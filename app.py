# ------------------------------------------------------------
#  TRASHFORMERS  -  Restaurant Food Waste and Donation System (Flask App)
#  Technology: Python, Flask, MySQL, SQL, File Handling
# ------------------------------------------------------------
import math
import os
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import pymysql
from flask import (Flask, render_template, request, redirect, url_for, flash, send_file,
                   session, g, abort, jsonify)
from werkzeug.security import generate_password_hash, check_password_hash

import config
import db
import file_handler

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"     # other websites cannot send our forms

# Type of place and the icon shown on the map
RESTAURANT_TYPES = {
    "Restaurant": "🍽", "Chinese & Fast Food": "🍜", "Sweets": "🍬",
    "Milk Dairy": "🥛", "Bakery": "🥐", "Other": "🏪",
}
UNITS = ["kg", "litre", "pieces"]
CLAIM_HOURS = 2       # an NGO must collect claimed food within this time


@app.errorhandler(pymysql.err.ProgrammingError)      # e.g. a table is missing
@app.errorhandler(pymysql.err.OperationalError)
def database_error(error):
    """Show a helpful page when MySQL is off or the password is wrong."""
    g.user = g.restaurant = g.ngo = None        # do not ask the database again
    return render_template("db_error.html", error=error), 500


# ============================================================
# LOGIN - admin and restaurant roles
# ============================================================
PUBLIC_PAGES = {"opening", "login", "setup_admin", "register_ngo", "static"}
# Pages for more than one role. They check inside what the user may see.
SHARED_PAGES = {"logout", "notifications", "open_notification", "read_all_notifications",
                "unread_notifications", "donation_history", "all_food", "update_post", "close_ngo_post"}
ADMIN_PAGES = {"city_map", "restaurants", "add_restaurant", "edit_restaurant",
               "delete_restaurant", "open_restaurant",
               "ngo_list", "new_ngo", "edit_ngo", "approve_ngo", "delete_ngo"}
NGO_PAGES = {"ngo_posts", "ngo_profile"}
BOARD_PAGES = {"ngo_board"}                      # admin and restaurants
HOME_PAGES = {"admin": "city_map", "restaurant": "dashboard", "ngo": "all_food"}
# All other pages show the data of one restaurant.


@app.before_request
def check_login():
    """Runs before every page: who is logged in, and what may they see?"""
    g.user = g.restaurant = g.ngo = None
    page = request.endpoint
    if page in PUBLIC_PAGES or page is None:
        return None

    if "user_id" in session:
        g.user = db.fetch_one("SELECT * FROM users WHERE user_id = %s", (session["user_id"],))
    if not g.user:
        session.clear()
        return redirect(url_for("login"))
    release_late_claims()
    role = g.user["role"]

    # A restaurant and an NGO always see their own data. The admin sees the chosen restaurant.
    if role == "restaurant":
        g.restaurant = get_restaurant(g.user["restaurant_id"])
        if page in ADMIN_PAGES | NGO_PAGES or page == "all_food":
            abort(403)
    elif role == "ngo":
        g.ngo = get_ngo(g.user["ngo_id"])
        if page == "dashboard":
            return redirect(url_for("all_food"))
        if page not in NGO_PAGES | SHARED_PAGES:
            abort(403)
    else:
        # The admin starts with the first restaurant and can choose another one in the menu
        g.restaurant = get_restaurant(session.get("open_restaurant")) or get_restaurant(
            db.fetch_one("SELECT MIN(restaurant_id) AS id FROM restaurants")["id"])
        if page in NGO_PAGES or page == "restaurant_profile":
            abort(403)
        if not g.restaurant and page not in ADMIN_PAGES | SHARED_PAGES | BOARD_PAGES:
            return redirect(url_for("city_map"))       # there is no restaurant yet
    return None


@app.context_processor
def shared_values():
    """Values that every template can use."""
    is_admin = g.get("user") and g.user["role"] == "admin"
    return {"all_restaurants": db.fetch_all("SELECT restaurant_id, name FROM restaurants ORDER BY name")
            if is_admin else [],
            "user": g.get("user"), "restaurant": g.get("restaurant"), "ngo": g.get("ngo"),
            "home_page": HOME_PAGES[g.user["role"]] if g.get("user") else "login",
            "type_icons": RESTAURANT_TYPES,
            "unread": count_unread() if g.get("user") else 0}


@app.template_filter("qty")
def show_qty(quantity):
    """6.00 is shown as 6, and 2.50 as 2.5"""
    return f"{quantity:.2f}".rstrip("0").rstrip(".")


def get_restaurant(restaurant_id):
    return db.fetch_one("""SELECT r.*, c.name AS city FROM restaurants r
                           JOIN cities c ON c.city_id = r.city_id
                           WHERE r.restaurant_id = %s""", (restaurant_id,))


def get_ngo(ngo_id):
    return db.fetch_one("""SELECT n.*, c.name AS city FROM ngos n
                           LEFT JOIN cities c ON c.city_id = n.city_id
                           WHERE n.ngo_id = %s""", (ngo_id,))


def current_id():
    """Id of the restaurant whose data is being shown."""
    return g.restaurant["restaurant_id"]


def write_log(message):
    file_handler.write_log(message, current_id())


# The three sections of the login page
LOGIN_SECTIONS = {
    "admin": {"label": "Admin", "icon": "🛡", "title": "Admin login", "text": "See and control everything."},
    "restaurant": {"label": "Restaurant", "icon": "🍽", "title": "Restaurant login",
                   "text": "Post extra food and set yourself open or closed. The admin gives you your login."},
    "ngo": {"label": "NGO", "icon": "🤝", "title": "NGO login",
            "text": "See extra food near you and claim it. Post what you need."},
}


def sharp_films():
    """The sharper films of the login page (made with blender/make_films.py) are complete."""
    folder = os.path.join(app.static_folder, "film", "2k")
    return all(os.path.exists(os.path.join(folder, f"{role}_{part}.mp4"))
               for role in LOGIN_SECTIONS for part in ("open", "idle", "close"))


def admin_exists():
    return db.fetch_one("SELECT user_id FROM users WHERE role = 'admin' LIMIT 1") is not None


def check_password(password):
    if len(password) < 6:
        raise ValueError("Password must have at least 6 characters.")
    return generate_password_hash(password)


@app.route("/login", methods=["GET", "POST"])
def login():
    if not admin_exists():
        return redirect(url_for("setup_admin"))
    # The chosen section of the login page. Without a choice: the section used at the last sign-in.
    role = request.values.get("role") or request.cookies.get("last_role")
    if role not in HOME_PAGES:
        role = "admin"
    if request.method == "POST":
        account = db.fetch_one("SELECT * FROM users WHERE username = %s AND role = %s",
                               (request.form["username"].strip(), role))
        if account and check_password_hash(account["password_hash"], request.form["password"]):
            session.clear()
            session["user_id"] = account["user_id"]
            response = redirect(url_for(HOME_PAGES[role]))
            response.set_cookie("last_role", role, max_age=60 * 60 * 24 * 90, samesite="Lax", httponly=True)
            return response
        flash("Wrong username or password. Please also check that you chose the right section.", "error")
    return render_template("login.html", first_time=False, role=role, sections=LOGIN_SECTIONS,
                           sharp_films=sharp_films())


@app.route("/setup", methods=["GET", "POST"])
def setup_admin():
    """First start only: choose the admin username and password."""
    if admin_exists():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            username = request.form["username"].strip()
            if not username or len(username) > 50:
                raise ValueError("Username must have 1 to 50 characters.")
            password_hash = check_password(request.form["password"])
            if request.form["password"] != request.form["password_again"]:
                raise ValueError("The two passwords are not the same.")
            db.run("INSERT INTO users (username, password_hash, role) VALUES (%s, %s, 'admin')",
                   (username, password_hash))
            flash("Admin login created. Please log in.", "success")
            return redirect(url_for("login"))
        except ValueError as e:
            flash(str(e), "error")
        except pymysql.err.IntegrityError:
            flash("This username is already used.", "error")
    return render_template("login.html", first_time=True, role="admin", sharp_films=sharp_films())


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


def get_categories():
    return db.fetch_all("SELECT * FROM categories ORDER BY name")


