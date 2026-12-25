#!/usr/bin/env python3
"""An SEO traffic forecast with a low, likely and high number, built from your own Search Console data.

  python3 forecast.py --daily Chart.csv --queries Queries.csv --plan plan.csv --brand "tidebook" --out report

Python 3.9 or newer. Nothing to install. Nothing leaves your computer.
"""
import argparse
import csv
import html
import re
from calendar import monthrange
from collections import defaultdict
from datetime import date
from pathlib import Path

CASES = ("low", "likely", "high")
MIN_IMPRESSIONS = 200


def fail(message):
    raise SystemExit(f"Error: {message}")


def rows_of(path):
    if not Path(path).exists():
        fail(f"{path} not found")
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if not isinstance(v, list)} for r in csv.DictReader(f)]


def number(text, where):
    try:
        return float(text.replace(",", "").replace("%", ""))
    except ValueError:
        fail(f"{where}: '{text}' is not a number")


def step(month, by):
    n = month[0] * 12 + month[1] - 1 + by
    return n // 12, n % 12 + 1


def name(month):
    return f"{month[0]}-{month[1]:02d}"


# ---------- where you are now ----------

def full_months(rows):
    """[(month, clicks per day)] for months where every day is in the export"""
    if not rows or "date" not in rows[0] or "clicks" not in rows[0]:
        fail("the daily file needs Date and Clicks columns (Chart.csv in a Search Console export)")
    days = {}
    for r in rows:
        try:
            d = date.fromisoformat(r["date"])
        except ValueError:
            fail(f"'{r['date']}' is not a date like 2026-01-31")
        days[d] = number(r["clicks"], r["date"])
    by = defaultdict(list)
    for d, clicks in days.items():
        by[(d.year, d.month)].append(clicks)
    months = [(m, sum(v) / len(v)) for m, v in sorted(by.items()) if len(v) == monthrange(*m)[1]]
    for a, b in zip(months, months[1:]):
        if step(a[0], 1) != b[0]:
            fail(f"there's a gap in the daily file between {name(a[0])} and {name(b[0])}")
    if len(months) < 7:
        fail(f"need at least 7 full months of daily data, found {len(months)}")
    return months


def past_swings(months, horizon):
    """How far clicks really moved from a 3 month average, 1 to `horizon` months later, in your own history.

    Returns [(low, high)] as multiples of the average. The range never gets narrower further out. Past the point
    the history can test, it keeps the widest range seen."""
    rates = [r for _, r in months]
    out, low, high = [], 1.0, 1.0
    for h in range(1, horizon + 1):
        for end in range(3, len(rates) - h + 1):
            base = sum(rates[end - 3:end]) / 3
            if base:
                ratio = rates[end + h - 1] / base
                low, high = min(low, ratio), max(high, ratio)
        out.append((low, high))
    return out


# ---------- click rate by position ----------

def click_curve(rows, brand):
    """{position: click rate} from your own queries, brand searches left out. Never rises as the position gets worse."""
    column = next((c for c in ("top queries", "query", "queries") if rows and c in rows[0]), None)
    if not column or not {"clicks", "impressions", "position"} <= set(rows[0]):
        fail("the queries file needs a query column plus Clicks, Impressions and Position")
    seen = defaultdict(lambda: [0.0, 0.0])
    for r in rows:
        if any(re.search(r"(?<!\w)" + re.escape(b.lower()) + r"(?!\w)", r[column].lower()) for b in brand):
            continue
        p = int(number(r["position"], r[column]) + .5)
        if 1 <= p <= 20:
            seen[p][0] += number(r["clicks"], r[column])
            seen[p][1] += number(r["impressions"], r[column])
    blocks = [[c, i, [p]] for p, (c, i) in sorted(seen.items()) if i >= MIN_IMPRESSIONS]
    if len(blocks) < 3:
        fail(f"need at least 3 positions with {MIN_IMPRESSIONS} or more impressions to learn your click rates, found {len(blocks)}")
    merged = []
    for b in blocks:  # if a worse position has a higher rate, average the two
        merged.append(b)
        while len(merged) > 1 and merged[-1][0] / merged[-1][1] > merged[-2][0] / merged[-2][1]:
            c, i, ps = merged.pop()
            merged[-1] = [merged[-1][0] + c, merged[-1][1] + i, merged[-1][2] + ps]
    return {p: c / i for c, i, ps in merged for p in ps}


