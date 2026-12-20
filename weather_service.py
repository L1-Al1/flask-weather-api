from typing import Any

import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
REQUEST_TIMEOUT = 10

ALLOWED_ACTIVITIES = ("outdoor", "walking", "running", "travel")

ACTIVITY_IDEAL_TEMP = {
    "outdoor": (18.0, 25.0),
    "walking": (15.0, 24.0),
    "running": (10.0, 18.0),
    "travel": (16.0, 26.0),
}

WEATHER_CODE_MAP = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class CityNotFoundError(Exception):
    """Raised when a city cannot be resolved by the geocoding API."""


class ExternalAPIError(Exception):
    """Raised when an upstream external API request fails or returns bad data."""


def geocode_city(city: str) -> dict[str, Any]:
    """Resolve a city name to coordinates using Open-Meteo Geocoding API."""
    try:
        response = requests.get(
            GEOCODING_URL,
            params={"name": city, "count": 1, "language": "en", "format": "json"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ExternalAPIError(f"Geocoding service failed: {exc}") from exc

    results = payload.get("results") or []
    if not results:
        raise CityNotFoundError(f"City '{city}' not found")

    top = results[0]
    return {
        "name": top.get("name", city),
        "country": top.get("country", "Unknown"),
        "latitude": top["latitude"],
        "longitude": top["longitude"],
        "timezone": top.get("timezone", "UTC"),
    }


def fetch_weather(latitude: float, longitude: float) -> dict[str, Any]:
    """Fetch current conditions and 24h hourly forecast from Open-Meteo."""
    try:
        response = requests.get(
            FORECAST_URL,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": (
                    "temperature_2m,relative_humidity_2m,apparent_temperature,"
                    "precipitation,weather_code,wind_speed_10m"
                ),
                "hourly": "temperature_2m,precipitation_probability,wind_speed_10m",
                "forecast_days": 1,
                "timezone": "auto",
            },
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ExternalAPIError(f"Weather forecast service failed: {exc}") from exc

    if "current" not in payload or "hourly" not in payload:
        raise ExternalAPIError("Unexpected weather API response format")

    return payload


def _describe_weather_code(code: Any) -> str:
    try:
        return WEATHER_CODE_MAP.get(int(code), "Unknown condition")
    except (TypeError, ValueError):
        return "Unknown condition"


def _calculate_comfort_score(
    temp_c: float,
    wind_kmh: float,
    rain_prob_pct: float,
    humidity_pct: float | None,
    activity: str,
) -> int:
    """Compute a 0-100 comfort score tailored to the selected activity."""
    low, high = ACTIVITY_IDEAL_TEMP[activity]
    score = 100.0

    # Temperature penalty outside the activity's ideal band
    if temp_c < low:
        score -= (low - temp_c) * 4.0
    elif temp_c > high:
        score -= (temp_c - high) * 4.5

    # Wind penalty
    if wind_kmh > 12:
        score -= (wind_kmh - 12) * 1.1

    # Rain probability penalty
    score -= max(0.0, rain_prob_pct) * 0.45

    # Humidity penalty for very dry or muggy conditions
    if humidity_pct is not None:
        if humidity_pct > 70:
            score -= (humidity_pct - 70) * 0.5
        elif humidity_pct < 25:
            score -= (25 - humidity_pct) * 0.4

    return max(0, min(100, int(round(score))))


def _suitability_label(score: int) -> str:
    if score >= 75:
        return "Ideal"
    if score >= 45:
        return "Moderate"
    return "Not Recommended"


def _clothing_advice(temp_c: float, max_rain_prob: float, wind_kmh: float) -> list[str]:
    advice: list[str] = []
    if temp_c < 5:
        advice.append("Wear a heavy winter coat, gloves, and warm layers.")
    elif temp_c < 13:
        advice.append("Wear a jacket or sweater with light layering.")
    elif temp_c < 22:
        advice.append("Comfortable light clothing is recommended.")
    elif temp_c < 30:
        advice.append("Wear breathable, light clothes and stay hydrated.")
    else:
        advice.append("Very hot: wear loose light fabrics, sunglasses, and drink plenty of water.")

    if max_rain_prob >= 50:
        advice.append("Bring an umbrella or waterproof jacket due to high rain risk.")
    elif max_rain_prob >= 25:
        advice.append("A compact umbrella or light rain shell may be useful.")

    if wind_kmh >= 25:
        advice.append("Expect noticeable wind; consider a windbreaker.")

    return advice


def _find_best_3h_window(
    times: list[str],
    temps: list[float],
    rain_probs: list[float],
    winds: list[float],
    activity: str,
) -> dict[str, Any] | None:
    """Find the best consecutive 3-hour window in the next 24 hours."""
    count = min(len(times), len(temps), len(rain_probs), len(winds))
    if count < 3:
        return None

    low, high = ACTIVITY_IDEAL_TEMP[activity]
    ideal_mid = (low + high) / 2.0
    best_window: dict[str, Any] | None = None
    best_rank: tuple[float, float] | None = None

    for idx in range(count - 2):
        w_temps = temps[idx : idx + 3]
        w_rains = rain_probs[idx : idx + 3]
        w_winds = winds[idx : idx + 3]

        avg_temp = sum(w_temps) / 3.0
        avg_rain = sum(w_rains) / 3.0
        avg_wind = sum(w_winds) / 3.0
        temp_diff = abs(avg_temp - ideal_mid)

        # Lower score is better: prioritize low rain probability, then ideal temperature
        score = _calculate_comfort_score(avg_temp, avg_wind, avg_rain, None, activity)
        rank = (avg_rain + temp_diff * 2.0, -score)
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best_window = {
                "start_time": times[idx],
                "end_time": times[idx + 2],
                "avg_temp_c": round(avg_temp, 1),
                "avg_rain_probability_pct": round(avg_rain, 1),
                "avg_wind_kmh": round(avg_wind, 1),
                "window_comfort_score": score,
            }

    return best_window


def get_city_weather(city: str) -> dict[str, Any]:
    """Fetch and normalize current weather for a single city."""
    location = geocode_city(city)
    weather_data = fetch_weather(location["latitude"], location["longitude"])
    current = weather_data["current"]

    return {
        "location": {
            "name": location["name"],
            "country": location["country"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "timezone": weather_data.get("timezone", location["timezone"]),
        },
        "current_weather": {
            "time": current.get("time"),
            "temperature_c": current.get("temperature_2m"),
            "feels_like_c": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "precipitation_mm": current.get("precipitation"),
            "wind_speed_kmh": current.get("wind_speed_10m"),
            "weather_code": current.get("weather_code"),
            "condition": _describe_weather_code(current.get("weather_code")),
        },
    }


def analyze_city_weather(city: str, activity: str = "outdoor") -> dict[str, Any]:
    """Multi-step analysis: geocode, fetch 24h forecast, calculate comfort score and advice."""
    location = geocode_city(city)
    weather_data = fetch_weather(location["latitude"], location["longitude"])
    current = weather_data["current"]
    hourly = weather_data["hourly"]

    times = hourly.get("time") or []
    temps = [float(t) for t in (hourly.get("temperature_2m") or []) if t is not None]
    rain_probs = [
        float(p) for p in (hourly.get("precipitation_probability") or []) if p is not None
    ]
    winds = [float(w) for w in (hourly.get("wind_speed_10m") or []) if w is not None]

    current_temp = float(current.get("temperature_2m", 0.0))
    current_humidity = float(current.get("relative_humidity_2m", 50.0))
    current_wind = float(current.get("wind_speed_10m", 0.0))
    max_rain_prob = max(rain_probs) if rain_probs else 0.0
    avg_rain_prob = (sum(rain_probs) / len(rain_probs)) if rain_probs else 0.0

    summary_24h = {
        "min_temp_c": round(min(temps), 1) if temps else round(current_temp, 1),
        "max_temp_c": round(max(temps), 1) if temps else round(current_temp, 1),
        "avg_temp_c": round(sum(temps) / len(temps), 1) if temps else round(current_temp, 1),
        "max_rain_probability_pct": round(max_rain_prob, 1),
        "max_wind_kmh": round(max(winds), 1) if winds else round(current_wind, 1),
    }

    comfort_score = _calculate_comfort_score(
        temp_c=current_temp,
        wind_kmh=current_wind,
        rain_prob_pct=avg_rain_prob,
        humidity_pct=current_humidity,
        activity=activity,
    )

    suitability = _suitability_label(comfort_score)
    clothing = _clothing_advice(current_temp, max_rain_prob, current_wind)
    best_window = _find_best_3h_window(times, temps, rain_probs, winds, activity)

    return {
        "location": {
            "name": location["name"],
            "country": location["country"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "timezone": weather_data.get("timezone", location["timezone"]),
        },
        "activity": activity,
        "current_weather": {
            "time": current.get("time"),
            "temperature_c": current.get("temperature_2m"),
            "feels_like_c": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "wind_speed_kmh": current.get("wind_speed_10m"),
            "condition": _describe_weather_code(current.get("weather_code")),
        },
        "forecast_24h_summary": summary_24h,
        "analysis": {
            "comfort_score": comfort_score,
            "suitability": suitability,
            "clothing_advice": clothing,
            "best_3h_window": best_window,
        },
    }


def compare_cities(cities: list[str], activity: str = "travel") -> dict[str, Any]:
    """Analyze and compare weather across multiple cities."""
    analyses = [analyze_city_weather(city, activity=activity) for city in cities]

    ranked = sorted(
        analyses,
        key=lambda item: item["analysis"]["comfort_score"],
        reverse=True,
    )

    temps = [float(item["current_weather"]["temperature_c"]) for item in analyses]
    warmest = max(analyses, key=lambda item: float(item["current_weather"]["temperature_c"]))
    coolest = min(analyses, key=lambda item: float(item["current_weather"]["temperature_c"]))
    most_comfortable = ranked[0]

    return {
        "activity": activity,
        "compared_count": len(analyses),
        "summary": {
            "warmest_city": warmest["location"]["name"],
            "coolest_city": coolest["location"]["name"],
            "most_comfortable_city": most_comfortable["location"]["name"],
            "average_temperature_c": round(sum(temps) / len(temps), 1),
            "temperature_spread_c": round(max(temps) - min(temps), 1),
        },
        "ranking": [
            {
                "rank": idx + 1,
                "city": item["location"]["name"],
                "country": item["location"]["country"],
                "temperature_c": item["current_weather"]["temperature_c"],
                "condition": item["current_weather"]["condition"],
                "comfort_score": item["analysis"]["comfort_score"],
                "suitability": item["analysis"]["suitability"],
            }
            for idx, item in enumerate(ranked)
        ],
    }
