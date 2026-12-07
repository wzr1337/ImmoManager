"""Drafts a Nachtrag zum Mietvertrag (rent + Betriebskosten changed by agreement,
§ 557 Abs. 1 BGB) plus a DIN-5008 Anschreiben for one contract.

Usage:
    python -m scripts.nachtrag --contract-id 2 --current-rent 420 --percent 3 \
        --vorauszahlung 87 --effective 2027-03-01 --reply-by 2027-01-31

Use this instead of scripts.mieterhoehung when no Mietspiegel/Vergleichsmiete
Begründung is available: the tenant may decline, but nothing is invalid for lack of
form. The Nettokaltmiete is not stored in the DB, so it is passed in."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calc_engine import rent_increase
from config.settings import load_settings
from db.connection import connect
from db.repositories import contract_repo, landlord_repo, property_repo, tenant_repo
from docgen import brief, nachtrag
from docgen.render import slug


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract-id", type=int, required=True)
    parser.add_argument("--current-rent", type=Decimal, required=True)
    parser.add_argument("--percent", type=Decimal, required=True)
    parser.add_argument("--vorauszahlung", type=Decimal, required=True, help="new monthly EUR")
    parser.add_argument("--effective", type=date.fromisoformat, required=True)
    parser.add_argument("--reply-by", type=date.fromisoformat, required=True)
    args = parser.parse_args()

    settings = load_settings()
    conn = connect(settings.db_path)
    try:
        landlord = landlord_repo.get(conn)
        contract = contract_repo.get(conn, args.contract_id)
        tenant = tenant_repo.get(conn, contract.tenant_id)
        unit = next(
            u
            for p in property_repo.list_all(conn)
            for u in property_repo.list_units(conn, p.id)
            if u.id == contract.unit_id
        )
        property_ = property_repo.get(conn, unit.property_id)
    finally:
        conn.close()

    terms = rent_increase.agreed_adjustment(
        current_rent=args.current_rent,
        percent=args.percent,
        current_vorauszahlung=Decimal(contract.monthly_vorauszahlung_nebenkosten_cents) / 100,
        new_vorauszahlung=args.vorauszahlung,
        effective_date=args.effective,
    )
    if terms.new_vorauszahlung < terms.current_vorauszahlung:
        print("NOTE: the new Vorauszahlung is lower than the current one.")

    stem = f"{slug(unit.label)}_{slug(tenant.last_name)}_{terms.effective_date.isoformat()}"
    output_dir = settings.generated_dir / "nachtrag"
    letter = brief.render_brief(
        brief.nachtrag_anschreiben(
            landlord=landlord,
            tenant=tenant,
            unit_label=unit.label,
            terms=terms,
            contract_start=contract.start_date,
            reply_by=args.reply_by,
            today=date.today(),
        ),
        output_dir / f"{stem}_anschreiben.docx",
    )
    document = nachtrag.render_nachtrag(
        terms=terms,
        landlord=landlord,
        tenant=tenant,
        unit_label=unit.label,
        property_address=property_.address,
        contract_start=contract.start_date,
        output_path=output_dir / f"{stem}_nachtrag.docx",
    )
    print(
        f"Kaltmiete {terms.current_rent} -> {terms.new_rent}, Vorauszahlung "
        f"{terms.current_vorauszahlung} -> {terms.new_vorauszahlung}, gesamt "
        f"{terms.current_total} -> {terms.new_total} ab {terms.effective_date}"
    )
    print(letter)
    print(document)


if __name__ == "__main__":
    main()
