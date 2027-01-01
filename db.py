# ------------------------------------------------------------
#  Database helper functions (MySQL using PyMySQL)
# ------------------------------------------------------------
import os
import pymysql
import pymysql.cursors
import config

SCHEMA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


def get_connection():
    """Open a connection to the MySQL database."""
    return pymysql.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME,
        cursorclass=pymysql.cursors.DictCursor,   # rows come back as dictionaries
    )


def fetch_all(sql, params=()):
    """Run a SELECT query and return all rows."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        conn.close()          # always close, even if the query fails


def fetch_one(sql, params=()):
    """Run a SELECT query and return only the first row."""
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def run(sql, params=()):
    """Run INSERT / UPDATE / DELETE and save the changes.
    The returned cursor has .rowcount (rows changed) and .lastrowid (new id)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        return cur
    finally:
        conn.close()


def create_database():
    """Read schema.sql (file handling) and create all tables."""
    conn = pymysql.connect(host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER,
                           password=config.DB_PASSWORD)
    cur = conn.cursor()

    with open(SCHEMA_FILE, "r", encoding="utf-8") as file:
        text = file.read().replace("food_donation_db", config.DB_NAME)

    # remove comment lines, then run each SQL statement one by one
    lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    for statement in "\n".join(lines).split(";"):
        if statement.strip():
            cur.execute(statement)

    conn.commit()
    conn.close()