def click_rate(curve, position):
    """Between two known positions it draws a straight line. Better than the best known: uses the best known. Worse than the last known: 0."""
    if position is None:
        return 0.0
    known = sorted(curve)
    if position <= known[0]:
        return curve[known[0]]
    if position > known[-1]:
        return 0.0
    for a, b in zip(known, known[1:]):
        if a <= position <= b:
            return curve[a] + (curve[b] - curve[a]) * (position - a) / (b - a)
    return curve[known[-1]]


# ---------- the plan ----------

def read_plan(rows):
    need = {"page", "monthly_searches", "position_now", "position_low", "position_likely", "position_high", "live_month"}
    if not rows or not need <= set(rows[0]):
        fail("the plan needs these columns: " + ", ".join(sorted(need)) + " (months_to_full is optional)")
    plan = []
    for r in rows:
        where = f"plan, {r['page']}"
        pos = lambda c: number(r[c], where) if r[c] else None
        p = {"page": r["page"], "searches": number(r["monthly_searches"], where), "now": pos("position_now"),
             **{c: pos(f"position_{c}") for c in CASES}}
        order = [p[c] if p[c] is not None else 999 for c in CASES]
        if order != sorted(order, reverse=True):
            fail(f"{where}: position_low should be the worst position and position_high the best")
        if any(p[c] is not None and p[c] < 1 for c in ("now", *CASES)):
            fail(f"{where}: positions start at 1")
        m = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", r["live_month"])
        if not m:
            fail(f"{where}: live_month should look like 2027-03")
        p["live"] = (int(m[1]), int(m[2]))
        p["ramp"] = int(number(r.get("months_to_full") or "6", where))
        if p["ramp"] < 1:
            fail(f"{where}: months_to_full must be 1 or more")
        plan.append(p)
    return plan


def forecast(months, plan, curve, horizon):
    last = months[-1][0]
    base = sum(r for _, r in months[-3:]) / 3
    swings = past_swings(months, horizon)
    for p in plan:
        for c in CASES:
            p[f"gain_{c}"] = p["searches"] * (click_rate(curve, p[c]) - click_rate(curve, p["now"]))
    out = []
    for h in range(1, horizon + 1):
        month = step(last, h)
        flat = base * monthrange(*month)[1]
        row = {"month": name(month), "now_low": flat * swings[h - 1][0], "now_likely": flat, "now_high": flat * swings[h - 1][1]}
        for c in CASES:
            gain = 0
            for p in plan:
                since = (month[0] - p["live"][0]) * 12 + month[1] - p["live"][1]
                gain += p[f"gain_{c}"] * min(1, max(0, since / p["ramp"]))
            row[f"plan_{c}"] = gain
            row[f"total_{c}"] = max(0, row[f"now_{c}"] + gain)
        out.append(row)
    return out


# ---------- report ----------

CSS = """*{box-sizing:border-box}body{margin:0;background:#F6F7F9;color:#16181D;font:16px/1.55 Inter,system-ui,sans-serif}
main{max-width:980px;margin:0 auto;padding:48px 24px 80px}h1{font-size:34px;line-height:1.15;margin:0 0 10px;letter-spacing:-.02em;max-width:24ch}
h2{font-size:21px;margin:44px 0 12px}p,li{max-width:70ch}p{margin:0 0 12px}.box{background:#fff;border:1px solid #DFE3EA;border-radius:12px;overflow-x:auto}
svg{display:block;width:100%;min-width:620px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:11px 16px;border-bottom:1px solid #E9ECF1}th:first-child,td:first-child{text-align:left}tr:last-child td{border-bottom:0}
th{font-size:13px;color:#5B6270}.b{font-weight:650}@media(max-width:640px){main{padding:28px 14px}h1{font-size:27px}th,td{padding:9px 10px}}"""


