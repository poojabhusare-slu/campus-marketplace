import logging

from sqlalchemy import text

from app.db import engine

logger = logging.getLogger("campus_marketplace.reservations")


def expire_pending_reservations() -> int:
    """Expire overdue holds and return their inventory atomically."""
    expired_count = 0
    with engine.begin() as connection:
        overdue = connection.execute(
            text(
                """SELECT id, listing_id FROM reservations
                   WHERE status = 'pending' AND expires_at <= UTC_TIMESTAMP()
                   ORDER BY id FOR UPDATE"""
            )
        ).mappings().all()

        for reservation in overdue:
            changed = connection.execute(
                text(
                    """UPDATE reservations SET status = 'expired'
                       WHERE id = :reservation_id AND status = 'pending'
                         AND expires_at <= UTC_TIMESTAMP()"""
                ),
                {"reservation_id": reservation["id"]},
            )
            if changed.rowcount != 1:
                continue
            connection.execute(
                text(
                    """UPDATE listings
                       SET quantity = quantity + 1,
                           status = CASE WHEN status = 'sold' THEN 'active' ELSE status END,
                           version = version + 1
                       WHERE id = :listing_id"""
                ),
                {"listing_id": reservation["listing_id"]},
            )
            expired_count += 1

    if expired_count:
        logger.info("Expired reservations and restored stock: count=%s", expired_count)
    return expired_count