# ============================================================
# OPENING PAGE - the 3D film, the quote and the sign-in button
# ============================================================
FILM_LENGTH = 20      # seconds; the film is drawn by static/opening3d.js
FILM_CAPTIONS = [
    {"start": 0.5, "end": 5.0, "text": "Good food ends up in the bin."},
    {"start": 5.8, "end": 11.0, "text": "Trashformers changes that."},
    {"start": 11.6, "end": 17.2, "text": "Extra food becomes someone's meal."},
]


@app.route("/")
def opening():
    """First page of the app. A logged in user goes straight to the own page from here."""
    account = None
    if "user_id" in session:
        account = db.fetch_one("SELECT role FROM users WHERE user_id = %s", (session["user_id"],))
    return render_template("opening.html", film_length=FILM_LENGTH, captions=FILM_CAPTIONS,
                           logged_in=account is not None,
                           next_page=HOME_PAGES[account["role"]] if account else "login")


# ============================================================
# 1. DASHBOARD - totals by date and by category
# ============================================================
@app.route("/dashboard")
def dashboard():
    summary = get_summary()

    # Category-wise totals
    by_category = db.fetch_all("""
        SELECT c.name AS category,
               SUM(r.prepared_qty)  AS prepared,
               SUM(r.served_qty)    AS served,
               SUM(r.discarded_qty) AS discarded
        FROM food_records r
        JOIN categories c ON c.category_id = r.category_id
        WHERE r.restaurant_id = %s
        GROUP BY c.name
        ORDER BY discarded DESC
    """, (current_id(),))

    # Item-wise totals: which food items this restaurant has, and how much is wasted
    by_item = db.fetch_all("""
        SELECT r.item_name, c.name AS category,
               SUM(r.prepared_qty)  AS prepared,
               SUM(r.discarded_qty) AS discarded,
               SUM(r.prepared_qty - r.served_qty - r.discarded_qty) AS surplus
        FROM food_records r
        JOIN categories c ON c.category_id = r.category_id
        WHERE r.restaurant_id = %s
        GROUP BY r.item_name, c.name
        ORDER BY discarded DESC, r.item_name
    """, (current_id(),))

    # Date-wise totals (last 7 dates)
    by_date = db.fetch_all("""
        SELECT record_date,
               SUM(prepared_qty)  AS prepared,
               SUM(served_qty)    AS served,
               SUM(discarded_qty) AS discarded
        FROM food_records
        WHERE restaurant_id = %s
        GROUP BY record_date
        ORDER BY record_date DESC
        LIMIT 7
    """, (current_id(),))

    return render_template("dashboard.html", summary=summary,
                           by_category=by_category, by_date=by_date, by_item=by_item,
                           posts=get_posts(only_open=True))


def get_summary():
    """Overall totals used on the dashboard and in the report."""
    row = db.fetch_one("""
        SELECT IFNULL(SUM(prepared_qty),0)  AS prepared,
               IFNULL(SUM(served_qty),0)    AS served,
               IFNULL(SUM(discarded_qty),0) AS discarded,
               IFNULL(SUM(prepared_qty - served_qty - discarded_qty),0) AS surplus
        FROM food_records
        WHERE restaurant_id = %s
    """, (current_id(),))
    donated = db.fetch_one("""SELECT IFNULL(SUM(quantity),0) AS total FROM donation_list
                              WHERE restaurant_id = %s AND unit = 'kg'""", (current_id(),))
    row["donated"] = donated["total"]
    if row["prepared"] > 0:
        row["waste_percent"] = round(row["discarded"] * 100 / row["prepared"], 1)
    else:
        row["waste_percent"] = 0
    return row


# ============================================================
# 2. ADD / VIEW / EDIT / DELETE FOOD RECORDS
# ============================================================
def to_quantity(text):
    """Convert typed text to a quantity in kg (Decimal avoids rounding errors)."""
    try:
        quantity = round(Decimal(text or "0"), 2)
        in_range = 0 <= quantity < 1000000
    except InvalidOperation:
        raise ValueError("Quantities must be numbers.")
    if not in_range:
        raise ValueError("Quantities must be between 0 and 999999.99 kg.")
    return quantity


def check_record(row):
    """Check one food record. Used by both the form and the CSV import."""
    data = {
        "record_date": date.fromisoformat(row["record_date"].strip()),
        "item_name": row["item_name"].strip(),
        "prepared_qty": to_quantity(row["prepared_qty"]),
        "served_qty": to_quantity(row["served_qty"]),
        "discarded_qty": to_quantity(row["discarded_qty"]),
    }
    if not data["item_name"]:
        raise ValueError("Item name cannot be empty.")
    if data["prepared_qty"] == 0:
        raise ValueError("Prepared quantity must be more than 0.")
    if data["served_qty"] + data["discarded_qty"] > data["prepared_qty"]:
        raise ValueError("Served + Discarded cannot be more than Prepared.")
    return data


def read_record_form():
    """Read and check the values typed in the record form."""
    data = check_record(request.form)
    data["category_id"] = int(request.form["category_id"])
    return data


