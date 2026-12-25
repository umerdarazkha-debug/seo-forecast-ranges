"""Rebuilds the sample input. Every number is invented. 'Tidebook' is a made-up booking app."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATES = [.27, .15, .10, .07, .05, .04, .03, .025, .021, .018, .010, .009, .008, .007, .006]
PLAN = [["page", "monthly_searches", "position_now", "position_low", "position_likely", "position_high", "live_month", "months_to_full"],
        ["/booking-app-for-salons", 5400, 9, 7, 4, 2, "2027-01", 5], ["/slotly-alternatives", 1900, "", 11, 6, 3, "2027-02", 6],
        ["/booking-app-with-deposits", 1300, 14, 10, 5, 3, "2027-02", 6], ["/dog-groomer-booking", 880, "", "", 7, 4, "2027-04", 6]]


def save(name, rows):
    with open(HERE / name, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)


def build():
    rng, day, rows, level = random.Random(7), date(2025, 9, 1), [["Date", "Clicks", "Impressions", "CTR", "Position"]], 210
    while day <= date(2026, 12, 20):
        level *= 1 + rng.gauss(.0002, .012)
        clicks = round(level * (.7 if day.weekday() > 4 else 1.1))
        rows.append([day.isoformat(), clicks, clicks * 38, "2.6%", 14.2])
        day += timedelta(1)
    save("Chart.csv", rows)
    rows = [["Top queries", "Clicks", "Impressions", "CTR", "Position"], ["tidebook", 2100, 3000, "70%", 1.0]]
    for i in range(90):
        p = min(15.4, max(1, 1 + i % 15 + rng.uniform(-.4, .4)))
        imp = rng.randint(150, 2600)
        c = round(imp * RATES[int(p + .5) - 1] * rng.uniform(.7, 1.3))
        rows.append([f"sample search {i + 1}", c, imp, f"{100 * c / imp:.1f}%", round(p, 1)])
    save("Queries.csv", rows)
    save("plan.csv", PLAN)


if __name__ == "__main__":
    build()
