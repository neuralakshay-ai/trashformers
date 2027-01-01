# ------------------------------------------------------------
#  Run this file ONCE before starting the app:
#      python setup_db.py
#  It creates the database and tables, and adds sample data.
#  Sample data is added only when the tables are empty.
#  Running this file again is safe.
# ------------------------------------------------------------
from datetime import date, datetime, timedelta

from werkzeug.security import generate_password_hash

import db

CATEGORIES = ["Rice", "Curry", "Bread", "Snacks", "Dessert"]

# Made-up NGOs, only for demonstration
NGOS = [
    ("Sample NGO - Helping Plate", "0000000001", "Sample address 1"),
    ("Sample NGO - Food For All", "0000000002", "Sample address 2"),
]

# item, category, prepared kg, and the served / discarded kg for 7 days
SAMPLE_ITEMS = [
    ("Veg Biryani", "Rice", 20, [15, 14, 19, 15, 13, 18, 15], [1, 2, 0.5, 1, 2, 1, 1]),
    ("Steamed Rice", "Rice", 25, [23, 24, 22, 24, 23, 24, 23], [1, 0.5, 2, 0.5, 1, 1, 1]),
    ("Dal Tadka", "Curry", 15, [14, 13, 14, 14.5, 14, 13.5, 14], [0.5, 1, 1, 0.5, 0.5, 1, 0.5]),
    ("Paneer Curry", "Curry", 12, [11, 11.5, 9, 11, 11.5, 11, 11], [0.5, 0.5, 1, 0.5, 0.5, 1, 0.5]),
    ("Tandoori Roti", "Bread", 10, [7, 8, 7.5, 9.5, 7, 8, 7], [1, 0.5, 1, 0.5, 1.5, 1, 1]),
    ("Samosa", "Snacks", 8, [7.5, 7, 7.5, 8, 7, 7.5, 7.5], [0.5, 0.5, 0.5, 0, 0.5, 0.5, 0.5]),
    ("Gulab Jamun", "Dessert", 6, [5.5, 5.5, 6, 4, 5.5, 5.5, 5.5], [0, 0.5, 0, 0.5, 0.5, 0, 0]),
]

# The restaurant that owns the first / older records. Change it on the Restaurants page.
MAIN_RESTAURANT = ("My Restaurant", "Restaurant", "Delhi", 28.6315, 77.2167)

# Made-up places, only for demonstration. All of them use DEMO_PASSWORD.
DEMO_PASSWORD = "demo1234"
# name, type, city, latitude, longitude, username,
# extra food (item, quantity, unit, note), today's record (item, category, prepared, served, discarded)
DEMO_RESTAURANTS = [
    ("Demo Dragon Wok", "Chinese & Fast Food", "Delhi", 28.6519, 77.1907, "dragonwok",
     ("Veg Noodles", 6, "kg", "Packed in boxes"), ("Veg Noodles", "Snacks", 20, 12, 2)),
    ("Demo Mithai Ghar", "Sweets", "Delhi", 28.6562, 77.2300, "mithaighar",
     ("Gulab Jamun", 80, "pieces", "Fresh today"), ("Gulab Jamun", "Dessert", 15, 10, 1)),
    ("Demo Amrit Milk Dairy", "Milk Dairy", "Delhi", 28.5677, 77.2433, "amritdairy",
     ("Milk", 12, "litre", "Keep it cold"), ("Paneer", "Dairy", 10, 7, 0.5)),
    ("Demo Pink City Sweets", "Sweets", "Jaipur", 26.9196, 75.8235, "pinkcity",
     ("Ghewar", 4, "kg", "Collect from the back door"), ("Ghewar", "Dessert", 12, 7, 1)),
    ("Demo Jaipur Milk Dairy", "Milk Dairy", "Jaipur", 26.8998, 75.8010, "jaipurdairy",
     None, ("Curd", "Dairy", 14, 13, 1)),
]

# Made-up NGOs with a login: name, contact, address, city, latitude, longitude, username
DEMO_NGOS = [
    ("Demo Roti Seva NGO", "0000000003", "Sample address 3", "Delhi", 28.6430, 77.2190, "rotiseva"),
    ("Demo Jaipur Meals NGO", "0000000004", "Sample address 4", "Jaipur", 26.9124, 75.7873, "jaipurmeals"),
]


def is_empty(table):
    return db.fetch_one(f"SELECT COUNT(*) AS total FROM {table}")["total"] == 0


def get_id(table, id_column, name):
    """Id of the city / category with this name. It is created if it is new."""
    row = db.fetch_one(f"SELECT {id_column} AS id FROM {table} WHERE name = %s", (name,))
    return row["id"] if row else db.run(f"INSERT INTO {table} (name) VALUES (%s)", (name,)).lastrowid


