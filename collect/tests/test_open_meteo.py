"""Unit tests for the Open-Meteo collector (no network calls)."""
from datetime import UTC, date, datetime

import pytest

import open_meteo
from open_meteo import build_params, fetch_window, settings, to_records, year_windows

RUN_TS = datetime(2026, 12, 1, 10, 4, 32, tzinfo=UTC)


def make_location(daily: dict) -> dict:
    """One Open-Meteo location object (simplified, same structure as the API)."""
    return {"latitude": 31.6, "longitude": -7.98, "daily": daily}


def all_points_payload(daily: dict) -> list[dict]:
    """The API returns one location object per requested point, in order."""
    return [make_location(daily) for _ in settings()["points"]]


class FakeResponse:
    """Stand-in for requests.Response, so tests never hit the real API."""

    def __init__(self, payload, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def test_build_params_sends_every_point_in_one_call():
    params = build_params(date(2024, 1, 1), date(2024, 1, 31))
    n_points = len(settings()["points"])
    assert len(params["latitude"].split(",")) == n_points
    assert len(params["longitude"].split(",")) == n_points
    assert params["start_date"] == "2024-01-01"


def test_to_records_pivots_columns_into_rows():
    daily = {
        "time": ["2024-01-01", "2024-01-02"],
        "precipitation_sum": [0.0, 1.2],
        "temperature_2m_max": [18.5, 17.0],
        "et0_fao_evapotranspiration": [2.1, 1.9],
    }
    records = to_records(all_points_payload(daily), RUN_TS)
    assert len(records) == 2 * len(settings()["points"])
    first = records[0]
    assert first["point_code"] == settings()["points"][0]["code"]
    assert first["obs_date"] == "2024-01-01"
    assert first["precipitation_sum"] == 0.0
    assert first["ingested_at"] == "2026-12-01T10:04:32+00:00"


def test_to_records_skips_days_without_any_value():
    daily = {
        "time": ["2024-01-01", "2024-01-02"],
        "precipitation_sum": [0.5, None],
        "temperature_2m_max": [18.5, None],
        "et0_fao_evapotranspiration": [2.1, None],
    }
    records = to_records(all_points_payload(daily), RUN_TS)
    assert {r["obs_date"] for r in records} == {"2024-01-01"}


def test_to_records_fails_if_point_count_mismatch():
    daily = {"time": [], "precipitation_sum": [], "temperature_2m_max": [],
             "et0_fao_evapotranspiration": []}
    with pytest.raises(ValueError):
        to_records([make_location(daily)], RUN_TS)  # 1 location for 12 points


def test_year_windows_split_on_calendar_years():
    windows = year_windows(date(2024, 11, 1), date(2026, 2, 15))
    assert windows == [
        (date(2024, 11, 1), date(2024, 12, 31)),
        (date(2025, 1, 1), date(2025, 12, 31)),
        (date(2026, 1, 1), date(2026, 2, 15)),
    ]


def test_fetch_window_retries_after_rate_limit(monkeypatch):
    responses = iter([FakeResponse(None, 429), FakeResponse([make_location({})])])
    monkeypatch.setattr(open_meteo.requests, "get", lambda *a, **k: next(responses))
    monkeypatch.setattr(open_meteo.time, "sleep", lambda seconds: None)
    assert fetch_window({}) == [make_location({})]


def test_fetch_window_fails_fast_on_client_error(monkeypatch):
    monkeypatch.setattr(open_meteo.requests, "get", lambda *a, **k: FakeResponse(None, 400))
    with pytest.raises(RuntimeError):
        fetch_window({})