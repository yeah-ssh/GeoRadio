"""Weather on the way, from Open-Meteo (free, no key)."""
from __future__ import annotations

import logging
import time

import httpx

from .geo import LatLng

log = logging.getLogger("georadio.weather")
WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
       51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
       80: "rain showers", 81: "heavy showers", 82: "violent showers", 95: "thunderstorms", 96: "thunderstorms with hail"}


class Weather:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._cache: dict = {}

    async def at(self, p: LatLng) -> dict:
        key = (round(p[0], 2), round(p[1], 2), int(time.time() // 900))
        if key in self._cache:
            return self._cache[key]
        try:
            r = await self.client.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": p[0], "longitude": p[1], "current": "temperature_2m,weather_code,precipitation",
                "hourly": "precipitation_probability", "forecast_hours": 3, "timezone": "auto"}, timeout=6)
            j = r.json()
            cur = j["current"]
            out = {"now": WMO.get(cur["weather_code"], "unsettled"), "temp_c": round(cur["temperature_2m"]),
                   "rain_chance_next_3h_pct": max(j["hourly"]["precipitation_probability"] or [0])}
        except Exception as e:
            log.warning("weather failed: %s", e)
            out = {"error": "weather unavailable"}
        self._cache[key] = out
        return out
