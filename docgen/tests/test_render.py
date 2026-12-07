from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor

from calc_engine import statement as st
from calc_engine.tests.fixtures import calberlah_worked_example as fx
from docgen import context_builder, render
from models.landlord import LandlordProfile

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
PERIOD_START = date(2025, 1, 1)
PERIOD_END = date(2025, 12, 31)
DEADLINE = date(2026, 12, 31)

LANDLORD = LandlordProfile(
    name="Wigand Thiele",
    street="Musterweg",
    house_number="1",
    postal_code="38547",
    city="Calberlah",
)


def _betriebskosten_statement():
    weight_maps = {"wohnflaeche": st.WeightMap("wohnflaeche", "m²", fx.WOHNFLAECHE_WEIGHTS)}
    cost_totals = {i + 1: total for i, (total, _) in enumerate(fx.BETRIEBSKOSTEN_LINES.values())}
    return st.build_betriebskosten_statement(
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
        distribution_key_by_type={code: "wohnflaeche" for code in cost_totals},
        weight_maps=weight_maps,
        advance_payments_total=fx.BETRIEBSKOSTEN_ADVANCE_PAYMENTS,
    )


class TestRenderBetriebskosten:
    def test_renders_without_unresolved_placeholders(self, tmp_path):
        context = context_builder.betriebskosten_context(_betriebskosten_statement(), LANDLORD)
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "betriebskostenabrechnung.docx",
            context=context,
            output_dir=tmp_path,
            property_slug="hauptstr-37",
            unit_label="1.OG links",
            tenant_lastname="Bartsch",
            billing_year=2025,
            document_type="betriebskosten",
        )
        assert output.exists()

    def test_garage_variant_renders(self, tmp_path):
        context = context_builder.betriebskosten_context(_betriebskosten_statement(), LANDLORD)
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "betriebskostenabrechnung_garage.docx",
            context=context,
            output_dir=tmp_path,
            property_slug="hauptstr-37",
            unit_label="Garage 1",
            tenant_lastname="Bartsch",
            billing_year=2025,
            document_type="betriebskosten",
        )
        assert output.exists()


def _render_betriebskosten(tmp_path, landlord=LANDLORD) -> Path:
    context = context_builder.betriebskosten_context(_betriebskosten_statement(), landlord)
    return render.render_statement(
        template_path=TEMPLATES_DIR / "betriebskostenabrechnung.docx",
        context=context,
        output_dir=tmp_path,
        property_slug="hauptstr-37",
        unit_label="1.OG links",
        tenant_lastname="Bartsch",
        billing_year=2025,
        document_type="betriebskosten",
    )


class TestBetriebskostenLayout:
    def test_ampersand_in_landlord_name_survives(self, tmp_path):
        landlord = replace(LANDLORD, name="Erika & Max Vermieter")

        section = Document(_render_betriebskosten(tmp_path, landlord)).sections[0]
        text = "\n".join(p.text for p in section.header.paragraphs + section.footer.paragraphs)

        assert "Erika & Max Vermieter" in text

    def test_cost_table_uses_small_font_so_the_calculation_fits(self, tmp_path):
        table = next(
            t
            for t in Document(_render_betriebskosten(tmp_path)).tables
            if t.rows[0].cells[0].text == "Kostenart"
        )

        sizes = {
            run.font.size
            for row in table.rows
            for cell in row.cells
            for paragraph in cell.paragraphs
            for run in paragraph.runs
            if run.text.strip()
        }
        assert sizes == {Pt(8)}


class TestRenderWasser:
    def test_renders_without_unresolved_placeholders(self, tmp_path):
        meter_lines = [
            st.MeterLine("7738", "hot_water", fx_dec("69125"), fx_dec("91049")),
            st.MeterLine("1540", "cold_water", fx_dec("83105"), fx_dec("113654")),
        ]
        consumption_by_unit = {
            fx.TENANT_UNIT_ID: fx.WASSER_TENANT_CONSUMPTION_M3,
            fx.OTHER_UNIT_ID: fx.WASSER_BUILDING_CONSUMPTION_M3 - fx.WASSER_TENANT_CONSUMPTION_M3,
        }
        statement = st.build_wasser_statement(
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
        context = context_builder.wasser_context(statement, LANDLORD)
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "wasserkostenabrechnung.docx",
            context=context,
            output_dir=tmp_path,
            property_slug="hauptstr-37",
            unit_label="1.OG links",
            tenant_lastname="Bartsch",
            billing_year=2025,
            document_type="wasser",
        )
        assert output.exists()


class TestRenderHeizkosten:
    def test_renders_without_unresolved_placeholders(self, tmp_path):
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
        warmwater_pct = (
            fx.HEIZKOSTEN_WARMWASSER_POOL / fx.HEIZKOSTEN_GESAMTKOSTEN_LIEGENSCHAFT * 100
        )

        statement = st.build_heizkosten_statement(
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
        context = context_builder.heizkosten_context(statement, LANDLORD)
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "heizkostenabrechnung.docx",
            context=context,
            output_dir=tmp_path,
            property_slug="hauptstr-37",
            unit_label="1.OG links",
            tenant_lastname="Bartsch",
            billing_year=2025,
            document_type="heizkosten",
        )
        assert output.exists()

    def test_noncompliant_metering_still_renders(self, tmp_path):
        wohnflaeche = {1: fx_dec("50"), 2: fx_dec("50")}
        readings = {1: fx_dec("10"), 2: fx_dec("10")}
        statement = st.build_heizkosten_statement(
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
            brennstoffkosten=fx_dec("1000.00"),
            other_ancillary_costs=fx_dec("0"),
            co2_landlord_share=fx_dec("0"),
            warmwater_share_pct=None,
            heating_consumption_pct=fx_dec("60"),
            warmwater_consumption_pct=fx_dec("60"),
            pre1994_uninsulated=False,
            metering_compliant=False,
            wohnflaeche_heizung=wohnflaeche,
            wohnflaeche_warmwasser=wohnflaeche,
            heating_meter_readings=readings,
            warmwater_meter_readings=readings,
            gradtagstabelle=fx.GRADTAGSTABELLE,
            advance_payments_total=fx_dec("0"),
        )
        context = context_builder.heizkosten_context(statement, LANDLORD)
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "heizkostenabrechnung.docx",
            context=context,
            output_dir=tmp_path,
            property_slug="p",
            unit_label="U",
            tenant_lastname="T",
            billing_year=2025,
            document_type="heizkosten",
        )
        assert output.exists()


