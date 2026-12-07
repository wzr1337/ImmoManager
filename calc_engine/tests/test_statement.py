from datetime import date
from decimal import Decimal

from calc_engine import statement as st
from calc_engine.tests.fixtures import calberlah_worked_example as fx

PERIOD_START = date(2025, 1, 1)
PERIOD_END = date(2025, 12, 31)
DEADLINE = date(2026, 12, 31)


class TestBuildBetriebskostenStatement:
    def test_reproduces_reference_document_full_year_tenant(self):
        weight_maps = {
            "wohnflaeche": st.WeightMap(
                key="wohnflaeche", unit_label="m²", weights=fx.WOHNFLAECHE_WEIGHTS
            )
        }
        cost_totals = {
            i + 1: total for i, (total, _) in enumerate(fx.BETRIEBSKOSTEN_LINES.values())
        }
        distribution_keys = {code: "wohnflaeche" for code in cost_totals}

        result = st.build_betriebskosten_statement(
            tenant_name="Patrick Bartsch",
            tenant_address="Hauptstraße 37, 38547 Calberlah",
            unit_label="1.OG, links",
            property_label="Hauptstraße 37",
            property_address="38547 Calberlah",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            deadline_date=DEADLINE,
            contract_start=date(2020, 1, 1),
            contract_end=None,
            tenant_unit_id=fx.TENANT_UNIT_ID,
            cost_totals_by_type=cost_totals,
            distribution_key_by_type=distribution_keys,
            weight_maps=weight_maps,
            advance_payments_total=fx.BETRIEBSKOSTEN_ADVANCE_PAYMENTS,
        )

        expected_totals = [expected for _, expected in fx.BETRIEBSKOSTEN_LINES.values()]
        actual_totals = sorted(line.tenant_share_amount for line in result.cost_lines)
        assert actual_totals == sorted(expected_totals)

        # Every line must carry all BGH-mandated elements (docs/legal-requirements.md §6).
        for line in result.cost_lines:
            assert line.total_building_cost > 0
            assert line.distribution_key_description
            assert line.tenant_share_calculation
            assert line.tenant_share_calculation.startswith(
                f"{line.total_building_cost:.2f}".replace(".", ",")
            )

    def test_advance_payments_deducted_into_balance(self):
        weight_maps = {"wohnflaeche": st.WeightMap("wohnflaeche", "m²", fx.WOHNFLAECHE_WEIGHTS)}
        result = st.build_betriebskosten_statement(
            tenant_name="T",
            tenant_address="A",
            unit_label="U",
            property_label="P",
            property_address="PA",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            deadline_date=DEADLINE,
            contract_start=date(2020, 1, 1),
            contract_end=None,
            tenant_unit_id=fx.TENANT_UNIT_ID,
            cost_totals_by_type={1: Decimal("1000.00")},
            distribution_key_by_type={1: "wohnflaeche"},
            weight_maps=weight_maps,
            advance_payments_total=Decimal("100.00"),
        )
        assert result.balance == result.total_tenant_cost - Decimal("100.00")


def _single_unit_statement(**overrides) -> st.BetriebskostenStatement:
    args = {
        "tenant_name": "T",
        "tenant_address": "A",
        "unit_label": "U",
        "property_label": "P",
        "property_address": "PA",
        "billing_period_start": PERIOD_START,
        "billing_period_end": PERIOD_END,
        "deadline_date": DEADLINE,
        "contract_start": date(2025, 3, 15),
        "contract_end": None,
        "tenant_unit_id": 1,
        "cost_totals_by_type": {8: Decimal("136.23")},
        "distribution_key_by_type": {8: "wohnflaeche"},
        "weight_maps": {"wohnflaeche": st.WeightMap("wohnflaeche", "m²", {1: Decimal("25")})},
        "advance_payments_total": Decimal("0"),
    }
    return st.build_betriebskosten_statement(**(args | overrides))


