"""Finnhub (free tier): earnings calendar with Wall Street consensus, actual results, and past surprises."""
from __future__ import annotations

import time
from datetime import date

import requests

BASE = "https://finnhub.io/api/v1"


class Finnhub:
    def __init__(self, api_key: str):
        if not api_key:
            raise RuntimeError("FINNHUB_API_KEY is not set")
        self.key = api_key
        self.s = requests.Session()

    def _get(self, path: str, **params):
        params["token"] = self.key
        for attempt in range(4):
            r = self.s.get(f"{BASE}{path}", params=params, timeout=30)
            if r.status_code == 429:  # free tier: 60 calls/minute
                time.sleep(15 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()

    def calendar(self, start: date, end: date, symbol: str | None = None) -> list[dict]:
        """Rows: date, symbol, hour (bmo/amc/dmh), quarter, year, epsEstimate, epsActual,
        revenueEstimate, revenueActual."""
        params = {"from": start.isoformat(), "to": end.isoformat()}
        if symbol:
            params["symbol"] = symbol
        return (self._get("/calendar/earnings", **params) or {}).get("earningsCalendar", []) or []

    def surprise_history(self, symbol: str) -> list[dict]:
        """Last few quarters of EPS actual vs estimate (free endpoint)."""
        rows = self._get("/stock/earnings", symbol=symbol) or []
        return [
            {"period": r.get("period"), "eps_actual": r.get("actual"), "eps_estimate": r.get("estimate"),
             "surprise_pct": r.get("surprisePercent")}
            for r in rows
        ]
