-- Expand the schema while keeping the previous version's read path.
ALTER TABLE customers ADD COLUMN display_name text
  GENERATED ALWAYS AS (full_name) STORED;
