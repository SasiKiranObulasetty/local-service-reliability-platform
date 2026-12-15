"""Provider discovery, Haversine ranking, profile management, and admin verification enforcement."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.models import ProviderProfile, Review, User
from backend.schemas import (
    AdminVerifyProviderRequest,
    ProviderDetailOut,
    ProviderProfileUpsert,
    ProviderSummaryOut,
    ReviewOut,
)
from backend.services.geo_service import haversine_km, resolve_coordinates
from backend.services.reliability_service import recalculate_provider_metrics


def _parse_skills(skills_json: str) -> list[str]:
    try:
        parsed = json.loads(skills_json)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except (json.JSONDecodeError, TypeError):
        pass
    return []


def to_provider_summary(provider: ProviderProfile, distance_km: float | None = None) -> ProviderSummaryOut:
    return ProviderSummaryOut(
        id=provider.id,
        user_id=provider.user_id,
        provider_name=provider.user.full_name if provider.user else provider.business_name,
        business_name=provider.business_name,
        category=provider.category,
        skills=_parse_skills(provider.skills_json),
        bio=provider.bio,
        years_experience=provider.years_experience,
        base_callout_fee=round(provider.base_callout_fee, 2),
        hourly_rate=round(provider.hourly_rate, 2),
        city=provider.city,
        zone=provider.zone,
        latitude=provider.latitude,
        longitude=provider.longitude,
        distance_km=distance_km,
        verified=provider.verified,
        verification_status=provider.verification_status,
        license_number=provider.license_number,
        verification_notes=provider.verification_notes,
        verified_at=provider.verified_at,
        avg_rating=round(provider.avg_rating, 2),
        weighted_rating=round(provider.weighted_rating, 2),
        reliability_score=round(provider.reliability_score, 1),
        total_reviews=provider.total_reviews,
        completed_jobs=provider.completed_jobs,
        disputes_total=provider.disputes_total,
        disputes_upheld=provider.disputes_upheld,
    )


def search_providers(
    db: Session,
    *,
    category: str | None = None,
    zone: str | None = None,
    city: str | None = None,
    verified_only: bool = False,
    min_reliability: float | None = None,
    max_callout: float | None = None,
    max_distance_km: float | None = None,
    query: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    sort_by: str = "distance",
) -> list[ProviderSummaryOut]:
    """Filter and rank providers using Haversine distance or reliability/rating/price."""
    q = db.query(ProviderProfile)
    if category:
        q = q.filter(ProviderProfile.category == category.strip().lower())
    if city:
        q = q.filter(ProviderProfile.city.ilike(f"%{city.strip()}%"))
    if verified_only:
        q = q.filter(ProviderProfile.verified.is_(True), ProviderProfile.verification_status == "verified")
    if min_reliability is not None:
        q = q.filter(ProviderProfile.reliability_score >= min_reliability)
    if max_callout is not None:
        q = q.filter(ProviderProfile.base_callout_fee <= max_callout)

    providers = q.all()

    ref_lat: float | None = None
    ref_lon: float | None = None
    if latitude is not None and longitude is not None:
        ref_lat, ref_lon = float(latitude), float(longitude)
    elif zone:
        ref_lat, ref_lon = resolve_coordinates(zone, None, None)

    search_term = query.strip().lower() if query else None
    results: list[ProviderSummaryOut] = []
    for p in providers:
        if search_term:
            haystack = " ".join(
                [
                    p.business_name,
                    p.user.full_name if p.user else "",
                    p.category,
                    p.zone,
                    p.bio,
                    " ".join(_parse_skills(p.skills_json)),
                ]
            ).lower()
            if search_term not in haystack:
                continue

        dist: float | None = None
        if ref_lat is not None and ref_lon is not None:
            dist = haversine_km(ref_lat, ref_lon, p.latitude, p.longitude)
            if max_distance_km is not None and dist > max_distance_km:
                continue

        results.append(to_provider_summary(p, distance_km=dist))

    if sort_by == "distance":
        # If reference coordinates exist, sort closest first, breaking ties by reliability & verified status
        if ref_lat is not None and ref_lon is not None:
            results.sort(
                key=lambda item: (
                    item.distance_km if item.distance_km is not None else 1e9,
                    not item.verified,
                    -item.reliability_score,
                )
            )
        else:
            results.sort(key=lambda item: (not item.verified, -item.reliability_score, item.base_callout_fee))
    elif sort_by == "reliability":
        results.sort(key=lambda item: (-item.reliability_score, not item.verified, item.distance_km or 0.0))
    elif sort_by == "rating":
        results.sort(key=lambda item: (-item.weighted_rating, -item.total_reviews, -item.reliability_score))
    elif sort_by == "price":
        results.sort(key=lambda item: (item.base_callout_fee, item.hourly_rate, -item.reliability_score))
    else:
        results.sort(key=lambda item: (-item.reliability_score, item.distance_km or 0.0))

    return results


def get_provider_detail(
    db: Session,
    provider_id: int,
    latitude: float | None = None,
    longitude: float | None = None,
    zone: str | None = None,
) -> ProviderDetailOut:
    provider = db.query(ProviderProfile).filter(ProviderProfile.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")

    dist: float | None = None
    if latitude is not None and longitude is not None:
        dist = haversine_km(latitude, longitude, provider.latitude, provider.longitude)
    elif zone:
        ref_lat, ref_lon = resolve_coordinates(zone, None, None)
        dist = haversine_km(ref_lat, ref_lon, provider.latitude, provider.longitude)

    summary = to_provider_summary(provider, distance_km=dist)
    reviews = (
        db.query(Review)
        .filter(Review.provider_id == provider.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    review_items = [
        ReviewOut(
            id=r.id,
            booking_id=r.booking_id,
            customer_id=r.customer_id,
            customer_name=r.customer.full_name if r.customer else "Verified Customer",
            provider_id=r.provider_id,
            rating=r.rating,
            on_time=r.on_time,
            price_matched_quote=r.price_matched_quote,
            comment=r.comment,
            verified_booking=r.verified_booking,
            created_at=r.created_at,
        )
        for r in reviews
    ]
    return ProviderDetailOut(**summary.model_dump(), reviews=review_items)


def upsert_provider_profile(db: Session, current_user: User, req: ProviderProfileUpsert) -> ProviderSummaryOut:
    """Create or update a provider's profile; verified badge status can ONLY be set by admins."""
    if current_user.role != "provider":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only provider accounts can manage a service provider profile",
        )

    lat, lon = resolve_coordinates(req.zone, req.latitude, req.longitude, current_user.latitude, current_user.longitude)
    cleaned_skills = [s.strip() for s in req.skills if s.strip()]

    profile = db.query(ProviderProfile).filter(ProviderProfile.user_id == current_user.id).first()
    if profile is None:
        profile = ProviderProfile(
            user_id=current_user.id,
            business_name=req.business_name.strip(),
            category=req.category,
            skills_json=json.dumps(cleaned_skills),
            bio=req.bio.strip(),
            years_experience=req.years_experience,
            base_callout_fee=round(req.base_callout_fee, 2),
            hourly_rate=round(req.hourly_rate, 2),
            city=req.city.strip(),
            zone=req.zone.strip(),
            latitude=lat,
            longitude=lon,
            license_number=req.license_number.strip(),
            verified=False,
            verification_status="pending",
            verification_notes="Submitted for admin credential verification.",
        )
        db.add(profile)
    else:
        license_changed = profile.license_number != req.license_number.strip()
        profile.business_name = req.business_name.strip()
        profile.category = req.category
        profile.skills_json = json.dumps(cleaned_skills)
        profile.bio = req.bio.strip()
        profile.years_experience = req.years_experience
        profile.base_callout_fee = round(req.base_callout_fee, 2)
        profile.hourly_rate = round(req.hourly_rate, 2)
        profile.city = req.city.strip()
        profile.zone = req.zone.strip()
        profile.latitude = lat
        profile.longitude = lon
        profile.license_number = req.license_number.strip()
        if license_changed:
            # Changing license details revokes badge until admin re-verifies
            profile.verified = False
            profile.verification_status = "pending"
            profile.verified_at = None
            profile.verified_by = None
            profile.verification_notes = "License updated; pending admin re-verification."

    db.commit()
    db.refresh(profile)
    recalculate_provider_metrics(db, profile.id)
    db.refresh(profile)
    return to_provider_summary(profile)


