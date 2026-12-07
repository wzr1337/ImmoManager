-- BGH: a statement must explain each distribution key. WEG keys such as "MEA Whg."
-- mean something different per building, so their explanation is stored per property.
CREATE TABLE IF NOT EXISTS weg_key_explanations (
    property_id INTEGER NOT NULL REFERENCES properties (id) ON DELETE CASCADE,
    key_label TEXT NOT NULL,
    explanation TEXT NOT NULL,
    PRIMARY KEY (property_id, key_label)
);
