"""Tests for dispute filing, admin resolution, reliability penalties, and system health."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, login_token


def test_health_and_frontend_root(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["providers_indexed"] >= 8

    root = client.get("/")
    assert root.status_code == 200
    assert "ReliableServe" in root.text


def test_dispute_resolution_workflow_and_reliability_penalty(client: TestClient) -> None:
    cust_token = login_token(client, "customer@reliableserve.local")
    admin_token = login_token(client, "admin@reliableserve.local")

    # Seed data includes an open dispute against ClearLine Plumbing & Drain (carlos.pipe)
    disputes = client.get("/api/disputes", headers=auth_headers(admin_token)).json()
    open_dispute = next(d for d in disputes if d["status"] == "open")
    prov_before = client.get(f"/api/providers/{open_dispute['provider_id']}").json()

    # Non-admin cannot resolve dispute
    forbid = client.patch(
        f"/api/disputes/{open_dispute['id']}/resolve",
        headers=auth_headers(cust_token),
        json={
            "status": "resolved_customer",
            "refund_amount": 100.0,
            "resolution_notes": "Customer trying to self-resolve.",
        },
    )
    assert forbid.status_code == 403

    # Admin resolves in customer's favor -> refund issued and provider reliability drops
    resolved = client.patch(
        f"/api/disputes/{open_dispute['id']}/resolve",
        headers=auth_headers(admin_token),
        json={
            "status": "resolved_customer",
            "refund_amount": 161.0,
            "resolution_notes": "Unapproved drain-snaking surcharge refunded to customer.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved_customer"
    assert resolved.json()["refund_amount"] == 161.0

    prov_after = client.get(f"/api/providers/{open_dispute['provider_id']}").json()
    assert prov_after["disputes_upheld"] == prov_before["disputes_upheld"] + 1
    assert prov_after["reliability_score"] < prov_before["reliability_score"]

    # Re-resolving a finalized dispute must be rejected
    re_resolve = client.patch(
        f"/api/disputes/{open_dispute['id']}/resolve",
        headers=auth_headers(admin_token),
        json={
            "status": "dismissed",
            "refund_amount": 0.0,
            "resolution_notes": "Attempt to overwrite finalized dispute.",
        },
    )
    assert re_resolve.status_code == 400


def test_file_new_dispute_and_reject_duplicate(client: TestClient) -> None:
    cust2_token = login_token(client, "customer2@reliableserve.local")
    # customer2 has a completed booking with SoCo Mobile Auto Mechanics (devon.wrench)
    bookings = client.get("/api/bookings", headers=auth_headers(cust2_token)).json()
    target_bk = next(b for b in bookings if b["status"] == "completed" and not b["has_dispute"])

    opened = client.post(
        "/api/disputes",
        headers=auth_headers(cust2_token),
        json={
            "booking_id": target_bk["id"],
            "reason": "quality_issue",
            "claimed_overcharge": 45.0,
            "description": "Brake squeal returned within 24 hours due to missing anti-rattle clip.",
        },
    )
    assert opened.status_code == 201
    assert opened.json()["status"] == "open"

    dup = client.post(
        "/api/disputes",
        headers=auth_headers(cust2_token),
        json={
            "booking_id": target_bk["id"],
            "reason": "quality_issue",
            "claimed_overcharge": 45.0,
            "description": "Duplicate dispute submission attempt.",
        },
    )
    assert dup.status_code == 400
