"""Tests for Haversine geospatial calculations and provider discovery filtering/ranking."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.services.geo_service import haversine_km


def test_haversine_distance_accuracy() -> None:
    # Austin Downtown (30.2672, -97.7431) to Round Rock (30.5083, -97.6789) is ~27.5 km
    dist = haversine_km(30.2672, -97.7431, 30.5083, -97.6789)
    assert 26.5 <= dist <= 28.5
    assert haversine_km(30.2672, -97.7431, 30.2672, -97.7431) == 0.0


def test_provider_distance_sorting_from_south_congress(client: TestClient) -> None:
    resp = client.get("/api/providers", params={"zone": "South Congress", "sort_by": "distance"})
    assert resp.status_code == 200
    providers = resp.json()
    assert len(providers) >= 6

    distances = [p["distance_km"] for p in providers]
    assert all(d is not None for d in distances)
    assert distances == sorted(distances)
    # Closest provider to South Congress in seed data is Devon Brooks (SoCo Mobile Auto Mechanics)
    assert providers[0]["business_name"] == "SoCo Mobile Auto Mechanics"


def test_provider_category_and_verified_only_filter(client: TestClient) -> None:
    all_plumbers = client.get("/api/providers", params={"category": "plumber"}).json()
    verified_plumbers = client.get(
        "/api/providers", params={"category": "plumber", "verified_only": "true"}
    ).json()

    assert len(all_plumbers) == 2
    assert len(verified_plumbers) == 1
    assert verified_plumbers[0]["verified"] is True
    assert verified_plumbers[0]["business_name"] == "ClearLine Plumbing & Drain"


def test_provider_max_distance_and_skill_query_filter(client: TestClient) -> None:
    resp = client.get(
        "/api/providers",
        params={"zone": "Downtown", "max_distance_km": 10.0, "query": "EV Charger"},
    )
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["business_name"] == "Vance Master Electrical"
    assert items[0]["distance_km"] <= 10.0
