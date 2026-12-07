-- Remove only users and rows created by frontend/e2e/marketplace.spec.js.
DELETE v FROM user_views v
WHERE v.user_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com')
   OR v.listing_id IN (SELECT id FROM listings
                       WHERE seller_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com'));
DELETE s FROM user_saves s
WHERE s.user_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com')
   OR s.listing_id IN (SELECT id FROM listings
                       WHERE seller_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com'));
DELETE r FROM reservations r
WHERE r.buyer_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com')
   OR r.listing_id IN (SELECT id FROM listings
                       WHERE seller_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com'));
DELETE FROM listings
WHERE seller_id IN (SELECT id FROM users WHERE email LIKE 'e2e-%@example.com');
DELETE FROM users WHERE email LIKE 'e2e-%@example.com';
