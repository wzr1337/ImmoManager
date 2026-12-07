"""DIN-5008 letters (Anschreiben) built from the same calc_engine results the
statements use. The layout lives in docgen/din5008/vorlage.docx; this module only
supplies the text."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from calc_engine.rent_increase import AgreedAdjustment, RentIncreaseCheck
from calc_engine.statement import BetriebskostenStatement
from docgen.din5008.build_brief import build
from docgen.format import fmt_date, fmt_money
from models.landlord import LandlordProfile
from models.tenant import Tenant

_GREETING_CLOSING = "Mit freundlichen Grüßen"
_ABSENDER_MAX_CHARS = 60


def _sender_fields(landlord: LandlordProfile, today: date) -> dict:
    footer = [landlord.name]
    if landlord.bank_iban:
        bank = f"IBAN {landlord.bank_iban}"
        if landlord.bank_bic:
            bank += f" · BIC {landlord.bank_bic}"
        footer = [f"{landlord.name} · {bank}"]
    contact = [
        line
        for line in (
            f"Telefon:\t{landlord.contact_phone}" if landlord.contact_phone else None,
            f"E-Mail:\t\t{landlord.contact_email}" if landlord.contact_email else None,
        )
        if line
    ]
    address = f"{landlord.street} {landlord.house_number}, {landlord.postal_code} {landlord.city}"
    absender = f"{landlord.name}, {address}"
    # The vorlage's return-address box is fixed-width and clips a second line.
    if len(absender) > _ABSENDER_MAX_CHARS and landlord.short_name:
        absender = f"{landlord.short_name}, {address}"
    return {
        "absender": absender,
        "kontakt": contact + [""],
        "datum": f"{landlord.city}, {fmt_date(today)}",
        "footer": footer,
    }


def abrechnung_anschreiben(
    statement: BetriebskostenStatement, landlord: LandlordProfile, *, today: date
) -> dict:
    amount = f"**{fmt_money(abs(statement.balance))}**"
    outcome = (
        f"Es ergibt sich eine Nachzahlung von {amount}. Bitte überweisen Sie den Betrag "
        "innerhalb von 30 Tagen auf das Mietkonto."
        if statement.balance > 0
        else f"Es ergibt sich ein Guthaben von {amount}. Bitte teilen Sie uns Ihre "
        "Bankverbindung (IBAN und Kontoinhaber) mit, dann überweisen wir Ihnen den Betrag."
    )
    year = statement.billing_period_end.year
    return {
        **_sender_fields(landlord, today),
        "empfaenger": [statement.tenant_name, *statement.tenant_address.split(", ")],
        "betreff": f"Betriebskostenabrechnung {statement.billing_period_end.year}",
        "body": [
            f"Guten Tag {statement.tenant_name},",
            f"anbei die Betriebskostenabrechnung {year} für {statement.property_label}.",
            (
                f"Ihr Anteil an den Kosten beträgt {fmt_money(statement.total_tenant_cost)}, "
                f"Ihre Vorauszahlungen {fmt_money(statement.advance_payments_total)}. {outcome}"
            ),
            f"{_GREETING_CLOSING}\n{landlord.name}",
        ],
    }


def mieterhoehung_schreiben(
    *,
    landlord: LandlordProfile,
    tenant: Tenant,
    unit_label: str,
    property_address: str,
    current_rent: Decimal,
    check: RentIncreaseCheck,
    begruendung: str,
    today: date,
) -> dict:
    return {
        **_sender_fields(landlord, today),
        "empfaenger": [tenant.full_name, tenant.street, f"{tenant.postal_code} {tenant.city}"],
        "betreff": "Mieterhöhungsverlangen gemäß § 558 BGB",
        "body": [
            f"Guten Tag {tenant.full_name},",
            (
                f"für {unit_label} ({property_address}) bitten wir Sie um Zustimmung "
                f"zur Erhöhung der monatlichen Nettokaltmiete von {fmt_money(current_rent)} auf "
                f"**{fmt_money(check.new_rent)}**. Das entspricht einer Erhöhung um "
                f"{fmt_money(check.new_rent - current_rent)} ({check.increase_pct} %). "
                f"Die erhöhte Miete soll ab **{fmt_date(check.effective_date)}** gelten."
            ),
            f"Begründung: {begruendung}",
            (
                f"Bitte stimmen Sie der Erhöhung bis zum **{fmt_date(check.zustimmungsfrist_end)}** "
                "schriftlich oder in Textform zu. Bei Zustimmung schulden Sie die erhöhte Miete "
                f"gemäß § 558b BGB ab {fmt_date(check.effective_date)}."
            ),
            f"{_GREETING_CLOSING}\n{landlord.name}",
        ],
    }


def nachtrag_anschreiben(
    *,
    landlord: LandlordProfile,
    tenant: Tenant,
    unit_label: str,
    terms: AgreedAdjustment,
    contract_start: date,
    reply_by: date,
    today: date,
) -> dict:
    effective = f"**{fmt_date(terms.effective_date)}**"
    percent = str(terms.percent).replace(".", ",")
    return {
        **_sender_fields(landlord, today),
        "empfaenger": [tenant.full_name, tenant.street, f"{tenant.postal_code} {tenant.city}"],
        "betreff": "Nachtrag zum Mietvertrag",
        "body": [
            f"Guten Tag {tenant.full_name},",
            (
                f"die Miete für {unit_label} ist seit Mietbeginn am {fmt_date(contract_start)} "
                f"unverändert. Ab dem {effective} möchten wir sie um {percent} % auf "
                f"**{fmt_money(terms.new_rent)}** anheben."
            ),
            (
                "Außerdem sollen künftig alle Betriebskosten umgelegt werden, die für die Wohnung "
                "tatsächlich anfallen, auch Wasser und Abwasser. Die monatliche Vorauszahlung "
                f"steigt dafür von {fmt_money(terms.current_vorauszahlung)} auf "
                f"**{fmt_money(terms.new_vorauszahlung)}**. Insgesamt zahlen Sie dann monatlich "
                f"**{fmt_money(terms.new_total)}** statt {fmt_money(terms.current_total)}."
            ),
            (
                "Der Nachtrag zum Mietvertrag liegt in zwei Exemplaren bei. Wenn Sie "
                "einverstanden sind, schicken Sie uns bitte ein unterschriebenes Exemplar bis zum "
                f"**{fmt_date(reply_by)}** zurück."
            ),
            f"{_GREETING_CLOSING}\n{landlord.name}",
        ],
    }


def render_brief(content: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    build(content, str(output_path))
    return output_path
