"""Current weather from Open-Meteo, to suggest fitting food. Never needed for anything else.

Only the coordinates of the city are sent, never the user's own location.
"""

import time

import httpx2

URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 900
_cache: dict[tuple[float, float], tuple[float, str | None]] = {}


def describe(temperature: float, rain: float) -> str:
    feeling = "hot" if temperature >= 32 else "cool" if temperature <= 18 else "mild"
    return f"{round(temperature)}°C, {feeling}, {'raining' if rain > 0 else 'no rain'}"


async def current_weather(latitude: float, longitude: float) -> str | None:
    """Return a short description, or None if the service does not answer quickly."""
    place = (latitude, longitude)
    saved = _cache.get(place)
    if saved and time.monotonic() - saved[0] < CACHE_SECONDS:
        return saved[1]
    text = None
    try:
        async with httpx2.AsyncClient(timeout=1.5) as http:
            query = {
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,precipitation",
            }
            response = await http.get(URL, params=query)
            response.raise_for_status()
            now = response.json()["current"]
            text = describe(float(now["temperature_2m"]), float(now["precipitation"]))
    except (httpx2.HTTPError, KeyError, TypeError, ValueError):
        pass  # Failures are remembered too, so an outage does not slow every message.
    _cache[place] = (time.monotonic(), text)
    return text