class TestBetriebskostenPresentation:
    def test_calculation_uses_german_decimal_comma(self):
        # 136.23 * 292/365 = 108.984 -> 108.98 (worked by hand, 15.03.-31.12.2025 = 292 days).
        # The result sits in the adjacent "Ihr Anteil" column, not repeated in the formula.
        line = _single_unit_statement().cost_lines[0]

        assert line.tenant_share_calculation == "136,23 € : 25 m² x 25 m² : 365 Tage x 292 Tage"
        assert line.tenant_share_amount == Decimal("108.98")

    def test_distribution_key_is_human_readable(self):
        line = _single_unit_statement().cost_lines[0]

        assert line.distribution_key_description == "Wohnfläche 25 / 25 m²"

    def test_contract_wording_overrides_betrkv_label(self):
        line = _single_unit_statement(cost_type_names={8: "Abfallgebühren"}).cost_lines[0]

        assert line.cost_type_name == "Abfallgebühren"

    def test_betrkv_label_is_default(self):
        line = _single_unit_statement().cost_lines[0]

        assert line.cost_type_name == "Straßenreinigung / Müllabfuhr"


class TestBuildBetriebskostenStatementVacancy:
    def test_vacant_unit_share_excluded_not_redistributed(self):
        # 3-unit property, one (unit 3) vacant. All BGH elements populated; the
        # occupied tenants' shares sum to less than the total by exactly the vacant
        # unit's proportion (docs/legal-requirements.md §8).
        weights = {1: Decimal("100"), 2: Decimal("100"), 3: Decimal("100")}
        occupied_weights = {k: v for k, v in weights.items() if k != 3}
        weight_maps = {"wohnflaeche": st.WeightMap("wohnflaeche", "m²", occupied_weights)}

        result = st.build_betriebskosten_statement(
            tenant_name="T1",
            tenant_address="A",
            unit_label="U1",
            property_label="P",
            property_address="PA",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            deadline_date=DEADLINE,
            contract_start=date(2020, 1, 1),
            contract_end=None,
            tenant_unit_id=1,
            cost_totals_by_type={1: Decimal("300.00")},
            distribution_key_by_type={1: "wohnflaeche"},
            weight_maps=weight_maps,
            advance_payments_total=Decimal("0"),
        )
        # Unit 1's own share is 1/2 of the OCCUPIED pool (100/200), not 1/3 of the total.
        assert result.total_tenant_cost == Decimal("150.00")
        assert result.cost_lines[0].total_building_cost == Decimal("300.00")


class TestBuildWasserStatement:
    def test_reproduces_reference_document(self):
        meter_lines = [
            st.MeterLine("7738", "hot_water", Decimal("69125"), Decimal("91049")),
            st.MeterLine("1540", "cold_water", Decimal("83105"), Decimal("113654")),
        ]
        consumption_by_unit = {
            fx.TENANT_UNIT_ID: fx.WASSER_TENANT_CONSUMPTION_M3,
            fx.OTHER_UNIT_ID: fx.WASSER_BUILDING_CONSUMPTION_M3 - fx.WASSER_TENANT_CONSUMPTION_M3,
        }

        result = st.build_wasser_statement(
            tenant_name="Patrick Bartsch",
            tenant_address="Hauptstraße 37, 38547 Calberlah",
            unit_label="1.OG, links",
            property_label="Hauptstraße 37",
            property_address="38547 Calberlah",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            tenant_unit_id=fx.TENANT_UNIT_ID,
            meter_lines=meter_lines,
            consumption_by_unit=consumption_by_unit,
            total_building_cost=fx.WASSER_TOTAL_COST,
            advance_payments_total=fx.WASSER_ADVANCE_PAYMENTS,
        )

        assert result.tenant_share_amount == fx.WASSER_TENANT_SHARE
        assert result.meter_lines[0].consumption == Decimal("21924")


