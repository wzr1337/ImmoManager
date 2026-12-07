import json

from bot.ocr.prompts import EXTRACT_INVOICE_TOOL, EXTRACTION_SYSTEM_PROMPT


def test_prompt_spells_german_words_with_umlauts():
    # The model copies the prompt's spelling into descriptions, which end up in the
    # tenant's statement.
    text = EXTRACTION_SYSTEM_PROMPT + json.dumps(EXTRACT_INVOICE_TOOL, ensure_ascii=False)

    for ascii_form in ("Muell", "Gebaeude", "Entwaesser", "Waesche", "umlagefaehig", "gebuehr"):
        assert ascii_form not in text
    assert "Müllabfuhr" in text
    assert "Umlaute" in text
