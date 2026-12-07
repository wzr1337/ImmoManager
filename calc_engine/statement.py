"""Assembles the three per-tenant statement documents from calc_engine primitives.

Pure data-in/data-out — no DB or filesystem I/O. The caller (db/repositories + a
future scripts/run_billing.py) is responsible for gathering cost entries, meter
readings, and contract dates from SQLite and handing them to these builders.

Each CostTypeLine carries all four BGH formal-correctness elements
(docs/legal-requirements.md §6): total building cost, the distribution key used,
the arithmetic producing the tenant's share, and (at the statement level) the
advance payments deducted. tenant_share_calculation is always built as an f-string
from the exact same Decimal values feeding tenant_share_amount, so the two can never
drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from calc_engine import co2kostaufg, heizkostenv, proration
from calc_engine.apportionment import apportion_by_weights
from config.cost_types import label_for

DISTRIBUTION_KEY_LABELS = {
    "wohnflaeche": "Wohnfläche",
    "personenzahl": "Personenzahl",
    "stueck": "Stück",
    "verbrauch": "Verbrauch",
    "mea": "Miteigentumsanteil",
    "custom": "Individueller Schlüssel",
}


def _de(value: Decimal) -> str:
    return str(value).replace(".", ",")


def _de_money(value: Decimal) -> str:
    return f"{value:.2f}".replace(".", ",")


def _de_grouped(value: Decimal) -> str:
    whole, _, frac = f"{value.normalize():f}".partition(".")
    grouped = f"{int(whole):,}".replace(",", ".")
    return f"{grouped},{frac}" if frac else grouped


@dataclass(frozen=True)
class WegShare:
    """The unit's share of a cost type as the WEG-Einzelabrechnung states it: the
    building total, the key's name, its total and the unit's share of it."""

    key_label: str
    building_total: Decimal
    key_total: Decimal
    unit_share: Decimal

    @property
    def unit_cost(self) -> Decimal:
        return (self.building_total * self.unit_share / self.key_total).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )


# § 556a Abs. 1 BGB default key; its meaning does not depend on the property.
_BUILT_IN_KEY_EXPLANATIONS = {
    "Wohnfläche": "Fläche Ihrer Wohnung im Verhältnis zur Wohnfläche aller Wohnungen des "
    "Mietobjekts (§ 556a Abs. 1 BGB).",
}


@dataclass(frozen=True)
class WeightMap:
    """A distribution key's per-unit weights for one property, covering EVERY unit
    (occupied or vacant) — this is the denominator the standard formula uses
    regardless of occupancy. Vacancy is handled by dropping a unit's *computed
    share* afterwards (see calc_engine/vacancy.py), never by removing its weight
    beforehand, which would incorrectly redistribute its cost onto other tenants."""

    key: str  # 'wohnflaeche' | 'personenzahl' | 'stueck' | 'verbrauch' | 'mea' | 'custom'
    unit_label: str  # display unit, e.g. "m²", "Personen", "Stück"
    weights: dict[int, Decimal]  # unit_id -> weight


@dataclass(frozen=True)
class CostItem:
    invoice_date: date | None
    vendor_name: str | None
    description: str | None
    amount: Decimal


@dataclass(frozen=True)
class CostTypeLine:
    cost_type_code: int
    cost_type_name: str
    total_building_cost: Decimal | None  # None: assigned to the unit alone, nothing split
    distribution_key_description: str
    tenant_share_calculation: str
    tenant_share_amount: Decimal
    unit_cost: Decimal
    period_description: str
    items: tuple[CostItem, ...] = ()
    weg_key: bool = False


@dataclass(frozen=True)
class BetriebskostenStatement:
    tenant_name: str
    tenant_address: str
    unit_label: str
    property_label: str
    property_address: str
    billing_period_start: date
    billing_period_end: date
    deadline_date: date
    cost_lines: list[CostTypeLine]
    total_tenant_cost: Decimal
    advance_payments_total: Decimal
    balance: Decimal  # positive = Nachzahlung, negative = Guthaben
    # BGH: the tenant must be able to understand each key; (label, text) per key used.
    key_explanations: tuple[tuple[str, str], ...] = ()


def build_betriebskosten_statement(
    *,
    tenant_name: str,
    tenant_address: str,
    unit_label: str,
    property_label: str,
    property_address: str,
    billing_period_start: date,
    billing_period_end: date,
    deadline_date: date,
    contract_start: date,
    contract_end: date | None,
    tenant_unit_id: int,
    cost_totals_by_type: dict[int, Decimal],  # cost_type_code -> total_building_cost for the year
    distribution_key_by_type: dict[
        int, str
    ],  # cost_type_code -> resolved key (contract override or property default)
    weight_maps: dict[str, WeightMap],  # distribution key -> WeightMap
    advance_payments_total: Decimal,
    cost_type_names: dict[int, str] | None = None,  # contract wording; BetrKV label otherwise
    cost_items_by_type: dict[int, tuple[CostItem, ...]] | None = None,
    # § 556a Abs. 3 BGB: for a rented Eigentumswohnung the WEG key applies, so the
    # booked amount is already the unit's cost and only the rental days split it.
    weg_shares_by_type: dict[int, WegShare] | None = None,
    key_explanations: dict[str, str] | None = None,  # key label -> plain-language meaning
    # Costs assessed for the unit alone (e.g. Grundsteuerbescheid of an Eigentumswohnung):
    # code -> label shown as key. Only the rental days split them.
    direct_costs_by_type: dict[int, str] | None = None,
) -> BetriebskostenStatement:
    occupied, total_period_days = proration.occupied_days(
        billing_period_start, billing_period_end, contract_start, contract_end
    )

    lines: list[CostTypeLine] = []
    used_keys: list[str] = []
    for cost_type_code, total_cost in cost_totals_by_type.items():
        items = tuple((cost_items_by_type or {}).get(cost_type_code, ()))
        # The annex lets the tenant re-add the invoices; a mismatch would make the
        # statement contradict itself.
        if items and sum((item.amount for item in items), Decimal(0)) != total_cost:
            raise ValueError(f"cost items for type {cost_type_code} do not add up to {total_cost}")
        weg_share = (weg_shares_by_type or {}).get(cost_type_code)
        direct_label = (direct_costs_by_type or {}).get(cost_type_code)
        if direct_label is not None:
            building_total = None
            unit_cost = total_cost
            key_label = direct_label
            key_description = direct_label
            calculation = f"{_de_money(total_cost)} € : {total_period_days} Tage x {occupied} Tage"
        elif weg_share is not None:
            if weg_share.unit_cost != total_cost:
                raise ValueError(
                    f"WEG key for type {cost_type_code} gives {weg_share.unit_cost}, "
                    f"booked amount is {total_cost}"
                )
            building_total = weg_share.building_total
            unit_cost = total_cost
            key_label = weg_share.key_label
            key_description = (
                f"{weg_share.key_label} {_de_grouped(weg_share.unit_share)} / "
                f"{_de_grouped(weg_share.key_total)}"
            )
            calculation = (
                f"{_de_money(building_total)} € : {_de_grouped(weg_share.key_total)} "
                f"x {_de_grouped(weg_share.unit_share)} = {_de_money(unit_cost)} € "
                f": {total_period_days} Tage x {occupied} Tage"
            )
        else:
            weight_map = weight_maps[distribution_key_by_type[cost_type_code]]
            building_total = total_cost
            key_label = DISTRIBUTION_KEY_LABELS[weight_map.key]
            unit_cost = apportion_by_weights(total_cost, weight_map.weights)[tenant_unit_id]
            total_weight = sum(weight_map.weights.values())
            tenant_weight = weight_map.weights[tenant_unit_id]
            key_description = (
                f"{DISTRIBUTION_KEY_LABELS[weight_map.key]} {_de_grouped(tenant_weight)} / "
                f"{_de_grouped(total_weight)} {weight_map.unit_label}"
            )
            calculation = (
                f"{_de_money(total_cost)} € : {_de(total_weight)} {weight_map.unit_label} "
                f"x {_de(tenant_weight)} {weight_map.unit_label} : {total_period_days} Tage "
                f"x {occupied} Tage"
            )
        tenant_share = proration.prorate_flat(unit_cost, occupied, total_period_days)
        if key_label not in used_keys:
            used_keys.append(key_label)

        lines.append(
            CostTypeLine(
                cost_type_code=cost_type_code,
                cost_type_name=(cost_type_names or {}).get(
                    cost_type_code, label_for(cost_type_code)
                ),
                total_building_cost=building_total,
                distribution_key_description=key_description,
                tenant_share_calculation=calculation,
                tenant_share_amount=tenant_share,
                unit_cost=unit_cost,
                period_description=f"{occupied} / {total_period_days} Tage",
                weg_key=weg_share is not None and direct_label is None,
                items=items,
            )
        )

    total_tenant_cost = sum((line.tenant_share_amount for line in lines), Decimal(0))
    balance = total_tenant_cost - advance_payments_total

    texts = _BUILT_IN_KEY_EXPLANATIONS | (key_explanations or {})
    missing = [label for label in used_keys if label not in texts]
    if missing:
        raise ValueError(f"no explanation for distribution key(s): {', '.join(missing)}")

    return BetriebskostenStatement(
        tenant_name=tenant_name,
        tenant_address=tenant_address,
        unit_label=unit_label,
        property_label=property_label,
        property_address=property_address,
        billing_period_start=billing_period_start,
        billing_period_end=billing_period_end,
        deadline_date=deadline_date,
        cost_lines=lines,
        total_tenant_cost=total_tenant_cost,
        advance_payments_total=advance_payments_total,
        balance=balance,
        key_explanations=tuple((label, texts[label]) for label in used_keys),
    )


@dataclass(frozen=True)
class MeterLine:
    meter_id: str
    meter_type: str
    reading_old: Decimal
    reading_new: Decimal

    @property
    def consumption(self) -> Decimal:
        return self.reading_new - self.reading_old


@dataclass(frozen=True)
class WasserStatement:
    tenant_name: str
    tenant_address: str
    unit_label: str
    property_label: str
    property_address: str
    billing_period_start: date
    billing_period_end: date
    meter_lines: list[MeterLine]
    tenant_consumption_total: Decimal
    building_consumption_total: Decimal
    total_building_cost: Decimal
    tenant_share_calculation: str
    tenant_share_amount: Decimal
    advance_payments_total: Decimal
    balance: Decimal


def build_wasser_statement(
    *,
    tenant_name: str,
    tenant_address: str,
    unit_label: str,
    property_label: str,
    property_address: str,
    billing_period_start: date,
    billing_period_end: date,
    tenant_unit_id: int,
    meter_lines: list[MeterLine],
    consumption_by_unit: dict[int, Decimal],  # unit_id -> combined kalt+warm m3 for the year
    total_building_cost: Decimal,  # Gesamtverbrauchskosten + Abrechnungskosten + Zaehlermiete
    advance_payments_total: Decimal,
) -> WasserStatement:
    shares = apportion_by_weights(total_building_cost, consumption_by_unit)
    tenant_share = shares[tenant_unit_id]
    building_total = sum(consumption_by_unit.values())
    tenant_consumption = consumption_by_unit[tenant_unit_id]

    calculation = (
        f"{total_building_cost:.2f} € : {building_total} m³ "
        f"x {tenant_consumption} m³ = {tenant_share:.2f} €"
    )

    return WasserStatement(
        tenant_name=tenant_name,
        tenant_address=tenant_address,
        unit_label=unit_label,
        property_label=property_label,
        property_address=property_address,
        billing_period_start=billing_period_start,
        billing_period_end=billing_period_end,
        meter_lines=meter_lines,
        tenant_consumption_total=tenant_consumption,
        building_consumption_total=building_total,
        total_building_cost=total_building_cost,
        tenant_share_calculation=calculation,
        tenant_share_amount=tenant_share,
        advance_payments_total=advance_payments_total,
        balance=tenant_share - advance_payments_total,
    )


@dataclass(frozen=True)
class HeizkostenPoolResult:
    grundkosten_total: Decimal
    verbrauch_total: Decimal
    tenant_grundkosten: Decimal
    tenant_verbrauch: Decimal
    grundkosten_calculation: str
    verbrauch_calculation: str


@dataclass(frozen=True)
class HeizkostenStatement:
    tenant_name: str
    tenant_address: str
    unit_label: str
    property_label: str
    property_address: str
    billing_period_start: date
    billing_period_end: date
    gesamtkosten_liegenschaft: Decimal
    co2_landlord_share: Decimal
    heating: HeizkostenPoolResult
    warmwater: HeizkostenPoolResult | None
    metering_compliant: bool
    tenant_total_before_penalty: Decimal
    tenant_total: Decimal
    advance_payments_total: Decimal
    balance: Decimal


def build_heizkosten_statement(
    *,
    tenant_name: str,
    tenant_address: str,
    unit_label: str,
    property_label: str,
    property_address: str,
    billing_period_start: date,
    billing_period_end: date,
    contract_start: date,
    contract_end: date | None,
    tenant_unit_id: int,
    brennstoffkosten: Decimal,
    other_ancillary_costs: Decimal,
    co2_landlord_share: Decimal,
    warmwater_share_pct: Decimal | None,  # None => separately metered, no combined-system split
    heating_consumption_pct: Decimal,
    warmwater_consumption_pct: Decimal,
    pre1994_uninsulated: bool,
    metering_compliant: bool,
    wohnflaeche_heizung: dict[int, Decimal],
    wohnflaeche_warmwasser: dict[int, Decimal],
    heating_meter_readings: dict[int, Decimal],
    warmwater_meter_readings: dict[int, Decimal],
    gradtagstabelle: dict[int, Decimal],
    advance_payments_total: Decimal,
) -> HeizkostenStatement:
    gesamtkosten_liegenschaft = (
        co2kostaufg.deduct_landlord_co2_share(brennstoffkosten, co2_landlord_share)
        + other_ancillary_costs
    )

    if warmwater_share_pct is not None:
        heizkosten_pool, warmwasser_pool = heizkostenv.split_combined_system(
            gesamtkosten_liegenschaft, warmwater_share_pct
        )
    else:
        heizkosten_pool, warmwasser_pool = gesamtkosten_liegenschaft, None

    tenant_anteile, total_anteile = proration.gradtag_anteile(
        billing_period_start, billing_period_end, contract_start, contract_end, gradtagstabelle
    )

    heating_result = _build_pool_result(
        pool=heizkosten_pool,
        consumption_pct=heating_consumption_pct,
        pre1994_uninsulated=pre1994_uninsulated,
        wohnflaeche=wohnflaeche_heizung,
        meter_readings=heating_meter_readings,
        tenant_unit_id=tenant_unit_id,
        prorate=lambda full_share: proration.prorate_gradtag(
            full_share, tenant_anteile, total_anteile
        ),
        grundkosten_unit_label=f"1000 A. ({tenant_anteile:g} von {total_anteile:g} Anteilen)",
    )

    warmwater_result: HeizkostenPoolResult | None = None
    if warmwasser_pool is not None:
        occupied_m, total_m = proration.occupied_months(
            billing_period_start, billing_period_end, contract_start, contract_end
        )
        warmwater_result = _build_pool_result(
            pool=warmwasser_pool,
            consumption_pct=warmwater_consumption_pct,
            pre1994_uninsulated=False,
            wohnflaeche=wohnflaeche_warmwasser,
            meter_readings=warmwater_meter_readings,
            tenant_unit_id=tenant_unit_id,
            prorate=lambda full_share: proration.prorate_flat(full_share, occupied_m, total_m),
            grundkosten_unit_label=f"{total_m} Monate x {occupied_m} Monate",
        )

    tenant_total_before_penalty = (
        heating_result.tenant_grundkosten + heating_result.tenant_verbrauch
    )
    if warmwater_result is not None:
        tenant_total_before_penalty += (
            warmwater_result.tenant_grundkosten + warmwater_result.tenant_verbrauch
        )

    tenant_total = heizkostenv.apply_metering_penalty(
        tenant_total_before_penalty, metering_compliant
    )

    return HeizkostenStatement(
        tenant_name=tenant_name,
        tenant_address=tenant_address,
        unit_label=unit_label,
        property_label=property_label,
        property_address=property_address,
        billing_period_start=billing_period_start,
        billing_period_end=billing_period_end,
        gesamtkosten_liegenschaft=gesamtkosten_liegenschaft,
        co2_landlord_share=co2_landlord_share,
        heating=heating_result,
        warmwater=warmwater_result,
        metering_compliant=metering_compliant,
        tenant_total_before_penalty=tenant_total_before_penalty,
        tenant_total=tenant_total,
        advance_payments_total=advance_payments_total,
        balance=tenant_total - advance_payments_total,
    )


def _build_pool_result(
    *,
    pool: Decimal,
    consumption_pct: Decimal,
    pre1994_uninsulated: bool,
    wohnflaeche: dict[int, Decimal],
    meter_readings: dict[int, Decimal],
    tenant_unit_id: int,
    prorate,
    grundkosten_unit_label: str,
) -> HeizkostenPoolResult:
    grundkosten_total, verbrauch_total = heizkostenv.split_grundkosten_verbrauch(
        pool, consumption_pct, pre1994_uninsulated
    )

    grundkosten_full_shares = apportion_by_weights(grundkosten_total, wohnflaeche)
    tenant_grundkosten_full = grundkosten_full_shares[tenant_unit_id]
    tenant_grundkosten = prorate(tenant_grundkosten_full)

    verbrauch_shares = heizkostenv.apportion_consumption_pool(verbrauch_total, meter_readings)
    tenant_verbrauch = verbrauch_shares[tenant_unit_id]

    total_wohnflaeche = sum(wohnflaeche.values())
    tenant_wohnflaeche = wohnflaeche[tenant_unit_id]
    total_verbrauch = sum(meter_readings.values())
    tenant_verbrauch_reading = meter_readings[tenant_unit_id]

    grundkosten_calc = (
        f"{grundkosten_total:.2f} € : {total_wohnflaeche} m² x {tenant_wohnflaeche} m² "
        f"; {grundkosten_unit_label} = {tenant_grundkosten:.2f} €"
    )
    verbrauch_calc = (
        f"{verbrauch_total:.2f} € : {total_verbrauch} Einh. x {tenant_verbrauch_reading} Einh. "
        f"= {tenant_verbrauch:.2f} €"
    )

    return HeizkostenPoolResult(
        grundkosten_total=grundkosten_total,
        verbrauch_total=verbrauch_total,
        tenant_grundkosten=tenant_grundkosten,
        tenant_verbrauch=tenant_verbrauch,
        grundkosten_calculation=grundkosten_calc,
        verbrauch_calculation=verbrauch_calc,
    )
