"""Converts generated .docx documents to PDF and sends them to the landlord's Telegram
chat(s) (TELEGRAM_ALLOWED_CHAT_IDS) via the bot.

Usage:
    python -m scripts.send_to_telegram data/generated/1/2025/*.docx --caption "BK 2025"

Needs LibreOffice (`soffice` or `libreoffice`) on PATH for the conversion."""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from telegram import Bot

from config.settings import load_settings


def to_pdf(document: Path) -> Path:
    if document.suffix.lower() == ".pdf":
        return document
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office is None:
        raise SystemExit("LibreOffice not found on PATH -- needed for docx -> pdf")
    subprocess.run(
        [
            office,
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(document.parent),
            str(document),
        ],
        check=True,
        capture_output=True,
    )
    pdf = document.with_suffix(".pdf")
    if not pdf.exists():
        raise SystemExit(f"conversion produced no PDF for {document.name}")
    return pdf


async def send(pdfs: list[Path], caption: str | None) -> None:
    settings = load_settings()
    if not settings.telegram_bot_token or not settings.telegram_allowed_chat_ids:
        raise SystemExit("TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_IDS must be set")
    async with Bot(settings.telegram_bot_token) as bot:
        for chat_id in settings.telegram_allowed_chat_ids:
            for pdf in pdfs:
                with pdf.open("rb") as handle:
                    await bot.send_document(
                        chat_id=chat_id, document=handle, filename=pdf.name, caption=caption
                    )
                print(f"sent {pdf.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", nargs="+", type=Path)
    parser.add_argument("--caption")
    parser.add_argument("--no-send", action="store_true", help="only convert to PDF")
    args = parser.parse_args()

    pdfs = [to_pdf(d) for d in args.documents]
    if args.no_send:
        print("\n".join(str(p) for p in pdfs))
        return
    asyncio.run(send(pdfs, args.caption))


if __name__ == "__main__":
    main()
