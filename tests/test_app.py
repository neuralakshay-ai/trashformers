# ------------------------------------------------------------
#  Tests. Run them in the main folder with:
#      python -m unittest discover tests
#  They need MySQL. They make their own database (trashformers_test)
#  and delete it at the end. The real database is never touched.
# ------------------------------------------------------------
import io
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta

TEST_DB = "trashformers_test"
os.environ["DB_NAME"] = TEST_DB                     # must be set before config is loaded
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymysql

import config
import db
import file_handler
import setup_db
from app import app

ADMIN = ("testadmin", "test-password")


def server():
    return pymysql.connect(host=config.DB_HOST, port=config.DB_PORT,
                           user=config.DB_USER, password=config.DB_PASSWORD)


def setUpModule():
    conn = server()
    cur = conn.cursor()
    if cur.execute("SHOW DATABASES LIKE %s", (TEST_DB,)):
        conn.close()
        raise RuntimeError(f"The database {TEST_DB} already exists. Delete it first.")
    conn.close()
    file_handler.DATA_FOLDER = tempfile.mkdtemp()   # logs and exports of the tests
    try:
        db.create_database()
        setup_db.add_sample_data()
        app.test_client().post("/setup", data={"username": ADMIN[0], "password": ADMIN[1],
                                               "password_again": ADMIN[1]})
    except Exception:
        tearDownModule()
        raise


def tearDownModule():
    assert config.DB_NAME == TEST_DB
    conn = server()
    conn.cursor().execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
    conn.close()
    shutil.rmtree(file_handler.DATA_FOLDER, ignore_errors=True)


def login(role, username, password=setup_db.DEMO_PASSWORD):
    client = app.test_client()
    client.post("/login", data={"role": role, "username": username, "password": password})
    return client