def chart(months, rows):
    past = [(name(m), r * monthrange(*m)[1]) for m, r in months]
    n, peak = len(past) + len(rows), max([v for _, v in past] + [r["total_high"] for r in rows]) or 1
    size = 10 ** (len(str(int(peak))) - 1)
    tick = next(s * size for s in (.25, .5, 1, 2, 2.5, 5) if s * size * 5 >= peak)
    count = int(-(-peak // tick))
    top = tick * count
    x = lambda i: 70 + i * 850 / (n - 1)
    y = lambda v: 310 - v / top * 270
    line = lambda pts: " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in pts)
    k = len(past) - 1
    fut = lambda c: [(k, past[-1][1])] + [(k + 1 + i, r[c]) for i, r in enumerate(rows)]
    out = ["<svg viewBox='0 0 960 360' role=img aria-label='Monthly clicks so far and the forecast range' font-family='Inter,system-ui,sans-serif' font-size=13>"]
    for j in range(count + 1):
        v = tick * j
        out.append(f"<line x1=70 x2=920 y1={y(v):.1f} y2={y(v):.1f} stroke='#E9ECF1'/><text x=60 y={y(v) + 4:.1f} text-anchor=end fill='#5B6270'>{v:,.0f}</text>")
    out.append(f"<polygon points='{line(fut('total_high'))} {line(fut('total_low')[::-1])}' fill='#DCE4FF'/>")
    out.append(f"<polyline points='{line(fut('now_likely'))}' fill=none stroke='#5B6270' stroke-width=2 stroke-dasharray='5 5'/>")
    out.append(f"<polyline points='{line(fut('total_likely'))}' fill=none stroke='#2F55F0' stroke-width=3 />")
    out.append(f"<polyline points='{line(list(enumerate(v for _, v in past)))}' fill=none stroke='#16181D' stroke-width=3 />")
    labels = [m for m, _ in past] + [r["month"] for r in rows]
    for i in range(0, n, max(1, n // 8)):
        out.append(f"<text x={x(i):.1f} y=338 text-anchor=middle fill='#5B6270'>{labels[i]}</text>")
    return "".join(out) + "</svg>"


def write(out, months, plan, curve, rows, brand, conversion=None, value=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "forecast.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k: v if k == "month" else round(v) for k, v in r.items()} for r in rows)
    e, last, now = html.escape, rows[-1], rows[-1]["now_likely"]
    total = {c: sum(r[f"total_{c}"] for r in rows) for c in CASES}
    added = {c: sum(r[f"plan_{c}"] for r in rows) for c in CASES}
    body = [f"<h1>{last['total_likely']:,.0f} clicks a month by {last['month']}, if the plan goes as expected</h1>",
            f"<p>The range is {last['total_low']:,.0f} to {last['total_high']:,.0f}. Without the plan, the likely number is {now:,.0f}.</p>",
            f"<div class=box>{chart(months, rows)}</div>",
            "<p style='margin-top:12px'>Black is what happened. Blue is the likely forecast, inside its low to high range. The dashed line is no plan.</p>",
            f"<h2>Over the next {len(rows)} months</h2><div class=box><table><tr><th>Clicks<th>Low<th>Likely<th>High</tr>",
            "<tr><td>Added by the plan" + "".join(f"<td>{added[c]:,.0f}" for c in CASES) + "</tr>",
            "<tr class=b><td>Total" + "".join(f"<td>{total[c]:,.0f}" for c in CASES) + "</tr>"]
    if conversion:
        body.append(f"<tr><td>Orders or leads from the plan, at {conversion:g}%" + "".join(f"<td>{added[c] * conversion / 100:,.0f}" for c in CASES) + "</tr>")
        if value:
            body.append(f"<tr><td>Value of those, at {value:,.2f} each" + "".join(f"<td>{added[c] * conversion / 100 * value:,.0f}" for c in CASES) + "</tr>")
    pos = lambda p: "not ranking" if p is None else f"{p:g}"
    body += ["</table></div><h2>What each page adds, per month at full effect</h2><div class=box><table>",
             "<tr><th>Page<th>Searches a month<th>Position now<th>Low<th>Likely<th>High<th>Live</tr>"]
    for p in sorted(plan, key=lambda p: -p["gain_likely"]):
        body.append(f"<tr><td>{e(p['page'])}<td>{p['searches']:,.0f}<td>{pos(p['now'])}" +
                    "".join(f"<td>{p[f'gain_{c}']:+,.0f} (at {pos(p[c])})" for c in CASES) + f"<td>{name(p['live'])}</tr>")
    known = ", ".join(f"position {p}: {curve[p] * 100:.1f}%" for p in sorted(curve))
    lo, hi = past_swings(months, len(rows))[-1]
    tested = min(len(rows), len(months) - 3)
    body += ["</table></div><h2>What this forecast assumes</h2><ul>",
             "<li>Without the plan, clicks stay at the average of the last 3 full months. It doesn't add growth or seasons.</li>",
             f"<li>The range without the plan comes from your own past. Clicks have been between {lo:.2f} and {hi:.2f} times an earlier 3 month average.</li>",
             f"<li>Your history can test that up to {tested} months ahead, and only {len(months) - 2 - tested} time{'s' if len(months) - 2 - tested != 1 else ''} at that distance." + (" Later months reuse the widest range seen, so trust them less." if tested < len(rows) else "") + "</li>",
             f"<li>Click rates come from your own searches{', without ' + e(', '.join(brand)) if brand else ', with brand searches included'}. {known}.</li>",
             "<li>The target positions, search counts and dates are the ones typed into the plan. They are judgement, not data.</li>",
             "<li>Each page grows in a straight line from its live month until full effect.</li>",
             "<li>The low total assumes every page lands at its low position at once, and the high total the opposite. Both are unlikely, so the range is wide on purpose.</li></ul>"]
    (out / "report.html").write_text("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                                     f"<title>SEO forecast</title><style>{CSS}</style><main>{''.join(body)}</main></html>", encoding="utf-8")
    return total, added


def main(argv=None):
    ap = argparse.ArgumentParser(description="SEO forecast with a low, likely and high number")
    ap.add_argument("--daily", required=True, help="Chart.csv from Search Console")
    ap.add_argument("--queries", required=True, help="Queries.csv from Search Console")
    ap.add_argument("--plan", required=True, help="your list of pages, see examples/plan.csv")
    ap.add_argument("--brand", nargs="*", default=[], help="brand words to leave out of the click rates")
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--conversion", type=float, help="percent of clicks that become an order or lead")
    ap.add_argument("--value", type=float, help="what one order or lead is worth")
    ap.add_argument("--out", default="report")
    a = ap.parse_args(argv)
    if not 1 <= a.months <= 24:
        fail("--months must be between 1 and 24")
    if a.value and not a.conversion:
        fail("--value needs --conversion as well")
    months, curve, plan = full_months(rows_of(a.daily)), click_curve(rows_of(a.queries), a.brand), read_plan(rows_of(a.plan))
    rows = forecast(months, plan, curve, a.months)
    total, added = write(a.out, months, plan, curve, rows, a.brand, a.conversion, a.value)
    last = rows[-1]
    print(f"By {last['month']}: {last['total_low']:,.0f} low, {last['total_likely']:,.0f} likely, {last['total_high']:,.0f} high clicks a month")
    print(f"Added by the plan over {a.months} months: {added['low']:,.0f} low, {added['likely']:,.0f} likely, {added['high']:,.0f} high")
    beyond = [p["page"] for p in plan if any(p[c] is not None and p[c] > max(curve) for c in ("now", *CASES))]
    if beyond:
        print(f"Note: your data has no click rate past position {max(curve)}, so those positions count as 0 clicks: {', '.join(beyond)}")
    print(f"Wrote {Path(a.out) / 'report.html'} and forecast.csv")


if __name__ == "__main__":
    main()
