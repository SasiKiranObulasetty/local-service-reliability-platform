"""Idempotent database seeding from data/seed_data.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.config import get_seed_data_path, should_auto_seed
from backend.models import Booking, Dispute, ProviderProfile, Review, User
from backend.services.auth_service import hash_password
from backend.services.pricing_service import compute_price_estimate
from backend.schemas import PriceEstimateRequest
from backend.services.reliability_service import recalculate_provider_metrics


def seed_if_empty(db: Session, force: bool = False) -> bool:
    """Populate initial demo users, providers, bookings, reviews, and disputes when DB is empty."""
    if not force and not should_auto_seed():
        return False

    if db.query(User).count() > 0:
        return False

    seed_path = get_seed_data_path()
    if not seed_path.exists():
        return False

    payload = json.loads(seed_path.read_text(encoding="utf-8"))
    demo_password = str(payload.get("demo_password", "DemoUser123!"))
    shared_pw_hash = hash_password(demo_password)

    users_by_email: dict[str, User] = {}
    for u_item in payload.get("users", []):
        user = User(
            email=u_item["email"].strip().lower(),
            full_name=u_item["full_name"],
            role=u_item["role"],
            password_hash=shared_pw_hash,
            city=u_item.get("city", "Austin"),
            zone=u_item.get("zone", "Downtown"),
            latitude=float(u_item["latitude"]),
            longitude=float(u_item["longitude"]),
        )
        db.add(user)
        db.flush()
        users_by_email[user.email] = user

    admin_user = next((u for u in users_by_email.values() if u.role == "admin"), None)
    now = datetime.now(timezone.utc)

    providers_by_email: dict[str, ProviderProfile] = {}
    for p_item in payload.get("providers", []):
        owner = users_by_email[p_item["user_email"].strip().lower()]
        is_verified = bool(p_item.get("verified", False))
        profile = ProviderProfile(
            user_id=owner.id,
            business_name=p_item["business_name"],
            category=p_item["category"],
            skills_json=json.dumps(p_item.get("skills", [])),
            bio=p_item.get("bio", ""),
            years_experience=int(p_item.get("years_experience", 1)),
            base_callout_fee=float(p_item["base_callout_fee"]),
            hourly_rate=float(p_item["hourly_rate"]),
            city=owner.city,
            zone=owner.zone,
            latitude=owner.latitude,
            longitude=owner.longitude,
            verified=is_verified,
            verification_status=p_item.get("verification_status", "verified" if is_verified else "pending"),
            license_number=p_item.get("license_number", ""),
            verification_notes=p_item.get("verification_notes", ""),
            verified_by=admin_user.id if is_verified and admin_user else None,
            verified_at=now if is_verified else None,
        )
        db.add(profile)
        db.flush()
        providers_by_email[owner.email] = profile

    for b_item in payload.get("bookings", []):
        cust = users_by_email[b_item["customer_email"].strip().lower()]
        prov = providers_by_email[b_item["provider_email"].strip().lower()]
        est = compute_price_estimate(
            db,
            PriceEstimateRequest(
                provider_id=prov.id,
                category=prov.category,  # type: ignore[arg-type]
                scope_tier=b_item.get("scope_tier", "standard"),
                urgency=b_item.get("urgency", "scheduled"),
                estimated_hours=b_item.get("estimated_hours"),
                materials_estimate=float(b_item.get("materials_estimate", 0.0)),
                customer_latitude=float(b_item["customer_latitude"]),
                customer_longitude=float(b_item["customer_longitude"]),
                customer_zone=b_item.get("address_zone"),
            ),
        )
        status_val = b_item.get("status", "requested")
        booking = Booking(
            customer_id=cust.id,
            provider_id=prov.id,
            service_category=b_item.get("service_category", prov.category),
            scope_tier=b_item.get("scope_tier", "standard"),
            urgency=b_item.get("urgency", "scheduled"),
            estimated_hours=est.estimated_hours,
            materials_estimate=est.materials_estimate,
            estimated_min_price=est.min_estimate,
            estimated_max_price=est.max_estimate,
            quoted_price=float(b_item.get("quoted_price", est.recommended_quote)),
            final_price=b_item.get("final_price"),
            address_zone=b_item.get("address_zone", cust.zone),
            customer_latitude=float(b_item["customer_latitude"]),
            customer_longitude=float(b_item["customer_longitude"]),
            issue_summary=b_item["issue_summary"],
            status=status_val,
            accepted_at=now if status_val in {"accepted", "completed"} else None,
            completed_at=now if status_val == "completed" else None,
        )
        db.add(booking)
        db.flush()

        rev_item = b_item.get("review")
        if rev_item:
            db.add(
                Review(
                    booking_id=booking.id,
                    customer_id=cust.id,
                    provider_id=prov.id,
                    rating=int(rev_item["rating"]),
                    on_time=bool(rev_item.get("on_time", True)),
                    price_matched_quote=bool(rev_item.get("price_matched_quote", True)),
                    comment=rev_item.get("comment", ""),
                    verified_booking=True,
                )
            )

        disp_item = b_item.get("dispute")
        if disp_item:
            db.add(
                Dispute(
                    booking_id=booking.id,
                    opened_by=cust.id,
                    provider_id=prov.id,
                    reason=disp_item["reason"],
                    description=disp_item["description"],
                    claimed_overcharge=float(disp_item.get("claimed_overcharge", 0.0)),
                    status=disp_item.get("status", "open"),
                )
            )

    db.commit()

    for prov in providers_by_email.values():
        recalculate_provider_metrics(db, prov.id)

    return True
