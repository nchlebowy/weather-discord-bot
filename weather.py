import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import aiohttp

import config

API_URL = "https://api.openweathermap.org/data/2.5/forecast"
TIMEOUT = aiohttp.ClientTimeout(total=10)

# If fewer than this many forecast slots remain in the city's local day
# (e.g. the job runs late in the evening), fall back to the next 24 hours.
MIN_SLOTS = 3


def make_session():
    """One shared session (with a timeout) for all requests."""
    return aiohttp.ClientSession(timeout=TIMEOUT)


def _local_date(ts, offset_seconds):
    """Convert a UTC unix timestamp to a date in the city's local time."""
    utc_dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return (utc_dt + timedelta(seconds=offset_seconds)).date()


async def get_weather(session, city):
    """
    city is a dictionary like:
    {
        "name": "Lockport, NY",
        "lat": 43.1706,
        "lon": -78.6903
    }
    """

    params = {
        "lat": city["lat"],
        "lon": city["lon"],
        "appid": config.WEATHER_KEY,
        "units": "imperial",
    }

    try:
        async with session.get(API_URL, params=params) as response:
            response.raise_for_status()
            data = await response.json()
    except aiohttp.ClientResponseError as e:
        # Raise a clean error so the API key (which is in the URL) never
        # ends up in logs.
        raise RuntimeError(f"OpenWeather returned HTTP {e.status}") from None

    slots = data["list"]
    offset = data["city"]["timezone"]  # seconds from UTC for this city

    # Keep only the forecast slots that fall on today's date *in the city's
    # local time*, rather than just "the next 24 hours".
    today = _local_date(time.time(), offset)
    day_slots = [s for s in slots if _local_date(s["dt"], offset) == today]

    if len(day_slots) < MIN_SLOTS:
        day_slots = slots[:8]

    temps = [s["main"]["temp"] for s in day_slots]
    high = max(temps)
    low = min(temps)

    # Chance of rain: the worst (highest) chance at any point in the day.
    rain = round(max(s.get("pop", 0) for s in day_slots) * 100)

    humidity = round(sum(s["main"]["humidity"] for s in day_slots) / len(day_slots))
    wind = round(max(s["wind"]["speed"] for s in day_slots))

    # Description/icon: whichever condition shows up most often today.
    descriptions = Counter(s["weather"][0]["description"] for s in day_slots)
    top_description = descriptions.most_common(1)[0][0]
    top_slot = next(
        s for s in day_slots if s["weather"][0]["description"] == top_description
    )
    # Normalize to the daytime icon so a night slot doesn't change the emoji.
    icon = top_slot["weather"][0]["icon"][:2] + "d"

    return {
        "city": city["name"],
        "high": round(high),
        "low": round(low),
        "description": top_description.title(),
        "humidity": humidity,
        "wind": wind,
        "rain": rain,
        "icon": icon,
    }