@app.route("/add", methods=["GET", "POST"])
def add_record():
    typed = None          # keeps the typed values if there is a mistake
    if request.method == "POST":
        try:
            d = read_record_form()
            db.run("""INSERT INTO food_records
                      (restaurant_id, record_date, item_name, category_id,
                       prepared_qty, served_qty, discarded_qty)
                      VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                   (current_id(), d["record_date"], d["item_name"], d["category_id"],
                    d["prepared_qty"], d["served_qty"], d["discarded_qty"]))
            write_log(f"Added record: {d['item_name']} on {d['record_date']}")
            flash("Record added successfully!", "success")
            return redirect(url_for("add_record"))
        except ValueError as e:
            flash(str(e), "error")
            typed = request.form

    return render_template("add_record.html", categories=get_categories(),
                           today=date.today().isoformat(),
                           record=typed, editing=False)


@app.route("/records")
def records():
    # Optional filters: from date, to date, category
    from_date = request.args.get("from_date", "")
    to_date = request.args.get("to_date", "")
    category_id = request.args.get("category_id", "")

    sql = """SELECT r.*, c.name AS category,
                    (r.prepared_qty - r.served_qty - r.discarded_qty) AS surplus
             FROM food_records r
             JOIN categories c ON c.category_id = r.category_id
             WHERE r.restaurant_id = %s"""
    params = [current_id()]
    if from_date:
        sql += " AND r.record_date >= %s"
        params.append(from_date)
    if to_date:
        sql += " AND r.record_date <= %s"
        params.append(to_date)
    if category_id:
        sql += " AND r.category_id = %s"
        params.append(category_id)
    sql += " ORDER BY r.record_date DESC, r.item_name"

    rows = db.fetch_all(sql, params)
    return render_template("records.html", rows=rows, categories=get_categories(),
                           from_date=from_date, to_date=to_date, category_id=category_id)


@app.route("/edit/<int:record_id>", methods=["GET", "POST"])
def edit_record(record_id):
    record = db.fetch_one("SELECT * FROM food_records WHERE record_id = %s AND restaurant_id = %s",
                          (record_id, current_id()))
    if not record:
        flash("Record not found.", "error")
        return redirect(url_for("records"))

    if request.method == "POST":
        try:
            d = read_record_form()
            db.run("""UPDATE food_records
                      SET record_date=%s, item_name=%s, category_id=%s,
                          prepared_qty=%s, served_qty=%s, discarded_qty=%s
                      WHERE record_id=%s AND restaurant_id=%s""",
                   (d["record_date"], d["item_name"], d["category_id"],
                    d["prepared_qty"], d["served_qty"], d["discarded_qty"],
                    record_id, current_id()))
            write_log(f"Edited record #{record_id}")
            flash("Record updated.", "success")
            return redirect(url_for("records"))
        except ValueError as e:
            flash(str(e), "error")
            record = request.form

    return render_template("add_record.html", categories=get_categories(),
                           today=date.today().isoformat(),
                           record=record, editing=True)


@app.route("/delete/<int:record_id>", methods=["POST"])
def delete_record(record_id):
    deleted = db.run("DELETE FROM food_records WHERE record_id = %s AND restaurant_id = %s",
                     (record_id, current_id()))
    if deleted.rowcount:
        write_log(f"Deleted record #{record_id}")
        flash("Record deleted.", "success")
    else:
        flash("Record not found.", "error")
    return redirect(url_for("records"))


@app.route("/categories", methods=["POST"])
def add_category():
    name = request.form["name"].strip()
    if name:
        existing = db.fetch_one("SELECT * FROM categories WHERE name = %s", (name,))
        if existing:
            flash("Category already exists.", "error")
        else:
            db.run("INSERT INTO categories (name) VALUES (%s)", (name,))
            write_log(f"Added category: {name}")
            flash(f"Category '{name}' added.", "success")
    return redirect(url_for("add_record"))


# ============================================================
# 3. RECURRING SURPLUS IDENTIFICATION
# ============================================================
def find_recurring_surplus():
    """
    For every item:
      leftover %  = (prepared - served) / prepared * 100
      surplus day = a day when leftover % > SURPLUS_PERCENT
    If surplus days / total days >= RECURRING_PERCENT, the item is a
    recurring surplus item.
    """
    sql = """
        SELECT r.item_name, c.name AS category,
               COUNT(*) AS total_days,
               SUM(CASE WHEN (r.prepared_qty - r.served_qty) * 100 / r.prepared_qty > %s
                        THEN 1 ELSE 0 END) AS surplus_days,
               ROUND(AVG(r.prepared_qty - r.served_qty), 2) AS avg_leftover,
               ROUND(SUM(r.prepared_qty - r.served_qty), 2) AS total_leftover,
               ROUND(SUM(r.prepared_qty - r.served_qty - r.discarded_qty), 2) AS total_edible
        FROM food_records r
        JOIN categories c ON c.category_id = r.category_id
        WHERE r.prepared_qty > 0 AND r.restaurant_id = %s
        GROUP BY r.item_name, c.name
        HAVING surplus_days * 100 / total_days >= %s
        ORDER BY surplus_days * 100 / total_days DESC, avg_leftover DESC
    """
    items = db.fetch_all(sql, (config.SURPLUS_PERCENT, current_id(), config.RECURRING_PERCENT))
    for item in items:
        item["surplus_share"] = round(item["surplus_days"] * 100 / item["total_days"])
    return items


@app.route("/surplus")
def surplus():
    items = find_recurring_surplus()

    # Category-wise surplus to see which food type repeats the most
    by_category = db.fetch_all("""
        SELECT c.name AS category,
               ROUND(SUM(r.prepared_qty - r.served_qty), 2) AS leftover,
               ROUND(SUM(r.prepared_qty - r.served_qty - r.discarded_qty), 2) AS edible
        FROM food_records r
        JOIN categories c ON c.category_id = r.category_id
        WHERE r.restaurant_id = %s
        GROUP BY c.name
        ORDER BY leftover DESC
    """, (current_id(),))
    return render_template("surplus.html", items=items, by_category=by_category,
                           surplus_percent=config.SURPLUS_PERCENT,
                           recurring_percent=config.RECURRING_PERCENT)


# ============================================================
# 4. DONATION PLANNING
# ============================================================
def available_surplus(on_date):
    """
    Edible surplus = prepared - served - discarded.
    Subtract what has already been donated for that item on that date.
    """
    return db.fetch_all("""
        SELECT r.item_name, c.name AS category,
               SUM(r.prepared_qty - r.served_qty - r.discarded_qty) AS edible,
               IFNULL((SELECT SUM(d.quantity) FROM donations d
                       WHERE d.item_name = r.item_name AND d.donation_date = %s
                         AND d.restaurant_id = %s), 0) AS donated
        FROM food_records r
        JOIN categories c ON c.category_id = r.category_id
        WHERE r.record_date = %s AND r.restaurant_id = %s
        GROUP BY r.item_name, c.name
        HAVING edible > 0
        ORDER BY edible DESC
    """, (on_date, current_id(), on_date, current_id()))


@app.route("/donations", methods=["GET", "POST"])
def donations():
    plan_date = request.args.get("date", date.today().isoformat())

    if request.method == "POST":
        donation_date = request.form["donation_date"]
        item_name = request.form["item_name"]
        try:
            quantity = to_quantity(request.form["quantity"])
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("donations", date=donation_date))
        ngo_id = int(request.form["ngo_id"])

        # make sure we do not donate more than the edible surplus left
        left = 0
        for row in available_surplus(donation_date):
            if row["item_name"] == item_name:
                left = row["edible"] - row["donated"]
        if quantity <= 0 or quantity > left:
            flash(f"Invalid quantity. Only {left:.2f} kg of {item_name} is available.", "error")
        else:
            db.run("""INSERT INTO donations
                      (restaurant_id, donation_date, ngo_id, item_name, quantity)
                      VALUES (%s, %s, %s, %s, %s)""",
                   (current_id(), donation_date, ngo_id, item_name, quantity))
            write_log(f"Donation planned: {quantity} kg {item_name} on {donation_date}")
            flash("Donation planned successfully!", "success")
        return redirect(url_for("donations", date=donation_date))

    surplus_rows = available_surplus(plan_date)
    for row in surplus_rows:
        row["remaining"] = round(row["edible"] - row["donated"], 2)

    ngos = db.fetch_all("SELECT * FROM ngos WHERE approved = 1 ORDER BY name")
    history = db.fetch_all("""
        SELECT d.*, n.name AS ngo_name
        FROM donations d JOIN ngos n ON n.ngo_id = d.ngo_id
        WHERE d.restaurant_id = %s
        ORDER BY d.donation_date DESC, d.donation_id DESC
        LIMIT 50
    """, (current_id(),))
    return render_template("donations.html", plan_date=plan_date, surplus_rows=surplus_rows,
                           ngos=ngos, history=history)


@app.route("/ngos", methods=["POST"])
def add_ngo():
    if not request.form["name"].strip():
        flash("NGO name cannot be empty.", "error")
        return redirect(url_for("donations"))
    is_admin = g.user["role"] == "admin"
    name = request.form["name"].strip()
    ngo_id = db.run("INSERT INTO ngos (name, contact, address, approved) VALUES (%s, %s, %s, %s)",
                    (name, request.form["contact"].strip(),
                     request.form["address"].strip(), is_admin)).lastrowid
    write_log(f"Added NGO: {name}")
    if is_admin:
        flash("NGO added.", "success")
    else:
        notify_admin(f"{g.restaurant['name']} added the NGO {name}. Please approve it.",
                     url_for("edit_ngo", ngo_id=ngo_id))
        flash("NGO added. You can choose it after the admin approves it.", "success")
    return redirect(url_for("donations"))


# ============================================================
# 5. FILE HANDLING - export, import, report, log
# ============================================================
@app.route("/files")
def files():
    return render_template("files.html", log_lines=file_handler.read_log(current_id()))


@app.route("/export/<what>")
def export(what):
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if what == "records":
        rows = db.fetch_all("""
            SELECT r.record_date, r.item_name, c.name AS category,
                   r.prepared_qty, r.served_qty, r.discarded_qty
            FROM food_records r JOIN categories c ON c.category_id = r.category_id
            WHERE r.restaurant_id = %s
            ORDER BY r.record_date""", (current_id(),))
        filename = f"food_records_{current_id()}_{stamp}.csv"
    elif what == "donations":
        rows = db.fetch_all("""
            SELECT d.donation_date, n.name AS ngo, d.item_name, d.quantity
            FROM donations d JOIN ngos n ON n.ngo_id = d.ngo_id
            WHERE d.restaurant_id = %s
            ORDER BY d.donation_date""", (current_id(),))
        filename = f"donations_{current_id()}_{stamp}.csv"
    else:
        return redirect(url_for("files"))

    path = file_handler.export_to_csv(rows, filename, current_id())
    return send_file(os.path.abspath(path), as_attachment=True)


@app.route("/import", methods=["POST"])
def import_csv():
    """Upload a CSV with columns:
       record_date, item_name, category, prepared_qty, served_qty, discarded_qty"""
    uploaded = request.files.get("csv_file")
    if not uploaded or not uploaded.filename.lower().endswith(".csv"):
        flash("Please choose a .csv file.", "error")
        return redirect(url_for("files"))

    path = os.path.join(file_handler.DATA_FOLDER, f"upload_{current_id()}.csv")
    uploaded.save(path)

    added, skipped = 0, 0
    for row in file_handler.read_csv(path):
        try:
            d = check_record(row)
            category = row["category"].strip()
            if not category:
                raise ValueError("Category cannot be empty.")

            # find the category, create it if it is new
            cat = db.fetch_one("SELECT category_id FROM categories WHERE name = %s", (category,))
            if not cat:
                db.run("INSERT INTO categories (name) VALUES (%s)", (category,))
                cat = db.fetch_one("SELECT category_id FROM categories WHERE name = %s", (category,))

            db.run("""INSERT INTO food_records
                      (restaurant_id, record_date, item_name, category_id,
                       prepared_qty, served_qty, discarded_qty)
                      VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                   (current_id(), d["record_date"], d["item_name"], cat["category_id"],
                    d["prepared_qty"], d["served_qty"], d["discarded_qty"]))
            added += 1
        except (ValueError, KeyError, AttributeError, pymysql.err.DataError):
            skipped += 1      # wrong or missing value in this row

    write_log(f"Imported CSV: {added} added, {skipped} skipped")
    flash(f"Import complete: {added} records added, {skipped} rows skipped.", "success")
    return redirect(url_for("files"))


