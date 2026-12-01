"""Unit tests for the USGS collector (no network calls)."""
from datetime import UTC, datetime

import pytest

import usgs
from storage import build_object_path, to_ndjson
from usgs import USGS_MAX_EVENTS, build_params, fetch_events, to_records

RUN_TS = datetime(2026, 12, 1, 10, 4, 32, tzinfo=UTC)

# Minimal USGS-like payload (simplified values, same structure as the API)
SAMPLE_PAYLOAD = {
    "metadata": {"count": 1},
    "features": [
        {
            "id": "us7000kufc",
            "properties": {"mag": 6.8, "updated": 1770843382743, "status": "reviewed"},
            "geometry": {"type": "Point", "coordinates": [-8.4, 31.1, 19.0]},
        }
    ],
}


class FakeResponse:
    """Stand-in for requests.Response, so tests never hit the real API."""

    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self._payload


def test_build_params_backfill_has_no_updatedafter():
    params = build_params("2000-01-01")
    assert params["starttime"] == "2000-01-01"
    assert "updatedafter" not in params
    assert "endtime" not in params


def test_build_params_incremental_sets_updatedafter():
    params = build_params("2000-01-01", updated_after="2026-11-01")
    assert params["updatedafter"] == "2026-11-01"


def test_build_params_reads_bbox_from_config():
    params = build_params("2000-01-01")
    assert params["minlatitude"] < params["maxlatitude"]
    assert params["minlongitude"] < params["maxlongitude"]


def test_to_records_keeps_raw_feature_and_keys():
    records = to_records(SAMPLE_PAYLOAD, RUN_TS)
    assert len(records) == 1
    record = records[0]
    assert record["event_id"] == "us7000kufc"
    assert record["updated_ms"] == 1770843382743
    assert record["ingested_at"] == "2026-12-01T10:04:32+00:00"
    assert record["payload"] == SAMPLE_PAYLOAD["features"][0]


def test_build_object_path_is_hive_partitioned():
    path = build_object_path("seismic", "usgs", RUN_TS)
    assert path == "seismic/source=usgs/dt=2026-12-01/run_20261201T100432Z.ndjson"


def test_to_ndjson_writes_one_line_per_record():
    text = to_ndjson([{"a": 1}, {"a": 2}])
    assert text.splitlines() == ['{"a": 1}', '{"a": 2}']


def test_fetch_events_returns_payload(monkeypatch):
    monkeypatch.setattr(usgs.requests, "get", lambda *a, **k: FakeResponse(SAMPLE_PAYLOAD))
    assert fetch_events({}) == SAMPLE_PAYLOAD


def test_fetch_events_fails_when_usgs_limit_reached(monkeypatch):
    payload = {"metadata": {"count": USGS_MAX_EVENTS}, "features": []}
    monkeypatch.setattr(usgs.requests, "get", lambda *a, **k: FakeResponse(payload))
    with pytest.raises(ValueError):
        fetch_events({})