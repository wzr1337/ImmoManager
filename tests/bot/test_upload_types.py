from pathlib import Path

from bot.handlers.invoice_intake import media_type_for, suffix_for_mime


class TestUploadTypes:
    def test_image_sent_as_file_keeps_its_format(self):
        assert suffix_for_mime("image/jpeg") == ".jpg"
        assert suffix_for_mime("image/png") == ".png"
        assert suffix_for_mime("image/webp") == ".webp"

    def test_formats_the_ocr_model_cannot_read_are_refused(self):
        assert suffix_for_mime("image/heic") is None
        assert suffix_for_mime(None) is None

    def test_media_type_follows_the_saved_file(self):
        assert media_type_for(Path("a.pdf")) == "application/pdf"
        assert media_type_for(Path("a.jpg")) == "image/jpeg"
        assert media_type_for(Path("a.png")) == "image/png"
