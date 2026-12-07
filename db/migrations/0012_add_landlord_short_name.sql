-- Short landlord name for the DIN-5008 return-address line, whose fixed-width text
-- box clips anything longer than about 60 characters. Re-running fails with
-- "duplicate column name", which scripts/init_db.py skips.
ALTER TABLE landlord_profile ADD COLUMN short_name TEXT;
