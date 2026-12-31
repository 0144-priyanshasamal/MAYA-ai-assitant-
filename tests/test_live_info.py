from fastapi.testclient import TestClient

import app as app_module
import live_info

client = TestClient(app_module.app)


def test_get_location_and_weather_endpoints(monkeypatch):
    live_info._LOCATION_CACHE = None
    live_info._WEATHER_CACHE.clear()

    def fake_get(url, timeout=10):
        class FakeResp:
            def __init__(self, status_code, payload):
                self.status_code = status_code
                self._payload = payload

            def json(self):
                return self._payload

        if "ipapi.co" in url:
            return FakeResp(429, {})
        if "ipwho.is" in url:
            return FakeResp(200, {
                "city": "Bhubaneswar",
                "region": "Odisha",
                "country": "India",
                "latitude": 20.2961,
                "longitude": 85.8245,
            })
        if "open-meteo.com" in url:
            return FakeResp(200, {
                "current": {
                    "temperature_2m": 26.5,
                    "relative_humidity_2m": 60,
                    "wind_speed_10m": 10.2,
                    "weather_code": 0,
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(live_info.requests, "get", fake_get)

    loc_res = client.get("/location")
    assert loc_res.status_code == 200
    assert "Bhubaneswar" in loc_res.json()["reply"]

    w_res = client.get("/weather")
    assert w_res.status_code == 200
    assert "26.5°C" in w_res.json()["reply"]
    assert "clear sky" in w_res.json()["reply"]


def test_get_news_endpoint(monkeypatch):
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Top Stories</title>
        <item><title>ISRO launches new satellite</title></item>
        <item><title>Python 3.14 preview released</title></item>
      </channel>
    </rss>"""

    class FakeResp:
        status_code = 200
        text = rss_xml

    monkeypatch.setattr(live_info.requests, "get", lambda url, timeout=10: FakeResp())

    res = client.get("/news?topic=tech")
    assert res.status_code == 200
    assert len(res.json()["headlines"]) == 2
    assert "ISRO launches new satellite" in res.json()["reply"]


def test_weather_falls_back_to_wttr_on_429(monkeypatch):
    live_info._LOCATION_CACHE = None
    live_info._WEATHER_CACHE.clear()

    def fake_get(url, headers=None, timeout=10):
        class FakeResp:
            def __init__(self, status_code, payload):
                self.status_code = status_code
                self._payload = payload

            def json(self):
                return self._payload

        if "geocoding-api.open-meteo.com" in url:
            return FakeResp(200, {"results": [{"name": "Delhi", "latitude": 28.6, "longitude": 77.2}]})
        if "api.open-meteo.com" in url:
            return FakeResp(429, {})
        if "wttr.in" in url:
            return FakeResp(200, {
                "current_condition": [{
                    "temp_C": "21",
                    "humidity": "50",
                    "windspeedKmph": "9",
                    "weatherDesc": [{"value": "Sunny"}],
                }]
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(live_info.requests, "get", fake_get)
    res = client.get("/weather?city=Delhi")
    assert res.status_code == 200
    assert "21°C" in res.json()["reply"]
    assert "sunny" in res.json()["reply"]

    coord_res = client.get("/weather?lat=20.29&lon=85.82&city=Bhubaneswar")
    assert coord_res.status_code == 200
    assert "Bhubaneswar" in coord_res.json()["reply"]
