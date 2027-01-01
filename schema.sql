-- ============================================================
--  TRASHFORMERS: Restaurant Food Waste and Donation System
--  Database: food_donation_db  (MySQL)
--
--  In MySQL Workbench: File > Open SQL Script, then click the
--  lightning button. Running it again is safe, it deletes nothing.
--
--  PART A  Basic lists     cities, categories, restaurants, ngos, users
--  PART B  Daily work      food_records, food_posts, donations,
--                          ngo_posts, notifications
--  PART C  Easy lists      the same data with names instead of id
--                          numbers (in Workbench under "Views")
-- ============================================================

CREATE DATABASE IF NOT EXISTS food_donation_db;
USE food_donation_db;

-- ============================================================
--  PART A - BASIC LISTS
-- ============================================================

-- A1. Cities
CREATE TABLE IF NOT EXISTS cities (
    city_id  INT AUTO_INCREMENT PRIMARY KEY,
    name     VARCHAR(60) NOT NULL UNIQUE
) COMMENT = 'Cities of the restaurants and NGOs';

-- A2. Food categories (Rice, Curry, Bread, Dessert ...)
CREATE TABLE IF NOT EXISTS categories (
    category_id  INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(50) NOT NULL UNIQUE
) COMMENT = 'Food categories';

-- A3. Restaurants, sweet shops, milk dairies ... with their place on the map
CREATE TABLE IF NOT EXISTS restaurants (
    restaurant_id  INT AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(100) NOT NULL,
    type           VARCHAR(40)  NOT NULL,
    city_id        INT          NOT NULL,
    address        VARCHAR(200) NOT NULL DEFAULT '',
    phone          VARCHAR(20)  NOT NULL DEFAULT '',
    latitude       DECIMAL(9,6) NOT NULL,
    longitude      DECIMAL(9,6) NOT NULL,
    is_open        TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '1 = open, 0 = closed',
    CONSTRAINT fk_restaurant_city FOREIGN KEY (city_id) REFERENCES cities(city_id)
) COMMENT = 'Restaurants, sweet shops and dairies';

-- A4. NGOs that collect the food
CREATE TABLE IF NOT EXISTS ngos (
    ngo_id     INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    contact    VARCHAR(20),
    address    VARCHAR(200),
    city_id    INT          NULL,
    latitude   DECIMAL(9,6) NULL,
    longitude  DECIMAL(9,6) NULL,
    approved   TINYINT(1)   NOT NULL DEFAULT 0 COMMENT '1 = approved by the admin',
    CONSTRAINT fk_ngo_city FOREIGN KEY (city_id) REFERENCES cities(city_id)
) COMMENT = 'NGOs that collect the food';

-- A5. Logins: a restaurant login has a restaurant, an NGO login has an NGO, the admin has none
CREATE TABLE IF NOT EXISTS users (
    user_id        INT AUTO_INCREMENT PRIMARY KEY,
    username       VARCHAR(50)  NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL COMMENT 'Scrambled password, it cannot be read back',
    role           ENUM('admin', 'restaurant', 'ngo') NOT NULL,
    restaurant_id  INT NULL UNIQUE,
    ngo_id         INT NULL UNIQUE,
    CONSTRAINT fk_user_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    CONSTRAINT fk_user_ngo FOREIGN KEY (ngo_id) REFERENCES ngos(ngo_id) ON DELETE CASCADE
) COMMENT = 'Logins of the admin, restaurants and NGOs';

-- ============================================================
--  PART B - DAILY WORK
-- ============================================================

-- B1. Daily food records: prepared, served and discarded quantity (kg)
CREATE TABLE IF NOT EXISTS food_records (
    record_id      INT AUTO_INCREMENT PRIMARY KEY,
    restaurant_id  INT          NOT NULL,
    record_date    DATE         NOT NULL,
    item_name      VARCHAR(100) NOT NULL,
    category_id    INT          NOT NULL,
    prepared_qty   DECIMAL(8,2) NOT NULL,
    served_qty     DECIMAL(8,2) NOT NULL,
    discarded_qty  DECIMAL(8,2) NOT NULL DEFAULT 0,
    CONSTRAINT fk_record_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    CONSTRAINT fk_record_category FOREIGN KEY (category_id) REFERENCES categories(category_id)
) COMMENT = 'Food prepared, served and wasted each day (kg)';

