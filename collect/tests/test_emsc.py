"""Unit tests for the EMSC collector (no network calls)."""
from datetime import UTC, datetime

import pytest

import emsc
from emsc import EMPTY_PAYLOAD, build_params, fetch_events, to_records

RUN_TS = datetime(2026, 12, 1, 10, 4, 32, tzinfo=UTC)

# Minimal EMSC-like payload (simplified values, same structure as the API)
SAMPLE_PAYLOAD = {
    "metadata": {"count": 1},
    "features": [
        {
            "id": "20230908_0000250",
            "properties": {"mag": 6.8, "lastupdate": "2023-09-10T08:00:00.0Z"},
            "geometry": {"type": "Point", "coordinates": [-8.4, 31.1, -26.0]},
        }
    ],
}


class FakeResponse:
    """Stand-in for requests.Response, so tests never hit the real API."""

    def __init__(self, payload: dict | None, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        if self._payload is None:
            raise ValueError("no JSON body")
        return self._payload


def test_build_params_sends_limit_from_config():
    params = build_params("2000-01-01")
    assert params["format"] == "json"
    assert params["limit"] > 0
    assert "updatedafter" not in params


def test_build_params_incremental_sets_updatedafter():
    params = build_params("2000-01-01", updated_after="2026-11-01")
    assert params["updatedafter"] == "2026-11-01"


def test_fetch_events_handles_204_no_content(monkeypatch):
    monkeypatch.setattr(emsc.requests, "get", lambda *a, **k: FakeResponse(None, status_code=204))
    assert fetch_events({"limit": 20000}) == EMPTY_PAYLOAD


def test_fetch_events_fails_when_limit_reached(monkeypatch):
    payload = {"metadata": {"count": 2}, "features": [{}, {}]}
    monkeypatch.setattr(emsc.requests, "get", lambda *a, **k: FakeResponse(payload))
    with pytest.raises(ValueError):
        fetch_events({"limit": 2})


def test_to_records_keeps_raw_feature_and_last_update():
    records = to_records(SAMPLE_PAYLOAD, RUN_TS)
    assert len(records) == 1
    record = records[0]
    assert record["event_id"] == "20230908_0000250"
    assert record["last_update"] == "2023-09-10T08:00:00.0Z"
    assert record["ingested_at"] == "2026-12-01T10:04:32+00:00"
    assert record["payload"] == SAMPLE_PAYLOAD["features"][0]


def test_run_without_events_writes_nothing(monkeypatch):
    monkeypatch.setattr(emsc, "fetch_events", lambda params: EMPTY_PAYLOAD)
    summary = emsc.run(updated_after="2026-11-01", run_ts=RUN_TS)
    assert summary["events"] == 0
    assert summary["file"] is None