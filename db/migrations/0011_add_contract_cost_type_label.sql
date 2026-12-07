-- Optional per-contract wording for an allowed cost type (e.g. "Abfallgebühren"
-- for BetrKV Nr. 8), so the statement names costs the way the Mietvertrag does.
-- Re-running fails with "duplicate column name", which scripts/init_db.py skips.
ALTER TABLE contract_cost_type_allowlist ADD COLUMN label TEXT;
