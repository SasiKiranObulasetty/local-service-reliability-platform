"""Booking lifecycle management (requested -> accepted -> completed) and verified reviews."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.models import Booking, ProviderProfile, Review, User
from backend.schemas import (
    BookingCreateRequest,
    BookingOut,
    BookingStatusUpdateRequest,
    PriceEstimateRequest,
    ReviewCreateRequest,
    ReviewOut,
)
from backend.services.geo_service import resolve_coordinates
from backend.services.pricing_service import compute_price_estimate
from backend.services.reliability_service import recalculate_provider_metrics


def to_booking_out(booking: Booking) -> BookingOut:
    return BookingOut(
        id=booking.id,
        customer_id=booking.customer_id,
        customer_name=booking.customer.full_name if booking.customer else "Customer",
        provider_id=booking.provider_id,
        provider_business_name=booking.provider.business_name if booking.provider else "Provider",
        provider_verified=bool(booking.provider.verified) if booking.provider else False,
        service_category=booking.service_category,
        scope_tier=booking.scope_tier,
        urgency=booking.urgency,
        estimated_hours=booking.estimated_hours,
        materials_estimate=round(booking.materials_estimate, 2),
        estimated_min_price=round(booking.estimated_min_price, 2),
        estimated_max_price=round(booking.estimated_max_price, 2),
        quoted_price=round(booking.quoted_price, 2),
        final_price=round(booking.final_price, 2) if booking.final_price is not None else None,
        address_zone=booking.address_zone,
        customer_latitude=booking.customer_latitude,
        customer_longitude=booking.customer_longitude,
        issue_summary=booking.issue_summary,
        status=booking.status,
        created_at=booking.created_at,
        accepted_at=booking.accepted_at,
        completed_at=booking.completed_at,
        has_review=booking.review is not None,
        has_dispute=booking.dispute is not None,
    )


def list_bookings_for_user(db: Session, current_user: User) -> list[BookingOut]:
    q = db.query(Booking)
    if current_user.role == "customer":
        q = q.filter(Booking.customer_id == current_user.id)
    elif current_user.role == "provider":
        provider = db.query(ProviderProfile).filter(ProviderProfile.user_id == current_user.id).first()
        if not provider:
            return []
        q = q.filter(Booking.provider_id == provider.id)
    elif current_user.role == "admin":
        pass
    else:
        return []

    bookings = q.order_by(Booking.created_at.desc(), Booking.id.desc()).all()
    return [to_booking_out(b) for b in bookings]


def create_booking(db: Session, current_user: User, req: BookingCreateRequest) -> BookingOut:
    if current_user.role not in {"customer", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customer accounts can submit service booking requests",
        )

    provider = db.query(ProviderProfile).filter(ProviderProfile.id == req.provider_id).first()
    if not provider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")

    cust_lat, cust_lon = resolve_coordinates(
        req.address_zone,
        req.customer_latitude,
        req.customer_longitude,
        fallback_lat=current_user.latitude,
        fallback_lon=current_user.longitude,
    )

    estimate = compute_price_estimate(
        db,
        PriceEstimateRequest(
            provider_id=provider.id,
            category=provider.category,  # type: ignore[arg-type]
            scope_tier=req.scope_tier,
            urgency=req.urgency,
            estimated_hours=req.estimated_hours,
            materials_estimate=req.materials_estimate,
            customer_latitude=cust_lat,
            customer_longitude=cust_lon,
            customer_zone=req.address_zone,
        ),
    )

    booking = Booking(
        customer_id=current_user.id,
        provider_id=provider.id,
        service_category=provider.category,
        scope_tier=req.scope_tier,
        urgency=req.urgency,
        estimated_hours=estimate.estimated_hours,
        materials_estimate=estimate.materials_estimate,
        estimated_min_price=estimate.min_estimate,
        estimated_max_price=estimate.max_estimate,
        quoted_price=estimate.recommended_quote,
        address_zone=req.address_zone.strip(),
        customer_latitude=cust_lat,
        customer_longitude=cust_lon,
        issue_summary=req.issue_summary.strip(),
        status="requested",
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return to_booking_out(booking)


def update_booking_status(
    db: Session,
    current_user: User,
    booking_id: int,
    req: BookingStatusUpdateRequest,
) -> BookingOut:
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    provider = db.query(ProviderProfile).filter(ProviderProfile.id == booking.provider_id).first()
    is_provider_owner = provider is not None and provider.user_id == current_user.id
    is_customer_owner = booking.customer_id == current_user.id
    is_admin = current_user.role == "admin"

    if booking.status in {"completed", "cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Booking is already in terminal state '{booking.status}'",
        )

    now = datetime.now(timezone.utc)

    if req.status == "accepted":
        if not (is_provider_owner or is_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the assigned provider can accept a booking request",
            )
        if booking.status != "requested":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot accept booking from status '{booking.status}'",
            )
        booking.status = "accepted"
        booking.accepted_at = now

    elif req.status == "completed":
        if not (is_provider_owner or is_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the assigned provider or admin can mark a booking completed",
            )
        if booking.status != "accepted":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Booking must be accepted before it can be completed",
            )
        booking.status = "completed"
        booking.completed_at = now
        booking.final_price = round(req.final_price, 2) if req.final_price is not None else booking.quoted_price

    elif req.status == "cancelled":
        if not (is_customer_owner or is_provider_owner or is_admin):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to cancel this booking",
            )
        booking.status = "cancelled"

    db.add(booking)
    db.commit()
    db.refresh(booking)

    if booking.status == "completed":
        recalculate_provider_metrics(db, booking.provider_id)
        db.refresh(booking)

    return to_booking_out(booking)


def create_verified_review(
    db: Session,
    current_user: User,
    booking_id: int,
    req: ReviewCreateRequest,
) -> ReviewOut:
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if booking.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the customer who booked this service can submit a verified review",
        )

    if booking.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verified reviews can only be submitted after booking completion",
        )

    existing = db.query(Review).filter(Review.booking_id == booking.id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A verified review has already been submitted for this booking",
        )

    review = Review(
        booking_id=booking.id,
        customer_id=current_user.id,
        provider_id=booking.provider_id,
        rating=req.rating,
        on_time=req.on_time,
        price_matched_quote=req.price_matched_quote,
        comment=req.comment.strip(),
        verified_booking=True,
    )
    db.add(review)
    db.commit()
    db.refresh(review)

    recalculate_provider_metrics(db, booking.provider_id)
    return ReviewOut(
        id=review.id,
        booking_id=review.booking_id,
        customer_id=review.customer_id,
        customer_name=current_user.full_name,
        provider_id=review.provider_id,
        rating=review.rating,
        on_time=review.on_time,
        price_matched_quote=review.price_matched_quote,
        comment=review.comment,
        verified_booking=review.verified_booking,
        created_at=review.created_at,
    )
