# Trashformers

**Do not waste the food. Donate it.**

A web app that helps restaurants track food waste and pass extra food to nearby NGOs before it spoils.

![Login page with a 3D film made in Blender](docs/login.jpg)

## What it does

1. A restaurant posts its extra food with a "collect before" time.
2. Approved NGOs in the same city are notified and see the food, nearest first.
3. An NGO claims it and has 2 hours to collect it. Late claims are released to others automatically.
4. When food measured in kg is collected by an NGO, it is saved as a donation.

Restaurants also record how much they prepare, serve and discard. The app finds dishes that are over-prepared again and again, so they can cook less of them.

| Dashboard | Waste charts |
|---|---|
| ![Dashboard](docs/dashboard.jpg) | ![Charts](docs/charts.jpg) |

![City map of restaurants and NGOs](docs/map.jpg)

## Features

- **Three roles:** admin, restaurant and NGO, each with its own pages and permissions
- **Extra food:** post, claim, release and collect, with protection against claiming twice
- **City map:** restaurants and NGOs on OpenStreetMap, with straight-line distances
- **Surplus detection:** finds dishes with regular leftovers
- **Charts:** daily trend, most wasted dishes and waste by category
- **Notifications** inside the app for new food, claims and approvals
- **Files:** CSV import and export, text and date-range reports, activity log

## Built with

- **Backend:** Python, Flask, PyMySQL
- **Database:** MySQL, with 10 tables and 8 views
- **Frontend:** HTML, CSS, JavaScript, Chart.js, Leaflet, three.js
- **Login films:** Blender, controlled with Python scripts

## Run it on your computer

You need Python 3.10 or newer and MySQL 8 or newer. The charts, maps and fonts need internet.

1. Install the packages:

   ```
   python -m pip install -r requirements.txt
   ```

2. Copy `.env.example`, name the copy `.env`, and write your MySQL password in it.
3. Create the database with sample data, then start the app:

   ```
   python setup_db.py
   python app.py
   ```

4. Open http://127.0.0.1:5000. The first time, it asks you to choose the admin login.

### Demo logins

All demo places are made up. The password is `demo1234`. Delete these accounts before real use.

| Role | Usernames |
|---|---|
| Restaurant | `dragonwok`, `mithaighar`, `amritdairy`, `pinkcity`, `jaipurdairy` |
| NGO | `rotiseva` (Delhi), `jaipurmeals` (Jaipur) |

## Tests

```
python -m unittest discover tests
```

The tests cover logins, permissions, the full donation flow, food records, CSV import and downloads. They create a separate database, `trashformers_test`, and delete it at the end.

## How surplus is calculated

- Leftover = prepared - served
- Edible surplus = prepared - served - discarded
- Surplus day = more than 15% of the prepared food was left over
- Recurring surplus = at least 40% of a dish's days are surplus days

Both percentages can be changed in `config.py`.

## Project structure

| Path | Purpose |
|---|---|
| `app.py` | Pages and rules of the app |
| `db.py`, `schema.sql` | Database connection, tables and views |
| `setup_db.py` | Creates the database and the sample data |
| `file_handler.py` | CSV files, reports and the activity log |
| `config.py`, `.env.example` | Settings |
| `templates/`, `static/` | HTML, CSS, JavaScript and films |
| `blender/` | Scripts that built and rendered the login films |
| `tests/` | Automated tests |

## Limits

- It runs with Flask's development server. Hosting it needs a production server and HTTPS.
- Distances are straight lines, not road distances.
- Notifications appear only inside the app, not by email or SMS.

## Credits

Uses [Motion](https://github.com/motiondivision/motion), [three.js](https://github.com/mrdoob/three.js) and a smoke effect based on [WebGL Fluid Simulation](https://github.com/PavelDoGreat/WebGL-Fluid-Simulation). Their licences are in `static/licences.txt` and `static/three/LICENSE`. Map data © OpenStreetMap contributors.
