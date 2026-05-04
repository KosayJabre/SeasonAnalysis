import requests
from typing import Any

BASE_URL = "https://api.polygon.io"


class PolygonClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.params = {"apiKey": api_key}  # type: ignore[assignment]

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(f"{BASE_URL}{path}", params=params or {})
        response.raise_for_status()
        return response.json()

    def get_ticker_details(self, ticker: str) -> dict[str, Any]:
        data = self._get(f"/v3/reference/tickers/{ticker}")
        return data.get("results", {})

    def get_daily_bars(
        self,
        ticker: str,
        from_date: str,
        to_date: str,
        adjusted: bool = True,
        limit: int = 120,
    ) -> list[dict[str, Any]]:
        """Return OHLCV bars for `ticker` between from_date and to_date (YYYY-MM-DD)."""
        data = self._get(
            f"/v2/aggs/ticker/{ticker}/range/1/day/{from_date}/{to_date}",
            params={"adjusted": str(adjusted).lower(), "sort": "asc", "limit": limit},
        )
        return data.get("results", [])

    def get_snapshot(self, ticker: str) -> dict[str, Any]:
        """Return the latest market snapshot for a single ticker."""
        data = self._get(f"/v2/snapshot/locale/us/markets/stocks/tickers/{ticker}")
        return data.get("ticker", {})

    def get_previous_close(self, ticker: str) -> dict[str, Any]:
        data = self._get(f"/v2/aggs/ticker/{ticker}/prev")
        results = data.get("results", [])
        return results[0] if results else {}