def list_verification_queue(db: Session, status_filter: str | None = None) -> list[ProviderSummaryOut]:
    q = db.query(ProviderProfile)
    if status_filter:
        q = q.filter(ProviderProfile.verification_status == status_filter)
    providers = q.order_by(ProviderProfile.created_at.desc()).all()
    return [to_provider_summary(p) for p in providers]


def verify_provider_badge(
    db: Session,
    admin_user: User,
    provider_id: int,
    req: AdminVerifyProviderRequest,
) -> ProviderSummaryOut:
    """Enforce admin-only verification decisions and recalculate provider reliability."""
    if admin_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can approve or revoke verified badges",
        )

    provider = db.query(ProviderProfile).filter(ProviderProfile.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider profile not found")

    if req.decision == "verified":
        if not provider.license_number or len(provider.license_number.strip()) < 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot verify provider without a valid license number",
            )
        provider.verified = True
        provider.verification_status = "verified"
        provider.verified_by = admin_user.id
        provider.verified_at = datetime.now(timezone.utc)
    elif req.decision == "rejected":
        provider.verified = False
        provider.verification_status = "rejected"
        provider.verified_by = admin_user.id
        provider.verified_at = None
    else:
        provider.verified = False
        provider.verification_status = "pending"
        provider.verified_by = None
        provider.verified_at = None

    provider.verification_notes = req.verification_notes.strip() or f"Status updated to {req.decision} by admin."
    db.add(provider)
    db.commit()
    db.refresh(provider)

    recalculate_provider_metrics(db, provider.id)
    db.refresh(provider)
    return to_provider_summary(provider)