def insert_restaurant(name, kind, city, latitude, longitude):
    return db.run("""INSERT INTO restaurants (name, type, city_id, latitude, longitude)
                     VALUES (%s, %s, %s, %s, %s)""",
                  (name, kind, get_id("cities", "city_id", city), latitude, longitude)).lastrowid


def main_restaurant():
    """Id of the first restaurant. It is created if there is none."""
    row = db.fetch_one("SELECT MIN(restaurant_id) AS id FROM restaurants")
    return row["id"] or insert_restaurant(*MAIN_RESTAURANT)


def add_demo_ngos():
    now = datetime.now().replace(second=0, microsecond=0)
    ids = []
    for name, contact, address, city, latitude, longitude, username in DEMO_NGOS:
        if db.fetch_one("SELECT 1 AS x FROM users WHERE username = %s", (username,)):
            continue
        ngo_id = db.run("""INSERT INTO ngos (name, contact, address, city_id, latitude, longitude, approved)
                           VALUES (%s, %s, %s, %s, %s, %s, 1)""",
                        (name, contact, address, get_id("cities", "city_id", city), latitude, longitude)).lastrowid
        db.run("INSERT INTO users (username, password_hash, role, ngo_id) VALUES (%s, %s, 'ngo', %s)",
               (username, generate_password_hash(DEMO_PASSWORD), ngo_id))
        ids.append(ngo_id)
    if len(ids) == 2:
        sql = """INSERT INTO ngo_posts (ngo_id, kind, title, people, place, details, post_time, created_at)
                 VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"""
        db.run(sql, (ids[0], "need", "Dinner needed", 50, "", "Any cooked vegetarian food",
                     now + timedelta(days=2), now))
        db.run(sql, (ids[1], "event", "Food distribution", 100, "Sample park, Jaipur", "Everyone is welcome",
                     now + timedelta(days=3), now))


def add_demo_restaurants():
    now = datetime.now().replace(second=0, microsecond=0)
    for name, kind, city, latitude, longitude, username, extra, record in DEMO_RESTAURANTS:
        restaurant_id = insert_restaurant(name, kind, city, latitude, longitude)
        db.run("""INSERT INTO users (username, password_hash, role, restaurant_id)
                  VALUES (%s, %s, 'restaurant', %s)""",
               (username, generate_password_hash(DEMO_PASSWORD), restaurant_id))

        item, category, prepared, served, discarded = record
        db.run("""INSERT INTO food_records (restaurant_id, record_date, item_name, category_id,
                                            prepared_qty, served_qty, discarded_qty)
                  VALUES (%s, %s, %s, %s, %s, %s, %s)""",
               (restaurant_id, date.today(), item, get_id("categories", "category_id", category),
                prepared, served, discarded))
        if extra:
            item, quantity, unit, note = extra
            db.run("""INSERT INTO food_posts
                      (restaurant_id, item_name, quantity, unit, note, collect_before, created_at)
                      VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                   (restaurant_id, item, quantity, unit, note, now + timedelta(days=2), now))
            db.run("""INSERT INTO notifications (for_admin, restaurant_id, message, created_at)
                      VALUES (1, %s, %s, %s)""",
                   (restaurant_id, f"{name} ({city}) has {quantity} {unit} of {item} to donate. "
                                   f"Food wasted there today: {discarded} kg.", now))


def add_sample_data():
    if is_empty("categories"):
        for name in CATEGORIES:
            db.run("INSERT INTO categories (name) VALUES (%s)", (name,))

    if is_empty("ngos"):
        for ngo in NGOS:
            db.run("INSERT INTO ngos (name, contact, address, approved) VALUES (%s, %s, %s, 1)", ngo)

    main_id = main_restaurant()
    if is_empty("food_records"):
        for item, category, prepared, served, discarded in SAMPLE_ITEMS:
            for day in range(7):
                record_date = date.today() - timedelta(days=6 - day)
                db.run("""INSERT INTO food_records
                          (restaurant_id, record_date, item_name, category_id,
                           prepared_qty, served_qty, discarded_qty)
                          SELECT %s, %s, %s, category_id, %s, %s, %s
                          FROM categories WHERE name = %s""",
                       (main_id, record_date, item, prepared, served[day], discarded[day], category))

    # demo places are added once, while there is only the main restaurant and no login
    if is_empty("users") and db.fetch_one("SELECT COUNT(*) AS n FROM restaurants")["n"] == 1:
        add_demo_restaurants()
        add_demo_ngos()


if __name__ == "__main__":
    db.create_database()
    print("Database and tables are ready.")
    add_sample_data()
    print("Sample data is ready. Now run:  python app.py")
    print("The first time you open the app, it asks you to choose the admin password.")
