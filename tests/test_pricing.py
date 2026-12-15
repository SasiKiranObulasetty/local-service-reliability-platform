"""Tests for dynamic price estimation logic and edge cases."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_price_estimate_provider_scheduled_within_free_zone(client: TestClient) -> None:
    providers = client.get("/api/providers", params={"query": "Vance Master"}).json()
    vance = providers[0]
    # Vance: base_callout_fee=75, hourly_rate=115, zone=Downtown
    resp = client.post(
        "/api/estimate",
        json={
            "provider_id": vance["id"],
            "category": "electrician",
            "scope_tier": "standard",  # 2.0h
            "urgency": "scheduled",    # 1.0x
            "materials_estimate": 50.0,
            "customer_zone": "Downtown",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["base_callout_fee"] == 75.0
    assert data["labor_subtotal"] == 230.0
    assert data["urgency_surcharge"] == 0.0
    assert data["travel_surcharge"] == 0.0
    assert data["recommended_quote"] == 355.0
    assert data["min_estimate"] <= data["recommended_quote"] <= data["max_estimate"]


def test_price_estimate_emergency_and_long_distance_surcharge(client: TestClient) -> None:
    providers = client.get("/api/providers", params={"query": "Vance Master"}).json()
    vance = providers[0]
    # Downtown -> Round Rock is > 10km so travel surcharge must be positive, emergency is 1.6x
    resp = client.post(
        "/api/estimate",
        json={
            "provider_id": vance["id"],
            "category": "electrician",
            "scope_tier": "complex",  # 4.0h
            "urgency": "emergency",   # 1.6x
            "materials_estimate": 100.0,
            "customer_zone": "Round Rock",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["distance_km"] > 10.0
    assert data["travel_surcharge"] > 0.0
    assert data["urgency_multiplier"] == 1.6
    # (75 + 4*115) = 535 * 0.6 = 321 urgency surcharge
    assert data["urgency_surcharge"] == 321.0
    assert data["recommended_quote"] == round(535.0 + 321.0 + data["travel_surcharge"] + 100.0, 2)


def test_price_estimate_category_baseline_and_custom_hours(client: TestClient) -> None:
    resp = client.post(
        "/api/estimate",
        json={
            "category": "hvac",
            "scope_tier": "diagnostic",
            "urgency": "same_day",
            "estimated_hours": 1.5,
            "materials_estimate": 0.0,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider_id"] is None
    assert data["estimated_hours"] == 1.5
    assert data["urgency_multiplier"] == 1.25
    assert data["recommended_quote"] > 0


def test_price_estimate_rejects_invalid_inputs_and_unknown_provider(client: TestClient) -> None:
    bad_hours = client.post(
        "/api/estimate",
        json={"category": "plumber", "scope_tier": "standard", "urgency": "scheduled", "estimated_hours": -2},
    )
    assert bad_hours.status_code == 422

    missing_provider = client.post(
        "/api/estimate",
        json={"provider_id": 99999, "category": "plumber", "scope_tier": "standard", "urgency": "scheduled"},
    )
    assert missing_provider.status_code == 404
