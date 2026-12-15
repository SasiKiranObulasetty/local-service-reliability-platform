"""Dispute filing and admin resolution workflow with reliability impact."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.models import Booking, Dispute, ProviderProfile, User
from backend.schemas import DisputeCreateRequest, DisputeOut, DisputeResolveRequest
from backend.services.reliability_service import recalculate_provider_metrics


def to_dispute_out(dispute: Dispute) -> DisputeOut:
    return DisputeOut(
        id=dispute.id,
        booking_id=dispute.booking_id,
        opened_by=dispute.opened_by,
        customer_name=dispute.opener.full_name if dispute.opener else "Customer",
        provider_id=dispute.provider_id,
        provider_business_name=dispute.provider.business_name if dispute.provider else "Provider",
        reason=dispute.reason,
        description=dispute.description,
        claimed_overcharge=round(dispute.claimed_overcharge, 2),
        status=dispute.status,
        resolution_notes=dispute.resolution_notes,
        refund_amount=round(dispute.refund_amount, 2),
        resolved_by=dispute.resolved_by,
        created_at=dispute.created_at,
        resolved_at=dispute.resolved_at,
        booking_quoted_price=round(dispute.booking.quoted_price, 2) if dispute.booking else 0.0,
        booking_final_price=(
            round(dispute.booking.final_price, 2)
            if dispute.booking and dispute.booking.final_price is not None
            else None
        ),
    )


def list_disputes_for_user(db: Session, current_user: User) -> list[DisputeOut]:
    q = db.query(Dispute)
    if current_user.role == "customer":
        q = q.filter(Dispute.opened_by == current_user.id)
    elif current_user.role == "provider":
        provider = db.query(ProviderProfile).filter(ProviderProfile.user_id == current_user.id).first()
        if not provider:
            return []
        q = q.filter(Dispute.provider_id == provider.id)
    elif current_user.role == "admin":
        pass
    else:
        return []

    disputes = q.order_by(Dispute.created_at.desc(), Dispute.id.desc()).all()
    return [to_dispute_out(d) for d in disputes]


def file_dispute(db: Session, current_user: User, req: DisputeCreateRequest) -> DisputeOut:
    booking = db.query(Booking).filter(Booking.id == req.booking_id).first()
    if not booking:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")

    if booking.customer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the customer associated with this booking can file a dispute",
        )

    if booking.status not in {"accepted", "completed"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Disputes can only be filed for accepted or completed bookings",
        )

    existing = db.query(Dispute).filter(Dispute.booking_id == booking.id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A dispute has already been opened for this booking",
        )

    dispute = Dispute(
        booking_id=booking.id,
        opened_by=current_user.id,
        provider_id=booking.provider_id,
        reason=req.reason,
        description=req.description.strip(),
        claimed_overcharge=round(req.claimed_overcharge, 2),
        status="open",
    )
    db.add(dispute)
    db.commit()
    db.refresh(dispute)

    recalculate_provider_metrics(db, booking.provider_id)
    db.refresh(dispute)
    return to_dispute_out(dispute)


def resolve_dispute(
    db: Session,
    admin_user: User,
    dispute_id: int,
    req: DisputeResolveRequest,
) -> DisputeOut:
    if admin_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can resolve disputes",
        )

    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispute not found")

    if dispute.status in {"resolved_customer", "resolved_provider", "dismissed"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dispute is already finalized with status '{dispute.status}'",
        )

    if req.status != "resolved_customer" and req.refund_amount > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refund amount can only be positive when resolving in favor of the customer",
        )

    dispute.status = req.status
    dispute.resolution_notes = req.resolution_notes.strip()
    dispute.refund_amount = round(req.refund_amount, 2)
    dispute.resolved_by = admin_user.id
    if req.status != "under_review":
        dispute.resolved_at = datetime.now(timezone.utc)

    db.add(dispute)
    db.commit()
    db.refresh(dispute)

    recalculate_provider_metrics(db, dispute.provider_id)
    db.refresh(dispute)
    return to_dispute_out(dispute)
