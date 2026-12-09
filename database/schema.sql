CREATE TABLE users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    name VARCHAR(120) NOT NULL,
    role ENUM('buyer', 'seller') NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE categories (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(80) NOT NULL UNIQUE
);

CREATE TABLE listings (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    seller_id BIGINT UNSIGNED NOT NULL,
    category_id BIGINT UNSIGNED NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    image_url VARCHAR(500) NULL,
    item_condition VARCHAR(40) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    quantity INT UNSIGNED NOT NULL DEFAULT 1,
    version INT UNSIGNED NOT NULL DEFAULT 0,
    status ENUM('active', 'sold', 'inactive') NOT NULL DEFAULT 'active',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_listings_seller
        FOREIGN KEY (seller_id) REFERENCES users(id),
    CONSTRAINT fk_listings_category
        FOREIGN KEY (category_id) REFERENCES categories(id),
    CONSTRAINT chk_listings_price CHECK (price > 0),
    FULLTEXT KEY ft_listings_search (title, description)
);

CREATE TABLE reservations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    buyer_id BIGINT UNSIGNED NOT NULL,
    listing_id BIGINT UNSIGNED NOT NULL,
    status ENUM('pending', 'confirmed', 'expired', 'cancelled')
        NOT NULL DEFAULT 'pending',
    expires_at DATETIME NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_reservations_buyer
        FOREIGN KEY (buyer_id) REFERENCES users(id),
    CONSTRAINT fk_reservations_listing
        FOREIGN KEY (listing_id) REFERENCES listings(id),
    CONSTRAINT uq_reservations_buyer_listing
        UNIQUE (buyer_id, listing_id),
    INDEX idx_reservations_expiry (status, expires_at)
);

CREATE TABLE messages (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    listing_id BIGINT UNSIGNED NOT NULL,
    sender_id BIGINT UNSIGNED NOT NULL,
    recipient_id BIGINT UNSIGNED NOT NULL,
    body VARCHAR(2000) NOT NULL,
    sent_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at DATETIME NULL DEFAULT NULL,
    CONSTRAINT fk_messages_listing
        FOREIGN KEY (listing_id) REFERENCES listings(id),
    CONSTRAINT fk_messages_sender
        FOREIGN KEY (sender_id) REFERENCES users(id),
    CONSTRAINT fk_messages_recipient
        FOREIGN KEY (recipient_id) REFERENCES users(id),
    CONSTRAINT chk_messages_different_participants
        CHECK (sender_id <> recipient_id),
    INDEX idx_messages_recipient_unread (recipient_id, read_at, sent_at),
    INDEX idx_messages_thread (listing_id, sender_id, recipient_id, id)
);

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