def post_food(client, item, quantity="5", unit="kg"):
    """A restaurant posts extra food. Returns the id of the post."""
    client.post("/extra_food", data={
        "item_name": item, "quantity": quantity, "unit": unit, "note": "",
        "collect_before": (datetime.now() + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M")})
    return db.fetch_one("SELECT MAX(post_id) AS id FROM food_posts WHERE item_name = %s", (item,))["id"]


def post(post_id):
    return db.fetch_one("SELECT * FROM food_posts WHERE post_id = %s", (post_id,))


class LoginTests(unittest.TestCase):
    def test_pages_need_a_login(self):
        reply = app.test_client().get("/dashboard")
        self.assertEqual(reply.status_code, 302)
        self.assertIn("/login", reply.location)

    def test_wrong_password_is_refused(self):
        client = login("restaurant", "dragonwok", "wrong-password")
        self.assertEqual(client.get("/dashboard").status_code, 302)

    def test_second_admin_cannot_be_created(self):
        app.test_client().post("/setup", data={"username": "intruder", "password": "123456",
                                               "password_again": "123456"})
        self.assertIsNone(db.fetch_one("SELECT 1 AS x FROM users WHERE username = 'intruder'"))

    def test_each_role_sees_only_its_own_pages(self):
        self.assertEqual(login("admin", *ADMIN).get("/map").status_code, 200)
        self.assertEqual(login("restaurant", "dragonwok").get("/map").status_code, 403)
        self.assertEqual(login("ngo", "rotiseva").get("/records").status_code, 403)


class DonationTests(unittest.TestCase):
    def setUp(self):
        self.restaurant = login("restaurant", "dragonwok")       # Delhi
        self.ngo = login("ngo", "rotiseva")                      # Delhi
        self.other_city = login("ngo", "jaipurmeals")            # Jaipur

    def test_post_claim_and_collect(self):
        post_id = post_food(self.restaurant, "Test Pulao", "7.5")
        self.assertIn(b"Test Pulao", self.ngo.get("/all_food").data)

        self.ngo.post(f"/extra_food/{post_id}/claim")
        self.assertEqual(post(post_id)["status"], "claimed")
        self.ngo.post(f"/extra_food/{post_id}/collect")
        self.assertEqual(post(post_id)["status"], "collected")

        donation = db.fetch_one("SELECT * FROM donations WHERE item_name = 'Test Pulao'")
        self.assertEqual(float(donation["quantity"]), 7.5)
        self.assertIn(b"Test Pulao", self.restaurant.get("/donation_history").data)

    def test_food_cannot_be_claimed_twice(self):
        post_id = post_food(self.restaurant, "Test Dal")
        self.ngo.post(f"/extra_food/{post_id}/claim")
        first = post(post_id)
        login("admin", *ADMIN).post(f"/extra_food/{post_id}/claim")
        self.assertEqual(post(post_id)["ngo_id"], first["ngo_id"])

    def test_ngo_of_another_city_cannot_claim(self):
        post_id = post_food(self.restaurant, "Test Roti")
        reply = self.other_city.post(f"/extra_food/{post_id}/claim")
        self.assertEqual(reply.status_code, 403)
        self.assertEqual(post(post_id)["status"], "available")

    def test_late_claim_is_released(self):
        post_id = post_food(self.restaurant, "Test Curry")
        self.ngo.post(f"/extra_food/{post_id}/claim")
        db.run("UPDATE food_posts SET claim_until = %s WHERE post_id = %s",
               (datetime.now() - timedelta(minutes=1), post_id))
        self.restaurant.get("/dashboard")                        # every page releases late claims
        self.assertEqual(post(post_id)["status"], "available")

    def test_new_ngo_waits_for_approval(self):
        app.test_client().post("/register_ngo", data={
            "name": "Test NGO", "city": "Delhi", "address": "", "contact": "", "username": "testngo",
            "password": "test-password", "latitude": "28.64", "longitude": "77.21"})
        post_id = post_food(self.restaurant, "Test Kheer")
        ngo = login("ngo", "testngo", "test-password")
        self.assertEqual(ngo.post(f"/extra_food/{post_id}/claim").status_code, 403)

        ngo_id = db.fetch_one("SELECT ngo_id FROM ngos WHERE name = 'Test NGO'")["ngo_id"]
        login("admin", *ADMIN).post(f"/ngos/{ngo_id}/approve", data={"approved": "1"})
        ngo.post(f"/extra_food/{post_id}/claim")
        self.assertEqual(post(post_id)["ngo_id"], ngo_id)


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.client = login("restaurant", "mithaighar")

    def add(self, item, prepared, served, discarded):
        category = db.fetch_one("SELECT MIN(category_id) AS id FROM categories")["id"]
        self.client.post("/add", data={"record_date": date.today().isoformat(), "item_name": item,
                                       "category_id": category, "prepared_qty": prepared,
                                       "served_qty": served, "discarded_qty": discarded})
        return db.fetch_one("SELECT * FROM food_records WHERE item_name = %s", (item,))

    def test_add_and_delete_record(self):
        record = self.add("Test Barfi", "10", "6", "1")
        self.assertIsNotNone(record)
        # another restaurant cannot delete it
        login("restaurant", "pinkcity").post(f"/delete/{record['record_id']}")
        self.assertIsNotNone(db.fetch_one("SELECT 1 AS x FROM food_records WHERE item_name = 'Test Barfi'"))
        self.client.post(f"/delete/{record['record_id']}")
        self.assertIsNone(db.fetch_one("SELECT 1 AS x FROM food_records WHERE item_name = 'Test Barfi'"))

    def test_served_and_discarded_cannot_exceed_prepared(self):
        self.assertIsNone(self.add("Test Halwa", "5", "4", "2"))

    def test_recurring_surplus_is_found(self):
        admin = login("admin", *ADMIN)                           # starts with the sample restaurant
        page = admin.get("/surplus").data
        self.assertIn(b"Veg Biryani", page)

    def test_csv_import_skips_wrong_rows(self):
        text = ("record_date,item_name,category,prepared_qty,served_qty,discarded_qty\n"
                "2026-01-05,Test Import,Dessert,10,8,1\n"
                "not-a-date,Test Broken,Dessert,10,8,1\n")
        self.client.post("/import", data={"csv_file": (io.BytesIO(text.encode()), "test.csv")})
        self.assertIsNotNone(db.fetch_one("SELECT 1 AS x FROM food_records WHERE item_name = 'Test Import'"))
        self.assertIsNone(db.fetch_one("SELECT 1 AS x FROM food_records WHERE item_name = 'Test Broken'"))

    def test_downloads(self):
        for page in ("/export/records", "/export/donations", "/report", "/download_report"):
            with self.subTest(page=page):
                reply = self.client.get(page)
                self.assertEqual(reply.status_code, 200)
                self.assertIn("attachment", reply.headers["Content-Disposition"])
                reply.close()


if __name__ == "__main__":
    unittest.main()
