"""Nachtrag zum Mietvertrag: rent and Betriebskosten changed by mutual agreement.
A plain flowing .docx rather than the DIN-5008 vorlage, whose fixed-height body
box would clip clauses and signature lines; the DIN letter only accompanies it."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from calc_engine.rent_increase import AgreedAdjustment
from docgen import house_style
from docgen.format import fmt_date, fmt_money
from models.landlord import LandlordProfile
from models.tenant import Tenant

# BetrKV § 2 Nr. 1-16 in plain words, so the tenant sees what the reference covers.
_BETRKV_EXAMPLES = (
    "Grundsteuer, Wasserversorgung, Entwässerung einschließlich Niederschlagswasser, "
    "Heizung und Warmwasser, Aufzug, Straßenreinigung und Müllbeseitigung einschließlich "
    "Winterdienst, Gebäudereinigung und Ungezieferbekämpfung, Gartenpflege, Beleuchtung "
    "(Allgemeinstrom), Schornsteinreinigung, Sach- und Haftpflichtversicherung, Hauswart, "
    "Gemeinschafts-Antennen- bzw. Satellitenanlage, Einrichtungen für die Wäschepflege"
)
# § 2 Nr. 17 BetrKV: "sonstige" costs are only apportionable when named individually.
_SONSTIGE = ("Wartung der Feuerlöscher", "Wartung der Rauchwarnmelder")


def _add_paragraph(doc, text: str) -> None:
    paragraph = doc.add_paragraph()
    for index, piece in enumerate(text.split("**")):
        if piece:
            paragraph.add_run(piece).bold = index % 2 == 1


def _clauses(terms: AgreedAdjustment) -> list[tuple[str, list[str]]]:
    effective = f"**{fmt_date(terms.effective_date)}**"
    plain_effective = fmt_date(terms.effective_date)
    return [
        (
            "§ 1 Miete",
            [
                (
                    f"Die monatliche Nettokaltmiete wird mit Wirkung ab {effective} einvernehmlich "
                    f"von {fmt_money(terms.current_rent)} auf **{fmt_money(terms.new_rent)}** angepasst "
                    f"(+{terms.percent} %)."
                ),
            ],
        ),
        (
            "§ 2 Betriebskosten",
            [
                (
                    f"(1) Abweichend von § 3 Abs. 1 des Mietvertrags trägt der Mieter ab {plain_effective} "
                    "die Betriebskosten im Sinne von § 2 Nr. 1 bis 17 der Betriebskostenverordnung "
                    "(BetrKV) in der jeweils geltenden Fassung, soweit sie für die Wohnung anfallen. "
                    f"Dazu gehören insbesondere: {_BETRKV_EXAMPLES}."
                ),
                (
                    "(2) Als sonstige Betriebskosten nach § 2 Nr. 17 BetrKV werden vereinbart: "
                    f"{' und '.join(_SONSTIGE)}."
                ),
                (
                    "(3) Die Regelung in § 3 Abs. 1 des Mietvertrags, wonach der Mieter die Kosten "
                    "für Wasser selbst an den Versorger abführt, entfällt. Wasser- und "
                    "Abwasserkosten werden über die Betriebskostenabrechnung abgerechnet. Strom "
                    "bezieht der Mieter weiterhin selbst."
                ),
                (
                    "(4) Die Kosten werden nach dem Maßstab umgelegt, nach dem sie dem Vermieter in "
                    "der Abrechnung der Wohnungseigentümergemeinschaft zugeordnet werden "
                    "(§ 556a Abs. 3 BGB); verbrauchsabhängig erfasste Kosten nach Verbrauch."
                ),
            ],
        ),
        (
            "§ 3 Betriebskostenvorauszahlung",
            [
                (
                    f"Die monatliche Vorauszahlung auf die Betriebskosten beträgt ab {effective} "
                    f"**{fmt_money(terms.new_vorauszahlung)}** (bisher "
                    f"{fmt_money(terms.current_vorauszahlung)}). Über die Vorauszahlungen wird "
                    "jährlich abgerechnet."
                ),
            ],
        ),
        (
            "§ 4 Monatliche Zahlung",
            [
                (
                    f"Ab {effective} sind monatlich zu zahlen: Nettokaltmiete "
                    f"{fmt_money(terms.new_rent)} zuzüglich Betriebskostenvorauszahlung "
                    f"{fmt_money(terms.new_vorauszahlung)}, insgesamt **{fmt_money(terms.new_total)}** "
                    f"(bisher {fmt_money(terms.current_total)})."
                ),
            ],
        ),
        (
            "§ 5 Übrige Bestimmungen",
            ["Im Übrigen gelten die Bestimmungen des Mietvertrags unverändert fort."],
        ),
    ]


def render_nachtrag(
    *,
    terms: AgreedAdjustment,
    landlord: LandlordProfile,
    tenant: Tenant,
    unit_label: str,
    property_address: str,
    contract_start: date,
    output_path: Path,
) -> Path:
    doc = Document()
    house_style.apply(
        doc,
        title="Nachtrag zum Mietvertrag",
        sender=landlord.name,
        footer=f"{landlord.name} · {landlord.address}",
    )

    title = doc.add_heading("Nachtrag zum Wohnungsmietvertrag", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(
        f"zum Mietvertrag über {unit_label}, {property_address}, "
        f"Mietbeginn {fmt_date(contract_start)}"
    ).alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph(f"zwischen\n{landlord.name}, {landlord.address}\n– Vermieter –")
    doc.add_paragraph(f"und\n{tenant.full_name}, {tenant.address}\n– Mieter –")
    doc.add_paragraph("wird folgender Nachtrag vereinbart:")

    for heading, paragraphs in _clauses(terms):
        doc.add_heading(heading, level=2)
        for text in paragraphs:
            _add_paragraph(doc, text)

    doc.add_paragraph()
    signatures = doc.add_table(rows=3, cols=2)
    labels = (
        ("Ort, Datum", "Ort, Datum"),
        ("", ""),
        (f"Vermieter: {landlord.name}", f"Mieter: {tenant.full_name}"),
    )
    for row, (left, right) in zip(signatures.rows, labels, strict=True):
        row.cells[0].text = left
        row.cells[1].text = right
    for cell in signatures.rows[1].cells:
        cell.text = "\n\n______________________________"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return output_path
