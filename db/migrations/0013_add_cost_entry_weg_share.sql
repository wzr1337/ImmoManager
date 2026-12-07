-- § 556a Abs. 3 BGB: a rented Eigentumswohnung is billed by the WEG key. The
-- statement must show the building total and the key behind the unit's amount
-- (docs/legal-requirements.md §6), so both are kept with the cost entry.
ALTER TABLE cost_entries ADD COLUMN weg_building_total_cents INTEGER;
ALTER TABLE cost_entries ADD COLUMN weg_key_label TEXT;
ALTER TABLE cost_entries ADD COLUMN weg_key_total TEXT;
ALTER TABLE cost_entries ADD COLUMN weg_unit_share TEXT;