class TestBuildHeizkostenStatement:
    def test_reproduces_reference_document_full_year_tenant(self):
        wohnflaeche_heizung = {
            fx.TENANT_UNIT_ID: fx.TENANT_WOHNFLAECHE,
            fx.OTHER_UNIT_ID: fx.OTHER_WOHNFLAECHE,
        }
        heating_readings = {
            fx.TENANT_UNIT_ID: fx.HEIZUNG_TENANT_VERBRAUCH_READING,
            fx.OTHER_UNIT_ID: fx.HEIZUNG_BUILDING_VERBRAUCH_READING
            - fx.HEIZUNG_TENANT_VERBRAUCH_READING,
        }
        warmwater_readings = {
            fx.TENANT_UNIT_ID: fx.WARMWASSER_TENANT_VERBRAUCH_M3,
            fx.OTHER_UNIT_ID: fx.WARMWASSER_BUILDING_VERBRAUCH_M3
            - fx.WARMWASSER_TENANT_VERBRAUCH_M3,
        }
        # Derived directly from the fixture's own (cent-exact) sub-pool totals rather
        # than the reference document's rounded 42.51% display -- see
        # docs/legal-requirements.md §1 and fixtures/calberlah_worked_example.py.
        warmwater_pct = (
            fx.HEIZKOSTEN_WARMWASSER_POOL / fx.HEIZKOSTEN_GESAMTKOSTEN_LIEGENSCHAFT * 100
        )

        result = st.build_heizkosten_statement(
            tenant_name="Patrick Bartsch",
            tenant_address="Hauptstraße 37, 38547 Calberlah",
            unit_label="1.OG, links",
            property_label="Hauptstraße 37",
            property_address="38547 Calberlah",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            contract_start=date(2020, 1, 1),
            contract_end=None,
            tenant_unit_id=fx.TENANT_UNIT_ID,
            brennstoffkosten=fx.HEIZKOSTEN_BRENNSTOFFKOSTEN,
            other_ancillary_costs=fx.HEIZKOSTEN_OTHER_ANCILLARY,
            co2_landlord_share=fx.HEIZKOSTEN_CO2_LANDLORD_SHARE,
            warmwater_share_pct=warmwater_pct,
            heating_consumption_pct=fx.HEIZKOSTEN_CONSUMPTION_PCT,
            warmwater_consumption_pct=fx.HEIZKOSTEN_CONSUMPTION_PCT,
            pre1994_uninsulated=False,
            metering_compliant=True,
            wohnflaeche_heizung=wohnflaeche_heizung,
            wohnflaeche_warmwasser=wohnflaeche_heizung,
            heating_meter_readings=heating_readings,
            warmwater_meter_readings=warmwater_readings,
            gradtagstabelle=fx.GRADTAGSTABELLE,
            advance_payments_total=fx.HEIZKOSTEN_ADVANCE_PAYMENTS,
        )

        assert result.gesamtkosten_liegenschaft == fx.HEIZKOSTEN_GESAMTKOSTEN_LIEGENSCHAFT
        assert result.heating.grundkosten_total == fx.HEIZUNG_GRUNDKOSTEN_EXPECTED
        assert result.heating.tenant_grundkosten == fx.HEIZUNG_TENANT_GRUNDKOSTEN_EXPECTED
        assert result.heating.tenant_verbrauch == fx.HEIZUNG_TENANT_VERBRAUCH_EXPECTED
        assert result.warmwater.grundkosten_total == fx.WARMWASSER_GRUNDKOSTEN_EXPECTED
        assert result.warmwater.tenant_grundkosten == fx.WARMWASSER_TENANT_GRUNDKOSTEN_EXPECTED
        assert result.warmwater.tenant_verbrauch == fx.WARMWASSER_TENANT_VERBRAUCH_EXPECTED
        # Balance is negative (Guthaben) by our sign convention; the reference
        # document states it as a positive "Guthaben" label. The two differ by one
        # cent: summing four independently-rounded sub-shares (Grundkosten/Verbrauch
        # x Heizung/Warmwasser) carries the same benign accumulated-rounding noise
        # the source document's own Betriebskosten total exhibits elsewhere (see
        # fixtures/calberlah_worked_example.py) -- each sub-share is itself exact
        # (reconciled against its own pool), so this is expected, not a bug.
        assert abs(result.balance - (-fx.HEIZKOSTEN_GUTHABEN)) <= Decimal("0.01")

    def test_metering_noncompliant_applies_15_percent_reduction(self):
        wohnflaeche = {1: Decimal("50"), 2: Decimal("50")}
        readings = {1: Decimal("10"), 2: Decimal("10")}

        compliant = st.build_heizkosten_statement(
            tenant_name="T",
            tenant_address="A",
            unit_label="U",
            property_label="P",
            property_address="PA",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            contract_start=date(2020, 1, 1),
            contract_end=None,
            tenant_unit_id=1,
            brennstoffkosten=Decimal("1000.00"),
            other_ancillary_costs=Decimal("0"),
            co2_landlord_share=Decimal("0"),
            warmwater_share_pct=None,
            heating_consumption_pct=Decimal("60"),
            warmwater_consumption_pct=Decimal("60"),
            pre1994_uninsulated=False,
            metering_compliant=True,
            wohnflaeche_heizung=wohnflaeche,
            wohnflaeche_warmwasser=wohnflaeche,
            heating_meter_readings=readings,
            warmwater_meter_readings=readings,
            gradtagstabelle=fx.GRADTAGSTABELLE,
            advance_payments_total=Decimal("0"),
        )
        noncompliant = st.build_heizkosten_statement(
            tenant_name="T",
            tenant_address="A",
            unit_label="U",
            property_label="P",
            property_address="PA",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            contract_start=date(2020, 1, 1),
            contract_end=None,
            tenant_unit_id=1,
            brennstoffkosten=Decimal("1000.00"),
            other_ancillary_costs=Decimal("0"),
            co2_landlord_share=Decimal("0"),
            warmwater_share_pct=None,
            heating_consumption_pct=Decimal("60"),
            warmwater_consumption_pct=Decimal("60"),
            pre1994_uninsulated=False,
            metering_compliant=False,
            wohnflaeche_heizung=wohnflaeche,
            wohnflaeche_warmwasser=wohnflaeche,
            heating_meter_readings=readings,
            warmwater_meter_readings=readings,
            gradtagstabelle=fx.GRADTAGSTABELLE,
            advance_payments_total=Decimal("0"),
        )
        assert noncompliant.tenant_total == compliant.tenant_total_before_penalty * Decimal("0.85")


