import zipfile
from datetime import date
from decimal import Decimal

from calc_engine import rent_increase as ri
from docgen import brief, nachtrag
from models.landlord import LandlordProfile
from models.tenant import Tenant

LANDLORD = LandlordProfile(
    name="Max Vermieter",
    street="Musterweg",
    house_number="1",
    postal_code="12345",
    city="Musterstadt",
)
TENANT = Tenant(
    id=1,
    first_name="Erika",
    last_name="Beispiel",
    street="Hansaplatz 22",
    postal_code="38448",
    city="Wolfsburg",
)


def _terms() -> ri.AgreedAdjustment:
    return ri.agreed_adjustment(
        current_rent=Decimal("420.00"),
        percent=Decimal("3"),
        current_vorauszahlung=Decimal("70.00"),
        new_vorauszahlung=Decimal("87.00"),
        effective_date=date(2027, 3, 1),
    )


class TestBuildTerms:
    def test_rent_and_total_worked_by_hand(self):
        # 420,00 * 1,03 = 432,60; 432,60 + 87,00 = 519,60; previously 420 + 70 = 490
        terms = _terms()

        assert terms.new_rent == Decimal("432.60")
        assert terms.new_total == Decimal("519.60")
        assert terms.current_total == Decimal("490.00")


def _text(path) -> str:
    from docx import Document

    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    return xml + "\n".join(p.text for p in Document(str(path)).paragraphs)


class TestNachtragDocument:
    def test_states_new_rent_advance_and_effective_date(self, tmp_path):
        path = nachtrag.render_nachtrag(
            terms=_terms(),
            landlord=LANDLORD,
            tenant=TENANT,
            unit_label="Wohnung 102 (EG)",
            property_address="Hansaplatz 22, 38448 Wolfsburg",
            contract_start=date(2025, 3, 15),
            output_path=tmp_path / "nachtrag.docx",
        )

        text = _text(path)
        assert "von 420,00 € auf 432,60 €" in text
        assert "01.03.2027" in text
        assert "87,00 €" in text
        assert "519,60 €" in text
        assert "15.03.2025" in text

    def test_names_sonstige_betriebskosten_individually(self, tmp_path):
        # § 2 Nr. 17 BetrKV: sonstige costs are only apportionable if named individually.
        path = nachtrag.render_nachtrag(
            terms=_terms(),
            landlord=LANDLORD,
            tenant=TENANT,
            unit_label="Wohnung 102 (EG)",
            property_address="Hansaplatz 22, 38448 Wolfsburg",
            contract_start=date(2025, 3, 15),
            output_path=tmp_path / "nachtrag.docx",
        )

        text = _text(path)
        assert "Wartung der Feuerlöscher" in text
        assert "Wartung der Rauchwarnmelder" in text
        assert "§ 556a Abs. 3 BGB" in text


class TestNachtragAnschreiben:
    def test_letter_summarises_change_and_asks_for_signature(self):
        content = brief.nachtrag_anschreiben(
            landlord=LANDLORD,
            tenant=TENANT,
            unit_label="Wohnung 102 (EG)",
            terms=_terms(),
            contract_start=date(2025, 3, 15),
            reply_by=date(2027, 1, 31),
            today=date(2026, 12, 7),
        )

        text = " ".join(content["body"]).replace("**", "")
        assert "432,60 €" in text
        assert "87,00 €" in text
        assert "519,60 €" in text
        assert "bis zum 31.01.2027" in text
        assert len(content["betreff"]) <= 40
        assert "Wohnung Wohnung" not in text
        assert "seit Mietbeginn am 15.03.2025" in text


class TestNachtragHouseStyle:
    def test_has_header_footer_and_black_headings(self, tmp_path):
        from docx import Document

        path = nachtrag.render_nachtrag(
            terms=_terms(),
            landlord=LANDLORD,
            tenant=TENANT,
            unit_label="Wohnung 102 (EG)",
            property_address="Hansaplatz 22, 38448 Wolfsburg",
            contract_start=date(2025, 3, 15),
            output_path=tmp_path / "nachtrag.docx",
        )

        doc = Document(str(path))
        section = doc.sections[0]
        assert "Max Vermieter" in " ".join(p.text for p in section.header.paragraphs)
        assert "NUMPAGES" in section.footer._element.xml
        assert doc.styles["Heading 2"].font.color.theme_color is None


class TestNachtragKeyFiguresBold:
    def test_new_rent_advance_total_and_date_are_bold(self, tmp_path):
        from docx import Document

        path = nachtrag.render_nachtrag(
            terms=_terms(),
            landlord=LANDLORD,
            tenant=TENANT,
            unit_label="Wohnung 102 (EG)",
            property_address="Hansaplatz 22, 38448 Wolfsburg",
            contract_start=date(2025, 3, 15),
            output_path=tmp_path / "nachtrag.docx",
        )

        doc = Document(str(path))
        bold = {run.text for p in doc.paragraphs for run in p.runs if run.bold}
        for figure in ("432,60 €", "87,00 €", "519,60 €", "01.03.2027"):
            assert figure in bold
        assert "**" not in _text(path)
