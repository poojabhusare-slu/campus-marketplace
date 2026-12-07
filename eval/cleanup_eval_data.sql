-- Remove only dedicated evaluation accounts and their generated fixtures.
SET @eval_seller_id = (SELECT id FROM users WHERE email = 'eval-seller@eval-campus-marketplace.com');

DELETE v FROM user_views v
WHERE v.user_id IN (SELECT id FROM users WHERE email LIKE 'eval-%@eval-campus-marketplace.com')
   OR v.listing_id IN (SELECT id FROM listings WHERE seller_id = @eval_seller_id AND title LIKE 'EVAL-%');
DELETE s FROM user_saves s
WHERE s.user_id IN (SELECT id FROM users WHERE email LIKE 'eval-%@eval-campus-marketplace.com')
   OR s.listing_id IN (SELECT id FROM listings WHERE seller_id = @eval_seller_id AND title LIKE 'EVAL-%');
DELETE r FROM reservations r
WHERE r.buyer_id IN (SELECT id FROM users WHERE email LIKE 'eval-%@eval-campus-marketplace.com')
   OR r.listing_id IN (SELECT id FROM listings WHERE seller_id = @eval_seller_id AND title LIKE 'EVAL-%');
DELETE FROM listings WHERE seller_id = @eval_seller_id AND title LIKE 'EVAL-%';
DELETE FROM users WHERE email LIKE 'eval-%@eval-campus-marketplace.com';