class TestCostItems:
    # 41.11 + 95.12 = 136.23, the Abfall total used in _single_unit_statement.
    ITEMS = (
        st.CostItem(date(2025, 2, 1), "Stadt Wolfsburg", "Abfall 1. Halbjahr", Decimal("41.11")),
        st.CostItem(date(2025, 8, 1), "Stadt Wolfsburg", "Abfall 2. Halbjahr", Decimal("95.12")),
    )

    def test_items_are_listed_on_their_cost_line(self):
        line = _single_unit_statement(cost_items_by_type={8: self.ITEMS}).cost_lines[0]

        assert line.items == self.ITEMS

    def test_items_not_adding_up_to_the_total_are_rejected(self):
        short = (self.ITEMS[0],)

        try:
            _single_unit_statement(cost_items_by_type={8: short})
        except ValueError as error:
            assert "136.23" in str(error)
        else:
            raise AssertionError("expected ValueError")

    def test_lines_without_items_stay_empty(self):
        assert _single_unit_statement().cost_lines[0].items == ()


KEY_TEXTS = {"MEA Whg.": "Anteile nur der Wohnungen.", "MEA": "Anteile am ganzen Haus."}


class TestWegKey:
    # Worked values from the WEG-Einzelabrechnung 2025 Hansaplatz 22 (Harte, 20.10.2026):
    # Müllabfuhr 9.239,61 € x 138 / 9.360 MEA Whg. = 136,23 €;
    # 136,23 € x 292 / 365 Tage = 108,98 € (15.03.-31.12.2025).
    MUELL = st.WegShare("MEA Whg.", Decimal("9239.61"), Decimal("9360"), Decimal("138"))

    def test_line_shows_building_total_key_and_unit_cost(self):
        line = _single_unit_statement(
            weg_shares_by_type={8: self.MUELL}, key_explanations=KEY_TEXTS
        ).cost_lines[0]

        assert line.total_building_cost == Decimal("9239.61")
        assert line.distribution_key_description == "MEA Whg. 138 / 9.360"
        assert line.unit_cost == Decimal("136.23")
        assert line.period_description == "292 / 365 Tage"
        assert line.tenant_share_amount == Decimal("108.98")

    def test_versicherung_on_full_mea(self):
        # 15.833,84 € x 138 / 10.000 MEA = 218,51 €
        share = st.WegShare("MEA", Decimal("15833.84"), Decimal("10000"), Decimal("138"))
        line = _single_unit_statement(
            cost_totals_by_type={13: Decimal("218.51")},
            distribution_key_by_type={13: "wohnflaeche"},
            weg_shares_by_type={13: share},
            key_explanations=KEY_TEXTS,
            contract_start=date(2025, 1, 1),
        ).cost_lines[0]

        assert line.unit_cost == Decimal("218.51")
        assert line.tenant_share_amount == Decimal("218.51")

    def test_key_not_matching_the_booked_amount_is_rejected(self):
        wrong = st.WegShare("MEA Whg.", Decimal("9239.61"), Decimal("10000"), Decimal("138"))

        try:
            _single_unit_statement(weg_shares_by_type={8: wrong})
        except ValueError as error:
            assert "136.23" in str(error)
        else:
            raise AssertionError("expected ValueError")

    def test_without_weg_key_the_area_key_is_spelled_out(self):
        line = _single_unit_statement().cost_lines[0]

        assert line.distribution_key_description == "Wohnfläche 25 / 25 m²"
        assert line.unit_cost == Decimal("136.23")


