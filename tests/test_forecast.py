import csv, sys, tempfile, unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import forecast as f


def daily(start, end, clicks):
    out = []
    while start <= end:
        out.append({"date": start.isoformat(), "clicks": str(clicks(start))})
        start += timedelta(1)
    return out


FLAT = [((2026, m), 100.0) for m in range(1, 10)]


def page(**k):
    return {**{"page": "/a", "monthly_searches": "1000", "position_now": "10", "position_low": "8", "position_likely": "5",
               "position_high": "2", "live_month": "2026-10", "months_to_full": "2"}, **k}


class Now(unittest.TestCase):
    def test_part_months_are_dropped(self):
        m = f.full_months(daily(date(2026, 1, 5), date(2026, 9, 20), lambda d: 10))
        self.assertEqual((m[0], m[-1], len(m)), (((2026, 2), 10), ((2026, 8), 10), 7))

    def test_too_little_data_stops(self):
        with self.assertRaises(SystemExit):
            f.full_months(daily(date(2026, 1, 1), date(2026, 3, 31), lambda d: 10))

    def test_missing_day_makes_a_gap(self):
        rows = [r for r in daily(date(2026, 1, 1), date(2026, 9, 30), lambda d: 10) if r["date"] != "2026-05-10"]
        with self.assertRaises(SystemExit):
            f.full_months(rows)

    def test_swings_come_from_history(self):
        months = [((2026, i + 1), r) for i, r in enumerate([100, 100, 100, 80, 150, 100])]
        # one month ahead: 80/100, 150/93.33, 100/110. Two ahead adds 150/100 and 100/93.33
        s = f.past_swings(months, 2)
        self.assertAlmostEqual(s[0][0], .8)
        self.assertAlmostEqual(s[0][1], 150 / (280 / 3))
        self.assertEqual(s[1], s[0])


class Clicks(unittest.TestCase):
    def rows(self, *items):
        return [{"query": q, "clicks": str(c), "impressions": str(i), "position": str(p)} for q, c, i, p in items]

    def test_curve(self):
        c = f.click_curve(self.rows(("a", 300, 1000, 1), ("b", 100, 1000, 3), ("c", 20, 1000, 10), ("tidebook", 900, 1000, 1), ("d", 5, 50, 5)), ["tidebook"])
        self.assertEqual(c, {1: .3, 3: .1, 10: .02})
        self.assertAlmostEqual(f.click_rate(c, 2), .2)
        self.assertEqual((f.click_rate(c, 12), f.click_rate(c, None)), (0, 0))

    def test_worse_position_never_gets_more_clicks(self):
        c = f.click_curve(self.rows(("a", 300, 1000, 1), ("b", 50, 1000, 2), ("c", 150, 1000, 3)), [])
        self.assertEqual(c, {1: .3, 2: .1, 3: .1})


class Plan(unittest.TestCase):
    curve = {1: .3, 2: .2, 5: .1, 8: .05, 10: .02}

    def test_numbers_by_hand(self):
        rows = f.forecast(FLAT, f.read_plan([page()]), self.curve, 3)
        # October is the live month: no gain yet. November is half way. December is full: 1000 * (.1 - .02) = 80
        self.assertEqual([round(r["plan_likely"], 6) for r in rows], [0, 40, 80])
        self.assertAlmostEqual(rows[2]["total_likely"], 100 * 31 + 80)
        self.assertAlmostEqual(rows[2]["plan_low"], 30)
        self.assertAlmostEqual(rows[2]["plan_high"], 180)

    def test_not_ranking_counts_as_zero(self):
        p = f.read_plan([page(position_now="", position_low="")])
        f.forecast(FLAT, p, self.curve, 1)
        self.assertEqual(p[0]["gain_low"], 0)
        self.assertAlmostEqual(p[0]["gain_likely"], 100)

    def test_positions_in_the_wrong_order_stop(self):
        with self.assertRaises(SystemExit):
            f.read_plan([page(position_low="2", position_high="8")])

    def test_low_likely_high_stay_in_order_in_the_sample(self):
        ex = ROOT / "examples"
        with tempfile.TemporaryDirectory() as t:
            f.main(["--daily", str(ex / "Chart.csv"), "--queries", str(ex / "Queries.csv"), "--plan", str(ex / "plan.csv"), "--brand", "tidebook", "--out", t])
            with open(Path(t) / "forecast.csv", newline="") as fh:
                rows = list(csv.DictReader(fh))
        self.assertEqual((len(rows), rows[0]["month"]), (12, "2026-12"))
        for r in rows:
            self.assertTrue(int(r["total_low"]) <= int(r["total_likely"]) <= int(r["total_high"]))


if __name__ == "__main__":
    unittest.main()
