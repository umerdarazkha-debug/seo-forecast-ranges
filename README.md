# SEO forecast ranges

"How much traffic will this bring?" One number is a guess. This tool gives you a low, a likely and a high number, and writes down every assumption behind them.

![Forecast report with a chart showing the likely line inside a low to high range](examples/report.png)

## Run it

You need Python 3.9 or newer. There's nothing to install.

```bash
python3 forecast.py --daily examples/Chart.csv --queries examples/Queries.csv --plan examples/plan.csv --brand tidebook --out report
```

```
By 2027-11: 7,694 low, 8,414 likely, 12,586 high clicks a month
Added by the plan over 12 months: 550 low, 3,004 likely, 7,769 high
```

Add `--conversion 2 --value 60` to turn clicks into orders and money. The sample numbers are made up.

## What you give it

- **`--daily`**: `Chart.csv` from a Search Console export. It needs at least 7 full months. 16 months is better.
- **`--queries`**: `Queries.csv` from the same export.
- **`--brand`**: your brand words. People who search your name click far more, so those searches are left out of the click rates.
- **`--plan`**: the pages you'll build or improve:

| page | monthly_searches | position_now | position_low | position_likely | position_high | live_month | months_to_full |
|---|---|---|---|---|---|---|---|
| /booking-app-for-salons | 5400 | 9 | 7 | 4 | 2 | 2027-01 | 5 |

Leave a position empty if the page doesn't rank.

## How it works

1. **Without the plan.** It takes the average of your last 3 full months and keeps it flat. Then it looks back at your own history: how far did clicks really move from a 3 month average, 1 month later, 2 months later and so on? That gives the range.
2. **Click rates.** It learns how often people click at each position from your own searches. It has no built-in click rates, because an average from other websites isn't yours.
3. **The plan.** For each page, searches times the change in click rate. The gain grows in a straight line from the live month until full effect.

## What was tested

10 automatic tests check the maths against numbers worked out by hand. The tool hasn't been checked against a real site's later results, so treat the range as a planning aid.

Run the tests yourself with `python3 -m unittest discover -s tests`.

## Limits

- The target positions are your judgement. The tool can't know where a page will rank.
- It doesn't add seasons or growth to the "without the plan" line. If your business is seasonal, compare with the same month last year yourself.
- With little history, the later months rest on very few comparisons. The report says how many.
- Search Console exports show only your top 1,000 searches, and the click rates come from those.
- The low total assumes every page does badly at once, and the high total that every page does well. Both are unlikely.

## Who made this

Built by [Umer Daraz Khan](https://umerdarazkha-debug.github.io/), an SEO and AI search consultant. If you'd like this kind of work done on your site, see the [AI Search Visibility Audit](https://umerdarazkha-debug.github.io/#audit).

## License

MIT. See [LICENSE](LICENSE).
