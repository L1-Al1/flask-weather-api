import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import weather_service
from app import create_app


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


MOCK_CITIES = {
    "baku": {
        "name": "Baku",
        "country": "Azerbaijan",
        "latitude": 40.3777,
        "longitude": 49.892,
        "timezone": "Asia/Baku",
    },
    "istanbul": {
        "name": "Istanbul",
        "country": "Turkey",
        "latitude": 41.0138,
        "longitude": 28.9497,
        "timezone": "Europe/Istanbul",
    },
    "london": {
        "name": "London",
        "country": "United Kingdom",
        "latitude": 51.5085,
        "longitude": -0.1257,
        "timezone": "Europe/London",
    },
}

MOCK_WEATHER = {
    (40.3777, 49.892): {
        "timezone": "Asia/Baku",
        "current": {
            "time": "2026-12-19T16:00",
            "temperature_2m": 18.0,
            "apparent_temperature": 17.5,
            "relative_humidity_2m": 55,
            "precipitation": 0.0,
            "weather_code": 1,
            "wind_speed_10m": 10.0,
        },
        "hourly": {
            "time": [f"2026-12-19T{h:02d}:00" for h in range(6)],
            "temperature_2m": [16.0, 17.0, 18.0, 19.0, 18.5, 17.0],
            "precipitation_probability": [5, 5, 0, 0, 10, 15],
            "wind_speed_10m": [8.0, 9.0, 10.0, 11.0, 12.0, 10.0],
        },
    },
    (41.0138, 28.9497): {
        "timezone": "Europe/Istanbul",
        "current": {
            "time": "2026-12-19T15:00",
            "temperature_2m": 14.0,
            "apparent_temperature": 12.5,
            "relative_humidity_2m": 68,
            "precipitation": 0.2,
            "weather_code": 3,
            "wind_speed_10m": 16.0,
        },
        "hourly": {
            "time": [f"2026-12-19T{h:02d}:00" for h in range(6)],
            "temperature_2m": [12.0, 13.0, 14.0, 15.0, 14.0, 13.0],
            "precipitation_probability": [20, 30, 25, 20, 15, 10],
            "wind_speed_10m": [14.0, 15.0, 16.0, 18.0, 16.0, 14.0],
        },
    },
    (51.5085, -0.1257): {
        "timezone": "Europe/London",
        "current": {
            "time": "2026-12-19T12:00",
            "temperature_2m": 7.0,
            "apparent_temperature": 3.5,
            "relative_humidity_2m": 86,
            "precipitation": 2.4,
            "weather_code": 63,
            "wind_speed_10m": 28.0,
        },
        "hourly": {
            "time": [f"2026-12-19T{h:02d}:00" for h in range(6)],
            "temperature_2m": [6.0, 7.0, 7.5, 7.0, 6.5, 5.5],
            "precipitation_probability": [70, 80, 65, 60, 75, 85],
            "wind_speed_10m": [25.0, 28.0, 30.0, 26.0, 24.0, 22.0],
        },
    },
}


def fake_geocode(city):
    key = city.strip().lower()
    if key not in MOCK_CITIES:
        raise weather_service.CityNotFoundError(f"City '{city}' not found")
    return MOCK_CITIES[key]


def fake_fetch(lat, lon):
    return MOCK_WEATHER[(lat, lon)]


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.content_type.startswith("application/json")
    data = res.get_json()
    assert data["status"] == "ok"
    assert len(data["endpoints"]) == 4


def test_get_city_weather_success_and_errors(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", fake_geocode)
    monkeypatch.setattr(weather_service, "fetch_weather", fake_fetch)

    ok_res = client.get("/api/weather/Baku")
    assert ok_res.status_code == 200
    payload = ok_res.get_json()
    assert payload["location"]["name"] == "Baku"
    assert payload["current_weather"]["temperature_c"] == 18.0
    assert payload["current_weather"]["condition"] == "Mainly clear"

    not_found = client.get("/api/weather/Atlantis")
    assert not_found.status_code == 404
    assert "not found" in not_found.get_json()["error"].lower()


def test_get_city_weather_external_error(client, monkeypatch):
    def fail_geocode(_city):
        raise weather_service.ExternalAPIError("Upstream timeout")

    monkeypatch.setattr(weather_service, "geocode_city", fail_geocode)
    res = client.get("/api/weather/Baku")
    assert res.status_code == 502
    assert "timeout" in res.get_json()["error"].lower()


def test_analyze_city_weather_logic(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", fake_geocode)
    monkeypatch.setattr(weather_service, "fetch_weather", fake_fetch)

    baku_res = client.post(
        "/api/weather/analyze", json={"city": "Baku", "activity": "running"}
    )
    assert baku_res.status_code == 200
    baku = baku_res.get_json()
    assert baku["analysis"]["comfort_score"] >= 75
    assert baku["analysis"]["suitability"] == "Ideal"
    assert baku["forecast_24h_summary"]["min_temp_c"] == 16.0
    assert baku["forecast_24h_summary"]["max_temp_c"] == 19.0
    assert baku["analysis"]["best_3h_window"] is not None
    assert len(baku["analysis"]["clothing_advice"]) >= 1

    london_res = client.post(
        "/api/weather/analyze", json={"city": "London", "activity": "outdoor"}
    )
    assert london_res.status_code == 200
    london = london_res.get_json()
    assert london["analysis"]["comfort_score"] < 45
    assert london["analysis"]["suitability"] == "Not Recommended"


def test_analyze_validation_errors(client):
    assert client.post("/api/weather/analyze", data="bad", content_type="application/json").status_code == 400
    assert client.post("/api/weather/analyze", json={"city": "  "}).status_code == 400
    assert client.post("/api/weather/analyze", json={"city": "Baku", "activity": "skydiving"}).status_code == 400


def test_compare_cities_ranking_and_validation(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", fake_geocode)
    monkeypatch.setattr(weather_service, "fetch_weather", fake_fetch)

    res = client.post(
        "/api/weather/compare",
        json={"cities": ["London", "Istanbul", "Baku"], "activity": "travel"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["compared_count"] == 3
    assert data["summary"]["warmest_city"] == "Baku"
    assert data["summary"]["coolest_city"] == "London"
    assert data["summary"]["most_comfortable_city"] == "Baku"
    assert data["summary"]["temperature_spread_c"] == 11.0
    assert data["ranking"][0]["city"] == "Baku"
    assert data["ranking"][-1]["city"] == "London"

    assert client.post("/api/weather/compare", json={"cities": ["Baku"]}).status_code == 400
    assert client.post("/api/weather/compare", json={"cities": ["Baku", "baku"]}).status_code == 400
    assert client.post("/api/weather/compare", json={"cities": ["Baku", "Atlantis"]}).status_code == 404
    assert client.post("/api/weather/compare", json={"cities": ["Baku", "London"], "activity": "invalid"}).status_code == 400
