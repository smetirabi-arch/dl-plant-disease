"""Field conditions from Open-Meteo (free for non-commercial use, no API key).

Attribution required by the licence: "Weather data by Open-Meteo.com" (link to https://open-meteo.com).
"""
import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 8


def search_places(name, language="fr", count=5):
    """Find places by name. Returns a list of {name, admin1, country, lat, lon}."""
    r = requests.get(
        GEOCODING_URL,
        params={"name": name, "count": count, "language": language, "format": "json"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return [
        {
            "name": p.get("name", ""),
            "admin1": p.get("admin1", ""),
            "country": p.get("country", ""),
            "lat": p["latitude"],
            "lon": p["longitude"],
        }
        for p in r.json().get("results", [])
    ]


def get_conditions(lat, lon):
    """Current temperature / humidity and rain expected over the next 3 days."""
    r = requests.get(
        FORECAST_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m",
            "daily": "precipitation_sum",
            "timezone": "auto",
            "forecast_days": 3,
        },
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    data = r.json()
    cur = data.get("current", {})
    rain = [v or 0 for v in data.get("daily", {}).get("precipitation_sum", [])]
    return {
        "temperature": cur.get("temperature_2m"),
        "humidity": cur.get("relative_humidity_2m"),
        "rain_3d_mm": round(sum(rain), 1),
    }


def moisture_risk(c):
    """Rough indicator of conditions that favour fungal leaf diseases.

    One point each for: humidity >= 80 %, >= 5 mm of rain in 3 days, temperature 10-28 C.
    This is a simple rule of thumb, NOT a validated disease-forecast model.
    Returns 'low', 'moderate' or 'high'.
    """
    score = 0
    if (c.get("humidity") or 0) >= 80:
        score += 1
    if (c.get("rain_3d_mm") or 0) >= 5:
        score += 1
    t = c.get("temperature")
    if t is not None and 10 <= t <= 28:
        score += 1
    return "low" if score <= 1 else "moderate" if score == 2 else "high"
