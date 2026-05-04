import csv
from collections import defaultdict
from datetime import date, datetime

import matplotlib.dates as mdates
import matplotlib.pyplot as plt

INPUT_CSV = "HistoricalQuotes.csv"
TICKER = "AAPL"


def parse_price(s: str) -> float:
    return float(s.strip().lstrip("$"))


def load_quotes(path: str) -> list[tuple[date, float]]:
    """Load (date, close) rows from a Nasdaq HistoricalQuotes CSV.

    Format: Date, Close/Last, Volume, Open, High, Low — dates MM/DD/YYYY, prices $-prefixed.
    """
    out = []
    with open(path) as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        for row in reader:
            d = datetime.strptime(row["Date"].strip(), "%m/%d/%Y").date()
            close = parse_price(row["Close/Last"])
            out.append((d, close))
    out.sort()
    return out


def main():
    rows = load_quotes(INPUT_CSV)
    first, last = rows[0][0], rows[-1][0]
    years_back = last.year - first.year
    print(f"Loaded {len(rows)} rows  {first} → {last}  ({years_back} years)")

    # Map each row to a (year_2000_normalized_date, close) so all years share the same x-axis.
    by_year: dict[int, list[tuple[date, float]]] = defaultdict(list)
    for d, close in rows:
        by_year[d.year].append((d.replace(year=2000), close))

    # Chart 1: absolute close, one line per year
    fig, ax = plt.subplots(figsize=(12, 6))
    for year in sorted(by_year):
        series = sorted(by_year[year])
        xs = [p[0] for p in series]
        ys = [p[1] for p in series]
        ax.plot(xs, ys, label=str(year), linewidth=1.2)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_xlim(date(2000, 1, 1), date(2000, 12, 31))
    ax.set_xlabel("Month")
    ax.set_ylabel("Close ($)")
    ax.set_title(f"{TICKER} daily close — overlaid by year")
    ax.legend(title="Year", ncol=2, fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(f"{TICKER}_yearly_overlay.jpg", dpi=150)
    print(f"Wrote {TICKER}_yearly_overlay.jpg")

    # Chart 2: % deviation from each year's mean close
    fig2, ax2 = plt.subplots(figsize=(12, 6))
    for year in sorted(by_year):
        series = sorted(by_year[year])
        xs = [p[0] for p in series]
        closes = [p[1] for p in series]
        mean_close = sum(closes) / len(closes)
        ys = [(c - mean_close) / mean_close * 100 for c in closes]
        ax2.plot(xs, ys, label=f"{year} (avg ${mean_close:.2f})", linewidth=1.2)
    ax2.axhline(0, color="black", linewidth=0.8, alpha=0.6)
    ax2.xaxis.set_major_locator(mdates.MonthLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax2.set_xlim(date(2000, 1, 1), date(2000, 12, 31))
    ax2.set_xlabel("Month")
    ax2.set_ylabel("% deviation from yearly average")
    ax2.set_title(f"{TICKER} — daily close vs yearly average (%)")
    ax2.legend(title="Year", ncol=2, fontsize=8)
    ax2.grid(alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(f"{TICKER}_yearly_normalized.jpg", dpi=150)
    print(f"Wrote {TICKER}_yearly_normalized.jpg")

    # Chart 3: seasonality — average % deviations across years per day-of-year, 7-day rolling
    by_day: dict[date, list[float]] = defaultdict(list)
    for year in by_year:
        series = by_year[year]
        closes = [p[1] for p in series]
        mean_close = sum(closes) / len(closes)
        for normalized_date, close in series:
            by_day[normalized_date].append((close - mean_close) / mean_close * 100)

    seasonal = sorted((d, sum(vals) / len(vals)) for d, vals in by_day.items())
    xs = [p[0] for p in seasonal]
    raw_ys = [p[1] for p in seasonal]

    window = 7
    half = window // 2
    ys = []
    for i in range(len(raw_ys)):
        lo = max(0, i - half)
        hi = min(len(raw_ys), i + half + 1)
        ys.append(sum(raw_ys[lo:hi]) / (hi - lo))

    fig3, ax3 = plt.subplots(figsize=(12, 6))
    ax3.plot(xs, raw_ys, color="#1f77b4", linewidth=0.6, alpha=0.3, label="daily")
    ax3.plot(xs, ys, color="#1f77b4", linewidth=2.0, label="7-day rolling avg")
    ax3.fill_between(xs, ys, 0, where=[y >= 0 for y in ys], alpha=0.2, color="green", interpolate=True)
    ax3.fill_between(xs, ys, 0, where=[y < 0 for y in ys], alpha=0.2, color="red", interpolate=True)
    ax3.axhline(0, color="black", linewidth=0.8, alpha=0.6)
    ax3.xaxis.set_major_locator(mdates.MonthLocator())
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax3.set_xlim(date(2000, 1, 1), date(2000, 12, 31))
    ax3.set_xlabel("Month")
    ax3.set_ylabel("Avg % deviation from yearly average")
    ax3.set_title(f"{TICKER} — seasonality ({years_back}-year mean of % deviation, 7-day rolling)")
    ax3.legend()
    ax3.grid(alpha=0.3)
    fig3.tight_layout()
    fig3.savefig(f"{TICKER}_seasonality.jpg", dpi=150)
    print(f"Wrote {TICKER}_seasonality.jpg")

    # Chart 4: Seasonax-style — rebase each year to its first close (= 0%),
    # align by trading-day index, then average across years.
    year_series: dict[int, list[tuple[date, float]]] = defaultdict(list)
    for d, close in rows:
        year_series[d.year].append((d, close))
    for y in year_series:
        year_series[y].sort()

    # Detrended seasonal: only fully-covered years (Jan → Dec). Per year, subtract a linear ramp
    # from start (100) to year-end indexed value, leaving each year's curve forced to 100 at both ends.
    full_years = {
        y: s for y, s in year_series.items()
        if s and s[0][0].month == 1 and s[-1][0].month == 12
    }

    tdi_pct: dict[int, list[float]] = defaultdict(list)
    tdi_dates: dict[int, list[date]] = defaultdict(list)
    for y, series in full_years.items():
        base = series[0][1]
        n = len(series)
        final_indexed = (series[-1][1] / base) * 100
        for i, (d, close) in enumerate(series):  # 0-indexed for the ramp math
            indexed = (close / base) * 100
            trend = 100 + (final_indexed - 100) * (i / (n - 1))
            detrended = indexed - trend + 100
            tdi_pct[i + 1].append(detrended)
            tdi_dates[i + 1].append(d.replace(year=2000))

    sorted_tdis = sorted(tdi_pct)
    xs4 = []
    ys4 = []
    for tdi in sorted_tdis:
        pcts = tdi_pct[tdi]
        if len(pcts) < len(full_years) * 0.6:  # require ≥60% of years to cover this trading day
            continue
        sorted_dates = sorted(tdi_dates[tdi])
        xs4.append(sorted_dates[len(sorted_dates) // 2])
        ys4.append(sum(pcts) / len(pcts))

    fig4, ax4 = plt.subplots(figsize=(12, 6))
    ax4.plot(xs4, ys4, color="#d62728", linewidth=2.0)
    ax4.fill_between(xs4, ys4, 100, where=[y >= 100 for y in ys4], alpha=0.2, color="green", interpolate=True)
    ax4.fill_between(xs4, ys4, 100, where=[y < 100 for y in ys4], alpha=0.2, color="red", interpolate=True)
    ax4.axhline(100, color="black", linewidth=0.8, alpha=0.6)
    ax4.xaxis.set_major_locator(mdates.MonthLocator())
    ax4.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax4.set_xlim(date(2000, 1, 1), date(2000, 12, 31))
    ax4.set_xlabel("Month")
    ax4.set_ylabel("Detrended index (year start & end = 100)")
    ax4.set_title(
        f"{TICKER} — Seasonax-style detrended seasonal chart "
        f"({len(full_years)} full years, linear trend removed per year)"
    )
    ax4.grid(alpha=0.3)
    fig4.tight_layout()
    fig4.savefig(f"{TICKER}_seasonax.jpg", dpi=150)
    print(f"Wrote {TICKER}_seasonax.jpg ({len(full_years)} full years used)")


if __name__ == "__main__":
    main()
