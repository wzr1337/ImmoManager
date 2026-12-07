-- Costs assessed for one Eigentumswohnung alone (Grundsteuerbescheid) are not split
-- by any key; the label names that on the statement instead of a fake 25 / 25 m².
ALTER TABLE cost_entries ADD COLUMN direct_label TEXT;