def fx_dec(s: str):
    from decimal import Decimal

    return Decimal(s)


class TestHouseStyle:
    def test_statement_has_header_and_paged_footer(self, tmp_path):
        doc = Document(_render_betriebskosten(tmp_path))
        section = doc.sections[0]

        header = " ".join(p.text for p in section.header.paragraphs)
        footer_xml = section.footer._element.xml
        assert "Wigand Thiele" in header
        assert "Betriebskostenabrechnung" in header
        assert "Musterweg 1, 38547 Calberlah" in " ".join(p.text for p in section.footer.paragraphs)
        assert "NUMPAGES" in footer_xml

    def test_statement_is_black_and_white(self, tmp_path):
        doc = Document(_render_betriebskosten(tmp_path))
        for style_name in ("Heading 1", "Heading 2", "Normal"):
            color = doc.styles[style_name].font.color
            assert color.theme_color is None
            assert color.rgb in (None, RGBColor(0, 0, 0))


class TestCostItemsAnnex:
    def test_annex_lists_each_invoice(self, tmp_path):
        items = (
            st.CostItem(
                date(2025, 2, 1), "Stadt Wolfsburg", "Abfall 1. Halbjahr", Decimal("41.11")
            ),
            st.CostItem(
                date(2025, 8, 1), "Stadt Wolfsburg", "Abfall 2. Halbjahr", Decimal("95.12")
            ),
        )
        statement = st.build_betriebskosten_statement(
            tenant_name="T",
            tenant_address="A",
            unit_label="U",
            property_label="P",
            property_address="PA",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            deadline_date=DEADLINE,
            contract_start=date(2025, 1, 1),
            contract_end=None,
            tenant_unit_id=1,
            cost_totals_by_type={8: Decimal("136.23")},
            distribution_key_by_type={8: "wohnflaeche"},
            weight_maps={"wohnflaeche": st.WeightMap("wohnflaeche", "m²", {1: Decimal("25")})},
            advance_payments_total=Decimal("0"),
            cost_items_by_type={8: items},
        )
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "betriebskostenabrechnung.docx",
            context=context_builder.betriebskosten_context(statement, LANDLORD),
            output_dir=tmp_path,
            property_slug="p",
            unit_label="U",
            tenant_lastname="T",
            billing_year=2025,
            document_type="betriebskosten",
        )
        text = "\n".join(
            cell.text
            for table in Document(output).tables
            for row in table.rows
            for cell in row.cells
        )

        assert "01.02.2025" in text
        assert "Abfall 2. Halbjahr" in text
        assert "95,12 €" in text
        assert "{%" not in text


class TestHeaderTitlePosition:
    def test_no_inherited_centre_tab_in_header_style(self, tmp_path):
        doc = Document(_render_betriebskosten(tmp_path))

        assert len(doc.styles["Header"].paragraph_format.tab_stops) == 0


class TestWegKeyColumns:
    def test_table_shows_building_total_key_unit_cost_and_days(self, tmp_path):
        statement = st.build_betriebskosten_statement(
            tenant_name="T",
            tenant_address="A",
            unit_label="U",
            property_label="P",
            property_address="PA",
            billing_period_start=PERIOD_START,
            billing_period_end=PERIOD_END,
            deadline_date=DEADLINE,
            contract_start=date(2025, 3, 15),
            contract_end=None,
            tenant_unit_id=1,
            cost_totals_by_type={8: Decimal("136.23")},
            distribution_key_by_type={8: "wohnflaeche"},
            weight_maps={"wohnflaeche": st.WeightMap("wohnflaeche", "m²", {1: Decimal("25")})},
            advance_payments_total=Decimal("0"),
            weg_shares_by_type={
                8: st.WegShare("MEA Whg.", Decimal("9239.61"), Decimal("9360"), Decimal("138"))
            },
            key_explanations={"MEA Whg.": "Anteile nur der Wohnungen, ohne Garagen."},
        )
        output = render.render_statement(
            template_path=TEMPLATES_DIR / "betriebskostenabrechnung.docx",
            context=context_builder.betriebskosten_context(statement, LANDLORD),
            output_dir=tmp_path,
            property_slug="p",
            unit_label="U",
            tenant_lastname="T",
            billing_year=2025,
            document_type="betriebskosten",
        )
        doc = Document(output)
        cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
        text = "\n".join(p.text for p in doc.paragraphs)

        for expected in ("9.239,61 €", "MEA Whg. 138 / 9.360", "136,23 €", "292 / 365 Tage"):
            assert expected in cells
        assert "556a Abs. 3 BGB" in text
        assert "MEA Whg.: Anteile nur der Wohnungen, ohne Garagen." in text