@app.route("/report")
def report():
    summary = get_summary()
    category_rows = db.fetch_all("""
        SELECT c.name AS category, SUM(r.discarded_qty) AS discarded
        FROM food_records r JOIN categories c ON c.category_id = r.category_id
        WHERE r.restaurant_id = %s
        GROUP BY c.name ORDER BY discarded DESC""", (current_id(),))
    filename = f"waste_report_{current_id()}_{datetime.now().strftime('%Y%m%d_%H%M')}.txt"
    path = file_handler.save_text_report(summary, category_rows,
                                         find_recurring_surplus(), filename, g.restaurant)
    return send_file(os.path.abspath(path), as_attachment=True)


# ============================================================
# 6. WASTE CHARTS (Chart.js draws the charts in the browser)
# ============================================================
def read_date_range():
    """Read the optional From / To dates. Wrong dates are ignored."""
    dates = []
    for name in ("from_date", "to_date"):
        text = request.args.get(name, "").strip()
        try:
            dates.append(date.fromisoformat(text).isoformat() if text else "")
        except ValueError:
            flash(f"Wrong date ignored: {text}", "error")
            dates.append("")
    return dates[0], dates[1]


def date_filter(table, column, from_date, to_date):
    """Build the WHERE part of the SQL for this restaurant and the chosen dates."""
    sql, params = f" WHERE {table}.restaurant_id = %s", [current_id()]
    if from_date:
        sql += f" AND {table}.{column} >= %s"
        params.append(from_date)
    if to_date:
        sql += f" AND {table}.{column} <= %s"
        params.append(to_date)
    return sql, params


@app.route("/charts")
def charts():
    from_date, to_date = read_date_range()
    where, params = date_filter("r", "record_date", from_date, to_date)

    # 1. Daily waste trend
    daily = db.fetch_all("""
        SELECT r.record_date, SUM(r.prepared_qty) AS prepared,
               SUM(r.served_qty) AS served, SUM(r.discarded_qty) AS discarded
        FROM food_records r""" + where + """
        GROUP BY r.record_date ORDER BY r.record_date""", params)

    # 2. Top 10 most wasted dishes
    dishes = db.fetch_all("""
        SELECT r.item_name, SUM(r.discarded_qty) AS discarded
        FROM food_records r""" + where + """
        GROUP BY r.item_name HAVING discarded > 0
        ORDER BY discarded DESC LIMIT 10""", params)

    # 3. Waste by category
    categories = db.fetch_all("""
        SELECT c.name AS category, SUM(r.discarded_qty) AS discarded
        FROM food_records r JOIN categories c ON c.category_id = r.category_id""" + where + """
        GROUP BY c.name HAVING discarded > 0
        ORDER BY discarded DESC""", params)

    # Plain lists of labels and numbers for the charts
    chart_data = {
        "days": [row["record_date"].strftime("%d-%m-%Y") for row in daily],
        "prepared": [float(row["prepared"]) for row in daily],
        "served": [float(row["served"]) for row in daily],
        "discarded": [float(row["discarded"]) for row in daily],
        "dish_names": [row["item_name"] for row in dishes],
        "dish_waste": [float(row["discarded"]) for row in dishes],
        "category_names": [row["category"] for row in categories],
        "category_waste": [float(row["discarded"]) for row in categories],
    }
    return render_template("charts.html", chart_data=chart_data,
                           from_date=from_date, to_date=to_date)


# ============================================================
# 7. DOWNLOAD REPORT for a chosen date range (CSV, opens in Excel)
# ============================================================
@app.route("/download_report")
def download_report():
    from_date, to_date = read_date_range()
    if from_date and to_date and from_date > to_date:
        flash("From date must be before To date.", "error")
        return redirect(url_for("files"))

    where, params = date_filter("r", "record_date", from_date, to_date)
    records = db.fetch_all("""
        SELECT r.record_date, r.item_name, c.name AS category,
               r.prepared_qty, r.served_qty, r.discarded_qty,
               (r.prepared_qty - r.served_qty - r.discarded_qty) AS edible_surplus
        FROM food_records r JOIN categories c ON c.category_id = r.category_id""" + where + """
        ORDER BY r.record_date, r.item_name""", params)

    where, params = date_filter("d", "donation_date", from_date, to_date)
    donations_rows = db.fetch_all("""
        SELECT d.donation_date, n.name AS ngo, d.item_name, d.quantity
        FROM donations d JOIN ngos n ON n.ngo_id = d.ngo_id""" + where + """
        ORDER BY d.donation_date""", params)

    period = f"{from_date or 'start'}_to_{to_date or 'today'}"
    filename = f"report_{current_id()}_{period}_{datetime.now().strftime('%H%M%S')}.csv"
    path = file_handler.save_period_report(records, donations_rows,
                                           from_date, to_date, filename, g.restaurant)
    return send_file(os.path.abspath(path), as_attachment=True)


# ============================================================
# 8. CITY MAP - restaurants and NGOs of a city (admin)
# ============================================================
@app.route("/map")
def city_map():
    cities = db.fetch_all("SELECT * FROM cities ORDER BY name")
    city_id = request.args.get("city_id", "")
    kind = request.args.get("type", "")

    sql = """SELECT r.*, c.name AS city,
                    (SELECT COUNT(*) FROM food_posts p
                     WHERE p.restaurant_id = r.restaurant_id
                       AND p.status = 'available' AND p.collect_before > %s) AS extra_items,
                    (SELECT IFNULL(SUM(f.discarded_qty), 0) FROM food_records f
                     WHERE f.restaurant_id = r.restaurant_id) AS wasted
             FROM restaurants r JOIN cities c ON c.city_id = r.city_id
             WHERE 1=1"""
    params = [datetime.now()]
    if city_id:
        sql += " AND r.city_id = %s"
        params.append(city_id)
    if kind:
        sql += " AND r.type = %s"
        params.append(kind)
    sql += " ORDER BY extra_items DESC, r.name"
    places = [] if kind == "NGO" else db.fetch_all(sql, params)

    ngos = []
    if kind in ("", "NGO"):
        ngos = db.fetch_all("""SELECT n.*, c.name AS city FROM ngos n
                               JOIN cities c ON c.city_id = n.city_id
                               WHERE (%s = '' OR n.city_id = %s) ORDER BY n.name""", (city_id, city_id))

    markers = []
    for p in places:
        text = f"{p['type']} · {'Open' if p['is_open'] else 'Closed'} · {p['extra_items']} extra food"
        markers.append(marker(p, RESTAURANT_TYPES.get(p["type"], "🏪"), text, gold=p["extra_items"] > 0,
                              url=url_for("open_restaurant", restaurant_id=p["restaurant_id"])))
    for n in ngos:
        text = "NGO" if n["approved"] else "NGO · waiting for approval"
        markers.append(marker(n, "🤝", text, ngo=True, url=url_for("edit_ngo", ngo_id=n["ngo_id"])))
    return render_template("city_map.html", cities=cities, places=places, ngos=ngos,
                           markers=markers, city_id=city_id, kind=kind)


