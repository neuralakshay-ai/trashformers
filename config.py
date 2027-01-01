# ------------------------------------------------------------
#  Configuration
#  Passwords are NOT written here. They come from the file .env,
#  which stays on your computer (see .env.example).
# ------------------------------------------------------------
import os
import secrets

ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


def load_env():
    """Read NAME=value lines from .env. Values that are already set are kept."""
    if not os.path.exists(ENV_FILE):
        return
    with open(ENV_FILE, "r", encoding="utf-8-sig") as file:
        for line in file:
            name, equals, value = line.strip().partition("=")
            if equals and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip())


load_env()

DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")         # this computer
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
DB_NAME = os.environ.get("DB_NAME", "food_donation_db")

# Protects the login cookies. Without one in .env, a new key is made at every
# start, so everybody has to log in again after a restart.
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

# Debug mode shows code in the browser after an error. Use it only on your own computer.
DEBUG = os.environ.get("DEBUG", "0") == "1"

# Surplus rule: if more than 15% of prepared food is left over,
# that day counts as a "surplus day" for the item.
SURPLUS_PERCENT = 15

# If an item has surplus on 40% or more of its days, it is a
# "recurring surplus" item.
RECURRING_PERCENT = 40