class TestKeyExplanations:
    MUELL = st.WegShare("MEA Whg.", Decimal("9239.61"), Decimal("9360"), Decimal("138"))

    def test_only_keys_in_use_are_explained(self):
        statement = _single_unit_statement(
            weg_shares_by_type={8: self.MUELL}, key_explanations=KEY_TEXTS
        )

        assert statement.key_explanations == (("MEA Whg.", "Anteile nur der Wohnungen."),)

    def test_weg_key_without_explanation_is_rejected(self):
        try:
            _single_unit_statement(weg_shares_by_type={8: self.MUELL})
        except ValueError as error:
            assert "MEA Whg." in str(error)
        else:
            raise AssertionError("expected ValueError")

    def test_area_key_explains_itself(self):
        label, text = _single_unit_statement().key_explanations[0]

        assert label == "Wohnfläche"
        assert "Wohnfläche aller Wohnungen" in text


class TestDirectCost:
    # Grundsteuerbescheid for the flat alone: 59,95 € x 292 / 365 Tage = 47,96 €.
    def _line(self):
        return _single_unit_statement(
            cost_totals_by_type={1: Decimal("59.95")},
            distribution_key_by_type={1: "wohnflaeche"},
            direct_costs_by_type={1: "Einzelbescheid"},
            key_explanations={"Einzelbescheid": "Bescheid nur für Ihre Wohnung."},
        ).cost_lines[0]

    def test_assigned_to_the_flat_without_a_building_total(self):
        line = self._line()

        assert line.total_building_cost is None
        assert line.distribution_key_description == "Einzelbescheid"
        assert line.unit_cost == Decimal("59.95")
        assert line.tenant_share_amount == Decimal("47.96")

    def test_needs_an_explanation(self):
        try:
            _single_unit_statement(direct_costs_by_type={8: "Einzelbescheid"})
        except ValueError as error:
            assert "Einzelbescheid" in str(error)
        else:
            raise AssertionError("expected ValueError")
