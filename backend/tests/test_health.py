"""Tests for the FastAPI foundation and seed data."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "specpath-api"}


def test_seed_tracks_data_is_valid_and_complete() -> None:
    seed_path = Path(__file__).resolve().parent.parent / "app" / "data" / "seed_tracks.json"
    data = json.loads(seed_path.read_text(encoding="utf-8"))

    assert len(data["interests"]) == 6
    assert len(data["tracks"]) == 6
    assert len(data["initialFacts"]) == 6

    resource_count = sum(
        len(step["resources"])
        for track in data["tracks"]
        for step in track["roadmap"]
    )
    assert resource_count == 23