-- B2. Extra food a restaurant wants to give away, and who claimed it
CREATE TABLE IF NOT EXISTS food_posts (
    post_id         INT AUTO_INCREMENT PRIMARY KEY,
    restaurant_id   INT          NOT NULL,
    item_name       VARCHAR(100) NOT NULL,
    quantity        DECIMAL(8,2) NOT NULL,
    unit            VARCHAR(10)  NOT NULL,
    note            VARCHAR(200) NOT NULL DEFAULT '',
    collect_before  DATETIME     NOT NULL,
    status          ENUM('available', 'claimed', 'collected', 'cancelled') NOT NULL DEFAULT 'available',
    ngo_id          INT          NULL COMMENT 'NGO that claimed it (empty = the admin or nobody)',
    claim_until     DATETIME     NULL COMMENT 'The NGO must collect it before this time',
    collected_at    DATETIME     NULL COMMENT 'When it was collected',
    created_at      DATETIME     NOT NULL,
    CONSTRAINT fk_post_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    CONSTRAINT fk_post_ngo FOREIGN KEY (ngo_id) REFERENCES ngos(ngo_id) ON DELETE SET NULL
) COMMENT = 'Extra food offered by restaurants';

-- B3. Donations given to NGOs (kg)
CREATE TABLE IF NOT EXISTS donations (
    donation_id    INT AUTO_INCREMENT PRIMARY KEY,
    restaurant_id  INT          NOT NULL,
    ngo_id         INT          NOT NULL,
    donation_date  DATE         NOT NULL,
    item_name      VARCHAR(100) NOT NULL,
    quantity       DECIMAL(8,2) NOT NULL,
    CONSTRAINT fk_donation_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    CONSTRAINT fk_donation_ngo FOREIGN KEY (ngo_id) REFERENCES ngos(ngo_id)
) COMMENT = 'Food given to NGOs (kg)';

-- B4. What an NGO needs, and its food distribution events
CREATE TABLE IF NOT EXISTS ngo_posts (
    ngo_post_id  INT AUTO_INCREMENT PRIMARY KEY,
    ngo_id       INT          NOT NULL,
    kind         ENUM('need', 'event') NOT NULL,
    title        VARCHAR(150) NOT NULL,
    people       INT          NULL,
    place        VARCHAR(200) NOT NULL DEFAULT '',
    details      VARCHAR(300) NOT NULL DEFAULT '',
    post_time    DATETIME     NOT NULL COMMENT 'Needed before, or time of the event',
    is_open      TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '0 = removed',
    created_at   DATETIME     NOT NULL,
    CONSTRAINT fk_ngo_post_ngo FOREIGN KEY (ngo_id) REFERENCES ngos(ngo_id) ON DELETE CASCADE
) COMMENT = 'Needs and events of NGOs';

-- B5. Notifications inside the app
CREATE TABLE IF NOT EXISTS notifications (
    notification_id  INT AUTO_INCREMENT PRIMARY KEY,
    for_admin        TINYINT(1)   NOT NULL COMMENT '1 = for the admin',
    restaurant_id    INT          NULL COMMENT 'The restaurant it is about or for',
    to_ngo           INT          NULL COMMENT 'Filled = for this NGO',
    message          VARCHAR(400) NOT NULL,
    link             VARCHAR(200) NOT NULL DEFAULT '' COMMENT 'Page to open',
    is_read          TINYINT(1)   NOT NULL DEFAULT 0,
    created_at       DATETIME     NOT NULL,
    CONSTRAINT fk_notice_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    CONSTRAINT fk_notice_ngo FOREIGN KEY (to_ngo) REFERENCES ngos(ngo_id) ON DELETE CASCADE
) COMMENT = 'Notifications inside the app';

-- ============================================================
--  PART C - EASY LISTS (views)
--  They always show the current data of the tables above.
-- ============================================================

-- C1. Donation history: which restaurant gave what, to whom and when.
--     Part 1 = donations to NGOs in kg.
--     Part 2 = collected extra food that is not in part 1 (litre, pieces, or collected by the admin).
CREATE OR REPLACE VIEW donation_list AS
SELECT d.donation_date,
       d.restaurant_id,
       d.ngo_id,
       r.name  AS restaurant_name,
       n.name  AS given_to,
       d.item_name,
       d.quantity,
       'kg'    AS unit
FROM donations d
JOIN restaurants r ON r.restaurant_id = d.restaurant_id
JOIN ngos n        ON n.ngo_id = d.ngo_id
UNION ALL
SELECT DATE(IFNULL(p.collected_at, p.created_at)),
       p.restaurant_id,
       p.ngo_id,
       r.name,
       IFNULL(n.name, 'Collected by the admin'),
       p.item_name,
       p.quantity,
       p.unit
FROM food_posts p
JOIN restaurants r ON r.restaurant_id = p.restaurant_id
LEFT JOIN ngos n   ON n.ngo_id = p.ngo_id
WHERE p.status = 'collected' AND (p.unit <> 'kg' OR p.ngo_id IS NULL);

-- C2. Daily totals of each restaurant (kg): prepared, served, wasted and donated
CREATE OR REPLACE VIEW daily_totals AS
SELECT t.total_date,
       r.name             AS restaurant_name,
       SUM(t.prepared_kg) AS prepared_kg,
       SUM(t.served_kg)   AS served_kg,
       SUM(t.wasted_kg)   AS wasted_kg,
       SUM(t.donated_kg)  AS donated_kg
