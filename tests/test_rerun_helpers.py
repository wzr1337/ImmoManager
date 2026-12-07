import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from db.repositories import billing_repo, invoice_repo, tenant_repo
from models.tenant import Tenant

SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


@pytest.fixture
def conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA.read_text())
    conn.execute("PRAGMA foreign_keys = OFF")
    yield conn
    conn.close()


def _run(conn) -> int:
    return billing_repo.create_run(
        conn,
        property_id=1,
        billing_year=2025,
        period_start=date(2025, 1, 1),
        period_end=date(2025, 12, 31),
    )


class TestDeleteRun:
    def test_generated_run_can_be_deleted_and_recreated(self, conn):
        _run(conn)

        billing_repo.delete_unsent_run(conn, property_id=1, billing_year=2025)

        assert _run(conn)

    def test_sent_run_is_kept(self, conn):
        # Once a statement has gone out it is the legal record; never overwrite it silently.
        run_id = _run(conn)
        billing_repo.set_run_status(conn, run_id, "sent")

        with pytest.raises(ValueError):
            billing_repo.delete_unsent_run(conn, property_id=1, billing_year=2025)

        assert billing_repo.get_run(conn, run_id) is not None


class TestSetTenantAddress:
    def test_address_is_updated(self, conn):
        tenant_id = tenant_repo.create(
            conn, Tenant(0, "Erika", "Beispiel", "Hansaplatz", "38448", "Wolfsburg")
        )

        tenant_repo.set_address(
            conn, tenant_id, street="ehemals Hansaplatz 22", postal_code="38448", city="Wolfsburg"
        )

        assert tenant_repo.get(conn, tenant_id).address == "ehemals Hansaplatz 22, 38448 Wolfsburg"


class TestSetInvoiceCostType:
    def test_hausgeld_moves_out_of_the_apportionable_totals(self, conn):
        conn.execute(
            "INSERT INTO cost_entries (id, property_id, cost_type_code, is_apportionable, "
            "billing_year, amount_cents, entry_method) VALUES (21, 1, 17, 1, 2025, 89251, 'manual')"
        )

        invoice_repo.set_cost_type(conn, 21, 105)

        assert invoice_repo.totals_by_cost_type(conn, 1, 2025) == {}

    def test_moves_into_apportionable_totals(self, conn):
        conn.execute(
            "INSERT INTO cost_entries (id, property_id, cost_type_code, is_apportionable, "
            "billing_year, amount_cents, entry_method) VALUES (5, 1, 105, 0, 2025, 13623, 'manual')"
        )

        invoice_repo.set_cost_type(conn, 5, 8)

        assert invoice_repo.totals_by_cost_type(conn, 1, 2025) == {8: Decimal("136.23")}


class TestWegShare:
    def test_weg_share_round_trips(self, conn):
        conn.execute(
            "INSERT INTO cost_entries (id, property_id, cost_type_code, is_apportionable, "
            "billing_year, amount_cents, entry_method) VALUES (37, 1, 8, 1, 2025, 13623, 'manual')"
        )

        invoice_repo.set_weg_share(
            conn,
            37,
            key_label="MEA Whg.",
            building_total=Decimal("9239.61"),
            key_total=Decimal("9360"),
            unit_share=Decimal("138"),
        )

        entry = invoice_repo.list_for_property_year(conn, 1, 2025)[0]
        assert entry.weg_key_label == "MEA Whg."
        assert entry.weg_building_total_cents == 923961
        assert entry.weg_key_total == Decimal("9360")
        assert entry.weg_unit_share == Decimal("138")


class TestSetText:
    def test_vendor_and_description_are_corrected(self, conn):
        conn.execute(
            "INSERT INTO cost_entries (id, property_id, cost_type_code, is_apportionable, "
            "billing_year, amount_cents, vendor_name, description, entry_method) VALUES "
            "(37, 1, 8, 1, 2025, 13623, 'Hausverwaltung_Harte', 'Muellabfuhr', 'manual')"
        )

        invoice_repo.set_text(
            conn, 37, vendor="Hausverwaltung Harte GmbH & Co. KG", description="Müllabfuhr"
        )

        entry = invoice_repo.list_for_property_year(conn, 1, 2025)[0]
        assert entry.vendor_name == "Hausverwaltung Harte GmbH & Co. KG"
        assert entry.description == "Müllabfuhr"

    def test_omitted_field_stays(self, conn):
        conn.execute(
            "INSERT INTO cost_entries (id, property_id, cost_type_code, is_apportionable, "
            "billing_year, amount_cents, vendor_name, description, entry_method) VALUES "
            "(38, 1, 9, 1, 2025, 6737, 'Harte', 'Hausreinigung', 'manual')"
        )

        invoice_repo.set_text(conn, 38, vendor="Hausverwaltung Harte GmbH & Co. KG")

        assert invoice_repo.list_for_property_year(conn, 1, 2025)[0].description == "Hausreinigung"


class TestKeyExplanationRepo:
    def test_explanation_round_trips_and_overwrites(self, conn):
        from db.repositories import property_repo

        property_repo.set_key_explanation(conn, 1, "MEA Whg.", "alt")
        property_repo.set_key_explanation(conn, 1, "MEA Whg.", "Anteile der Wohnungen.")

        assert property_repo.get_key_explanations(conn, 1) == {"MEA Whg.": "Anteile der Wohnungen."}


class TestDirectLabel:
    def test_direct_label_round_trips(self, conn):
        conn.execute(
            "INSERT INTO cost_entries (id, property_id, cost_type_code, is_apportionable, "
            "billing_year, amount_cents, entry_method) VALUES (20, 1, 1, 1, 2025, 5995, 'manual')"
        )

        invoice_repo.set_direct_label(conn, 20, "Einzelbescheid")

        assert (
            invoice_repo.list_for_property_year(conn, 1, 2025)[0].direct_label == "Einzelbescheid"
        )
