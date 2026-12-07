-- Run database/seed.sql first and register the eval accounts (see eval/README.md).
-- Idempotently replaces only listings owned by eval-seller@eval-campus-marketplace.com.
SET @eval_seller_id = (SELECT id FROM users WHERE email = 'eval-seller@eval-campus-marketplace.com');
SET @books = (SELECT id FROM categories WHERE name = 'Textbooks');
SET @electronics = (SELECT id FROM categories WHERE name = 'Electronics');
SET @furniture = (SELECT id FROM categories WHERE name = 'Furniture');
SET @other = (SELECT id FROM categories WHERE name = 'Other');

DELETE v FROM user_views v JOIN listings l ON l.id = v.listing_id
WHERE l.seller_id = @eval_seller_id AND l.title LIKE 'EVAL-%';
DELETE s FROM user_saves s JOIN listings l ON l.id = s.listing_id
WHERE l.seller_id = @eval_seller_id AND l.title LIKE 'EVAL-%';
DELETE r FROM reservations r JOIN listings l ON l.id = r.listing_id
WHERE l.seller_id = @eval_seller_id AND l.title LIKE 'EVAL-%';
DELETE FROM listings WHERE seller_id = @eval_seller_id AND title LIKE 'EVAL-%';

INSERT INTO listings (seller_id, category_id, title, description, item_condition, price, quantity)
WITH RECURSIVE numbers(n) AS (
    SELECT 0 UNION ALL SELECT n + 1 FROM numbers WHERE n < 499
)
SELECT @eval_seller_id,
       CASE MOD(n, 4) WHEN 0 THEN @books WHEN 1 THEN @electronics
                     WHEN 2 THEN @furniture ELSE @other END,
       CASE WHEN n BETWEEN 489 AND 498 THEN CONCAT('EVAL-RACE-', LPAD(n - 488, 2, '0'))
            WHEN n = 499 THEN 'EVAL-CHECKOUT-FIXTURE'
            ELSE CASE MOD(n, 4)
         WHEN 0 THEN CONCAT('EVAL-BOOKS-calculus-Textbook-', LPAD(n, 3, '0'))
         WHEN 1 THEN CONCAT('EVAL-ELECTRONICS-laptop-Tablet-', LPAD(n, 3, '0'))
         WHEN 2 THEN CONCAT('EVAL-FURNITURE-desk-chair-', LPAD(n, 3, '0'))
         ELSE CONCAT('EVAL-OTHER-lamp-kitchen-', LPAD(n, 3, '0')) END END,
       CASE MOD(n, 4)
         WHEN 0 THEN 'Calculus textbook and college study book for math students.'
         WHEN 1 THEN 'Laptop tablet electronics device for campus computing and study.'
         WHEN 2 THEN 'Desk chair furniture for a dorm room and study space.'
         ELSE 'Lamp kitchen household supplies for a campus apartment.' END,
       'Good', 10.00 + MOD(n, 90),
       CASE WHEN n BETWEEN 489 AND 499 THEN 1 ELSE 3 END
FROM numbers;

-- Give each test buyer three views from one topic, leaving matching items available.
INSERT INTO user_views (user_id, listing_id, price_at_view, viewed_at)
SELECT user_id, listing_id, price, UTC_TIMESTAMP()
FROM (
    SELECT u.id AS user_id, l.id AS listing_id, l.price,
           ROW_NUMBER() OVER (PARTITION BY u.id ORDER BY l.id) AS topic_view_number
    FROM users u
    JOIN listings l ON l.seller_id = @eval_seller_id AND l.title LIKE 'EVAL-%'
    WHERE u.email LIKE 'eval-buyer-%@eval-campus-marketplace.com'
      AND l.title LIKE CONCAT('EVAL-',
        CASE MOD(CAST(SUBSTRING_INDEX(SUBSTRING_INDEX(u.email, 'eval-buyer-', -1), '@', 1) AS UNSIGNED), 4)
          WHEN 0 THEN 'BOOKS%' WHEN 1 THEN 'ELECTRONICS%' WHEN 2 THEN 'FURNITURE%' ELSE 'OTHER%' END)
) AS topic_views
WHERE topic_view_number <= 3;
