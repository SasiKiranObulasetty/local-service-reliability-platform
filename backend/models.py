"""SQLAlchemy ORM models for users, verified providers, bookings, reviews, and disputes."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="customer")  # customer | provider | admin
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="Austin")
    zone: Mapped[str] = mapped_column(String(80), nullable=False, default="Downtown")
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=30.2672)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=-97.7431)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    provider_profile: Mapped["ProviderProfile | None"] = relationship(
        "ProviderProfile",
        back_populates="user",
        foreign_keys="ProviderProfile.user_id",
        uselist=False,
    )


class ProviderProfile(Base):
    __tablename__ = "provider_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    business_name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    years_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    base_callout_fee: Mapped[float] = mapped_column(Float, nullable=False, default=65.0)
    hourly_rate: Mapped[float] = mapped_column(Float, nullable=False, default=95.0)
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="Austin")
    zone: Mapped[str] = mapped_column(String(80), nullable=False, default="Downtown")
    latitude: Mapped[float] = mapped_column(Float, nullable=False, default=30.2672)
    longitude: Mapped[float] = mapped_column(Float, nullable=False, default=-97.7431)

    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    license_number: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    verification_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    avg_rating: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weighted_rating: Mapped[float] = mapped_column(Float, nullable=False, default=4.2)
    reliability_score: Mapped[float] = mapped_column(Float, nullable=False, default=72.0)
    total_reviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_jobs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    disputes_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    disputes_upheld: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="provider_profile", foreign_keys=[user_id])
    bookings: Mapped[list["Booking"]] = relationship("Booking", back_populates="provider")
    reviews: Mapped[list["Review"]] = relationship("Review", back_populates="provider")


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("provider_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    service_category: Mapped[str] = mapped_column(String(40), nullable=False)
    scope_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="standard")
    urgency: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
    estimated_hours: Mapped[float] = mapped_column(Float, nullable=False, default=2.0)
    materials_estimate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_min_price: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_max_price: Mapped[float] = mapped_column(Float, nullable=False)
    quoted_price: Mapped[float] = mapped_column(Float, nullable=False)
    final_price: Mapped[float | None] = mapped_column(Float, nullable=True)

    address_zone: Mapped[str] = mapped_column(String(80), nullable=False, default="Downtown")
    customer_latitude: Mapped[float] = mapped_column(Float, nullable=False, default=30.2672)
    customer_longitude: Mapped[float] = mapped_column(Float, nullable=False, default=-97.7431)
    issue_summary: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="requested", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    customer: Mapped["User"] = relationship("User", foreign_keys=[customer_id])
    provider: Mapped["ProviderProfile"] = relationship("ProviderProfile", back_populates="bookings")
    review: Mapped["Review | None"] = relationship("Review", back_populates="booking", uselist=False)
    dispute: Mapped["Dispute | None"] = relationship("Dispute", back_populates="booking", uselist=False)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    provider_id: Mapped[int] = mapped_column(ForeignKey("provider_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    on_time: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    price_matched_quote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verified_booking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    booking: Mapped["Booking"] = relationship("Booking", back_populates="review")
    customer: Mapped["User"] = relationship("User", foreign_keys=[customer_id])
    provider: Mapped["ProviderProfile"] = relationship("ProviderProfile", back_populates="reviews")


class Dispute(Base):
    __tablename__ = "disputes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=False)
    opened_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    provider_id: Mapped[int] = mapped_column(ForeignKey("provider_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    claimed_overcharge: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    resolution_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    refund_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    booking: Mapped["Booking"] = relationship("Booking", back_populates="dispute")
    opener: Mapped["User"] = relationship("User", foreign_keys=[opened_by])
    provider: Mapped["ProviderProfile"] = relationship("ProviderProfile", foreign_keys=[provider_id])
