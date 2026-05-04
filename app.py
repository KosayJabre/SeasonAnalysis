from collections import defaultdict
from datetime import date

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import streamlit as st
import yfinance as yf


@st.cache_data(show_spinner=False)
def fetch_bars(ticker: str, start_year: int, end_year: int) -> list[tuple[date, float]]:
    start = date(start_year, 1, 1)
    today = date.today()
    end = date(end_year, 12, 31) if end_year < today.year else today
    df = yf.Ticker(ticker).history(
        start=start.isoformat(),
        end=end.isoformat(),
        auto_adjust=True,  # split/dividend-adjusted closes
    )
    if df.empty:
        return []
    rows = []
    for ts, row in df.iterrows():
        d = ts.date() if hasattr(ts, "date") else ts
        rows.append((d, float(row["Close"])))
    rows.sort()
    return rows


def build_detrended_seasonal_chart(
    rows: list[tuple[date, float]],
    ticker: str,
    excluded_years: set[int] | None = None,
):
    excluded_years = excluded_years or set()
    year_series: dict[int, list[tuple[date, float]]] = defaultdict(list)
    for d, close in rows:
        year_series[d.year].append((d, close))
    for y in year_series:
        year_series[y].sort()

    full_years = {
        y: s for y, s in year_series.items()
        if s and s[0][0].month == 1 and s[-1][0].month == 12 and y not in excluded_years
    }
    if not full_years:
        return None, 0

    tdi_pct: dict[int, list[float]] = defaultdict(list)
    tdi_dates: dict[int, list[date]] = defaultdict(list)
    for y, series in full_years.items():
        base = series[0][1]
        n = len(series)
        final_indexed = (series[-1][1] / base) * 100
        for i, (d, close) in enumerate(series):
            indexed = (close / base) * 100
            trend = 100 + (final_indexed - 100) * (i / (n - 1))
            detrended = indexed - trend + 100
            tdi_pct[i + 1].append(detrended)
            tdi_dates[i + 1].append(d.replace(year=2000))

    sorted_tdis = sorted(tdi_pct)
    xs, ys = [], []
    threshold = len(full_years) * 0.6
    for tdi in sorted_tdis:
        pcts = tdi_pct[tdi]
        if len(pcts) < threshold:
            continue
        sd = sorted(tdi_dates[tdi])
        xs.append(sd[len(sd) // 2])
        ys.append(sum(pcts) / len(pcts))

    window = 7
    half = window // 2
    smoothed = []
    for i in range(len(ys)):
        lo = max(0, i - half)
        hi = min(len(ys), i + half + 1)
        smoothed.append(sum(ys[lo:hi]) / (hi - lo))

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(xs, ys, color="#1f77b4", linewidth=0.8, alpha=0.3, label="daily")
    ax.plot(xs, smoothed, color="#1f77b4", linewidth=2.0, label="7-day rolling avg")
    ax.legend()
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_xlim(date(2000, 1, 1), date(2000, 12, 31))
    ax.set_xlabel("Month")
    ax.set_ylabel("Detrended index (year start & end = 100)")
    ax.set_title(
        f"{ticker} — Seasonax-style detrended seasonal chart ({len(full_years)} full years)"
    )
    ax.grid(alpha=0.3)
    fig.tight_layout()
    return fig, len(full_years)


COMMODITIES = {
    "Gold": "GC=F",
    "Silver": "SI=F",
    "Platinum": "PL=F",
    "Palladium": "PA=F",
    "Copper": "HG=F",
    "Crude Oil (WTI)": "CL=F",
    "Brent Crude": "BZ=F",
    "Natural Gas": "NG=F",
    "Heating Oil": "HO=F",
    "Gasoline (RBOB)": "RB=F",
    "Corn": "ZC=F",
    "Wheat": "ZW=F",
    "Soybeans": "ZS=F",
    "Sugar": "SB=F",
    "Coffee": "KC=F",
    "Cocoa": "CC=F",
    "Cotton": "CT=F",
    "Orange Juice": "OJ=F",
    "Live Cattle": "LE=F",
    "Lean Hogs": "HE=F",
}


st.set_page_config(page_title="Seasonal Chart", layout="wide")
st.title("Seasonal Chart")
st.caption("Detrended seasonal pattern from Yahoo Finance daily bars")

current_year = date.today().year

asset_class = st.radio(
    "Asset class",
    ["Stocks", "Commodities"],
    horizontal=True,
    key="asset_class",
)

col1, col2 = st.columns([2, 3])
with col1:
    if asset_class == "Stocks":
        raw = st.text_input("Search", value="AAPL", placeholder="e.g. AAPL, MSFT, NVDA")
        ticker = raw.strip().upper()
        display_name = ticker
    else:
        raw = st.text_input("Search", value="Gold", placeholder="e.g. Gold, Crude Oil, GC=F")
        cleaned = raw.strip()
        # Friendly name → futures ticker; otherwise treat input as a raw ticker
        name_to_ticker = {k.lower(): v for k, v in COMMODITIES.items()}
        ticker_to_name = {v: k for k, v in COMMODITIES.items()}
        if cleaned.lower() in name_to_ticker:
            ticker = name_to_ticker[cleaned.lower()]
            display_name = f"{ticker_to_name[ticker]} ({ticker})"
        else:
            ticker = cleaned.upper()
            display_name = f"{ticker_to_name[ticker]} ({ticker})" if ticker in ticker_to_name else ticker
with col2:
    start_year, end_year = st.slider(
        "Year range",
        min_value=1970,
        max_value=current_year,
        value=(current_year - 10, current_year),
    )

# Exclusion multiselect — options auto-prune to the current range so stale
# selections from a wider range don't silently linger.
years_in_range = list(range(start_year, end_year + 1))
if "excluded_years" in st.session_state:
    st.session_state["excluded_years"] = [
        y for y in st.session_state["excluded_years"] if y in years_in_range
    ]
excluded_years_list = st.multiselect(
    "Exclude years (e.g. COVID, GFC)",
    options=years_in_range,
    key="excluded_years",
)
excluded_years = set(excluded_years_list)

if ticker:
    try:
        with st.spinner(f"Fetching {ticker} from Yahoo Finance…"):
            rows = fetch_bars(ticker, start_year, end_year)
    except Exception as e:
        st.error(f"Yahoo Finance request failed: {e}")
        st.stop()

    if not rows:
        st.warning(f"No data returned for {ticker}. Check the ticker symbol.")
        st.stop()

    first, last = rows[0][0], rows[-1][0]
    st.markdown(f"**{len(rows)} bars** · {first} → {last}")

    fig, n_full = build_detrended_seasonal_chart(rows, display_name, excluded_years)
    if fig is None:
        st.warning(f"Need at least one full Jan→Dec year of data; got none for {ticker}.")
    else:
        st.pyplot(fig)
        excl_note = f" · excluded: {', '.join(str(y) for y in sorted(excluded_years))}" if excluded_years else ""
        st.caption(
            f"Chart uses {n_full} full calendar year(s){excl_note}. Each year is rebased to 100 at Jan 1, "
            "linearly detrended to 100 at Dec 31, then averaged across years by trading-day index. "
            "Above 100 = stock historically trades above its own annual trend at this point in the year; below = trades below."
        )
