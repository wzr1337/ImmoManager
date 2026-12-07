---
name: nebenkostenabrechnung
description: Use when the landlord asks for a Nebenkosten- or Betriebskostenabrechnung for a property and year in ImmoManager, wants statements re-generated or sent as PDF via Telegram, or wants one combined with a Mieterhöhung or a Nachtrag zum Mietvertrag.
---

# Nebenkostenabrechnung erstellen

## Overview

Data lives only on the Pi: `ssh pi@nerderiapi5` (no `.local`, it does not resolve), repo `/home/pi/source/ImmoManager`. The local `data/immomanager.db` is empty. Every step is a script; no ad-hoc SQL, no money math outside `calc_engine`.

`run_billing` is the easy part. The statement is only as correct as the cost entries and the per-contract cost-type list, and both are usually wrong the first time.

Letters come from `docgen/brief.py`, which fills the vendored **din-5008-brief** template. REQUIRED: follow that skill's content rules (one page, Grußformel without punctuation, fixed text boxes clip overflow).

## Steps

On the Pi: `.venv/bin/python -m scripts.<name>`. Before writing anything: `cp data/immomanager.db data/immomanager.db.bak-$(date +%Y%m%d-%H%M%S)`.

1. **Ids**: `cli list-properties`, `cli list-contracts --property-id P`. Every contract active in year Y gets a statement, moved-out tenants included.
2. **Read the Mietvertrag yourself** (`cli list-documents --property-id P --category mietvertrag`, copy the PDF and read it). Its Betriebskosten clause decides what is billable. A lease naming items one by one allows only those. Store them in the lease's wording:
   `cli set-contract-cost-types --contract-id C --cost-types "1=Grundsteuer,8=Abfallgebühren,..."`
   If the user's statement contradicts the lease, quote the clause and ask.
3. **Cost entries**: `cli list-invoices --property-id P --billing-year Y`. Billable entries must be single BetrKV positions for this unit.
   - WEG units: take the unit's amounts from the **WEG-Einzelabrechnung for year Y** (arrives around autumn Y+1, often stored as a hausverwaltung document or a Telegram invoice of year Y+1; the bot books only its saldo). Add each position with `cli add-invoice ... --source-file`, then attach its Gesamtkosten and key from the same page: `cli set-invoice-weg-key --invoice-id N --building-total 9239.61 --key "MEA Whg." --key-total 9360 --unit-share 138`. The statement must show building cost and key (BGH); `run_billing` refuses a key that does not reproduce the booked amount. Each key needs a plain-language explanation once per property: `cli set-key-explanation --property-id P --key "MEA Whg." --text "..."` (what the total counts and why it differs from other keys).
   - Hausgeld-Vorschüsse and Abrechnungsspitzen are not Betriebskosten: `cli set-invoice-cost-type --invoice-id N --cost-type 105`.
   - Grundsteuer comes from the city's Grundbesitzabgabenbescheid. For an Eigentumswohnung it is assessed for the flat alone: `cli set-invoice-direct --invoice-id N --label Einzelbescheid` (plus a `set-key-explanation` for that label), never a pseudo key like Wohnfläche 25 / 25 m².
4. **Addresses**: a former tenant without a known new address: `cli set-tenant-address --tenant-id T --street "ehemals <Straße Nr>" ...`, and ask the user for the real one.
5. **Generate**: re-run? First `cli delete-billing-run --property-id P --billing-year Y` (refuses sent runs). Then `run_billing --property-id P --billing-year Y --din-letter`. Heiz- and Wasserkostenabrechnungen are not produced by it.
6. **Verify**: recompute one balance independently (share x days/365 per line, minus Vorauszahlung x days/365). `send_to_telegram <docx...> --no-send`, copy the PDFs to the Mac and read them: one line per table row (main table and annex; shorten long descriptions with `cli set-invoice-text`), nothing clipped in date, Betreff or return-address line, names and addresses complete, every key in the table explained below it, no ae/oe/ue in any text. Letters read like a private landlord wrote them: short, no bullet lists, no boilerplate such as "Für Fragen stehen wir gern zur Verfügung".
7. **Send**: confirm `TELEGRAM_ALLOWED_CHAT_IDS` is only the landlord (tenant data). `send_to_telegram <only this unit's PDFs> --caption "Review: ..."`.

Code changes: commit and push locally, then `git pull` on the Pi; never edit files on the Pi.

## Rent increase

§ 558 BGB needs a concrete Begründung (Mietspiegel field, 3 Vergleichswohnungen, Gutachten) and takes effect at the start of the 3rd month after Zugang: check a requested date against today. Without a Begründung use `scripts.nachtrag` (§ 557 agreement; also extends the cost types and sets the Vorauszahlung):
`scripts.nachtrag --contract-id C --current-rent 420 --percent 3 --vorauszahlung 87 --effective 2027-03-01 --reply-by 2027-01-31`
The current Nettokaltmiete is not in the DB; ask for it. The landlord does not want the Vorauszahlung lowered; propose a cost-covering figure (WEG-Wirtschaftsplan, umlagefähige Summe : 12) but the landlord decides.

## Invoices via the Telegram bot

Send scans as a photo or PDF; image files (JPG, PNG, WebP) work too, HEIC does not. Nothing saved in `data/invoices/incoming/` and no "invoice upload received" line in `journalctl -u immomanager-bot` means the bot never got the file.

## Common Mistakes

| Mistake | Fix |
|---|---|
| Hausgeld booked as code 17 and billed | Book the WEG positions one by one, Hausgeld to 105 |
| Hausgeld-Mahnung/Nachzahlung billed to the tenant | Not Betriebskosten; its costs arrive with next year's WEG statement |
| WEG position without `set-invoice-weg-key` | Statement shows only the unit amount; add building total and key |
| Texts with ae/oe/ue/ss instead of Umlaute | Write UTF-8 Umlaute and ß everywhere; fix with `cli set-invoice-text` |
| Trusting "X ist umlagefähig" without reading the lease | Read § Betriebskosten, quote it |
| Contract without cost-type list | `run_billing` then bills everything: set the list first |
| Sending before opening the PDF | Always render and read it |
| Effective date earlier than Zugang + 3 months | Tell the user the earliest possible date |

Deadline: statements must reach the tenant by 31.12. of Y+1 (§ 556 Abs. 3 BGB), or Nachzahlungen are lost.
