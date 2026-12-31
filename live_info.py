import time
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import requests


class LiveInfoError(Exception):
    """Raised when live weather, location, or news lookup fails."""


_LOCATION_CACHE: tuple[float, dict] | None = None
_LOCATION_TTL_SECONDS = 1800.0
_WEATHER_CACHE: dict[str, tuple[float, str]] = {}
_WEATHER_TTL_SECONDS = 300.0


_WMO_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "foggy",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    71: "slight snow",
    80: "rain showers",
    95: "thunderstorm",
}


def get_location(timeout: float = 8.0) -> dict:
    """Return approximate city, region, country, and coordinates with provider fallback."""
    global _LOCATION_CACHE
    now = time.monotonic()
    if _LOCATION_CACHE and (now - _LOCATION_CACHE[0]) < _LOCATION_TTL_SECONDS:
        return _LOCATION_CACHE[1]

    providers = [
        ("https://ipapi.co/json/", "latitude", "longitude", "region", "country_name"),
        ("https://ipwho.is/", "latitude", "longitude", "region", "country"),
        ("http://ip-api.com/json/", "lat", "lon", "regionName", "country"),
    ]

    last_err = "Location lookup failed."
    for url, lat_k, lon_k, reg_k, country_k in providers:
        try:
            res = requests.get(url, timeout=timeout)
            if res.status_code >= 400:
                last_err = f"Location lookup failed ({res.status_code})."
                continue
            data = res.json()
            lat = data.get(lat_k)
            lon = data.get(lon_k)
            if lat is None or lon is None:
                continue
            loc = {
                "city": data.get("city") or "your area",
                "region": data.get(reg_k) or "",
                "country": data.get(country_k) or "",
                "lat": float(lat),
                "lon": float(lon),
            }
            _LOCATION_CACHE = (now, loc)
            return loc
        except (requests.RequestException, ValueError, TypeError) as exc:
            last_err = f"Network error getting location: {exc}"
            continue

    raise LiveInfoError(last_err)


def get_weather(
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    timeout: float = 10.0,
) -> str:
    """Fetch live weather for explicit coordinates, a city name, or IP location."""
    if lat is not None and lon is not None:
        label = (city or "").strip() or "your location"
    elif city and city.strip():
        clean_city = city.strip()
        try:
            geo_res = requests.get(
                f"https://geocoding-api.open-meteo.com/v1/search?name={quote_plus(clean_city)}&count=1",
                timeout=timeout,
            )
            geo_data = geo_res.json()
            results = geo_data.get("results") or []
            if not results:
                raise LiveInfoError(f"Could not find weather for '{clean_city}'.")
            place = results[0]
            lat = float(place["latitude"])
            lon = float(place["longitude"])
            label = place.get("name", clean_city)
        except requests.RequestException as exc:
            raise LiveInfoError(f"Network error looking up city '{clean_city}': {exc}") from exc
    else:
        loc = get_location(timeout=timeout)
        lat = loc["lat"]
        lon = loc["lon"]
        label = loc["city"]

    cache_key = label.lower()
    now = time.monotonic()
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _WEATHER_TTL_SECONDS:
        return cached[1]

    try:
        w_res = requests.get(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
            timeout=timeout,
        )
        if w_res.status_code < 400:
            current = w_res.json()["current"]
            temp = current["temperature_2m"]
            hum = current["relative_humidity_2m"]
            wind = current["wind_speed_10m"]
            desc = _WMO_CODES.get(current.get("weather_code"), "current conditions")
            reply = (
                f"Current weather in {label}: {temp}°C, {desc}, "
                f"humidity {hum}%, wind {wind} km/h."
            )
            _WEATHER_CACHE[cache_key] = (now, reply)
            return reply
    except (requests.RequestException, KeyError, ValueError, TypeError):
        pass

    # Fallback provider (wttr.in) if Open-Meteo rate-limits (429) on shared cloud IPs
    try:
        wttr_res = requests.get(
            f"https://wttr.in/{quote_plus(label)}?format=j1",
            headers={"User-Agent": "MayaAssistant/1.0"},
            timeout=timeout,
        )
        if wttr_res.status_code >= 400:
            raise LiveInfoError(f"Weather API error ({wttr_res.status_code}).")
        cond = wttr_res.json()["current_condition"][0]
        temp = cond["temp_C"]
        hum = cond["humidity"]
        wind = cond["windspeedKmph"]
        desc = cond["weatherDesc"][0]["value"].lower()
        reply = (
            f"Current weather in {label}: {temp}°C, {desc}, "
            f"humidity {hum}%, wind {wind} km/h."
        )
        _WEATHER_CACHE[cache_key] = (now, reply)
        return reply
    except requests.RequestException as exc:
        raise LiveInfoError(f"Network error fetching weather: {exc}") from exc
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise LiveInfoError("Unexpected weather response format.") from exc


def get_news(topic: str | None = None, limit: int = 5, timeout: float = 10.0) -> list[dict]:
    """Fetch live news headlines from Google News RSS (no API key needed)."""
    if topic and topic.strip():
        url = (
            "https://news.google.com/rss/search?"
            f"q={quote_plus(topic.strip())}&hl=en-IN&gl=IN&ceid=IN:en"
        )
    else:
        url = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"

    try:
        res = requests.get(url, timeout=timeout)
        if res.status_code >= 400:
            raise LiveInfoError(f"News feed error ({res.status_code}).")
        root = ET.fromstring(res.text)
    except requests.RequestException as exc:
        raise LiveInfoError(f"Network error fetching news: {exc}") from exc
    except ET.ParseError as exc:
        raise LiveInfoError("Could not parse news feed.") from exc

    headlines = []
    for item in root.findall("./channel/item")[:limit]:
        title = (item.findtext("title") or "").strip()
        if title:
            headlines.append({"title": title})
    return headlines