FROM (SELECT record_date AS total_date, restaurant_id, prepared_qty AS prepared_kg,
             served_qty AS served_kg, discarded_qty AS wasted_kg, 0 AS donated_kg
      FROM food_records
      UNION ALL
      SELECT donation_date, restaurant_id, 0, 0, 0, quantity
      FROM donation_list WHERE unit = 'kg') t
JOIN restaurants r ON r.restaurant_id = t.restaurant_id
GROUP BY t.total_date, t.restaurant_id, r.name;

-- C3. Totals of each restaurant (kg) since the first record
CREATE OR REPLACE VIEW restaurant_totals AS
SELECT r.restaurant_id,
       r.name                        AS restaurant_name,
       c.name                        AS city,
       IFNULL(SUM(t.prepared_kg), 0) AS prepared_kg,
       IFNULL(SUM(t.served_kg), 0)   AS served_kg,
       IFNULL(SUM(t.wasted_kg), 0)   AS wasted_kg,
       IFNULL(SUM(t.donated_kg), 0)  AS donated_kg
FROM restaurants r
JOIN cities c ON c.city_id = r.city_id
LEFT JOIN (SELECT restaurant_id, prepared_qty AS prepared_kg, served_qty AS served_kg,
                  discarded_qty AS wasted_kg, 0 AS donated_kg
           FROM food_records
           UNION ALL
           SELECT restaurant_id, 0, 0, 0, quantity
           FROM donation_list WHERE unit = 'kg') t ON t.restaurant_id = r.restaurant_id
GROUP BY r.restaurant_id, r.name, c.name;

-- C4. Restaurants with city, status, login and totals
CREATE OR REPLACE VIEW restaurant_list AS
SELECT r.restaurant_id,
       r.name                          AS restaurant_name,
       r.type                          AS restaurant_type,
       c.name                          AS city,
       r.address,
       r.phone,
       IF(r.is_open, 'Open', 'Closed') AS status,
       u.username                      AS login_name,
       (SELECT IFNULL(SUM(f.discarded_qty), 0) FROM food_records f
        WHERE f.restaurant_id = r.restaurant_id) AS total_wasted_kg,
       (SELECT IFNULL(SUM(d.quantity), 0) FROM donation_list d
        WHERE d.restaurant_id = r.restaurant_id AND d.unit = 'kg') AS total_donated_kg
FROM restaurants r
JOIN cities c     ON c.city_id = r.city_id
LEFT JOIN users u ON u.restaurant_id = r.restaurant_id;

-- C5. NGOs with city, approval, login and total received
CREATE OR REPLACE VIEW ngo_list AS
SELECT n.ngo_id,
       n.name                                     AS ngo_name,
       c.name                                     AS city,
       n.address,
       n.contact,
       IF(n.approved, 'Approved', 'Not approved') AS status,
       u.username                                 AS login_name,
       (SELECT IFNULL(SUM(d.quantity), 0) FROM donations d
        WHERE d.ngo_id = n.ngo_id)                AS total_received_kg
FROM ngos n
LEFT JOIN cities c ON c.city_id = n.city_id
LEFT JOIN users u  ON u.ngo_id = n.ngo_id;

-- C6. Daily food records with restaurant and category names
CREATE OR REPLACE VIEW food_record_list AS
SELECT f.record_id,
       f.record_date,
       r.name          AS restaurant_name,
       f.item_name,
       g.name          AS category,
       f.prepared_qty  AS prepared_kg,
       f.served_qty    AS served_kg,
       f.discarded_qty AS wasted_kg,
       f.prepared_qty - f.served_qty - f.discarded_qty AS extra_kg
FROM food_records f
JOIN restaurants r ON r.restaurant_id = f.restaurant_id
JOIN categories g  ON g.category_id = f.category_id;

-- C7. Extra food: which restaurant offers it, which NGO claimed it
CREATE OR REPLACE VIEW extra_food_list AS
SELECT p.post_id,
       r.name AS restaurant_name,
       c.name AS city,
       p.item_name,
       p.quantity,
       p.unit,
       p.collect_before,
       p.status,
       CASE WHEN n.name IS NOT NULL THEN n.name
            WHEN p.status IN ('claimed', 'collected') THEN 'Admin'
            ELSE '' END AS claimed_by,
       p.created_at
FROM food_posts p
JOIN restaurants r ON r.restaurant_id = p.restaurant_id
JOIN cities c      ON c.city_id = r.city_id
LEFT JOIN ngos n   ON n.ngo_id = p.ngo_id;

-- C8. Needs and events with the NGO name
CREATE OR REPLACE VIEW ngo_post_list AS
SELECT p.ngo_post_id,
       n.name AS ngo_name,
       c.name AS city,
       p.kind,
       p.title,
       p.people,
       p.place,
       p.post_time,
       IF(p.is_open, 'Active', 'Removed') AS status
FROM ngo_posts p
JOIN ngos n        ON n.ngo_id = p.ngo_id
LEFT JOIN cities c ON c.city_id = n.city_id;
