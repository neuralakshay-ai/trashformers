-- ============================================================
--  Open this file in MySQL Workbench to see all the data.
--  Click on one line and press Ctrl+Enter to run only that line,
--  or click the lightning button to run all of them.
--  These lines only read data, they change nothing.
-- ============================================================
USE food_donation_db;

-- 1. Donation history: which restaurant gave what, to whom and when
SELECT donation_date, restaurant_name, given_to, item_name, quantity, unit
FROM donation_list ORDER BY donation_date DESC;

-- 2. Totals of each restaurant (kg): prepared, served, wasted, donated
SELECT * FROM restaurant_totals ORDER BY restaurant_name;

-- 3. The same totals for each day
SELECT * FROM daily_totals ORDER BY total_date DESC, restaurant_name;

-- 4. Total of all restaurants together (kg)
SELECT SUM(prepared_kg) AS prepared_kg, SUM(served_kg) AS served_kg,
       SUM(wasted_kg) AS wasted_kg, SUM(donated_kg) AS donated_kg
FROM restaurant_totals;

-- 5. All restaurants
SELECT * FROM restaurant_list ORDER BY city, restaurant_name;

-- 6. All NGOs
SELECT * FROM ngo_list ORDER BY city, ngo_name;

-- 7. Extra food: restaurant, item, and the NGO that claimed it
SELECT * FROM extra_food_list ORDER BY created_at DESC;

-- 8. What NGOs need, and their events
SELECT * FROM ngo_post_list ORDER BY post_time;

-- 9. Daily food records
SELECT * FROM food_record_list ORDER BY record_date DESC, restaurant_name;
