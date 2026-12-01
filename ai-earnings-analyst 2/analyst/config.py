"""Loads settings from config.yaml and secrets from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PRED_DIR = DATA_DIR / "predictions"
DOCS_DIR = ROOT / "docs"


@dataclass
class Settings:
    model: str
    predict_window_days: int
    max_doc_chars: int
    watchlist: list[dict] = field(default_factory=list)
    gemini_api_key: str = ""
    finnhub_api_key: str = ""
    sec_user_agent: str = ""

    @property
    def tickers(self) -> list[str]:
        return [w["ticker"].upper() for w in self.watchlist]

    def sector(self, ticker: str) -> str:
        for w in self.watchlist:
            if w["ticker"].upper() == ticker.upper():
                return w.get("sector", "Other")
        return "Other"


def load_settings(path: Path | None = None) -> Settings:
    raw = yaml.safe_load((path or ROOT / "config.yaml").read_text())
    return Settings(
        model=os.environ.get("GEMINI_MODEL") or raw.get("model", "gemini-flash-latest"),
        predict_window_days=int(raw.get("predict_window_days", 7)),
        max_doc_chars=int(raw.get("max_doc_chars", 45000)),
        watchlist=raw.get("watchlist", []),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
        finnhub_api_key=os.environ.get("FINNHUB_API_KEY", ""),
        # The SEC requires a User-Agent that identifies you, e.g. "Jane Doe jane@example.com"
        sec_user_agent=os.environ.get("SEC_USER_AGENT", "AI Earnings Analyst research project"),
    )
