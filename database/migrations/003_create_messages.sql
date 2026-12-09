-- Apply once to existing databases after migrations 001 and 002.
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
