"""Tests for authentication, RBAC, and admin-enforced verified badge controls."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, login_token


def test_register_login_and_invalid_auth(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "new.customer@example.com",
            "full_name": "Taylor Morgan",
            "password": "StrongPassword1!",
            "role": "customer",
            "zone": "Westlake",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    me = client.get("/api/auth/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["email"] == "new.customer@example.com"
    assert me.json()["role"] == "customer"

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "new.customer@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    bad_token = client.get("/api/auth/me", headers=auth_headers("not.a.valid.jwt"))
    assert bad_token.status_code == 401


def test_verified_badge_enforcement_blocks_non_admins_and_self_verify(client: TestClient) -> None:
    # Register a new provider and create a profile; must start unverified
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "fresh.pro@example.com",
            "full_name": "Alex Chen",
            "password": "ProPassword123!",
            "role": "provider",
            "zone": "Downtown",
        },
    )
    assert reg.status_code == 201
    pro_token = reg.json()["access_token"]

    prof_resp = client.post(
        "/api/providers/profile",
        headers=auth_headers(pro_token),
        json={
            "business_name": "Chen Precision Electric",
            "category": "electrician",
            "skills": ["Rewiring", "Panel Diagnostics"],
            "bio": "Licensed residential electrician.",
            "years_experience": 6,
            "base_callout_fee": 70.0,
            "hourly_rate": 100.0,
            "zone": "Downtown",
            "license_number": "TX-EL-99201",
        },
    )
    assert prof_resp.status_code == 200
    prof = prof_resp.json()
    assert prof["verified"] is False
    assert prof["verification_status"] == "pending"

    # Provider cannot call admin verify endpoint (403)
    forbid_pro = client.patch(
        f"/api/admin/providers/{prof['id']}/verify",
        headers=auth_headers(pro_token),
        json={"decision": "verified", "verification_notes": "Self-approve attempt"},
    )
    assert forbid_pro.status_code == 403

    # Customer cannot call admin verify endpoint (403)
    cust_token = login_token(client, "customer@reliableserve.local")
    forbid_cust = client.patch(
        f"/api/admin/providers/{prof['id']}/verify",
        headers=auth_headers(cust_token),
        json={"decision": "verified", "verification_notes": "Customer attempt"},
    )
    assert forbid_cust.status_code == 403

    # Admin approves verification -> verified=True and excluded->included in verified_only search
    admin_token = login_token(client, "admin@reliableserve.local")
    approve = client.patch(
        f"/api/admin/providers/{prof['id']}/verify",
        headers=auth_headers(admin_token),
        json={"decision": "verified", "verification_notes": "Verified TX-EL-99201"},
    )
    assert approve.status_code == 200
    assert approve.json()["verified"] is True
    assert approve.json()["verification_status"] == "verified"

    # Updating license number automatically revokes verified badge until re-verified
    update_lic = client.post(
        "/api/providers/profile",
        headers=auth_headers(pro_token),
        json={
            "business_name": "Chen Precision Electric",
            "category": "electrician",
            "skills": ["Rewiring", "Panel Diagnostics"],
            "bio": "Updated license.",
            "years_experience": 6,
            "base_callout_fee": 70.0,
            "hourly_rate": 100.0,
            "zone": "Downtown",
            "license_number": "TX-EL-99202-NEW",
        },
    )
    assert update_lic.status_code == 200
    assert update_lic.json()["verified"] is False
    assert update_lic.json()["verification_status"] == "pending"
