"""SEC EDGAR access (free, no key). Pulls filings, earnings press releases, and reported revenue.

EDGAR rules: identify yourself in the User-Agent and stay under 10 requests/second.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime

import requests
from bs4 import BeautifulSoup

SEC_WWW = "https://www.sec.gov"
SEC_DATA = "https://data.sec.gov"

REVENUE_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "RevenuesNetOfInterestExpense",  # banks
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
]


class SEC:
    def __init__(self, user_agent: str):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self._tickers: dict[str, int] | None = None
        self._last = 0.0

    # ---- low level -------------------------------------------------------
    def _get(self, url: str, as_json: bool = True):
        wait = 0.15 - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            r = self.s.get(url, timeout=30)
            self._last = time.time()
            if r.status_code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json() if as_json else r.text
        r.raise_for_status()

    # ---- lookups ---------------------------------------------------------
    def cik(self, ticker: str) -> int:
        if self._tickers is None:
            data = self._get(f"{SEC_WWW}/files/company_tickers.json")
            self._tickers = {v["ticker"].upper(): int(v["cik_str"]) for v in data.values()}
            self._titles = {v["ticker"].upper(): v["title"] for v in data.values()}
        t = ticker.upper().replace(".", "-")
        if t not in self._tickers:
            raise KeyError(f"{ticker} not found in SEC ticker list")
        return self._tickers[t]

    def company_name(self, ticker: str) -> str:
        self.cik(ticker)
        raw = self._titles.get(ticker.upper().replace(".", "-"), ticker)
        raw = re.sub(r"\s*/[A-Z]{1,4}/?\s*$", "", raw)  # "COSTCO WHOLESALE CORP /NEW" -> "COSTCO WHOLESALE CORP"
        return raw.title() if raw.isupper() else raw

    def filings(self, cik: int) -> list[dict]:
        """Recent filings, newest first, as a list of dicts."""
        sub = self._get(f"{SEC_DATA}/submissions/CIK{cik:010d}.json")["filings"]["recent"]
        keys = ["accessionNumber", "filingDate", "form", "primaryDocument", "items"]
        rows = [dict(zip(keys, vals)) for vals in zip(*(sub.get(k, [""] * len(sub["form"])) for k in keys))]
        for r in rows:
            r["filingDate"] = date.fromisoformat(r["filingDate"])
        return rows

    def _folder(self, cik: int, accession: str) -> str:
        return f"{SEC_WWW}/Archives/edgar/data/{cik}/{accession.replace('-', '')}"

    def doc_text(self, url: str) -> str:
        html = self._get(url, as_json=False)
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        text = soup.get_text(" ")
        text = re.sub(r"[ \t\xa0]+", " ", text)
        return re.sub(r"\s*\n\s*", "\n", text).strip()

    # ---- earnings press release (8-K Item 2.02, Exhibit 99.x) -------------
    def earnings_releases(self, cik: int, before: date | None = None, after: date | None = None) -> list[dict]:
        out = []
        for f in self.filings(cik):
            if f["form"] not in ("8-K", "8-K/A") or "2.02" not in (f.get("items") or ""):
                continue
            if before and f["filingDate"] >= before:
                continue
            if after and f["filingDate"] < after:
                continue
            out.append(f)
        return out

    def exhibit_99_url(self, cik: int, filing: dict) -> str:
        folder = self._folder(cik, filing["accessionNumber"])
        try:
            idx = self._get(f"{folder}/index.json")
            names = [i["name"] for i in idx["directory"]["item"]]
            cands = [n for n in names if re.search(r"ex[-_]?99|exhibit[-_]?99|dex99", n, re.I)
                     and n.lower().endswith((".htm", ".html", ".txt"))]
            if cands:
                cands.sort(key=lambda n: (not re.search(r"99[-_.]?0?1", n), n))
                return f"{folder}/{cands[0]}"
        except Exception:
            pass
        return f"{folder}/{filing['primaryDocument']}"

    def earnings_release_text(self, cik: int, filing: dict, max_chars: int) -> tuple[str, str]:
        url = self.exhibit_99_url(cik, filing)
        return self.doc_text(url)[:max_chars], url

    # ---- latest 10-Q / 10-K MD&A ------------------------------------------
    def latest_periodic(self, cik: int, before: date) -> dict | None:
        for f in self.filings(cik):
            if f["form"] in ("10-Q", "10-K") and f["filingDate"] < before:
                return f
        return None

    def mdna_text(self, cik: int, filing: dict, max_chars: int) -> tuple[str, str]:
        url = f"{self._folder(cik, filing['accessionNumber'])}/{filing['primaryDocument']}"
        text = self.doc_text(url)
        return extract_mdna(text, max_chars), url

    # ---- reported quarterly revenue (XBRL) ---------------------------------
    def quarterly_revenue(self, cik: int, n: int = 8) -> list[dict]:
        """Last n reported quarterly revenues computed from XBRL facts. Q4 is derived as FY - (Q1+Q2+Q3)."""
        facts = self._get(f"{SEC_DATA}/api/xbrl/companyfacts/CIK{cik:010d}.json").get("facts", {}).get("us-gaap", {})
        best: list[dict] = []
        for tag in REVENUE_TAGS:
            units = facts.get(tag, {}).get("units", {}).get("USD")
            if not units:
                continue
            quarters, annual = {}, {}
            for u in units:
                if "start" not in u:
                    continue
                s, e = date.fromisoformat(u["start"]), date.fromisoformat(u["end"])
                days = (e - s).days
                if 80 <= days <= 100:
                    quarters[(s, e)] = u["val"]
                elif 350 <= days <= 380:
                    annual[(s, e)] = u["val"]
            # derive Q4 = annual - three quarters inside it
            for (s, e), val in annual.items():
                inside = [v for (qs, qe), v in quarters.items() if qs >= s and qe <= e]
                has_last = any(abs((qe - e).days) <= 5 for (qs, qe) in quarters if qs >= s and qe <= e)
                if len(inside) == 3 and not has_last:
                    q4_start = max(qe for (qs, qe) in quarters if qs >= s and qe <= e)
                    quarters[(q4_start, e)] = val - sum(inside)
            rows = [{"period_end": e.isoformat(), "revenue": v} for (s, e), v in quarters.items()]
            rows.sort(key=lambda r: r["period_end"])
            if rows and (not best or rows[-1]["period_end"] > best[-1]["period_end"]):
                best = rows
        best = best[-n:]
        for i, r in enumerate(best):  # growth computed in code, never by the AI
            if i >= 4 and best[i - 4]["revenue"]:
                r["yoy_growth_pct"] = round(100 * (r["revenue"] / best[i - 4]["revenue"] - 1), 1)
        return best


def extract_mdna(text: str, max_chars: int) -> str:
    """Find the real MD&A section (not the table-of-contents entry) and return it."""
    pat = re.compile(r"management[’'`s]*\s+discussion\s+and\s+analysis", re.I)
    end_pat = re.compile(r"quantitative\s+and\s+qualitative\s+disclosures?\s+about\s+market\s+risk", re.I)
    best_start, best_len = None, 0
    for m in pat.finditer(text):
        nxt = end_pat.search(text, m.end())
        length = (nxt.start() if nxt else len(text)) - m.start()
        if length > best_len:
            best_start, best_len = m.start(), length
    if best_start is None:
        return text[:max_chars]
    return text[best_start: best_start + min(best_len, max_chars)]


def parse_date(s: str) -> date:
    return datetime.strptime(s[:10], "%Y-%m-%d").date()
