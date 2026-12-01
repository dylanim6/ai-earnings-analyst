"""Google Gemini API (free tier) — returns parsed JSON."""
from __future__ import annotations

import json
import re
import time

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class Gemini:
    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        self.key, self.model = api_key, model

    def json(self, prompt: str, temperature: float = 0.2) -> dict:
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
        }
        last = None
        for attempt in range(5):
            r = requests.post(URL.format(model=self.model), json=body, timeout=180,
                              headers={"x-goog-api-key": self.key})
            if r.status_code in (429, 500, 503):  # free-tier rate limit or overload: back off
                last = r
                time.sleep(20 * (attempt + 1))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:500]}")
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
            return parse_json(text)
        raise RuntimeError(f"Gemini kept failing: {last.status_code if last else '?'} {last.text[:300] if last else ''}")


def parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))