def marker(place, icon, text, gold=False, ngo=False, url=""):
    """Plain values for one pin on the map."""
    return {"name": place["name"], "icon": icon, "text": text, "gold": gold, "ngo": ngo, "url": url,
            "lat": float(place["latitude"]), "lng": float(place["longitude"])}


def distance_km(a, b):
    """Straight line distance between two places (haversine formula)."""
    lat1, lng1, lat2, lng2 = [math.radians(float(x)) for x in
                              (a["latitude"], a["longitude"], b["latitude"], b["longitude"])]
    h = (math.sin((lat2 - lat1) / 2) ** 2 +
         math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return round(6371 * 2 * math.asin(math.sqrt(h)), 1)


@app.route("/restaurant/<int:restaurant_id>")
def open_restaurant(restaurant_id):
    """The admin opens a restaurant: from now on its dashboard and pages are shown."""
    if not get_restaurant(restaurant_id):
        flash("Restaurant not found.", "error")
        return redirect(url_for("city_map"))
    session["open_restaurant"] = restaurant_id
    return redirect(url_for("dashboard"))


# ============================================================
# 9. RESTAURANTS - add, edit, delete (admin)
# ============================================================
@app.route("/restaurants")
def restaurants():
    rows = db.fetch_all("""SELECT r.*, c.name AS city, u.username
                           FROM restaurants r
                           JOIN cities c ON c.city_id = r.city_id
                           LEFT JOIN users u ON u.restaurant_id = r.restaurant_id
                           ORDER BY c.name, r.name""")
    return render_template("restaurants.html", rows=rows)


def read_place_form(names):
    """Read the name, city, map place and other text boxes of a restaurant or NGO."""
    data = {name: request.form.get(name, "").strip() for name in names}
    if not data["name"] or not data["city"]:
        raise ValueError("Name and city cannot be empty.")
    try:
        data["latitude"] = float(request.form["latitude"])
        data["longitude"] = float(request.form["longitude"])
    except (KeyError, ValueError):
        raise ValueError("Click on the map to set the place.")
    if not (-90 <= data["latitude"] <= 90 and -180 <= data["longitude"] <= 180):
        raise ValueError("Click on the map to set the place.")
    return data


def read_restaurant_form():
    data = read_place_form(("name", "type", "city", "address", "phone", "username"))
    if data["type"] not in RESTAURANT_TYPES:
        raise ValueError("Please choose a type.")
    return data


def check_new_login(owner, owner_id, username):
    """Check the login part of a form before anything is saved.
    owner is 'restaurant' or 'ngo'. Returns the old account and the new password."""
    password = request.form.get("password", "")
    account = db.fetch_one(f"SELECT * FROM users WHERE {owner}_id = %s", (owner_id,))
    same_name = db.fetch_one("SELECT * FROM users WHERE username = %s", (username,))
    if username:
        if same_name and (not account or same_name["user_id"] != account["user_id"]):
            raise ValueError("This username is already used.")
        if not account and not password:
            raise ValueError("Please choose a password for the new login.")
    elif password or account:
        raise ValueError("Username cannot be empty.")
    return account, check_password(password) if password else None


def save_login(owner, owner_id, username, account, password_hash):
    if account:
        db.run("UPDATE users SET username=%s, password_hash=%s WHERE user_id=%s",
               (username, password_hash or account["password_hash"], account["user_id"]))
    elif username:
        db.run(f"INSERT INTO users (username, password_hash, role, {owner}_id) VALUES (%s, %s, %s, %s)",
               (username, password_hash, owner, owner_id))


def get_city_id(name):
    """Id of the city. It is created if it is new."""
    city = db.fetch_one("SELECT city_id FROM cities WHERE name = %s", (name,))
    return city["city_id"] if city else db.run("INSERT INTO cities (name) VALUES (%s)", (name,)).lastrowid


def save_restaurant(d, restaurant_id=None):
    """Save the restaurant and its login."""
    account, password_hash = check_new_login("restaurant", restaurant_id, d["username"])
    values = (d["name"], d["type"], get_city_id(d["city"]), d["address"], d["phone"],
              d["latitude"], d["longitude"])
    if restaurant_id:
        db.run("""UPDATE restaurants SET name=%s, type=%s, city_id=%s, address=%s, phone=%s,
                  latitude=%s, longitude=%s WHERE restaurant_id=%s""", values + (restaurant_id,))
    else:
        restaurant_id = db.run("""INSERT INTO restaurants
                  (name, type, city_id, address, phone, latitude, longitude)
                  VALUES (%s, %s, %s, %s, %s, %s, %s)""", values).lastrowid
    save_login("restaurant", restaurant_id, d["username"], account, password_hash)
    remove_empty_cities()


def remove_empty_cities():
    db.run("""DELETE FROM cities WHERE city_id NOT IN (SELECT city_id FROM restaurants)
              AND city_id NOT IN (SELECT city_id FROM ngos WHERE city_id IS NOT NULL)""")


def show_restaurant_form(place, editing):
    return render_template("restaurant_form.html", place=place, editing=editing,
                           cities=db.fetch_all("SELECT * FROM cities ORDER BY name"))


@app.route("/my_profile", methods=["GET", "POST"])
def restaurant_profile():
    """The restaurant changes its own details, place and login."""
    place = dict(g.restaurant, username=g.user["username"])
    if request.method == "POST":
        try:
            save_restaurant(read_restaurant_form(), current_id())
            flash("Your profile is updated.", "success")
            return redirect(url_for("restaurant_profile"))
        except ValueError as e:
            flash(str(e), "error")
            place = request.form
    return show_restaurant_form(place, editing=True)


@app.route("/open_status", methods=["POST"])
def open_status():
    """Open or Closed: set by the restaurant itself, or by the admin."""
    is_open = request.form.get("is_open") == "1"
    db.run("UPDATE restaurants SET is_open = %s WHERE restaurant_id = %s", (is_open, current_id()))
    word = "open" if is_open else "closed"
    name = g.restaurant["name"]
    if g.user["role"] == "admin":
        notify_restaurant(current_id(), f"The admin marked your restaurant as {word}.", url_for("dashboard"))
    if not is_open:
        for row in db.fetch_all("""SELECT DISTINCT ngo_id FROM food_posts WHERE status = 'claimed'
                                   AND ngo_id IS NOT NULL AND restaurant_id = %s""", (current_id(),)):
            notify_ngo(row["ngo_id"], f"{name} is closed now. Please call before you go to collect your food.",
                       url_for("all_food"), current_id())
    write_log(f"Marked as {word}")
    flash(f"{name} is now {word}.", "success")
    return redirect(url_for("dashboard"))


@app.route("/restaurants/add", methods=["GET", "POST"])
def add_restaurant():
    typed = {}
    if request.method == "POST":
        try:
            save_restaurant(read_restaurant_form())
            flash("Restaurant added.", "success")
            return redirect(url_for("restaurants"))
        except ValueError as e:
            flash(str(e), "error")
            typed = request.form
    return show_restaurant_form(typed, editing=False)


@app.route("/restaurants/<int:restaurant_id>/edit", methods=["GET", "POST"])
def edit_restaurant(restaurant_id):
    place = db.fetch_one("""SELECT r.*, c.name AS city, u.username
                            FROM restaurants r
                            JOIN cities c ON c.city_id = r.city_id
                            LEFT JOIN users u ON u.restaurant_id = r.restaurant_id
                            WHERE r.restaurant_id = %s""", (restaurant_id,))
    if not place:
        flash("Restaurant not found.", "error")
        return redirect(url_for("restaurants"))
    if request.method == "POST":
        try:
            save_restaurant(read_restaurant_form(), restaurant_id)
            flash("Restaurant updated.", "success")
            return redirect(url_for("restaurants"))
        except ValueError as e:
            flash(str(e), "error")
            place = request.form
    return show_restaurant_form(place, editing=True)


@app.route("/restaurants/<int:restaurant_id>/delete", methods=["POST"])
def delete_restaurant(restaurant_id):
    """Deletes the restaurant with its login, records, donations and posts."""
    db.run("DELETE FROM restaurants WHERE restaurant_id = %s", (restaurant_id,))
    remove_empty_cities()
    if session.get("open_restaurant") == restaurant_id:
        session.pop("open_restaurant")
    flash("Restaurant deleted.", "success")
    return redirect(url_for("restaurants"))


# ============================================================
# 10. EXTRA FOOD - a restaurant posts it, the admin collects it
# ============================================================
def get_posts(only_open=False):
    """Extra food of the current restaurant. Open = can still be claimed or collected."""
    now = datetime.now()
    sql = """SELECT p.*, n.name AS ngo_name, n.contact AS ngo_contact
             FROM food_posts p LEFT JOIN ngos n ON n.ngo_id = p.ngo_id
             WHERE p.restaurant_id = %s"""
    params = [current_id()]
    if only_open:
        sql += " AND (p.status = 'claimed' OR (p.status = 'available' AND p.collect_before > %s))"
        params.append(now)
    posts = db.fetch_all(sql + " ORDER BY p.created_at DESC, p.post_id DESC LIMIT 100", params)
    for post in posts:
        if post["status"] == "available" and post["collect_before"] <= now:
            post["status"] = "expired"
    return posts


@app.route("/extra_food", methods=["GET", "POST"])
def extra_food():
    typed = {}
    if request.method == "POST":
        try:
            item = request.form["item_name"].strip()
            quantity = to_quantity(request.form["quantity"])
            unit = request.form["unit"]
            note = request.form["note"].strip()
            try:
                collect_before = datetime.fromisoformat(request.form["collect_before"])
            except ValueError:
                raise ValueError("Please choose the collect before time.")
            if not item or len(item) > 100 or len(note) > 200:
                raise ValueError("Please check the food item and the note.")
            if quantity == 0:
                raise ValueError("Quantity must be more than 0.")
            if unit not in UNITS:
                raise ValueError("Please choose a unit.")
            if not g.restaurant["is_open"]:
                raise ValueError("You are marked as closed. Set yourself to open first, so NGOs can come.")
            if collect_before <= datetime.now():
                raise ValueError("Collect before must be a time in the future.")

            db.run("""INSERT INTO food_posts
                      (restaurant_id, item_name, quantity, unit, note, collect_before, created_at)
                      VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                   (current_id(), item, quantity, unit, note, collect_before, datetime.now()))

            wasted = db.fetch_one("""SELECT IFNULL(SUM(discarded_qty), 0) AS kg FROM food_records
                                     WHERE restaurant_id = %s AND record_date = %s""",
                                  (current_id(), date.today()))["kg"]
            food = f"{g.restaurant['name']} ({g.restaurant['city']}) has {show_qty(quantity)} {unit} of {item} to donate."
            notify_admin(f"{food} Food wasted there today: {show_qty(wasted)} kg.",
                         url_for("open_restaurant", restaurant_id=current_id()), current_id())
            for ngo in ngos_in_city(g.restaurant):
                notify_ngo(ngo["ngo_id"], f"{food} It is {ngo['km']} km from you.",
                           url_for("all_food"), current_id())
            write_log(f"Extra food posted: {show_qty(quantity)} {unit} {item}")
            flash("Posted! The admin and the NGOs in your city have been notified.", "success")
            return redirect(url_for("extra_food"))
        except ValueError as e:
            flash(str(e), "error")
            typed = request.form

    in_4_hours = (datetime.now() + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M")
    return render_template("extra_food.html", posts=get_posts(), typed=typed, units=UNITS,
                           default_time=in_4_hours)


# action: (status before, status after)
POST_ACTIONS = {
    "claim": ("available", "claimed"),
    "release": ("claimed", "available"),
    "collect": ("claimed", "collected"),
    "cancel": ("available", "cancelled"),
}


@app.route("/extra_food/<int:post_id>/<action>", methods=["POST"])
def update_post(post_id, action):
    """Claim, release, collect or cancel extra food."""
    post = db.fetch_one("""SELECT p.*, r.name AS restaurant_name, r.city_id, r.is_open
                           FROM food_posts p JOIN restaurants r ON r.restaurant_id = p.restaurant_id
                           WHERE p.post_id = %s""", (post_id,))
    if action not in POST_ACTIONS or not post:
        abort(404)

    # Who may do what? The admin may do everything.
    role = g.user["role"]
    if role == "restaurant":
        if post["restaurant_id"] != current_id() or action not in ("collect", "cancel"):
            abort(403)
    elif role == "ngo":
        if not g.ngo["approved"] or action == "cancel":
            abort(403)
        if action == "claim" and post["city_id"] != g.ngo["city_id"]:
            abort(403)
        if action != "claim" and post["ngo_id"] != g.ngo["ngo_id"]:
            abort(403)
        if action == "claim" and not post["is_open"]:
            flash(f"{post['restaurant_name']} is closed now.", "error")
            return redirect(url_for("all_food"))

    # The status is checked inside the UPDATE, so food cannot be claimed twice
    now = datetime.now()
    before, after = POST_ACTIONS[action]
    if action == "claim":
        ngo_id = g.ngo["ngo_id"] if role == "ngo" else None
        claim_until = min(now + timedelta(hours=CLAIM_HOURS), post["collect_before"]) if ngo_id else None
        done = db.run("""UPDATE food_posts SET status = 'claimed', ngo_id = %s, claim_until = %s
                         WHERE post_id = %s AND status = 'available' AND collect_before > %s""",
                      (ngo_id, claim_until, post_id, now))
    elif action == "release":
        done = db.run("""UPDATE food_posts SET status = 'available', ngo_id = NULL, claim_until = NULL
                         WHERE post_id = %s AND status = 'claimed' AND ngo_id <=> %s""",
                      (post_id, post["ngo_id"]))
    else:
        collected_at = now if action == "collect" else None
        done = db.run("""UPDATE food_posts SET status = %s, collected_at = %s
                         WHERE post_id = %s AND status = %s AND ngo_id <=> %s""",
                      (after, collected_at, post_id, before, post["ngo_id"]))

    if done.rowcount == 0:
        flash("This food was already taken, cancelled or has expired.", "error")
    else:
        if action == "collect" and post["ngo_id"] and post["unit"] == "kg":
            db.run("""INSERT INTO donations (restaurant_id, donation_date, ngo_id, item_name, quantity)
                      VALUES (%s, %s, %s, %s, %s)""",
                   (post["restaurant_id"], now.date(), post["ngo_id"], post["item_name"], post["quantity"]))
        tell_others(post, action)
        file_handler.write_log(f"Extra food {after}: {post['item_name']}", post["restaurant_id"])
        flash(f"{post['item_name']}: {after}.", "success")

    if role == "ngo" or request.form.get("back") == "all_food":
        return redirect(url_for("all_food"))
    return redirect(url_for("extra_food" if role == "restaurant" else "dashboard"))


def tell_others(post, action):
    """Notify everybody except the one who pressed the button."""
    role = g.user["role"]
    who = {"admin": "the admin", "restaurant": post["restaurant_name"]}.get(role) or g.ngo["name"]
    what = f"{show_qty(post['quantity'])} {post['unit']} of {post['item_name']}"
    text = {
        "claim": f"{what} from {post['restaurant_name']}: claimed by {who}, who will come to collect it.",
        "release": f"{what} from {post['restaurant_name']}: the claim was cancelled by {who}. It is available again.",
        "collect": f"{what} from {post['restaurant_name']}: collected. Marked by {who}. Thank you!",
        "cancel": f"{what} from {post['restaurant_name']}: removed by {who}.",
    }[action]
    if role != "restaurant":
        notify_restaurant(post["restaurant_id"], text, url_for("extra_food"))
    if role != "ngo" and post["ngo_id"]:
        notify_ngo(post["ngo_id"], text, url_for("all_food"), post["restaurant_id"])
    if role != "admin":
        notify_admin(text, url_for("open_restaurant", restaurant_id=post["restaurant_id"]), post["restaurant_id"])


def release_claims(where, params, reason):
    """Offer claimed food to others again."""
    posts = db.fetch_all("SELECT * FROM food_posts WHERE status = 'claimed' AND " + where, params)
    for post in posts:
        done = db.run("""UPDATE food_posts SET status = 'available', ngo_id = NULL, claim_until = NULL
                         WHERE post_id = %s AND status = 'claimed' AND ngo_id = %s""",
                      (post["post_id"], post["ngo_id"]))
        if done.rowcount:
            text = f"The claim on {post['item_name']} has ended: {reason}"
            notify_restaurant(post["restaurant_id"], text, url_for("extra_food"))
            notify_ngo(post["ngo_id"], text, url_for("all_food"), post["restaurant_id"])


def release_late_claims():
    """An NGO that does not come in time loses its claim."""
    release_claims("claim_until < %s", (datetime.now(),), "it was not collected in time.")


@app.route("/all_food")
def all_food():
    """Food that can be collected: all cities for the admin, the own city for an NGO."""
    sql = """SELECT p.*, r.name, r.type, r.address, r.phone, r.latitude, r.longitude, r.is_open,
                    c.name AS city, n.name AS ngo_name, n.contact AS ngo_contact
             FROM food_posts p
             JOIN restaurants r ON r.restaurant_id = p.restaurant_id
             JOIN cities c ON c.city_id = r.city_id
             LEFT JOIN ngos n ON n.ngo_id = p.ngo_id
             WHERE """
    free = "(p.status = 'available' AND p.collect_before > %s)"
    params = [datetime.now()]
    if g.ngo:
        sql += f"({free} AND r.city_id = %s) OR (p.status = 'claimed' AND p.ngo_id = %s)"
        params += [g.ngo["city_id"], g.ngo["ngo_id"]]
    else:
        sql += f"{free} OR p.status = 'claimed'"
    posts = db.fetch_all(sql + " ORDER BY p.collect_before", params)

    markers = []
    if g.ngo:
        if not g.ngo["approved"]:
            posts = []                       # wait for the admin first
        for post in posts:
            post["km"] = distance_km(g.ngo, post)
        # own claims first, then the nearest restaurant
        posts = sorted(posts, key=lambda post: (post["status"] != "claimed", post["km"]))
        markers.append(marker(g.ngo, "🤝", "You are here", ngo=True))

    by_place = {}
    for post in posts:
        by_place.setdefault(post["restaurant_id"], []).append(post)
    for restaurant_id, food in by_place.items():
        names = ", ".join(post["item_name"] for post in food)
        url = "" if g.ngo else url_for("open_restaurant", restaurant_id=restaurant_id)
        markers.append(marker(food[0], RESTAURANT_TYPES.get(food[0]["type"], "🏪"), names, gold=True, url=url))
    return render_template("all_food.html", posts=posts, markers=markers, claim_hours=CLAIM_HOURS)


# ============================================================
# 11. NOTIFICATIONS inside the app
# ============================================================
def save_notification(message, link, for_admin=False, restaurant_id=None, to_ngo=None):
    db.run("""INSERT INTO notifications (for_admin, restaurant_id, to_ngo, message, link, created_at)
              VALUES (%s, %s, %s, %s, %s, %s)""",
           (for_admin, restaurant_id, to_ngo, message[:400], link, datetime.now()))


def notify_admin(message, link, restaurant_id=None):
    save_notification(message, link, for_admin=True, restaurant_id=restaurant_id)


def notify_restaurant(restaurant_id, message, link):
    save_notification(message, link, restaurant_id=restaurant_id)


def notify_ngo(ngo_id, message, link, restaurant_id=None):
    save_notification(message, link, restaurant_id=restaurant_id, to_ngo=ngo_id)


def my_notifications():
    """WHERE part of the SQL: which notifications belong to the logged in user."""
    if g.user["role"] == "admin":
        return " WHERE n.for_admin = 1", []
    if g.user["role"] == "ngo":
        return " WHERE n.to_ngo = %s", [g.user["ngo_id"]]
    return (" WHERE n.for_admin = 0 AND n.to_ngo IS NULL AND n.restaurant_id = %s",
            [g.user["restaurant_id"]])


def count_unread():
    where, params = my_notifications()
    return db.fetch_one("SELECT COUNT(*) AS total FROM notifications n" + where +
                        " AND n.is_read = 0", params)["total"]


@app.route("/notifications")
def notifications():
    where, params = my_notifications()
    rows = db.fetch_all("""SELECT n.*, r.type
                           FROM notifications n
                           LEFT JOIN restaurants r ON r.restaurant_id = n.restaurant_id""" + where + """
                           ORDER BY n.notification_id DESC LIMIT 100""", params)
    return render_template("notifications.html", rows=rows)


@app.route("/notifications/unread")
def unread_notifications():
    """Used by the page every few seconds to show new notifications."""
    where, params = my_notifications()
    latest = db.fetch_one("SELECT n.message FROM notifications n" + where +
                          " AND n.is_read = 0 ORDER BY n.notification_id DESC LIMIT 1", params)
    return jsonify(count=count_unread(), message=latest["message"] if latest else "")


@app.route("/notifications/<int:notification_id>")
def open_notification(notification_id):
    """Mark it as read and open the page it is about."""
    where, params = my_notifications()
    row = db.fetch_one("SELECT n.* FROM notifications n" + where + " AND n.notification_id = %s",
                       params + [notification_id])
    if not row:
        return redirect(url_for("notifications"))
    db.run("UPDATE notifications SET is_read = 1 WHERE notification_id = %s", (notification_id,))
    if row["link"]:
        return redirect(row["link"])
    if g.user["role"] == "admin":          # older notifications have no link
        return redirect(url_for("open_restaurant", restaurant_id=row["restaurant_id"]))
    return redirect(url_for("extra_food"))


@app.route("/notifications/read_all", methods=["POST"])
def read_all_notifications():
    where, params = my_notifications()
    db.run("UPDATE notifications n SET n.is_read = 1" + where, params)
    return redirect(url_for("notifications"))


# ============================================================
# 12. NGOs - register, approve, profile
# ============================================================
def ngos_in_city(place):
    """Approved NGOs in the city of a restaurant, nearest first."""
    rows = db.fetch_all("""SELECT * FROM ngos WHERE approved = 1 AND city_id = %s
                           AND latitude IS NOT NULL""", (place["city_id"],))
    for row in rows:
        row["km"] = distance_km(place, row)
    return sorted(rows, key=lambda row: row["km"])


def save_ngo(ngo_id=None, approved=False, need_login=False):
    """Read the NGO form, check it and save the NGO with its login. Returns the id and name."""
    d = read_place_form(("name", "city", "address", "contact", "username"))
    if need_login and not d["username"]:
        raise ValueError("Username cannot be empty.")
    account, password_hash = check_new_login("ngo", ngo_id, d["username"])
    values = (d["name"], d["contact"], d["address"], get_city_id(d["city"]), d["latitude"], d["longitude"])
    if ngo_id:
        db.run("""UPDATE ngos SET name=%s, contact=%s, address=%s, city_id=%s, latitude=%s, longitude=%s
                  WHERE ngo_id=%s""", values + (ngo_id,))
    else:
        ngo_id = db.run("""INSERT INTO ngos (name, contact, address, city_id, latitude, longitude, approved)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""", values + (approved,)).lastrowid
    save_login("ngo", ngo_id, d["username"], account, password_hash)
    remove_empty_cities()
    return ngo_id, d["name"]


def show_ngo_form(place, title):
    return render_template("ngo_form.html", place=place, title=title,
                           cities=db.fetch_all("SELECT * FROM cities ORDER BY name"))


@app.route("/register_ngo", methods=["GET", "POST"])
def register_ngo():
    """An NGO makes its own login. It can claim food after the admin approves it."""
    typed = {}
    if request.method == "POST":
        try:
            ngo_id, name = save_ngo(need_login=True)
            notify_admin(f"New NGO: {name} has registered. Please check and approve it.",
                         url_for("edit_ngo", ngo_id=ngo_id))
            flash("Registered! You can log in now. The admin will approve your NGO.", "success")
            return redirect(url_for("login", role="ngo"))
        except ValueError as e:
            flash(str(e), "error")
            typed = request.form
    return show_ngo_form(typed, "Register your NGO")


@app.route("/ngo/profile", methods=["GET", "POST"])
def ngo_profile():
    place = dict(g.ngo, username=g.user["username"])
    if request.method == "POST":
        try:
            save_ngo(g.ngo["ngo_id"], need_login=True)
            flash("Your profile is updated.", "success")
            return redirect(url_for("ngo_profile"))
        except ValueError as e:
            flash(str(e), "error")
            place = request.form
    return show_ngo_form(place, "My Profile")


@app.route("/ngos")
def ngo_list():
    rows = db.fetch_all("""SELECT n.*, c.name AS city, u.username,
                                  (SELECT COUNT(*) FROM food_posts p
                                   WHERE p.ngo_id = n.ngo_id AND p.status = 'collected') AS collected
                           FROM ngos n
                           LEFT JOIN cities c ON c.city_id = n.city_id
                           LEFT JOIN users u ON u.ngo_id = n.ngo_id
                           ORDER BY n.approved, n.name""")
    return render_template("ngos.html", rows=rows)


@app.route("/ngos/new", methods=["GET", "POST"])
def new_ngo():
    typed = {}
    if request.method == "POST":
        try:
            save_ngo(approved=True)
            flash("NGO added.", "success")
            return redirect(url_for("ngo_list"))
        except ValueError as e:
            flash(str(e), "error")
            typed = request.form
    return show_ngo_form(typed, "Add NGO")


@app.route("/ngos/<int:ngo_id>/edit", methods=["GET", "POST"])
def edit_ngo(ngo_id):
    place = get_ngo(ngo_id)
    if not place:
        flash("NGO not found.", "error")
        return redirect(url_for("ngo_list"))
    account = db.fetch_one("SELECT username FROM users WHERE ngo_id = %s", (ngo_id,))
    place["username"] = account["username"] if account else ""
    if request.method == "POST":
        try:
            save_ngo(ngo_id)
            flash("NGO updated.", "success")
            return redirect(url_for("ngo_list"))
        except ValueError as e:
            flash(str(e), "error")
            place = dict(request.form.items(), ngo_id=ngo_id, approved=place["approved"])
    return show_ngo_form(place, "Edit NGO")


@app.route("/ngos/<int:ngo_id>/approve", methods=["POST"])
def approve_ngo(ngo_id):
    """The admin approves or blocks an NGO."""
    approved = request.form.get("approved") == "1"
    done = db.run("UPDATE ngos SET approved = %s WHERE ngo_id = %s", (approved, ngo_id))
    if done.rowcount:
        if approved:
            notify_ngo(ngo_id, "Your NGO is approved. You can claim extra food now.", url_for("all_food"))
        else:
            release_claims("ngo_id = %s", (ngo_id,), "the NGO was blocked by the admin.")
        flash("NGO approved." if approved else "NGO blocked. Its claims are open to others again.", "success")
    return redirect(url_for("ngo_list"))


@app.route("/ngos/<int:ngo_id>/delete", methods=["POST"])
def delete_ngo(ngo_id):
    if db.fetch_one("SELECT donation_id FROM donations WHERE ngo_id = %s LIMIT 1", (ngo_id,)):
        flash("This NGO has donation records, so it cannot be deleted. You can block it.", "error")
    else:
        release_claims("ngo_id = %s", (ngo_id,), "the NGO was removed by the admin.")
        db.run("DELETE FROM ngos WHERE ngo_id = %s", (ngo_id,))
        remove_empty_cities()
        flash("NGO deleted.", "success")
    return redirect(url_for("ngo_list"))


# ============================================================
# 13. NGO NEEDS AND EVENTS
# ============================================================
def fetch_ngo_posts(where, params):
    return db.fetch_all("""SELECT p.*, n.name AS ngo_name, n.contact, c.name AS city
                           FROM ngo_posts p
                           JOIN ngos n ON n.ngo_id = p.ngo_id
                           LEFT JOIN cities c ON c.city_id = n.city_id
                           WHERE """ + where + " ORDER BY p.post_time LIMIT 100", params)


@app.route("/ngo/posts", methods=["GET", "POST"])
def ngo_posts():
    """The NGO posts what it needs, or a food distribution event."""
    typed = {}
    if request.method == "POST":
        try:
            if not g.ngo["approved"]:
                raise ValueError("The admin must approve your NGO first.")
            kind = request.form["kind"]
            title, place, details = [request.form[name].strip() for name in ("title", "place", "details")]
            people = request.form["people"].strip()
            if kind not in ("need", "event"):
                raise ValueError("Please choose need or event.")
            if not title or len(title) > 150 or len(place) > 200 or len(details) > 300:
                raise ValueError("Please check the title, place and details.")
            if kind == "event" and not place:
                raise ValueError("Please write the place of the event.")
            if people and not (people.isdecimal() and 0 < int(people) <= 1000000):
                raise ValueError("Number of people must be a whole number above 0.")
            try:
                post_time = datetime.fromisoformat(request.form["post_time"])
            except ValueError:
                raise ValueError("Please choose the date and time.")
            if post_time <= datetime.now():
                raise ValueError("The date and time must be in the future.")

            db.run("""INSERT INTO ngo_posts (ngo_id, kind, title, people, place, details, post_time, created_at)
                      VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                   (g.ngo["ngo_id"], kind, title, int(people) if people else None, place, details,
                    post_time, datetime.now()))

            text = (f"{g.ngo['name']} ({g.ngo['city']}) " +
                    ("needs food: " if kind == "need" else "has an event: ") + title +
                    (f", for {people} people" if people else "") +
                    f", {'before' if kind == 'need' else 'on'} {post_time.strftime('%d-%m-%Y %I:%M %p')}.")
            notify_admin(text, url_for("ngo_board"))
            for row in db.fetch_all("SELECT restaurant_id FROM restaurants WHERE city_id = %s", (g.ngo["city_id"],)):
                notify_restaurant(row["restaurant_id"], text, url_for("ngo_board"))
            flash("Posted! The admin and the restaurants in your city have been notified.", "success")
            return redirect(url_for("ngo_posts"))
        except ValueError as e:
            flash(str(e), "error")
            typed = request.form
    rows = fetch_ngo_posts("p.ngo_id = %s AND p.is_open = 1", (g.ngo["ngo_id"],))
    return render_template("ngo_posts.html", rows=rows, typed=typed, now=datetime.now())


@app.route("/ngo_board")
def ngo_board():
    """Needs and events: all cities for the admin, the own city for a restaurant."""
    where, params, nearby = "p.is_open = 1 AND p.post_time > %s", [datetime.now()], []
    if g.user["role"] == "restaurant":
        where += " AND n.approved = 1 AND n.city_id = %s"
        params.append(g.restaurant["city_id"])
        nearby = ngos_in_city(g.restaurant)
    return render_template("ngo_board.html", rows=fetch_ngo_posts(where, params), nearby=nearby)


@app.route("/ngo/posts/<int:ngo_post_id>/close", methods=["POST"])
def close_ngo_post(ngo_post_id):
    """The NGO closes its own post. The admin can remove any post."""
    post = db.fetch_one("SELECT * FROM ngo_posts WHERE ngo_post_id = %s", (ngo_post_id,))
    is_admin = g.user["role"] == "admin"
    if not post or not (is_admin or g.ngo and post["ngo_id"] == g.ngo["ngo_id"]):
        abort(403)
    db.run("UPDATE ngo_posts SET is_open = 0 WHERE ngo_post_id = %s", (ngo_post_id,))
    if is_admin:
        notify_ngo(post["ngo_id"], f"The admin removed your post: {post['title']}", url_for("ngo_posts"))
    flash("Post removed.", "success")
    return redirect(url_for("ngo_board" if is_admin else "ngo_posts"))



# ============================================================
# 14. DONATION HISTORY AND TOTALS
# ============================================================
@app.route("/donation_history")
def donation_history():
    """What was given to whom, and how much was served, wasted and donated.
    The admin sees everything, a restaurant and an NGO see only their own."""
    where, params, totals = "", [], []
    if g.ngo:
        where, params = " WHERE ngo_id = %s", [g.ngo["ngo_id"]]
    elif g.user["role"] == "restaurant":
        where, params = " WHERE restaurant_id = %s", [current_id()]
    rows = db.fetch_all("SELECT * FROM donation_list" + where + " ORDER BY donation_date DESC LIMIT 200", params)
    if not g.ngo:
        totals = db.fetch_all("SELECT * FROM restaurant_totals" + where + " ORDER BY restaurant_name", params)
    overall = {name: sum(row[name] for row in totals)
               for name in ("prepared_kg", "served_kg", "wasted_kg", "donated_kg")}
    return render_template("donation_history.html", rows=rows, totals=totals, overall=overall)


if __name__ == "__main__":
    app.run(debug=config.DEBUG)          # DEBUG=1 in .env shows error details
