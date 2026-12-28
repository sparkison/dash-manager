"""Weather from Open-Meteo: free for home use, without a key. It's only ever told a town, never an address."""
import asyncio
import contextlib
import logging
import time

import httpx

from .db import Database

log = logging.getLogger("dash-manager")

SEARCH = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 8
KEEP, RETRY, TOO_OLD = 30 * 60, 5 * 60, 3 * 3600  # seconds
FAHRENHEIT = {"US", "PR", "GU", "VI", "BS", "BZ", "KY", "LR", "PW"}
PAST, AHEAD = 7, 4  # days of rain to add up, today counting as ahead


def search(text: str) -> list[dict]:
    """Towns by name or postcode, the likeliest first."""
    res = httpx.get(SEARCH, params={"name": text, "count": 8, "language": "en"}, timeout=TIMEOUT)
    res.raise_for_status()

    def region(r: dict) -> str:
        country = "" if r.get("country_code") == "US" else r.get("country")  # a US state says enough
        return ", ".join(x for x in (r.get("admin1"), country) if x)

    return [
        {"name": r["name"], "region": region(r), "country_code": r.get("country_code", ""),
         "latitude": r["latitude"], "longitude": r["longitude"]}
        for r in res.json().get("results", []) if r.get("feature_code", "").startswith("PPL")
    ]


def forecast(place: dict) -> dict:
    us = place["country_code"] in FAHRENHEIT
    res = httpx.get(FORECAST, timeout=TIMEOUT, params={
        "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto",
        "current": "temperature_2m,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
        "past_days": PAST, "forecast_days": AHEAD,
        "temperature_unit": "fahrenheit" if us else "celsius", "precipitation_unit": "inch" if us else "mm",
    })
    res.raise_for_status()
    return summarise(res.json(), "in" if us else "mm")


def summarise(data: dict, unit: str) -> dict:
    now, daily = data["current"], data["daily"]
    wet = [p or 0 for p in daily["precipitation_sum"]]
    return {
        "temperature": now["temperature_2m"], "code": now["weather_code"], "is_day": bool(now["is_day"]),
        "days": [
            {"date": day, "code": code, "high": high, "low": low}
            for day, code, high, low in list(zip(daily["time"], daily["weather_code"], daily["temperature_2m_max"],
                                                 daily["temperature_2m_min"], strict=True))[PAST:]
        ],
        "wet_unit": unit, "wet_past": round(sum(wet[:PAST]), 2), "wet_ahead": round(sum(wet[PAST:]), 2),
    }


class Weather:
    """Keeps the forecast fresh in the background, so opening the page never waits for it or causes a request."""

    def __init__(self, db: Database):
        self.db = db
        self._tried = -RETRY
        self._changed = asyncio.Event()

    def set_place(self, place: dict | None) -> None:
        self.db.set_setting("place", place)
        self.db.set_setting("weather", None)
        self._tried = -RETRY
        self._changed.set()

    def current(self) -> dict | None:
        """Nothing without a town, or when the forecast is too old to be true."""
        kept = self.db.get_setting("weather")
        return kept["forecast"] if kept and time.time() - kept["at"] < TOO_OLD else None

    async def run(self) -> None:
        while True:
            self._changed.clear()
            await self.refresh()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._changed.wait(), 30)

    async def refresh(self) -> None:
        place, kept = self.db.get_setting("place"), self.db.get_setting("weather")
        if not place or (kept and time.time() - kept["at"] < KEEP) or time.monotonic() - self._tried < RETRY:
            return
        self._tried = time.monotonic()
        try:
            result = await asyncio.to_thread(forecast, place)
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("Couldn’t get the weather: %s", type(e).__name__)
            return
        if self.db.get_setting("place") == place:  # it can change while waiting
            self.db.set_setting("weather", {"at": time.time(), "forecast": result})
