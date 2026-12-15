"""Tests for booking state transitions, verified reviews, and reliability score recalculation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, login_token


def test_booking_lifecycle_and_review_recalculates_reliability(client: TestClient) -> None:
    cust_token = login_token(client, "customer@reliableserve.local")
    pro_token = login_token(client, "elena.spark@reliableserve.local")

    providers = client.get("/api/providers", params={"query": "NorthGrid"}).json()
    elena = providers[0]
    initial_reliability = elena["reliability_score"]
    initial_reviews = elena["total_reviews"]

    # 1. Customer creates booking request
    create_resp = client.post(
        "/api/bookings",
        headers=auth_headers(cust_token),
        json={
            "provider_id": elena["id"],
            "scope_tier": "standard",
            "urgency": "scheduled",
            "materials_estimate": 30.0,
            "address_zone": "Downtown",
            "issue_summary": "Install smart surge protector in main breaker box.",
        },
    )
    assert create_resp.status_code == 201
    booking = create_resp.json()
    assert booking["status"] == "requested"

    # Cannot review before completion
    early_review = client.post(
        f"/api/bookings/{booking['id']}/reviews",
        headers=auth_headers(cust_token),
        json={"rating": 5, "on_time": True, "price_matched_quote": True, "comment": "Too early"},
    )
    assert early_review.status_code == 400

    # Cannot complete before acceptance
    early_complete = client.patch(
        f"/api/bookings/{booking['id']}/status",
        headers=auth_headers(pro_token),
        json={"status": "completed", "final_price": 300.0},
    )
    assert early_complete.status_code == 400

    # 2. Provider accepts booking
    accept_resp = client.patch(
        f"/api/bookings/{booking['id']}/status",
        headers=auth_headers(pro_token),
        json={"status": "accepted"},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["status"] == "accepted"

    # 3. Provider completes booking
    complete_resp = client.patch(
        f"/api/bookings/{booking['id']}/status",
        headers=auth_headers(pro_token),
        json={"status": "completed", "final_price": booking["quoted_price"]},
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["status"] == "completed"

    # 4. Customer submits verified review (poor rating, late, overquote -> lowers reliability)
    rev_resp = client.post(
        f"/api/bookings/{booking['id']}/reviews",
        headers=auth_headers(cust_token),
        json={
            "rating": 2,
            "on_time": False,
            "price_matched_quote": False,
            "comment": "Arrived 90 minutes late and billed above quote.",
        },
    )
    assert rev_resp.status_code == 201
    assert rev_resp.json()["verified_booking"] is True

    # Duplicate review must fail
    dup_rev = client.post(
        f"/api/bookings/{booking['id']}/reviews",
        headers=auth_headers(cust_token),
        json={"rating": 5, "on_time": True, "price_matched_quote": True},
    )
    assert dup_rev.status_code == 400

    updated_elena = client.get(f"/api/providers/{elena['id']}").json()
    assert updated_elena["total_reviews"] == initial_reviews + 1
    assert updated_elena["completed_jobs"] >= 1
    assert updated_elena["reliability_score"] < initial_reliability


def test_non_owner_provider_cannot_accept_booking(client: TestClient) -> None:
    cust_token = login_token(client, "customer@reliableserve.local")
    other_pro_token = login_token(client, "provider@reliableserve.local")  # Marcus Vance

    elena = client.get("/api/providers", params={"query": "NorthGrid"}).json()[0]
    bk = client.post(
        "/api/bookings",
        headers=auth_headers(cust_token),
        json={
            "provider_id": elena["id"],
            "scope_tier": "diagnostic",
            "urgency": "scheduled",
            "address_zone": "Downtown",
            "issue_summary": "Diagnose flickering hallway circuit.",
        },
    ).json()

    forbidden = client.patch(
        f"/api/bookings/{bk['id']}/status",
        headers=auth_headers(other_pro_token),
        json={"status": "accepted"},
    )
    assert forbidden.status_code == 403
