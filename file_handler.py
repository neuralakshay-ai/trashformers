# ------------------------------------------------------------
#  File Handling: CSV export, CSV import, text report, activity log
# ------------------------------------------------------------
import csv
import os
from datetime import datetime

BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
DATA_FOLDER = os.path.join(BASE_FOLDER, "data")
os.makedirs(DATA_FOLDER, exist_ok=True)


def log_file(restaurant_id):
    """Every restaurant has its own activity log."""
    return os.path.join(DATA_FOLDER, f"activity_log_{restaurant_id}.txt")


def write_log(message, restaurant_id):
    """Append one line to the restaurant's activity log file."""
    time_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file(restaurant_id), "a", encoding="utf-8") as file:
        file.write(f"[{time_now}] {message}\n")


def read_log(restaurant_id, last_n=20):
    """Return the last few lines of the activity log."""
    if not os.path.exists(log_file(restaurant_id)):
        return []
    with open(log_file(restaurant_id), "r", encoding="utf-8") as file:
        lines = file.readlines()
    return [line.strip() for line in lines[-last_n:]][::-1]   # newest first


def export_to_csv(rows, filename, restaurant_id):
    """Save a list of dictionaries (database rows) into a CSV file."""
    path = os.path.join(DATA_FOLDER, filename)
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        if rows:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    write_log(f"Exported {len(rows)} rows to {filename}", restaurant_id)
    return path


def read_csv(path):
    """Read a CSV file and return its rows as dictionaries."""
    with open(path, "r", newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def save_text_report(summary, category_rows, surplus_items, filename, restaurant):
    """Write a simple summary report into a .txt file."""
    path = os.path.join(DATA_FOLDER, filename)
    with open(path, "w", encoding="utf-8") as file:
        file.write("=" * 55 + "\n")
        file.write("   TRASHFORMERS - RESTAURANT FOOD WASTE REPORT\n")
        file.write(f"   {restaurant['name']}, {restaurant['city']}\n")
        file.write(f"   Generated on: {datetime.now().strftime('%d-%m-%Y %H:%M')}\n")
        file.write("=" * 55 + "\n\n")

        file.write("OVERALL SUMMARY\n")
        file.write(f"  Total Prepared  : {summary['prepared']} kg\n")
        file.write(f"  Total Served    : {summary['served']} kg\n")
        file.write(f"  Total Discarded : {summary['discarded']} kg\n")
        file.write(f"  Edible Surplus  : {summary['surplus']} kg\n")
        file.write(f"  Total Donated   : {summary['donated']} kg\n")
        file.write(f"  Waste Percentage: {summary['waste_percent']} %\n\n")

        file.write("CATEGORY-WISE DISCARDED FOOD\n")
        for row in category_rows:
            file.write(f"  {row['category']:<15} {row['discarded']} kg\n")

        file.write("\nRECURRING SURPLUS ITEMS (reduce preparation)\n")
        if not surplus_items:
            file.write("  None\n")
        for item in surplus_items:
            file.write(f"  {item['item_name']:<22} surplus on {item['surplus_days']}/"
                       f"{item['total_days']} days, avg leftover {item['avg_leftover']} kg\n")

    write_log(f"Report generated: {filename}", restaurant["restaurant_id"])
    return path


def save_period_report(records, donations, from_date, to_date, filename, restaurant):
    """Write food records and donations for a date range into one CSV file.
    The file opens directly in Excel."""
    path = os.path.join(DATA_FOLDER, filename)
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["Trashformers - Restaurant Food Waste Report"])
        writer.writerow(["Restaurant", restaurant["name"], "City", restaurant["city"]])
        writer.writerow(["From", from_date or "first record", "To", to_date or "last record"])
        writer.writerow(["Generated on", datetime.now().strftime("%d-%m-%Y %H:%M")])
        writer.writerow([])

        writer.writerow(["FOOD RECORDS (kg)"])
        writer.writerow(["Date", "Item", "Category", "Prepared", "Served",
                         "Discarded", "Edible surplus"])
        for r in records:
            writer.writerow([r["record_date"], r["item_name"], r["category"],
                             r["prepared_qty"], r["served_qty"], r["discarded_qty"],
                             r["edible_surplus"]])
        writer.writerow(["TOTAL", "", "",
                         sum(r["prepared_qty"] for r in records),
                         sum(r["served_qty"] for r in records),
                         sum(r["discarded_qty"] for r in records),
                         sum(r["edible_surplus"] for r in records)])
        writer.writerow([])

        writer.writerow(["DONATIONS (kg)"])
        writer.writerow(["Date", "NGO", "Item", "Quantity"])
        for d in donations:
            writer.writerow([d["donation_date"], d["ngo"], d["item_name"], d["quantity"]])
        writer.writerow(["TOTAL", "", "", sum(d["quantity"] for d in donations)])

    write_log(f"Date range report: {len(records)} records, "
              f"{len(donations)} donations saved to {filename}", restaurant["restaurant_id"])
    return path
