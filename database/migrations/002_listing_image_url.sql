-- Apply once to existing databases after migration 001.
ALTER TABLE listings
    ADD COLUMN image_url VARCHAR(500) NULL AFTER description;
