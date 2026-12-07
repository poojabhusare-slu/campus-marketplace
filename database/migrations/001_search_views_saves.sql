-- Apply once to databases created from the earlier schema.sql.
ALTER TABLE listings
    ADD FULLTEXT INDEX ft_listings_search (title, description);

CREATE TABLE user_views (
    user_id BIGINT UNSIGNED NOT NULL,
    listing_id BIGINT UNSIGNED NOT NULL,
    price_at_view DECIMAL(10, 2) NOT NULL,
    viewed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, listing_id),
    INDEX idx_user_views_listing (listing_id),
    CONSTRAINT fk_user_views_user
        FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_user_views_listing
        FOREIGN KEY (listing_id) REFERENCES listings(id)
);

CREATE TABLE user_saves (
    user_id BIGINT UNSIGNED NOT NULL,
    listing_id BIGINT UNSIGNED NOT NULL,
    saved_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, listing_id),
    INDEX idx_user_saves_listing (listing_id),
    CONSTRAINT fk_user_saves_user
        FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_user_saves_listing
        FOREIGN KEY (listing_id) REFERENCES listings(id)
);
