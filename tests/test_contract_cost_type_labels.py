import sqlite3
from pathlib import Path

import pytest

from db.repositories import contract_repo
from scripts.cli import parse_cost_type_list

SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


class TestParseCostTypeList:
    def test_plain_codes_have_no_label(self):
        assert parse_cost_type_list("1, 8,13") == {1: None, 8: None, 13: None}

    def test_code_with_contract_wording(self):
        assert parse_cost_type_list("8=Abfallgebühren,13=Gebäudeversicherung") == {
            8: "Abfallgebühren",
            13: "Gebäudeversicherung",
        }

    def test_rejects_non_numeric_code(self):
        with pytest.raises(SystemExit):
            parse_cost_type_list("Müll=Abfall")


class TestCostTypeLabelsRoundTrip:
    @pytest.fixture
    def conn(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA.read_text())
        conn.execute("PRAGMA foreign_keys = OFF")
        yield conn
        conn.close()

    def test_labels_are_stored_per_contract(self, conn):
        contract_repo.set_cost_type_allowlist(conn, 7, {1: None, 8: "Abfallgebühren"})

        assert contract_repo.get_cost_type_allowlist(conn, 7) == [1, 8]
        assert contract_repo.get_cost_type_labels(conn, 7) == {8: "Abfallgebühren"}
