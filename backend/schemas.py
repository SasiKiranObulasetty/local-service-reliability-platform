"""Pydantic v2 request and response schemas for strict input validation."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


RoleType = Literal["customer", "provider", "admin"]
CategoryType = Literal["electrician", "plumber", "mechanic", "hvac", "appliance"]
ScopeTierType = Literal["diagnostic", "standard", "complex", "major"]
UrgencyType = Literal["scheduled", "same_day", "emergency"]
BookingStatusType = Literal["requested", "accepted", "completed", "cancelled"]
VerificationDecisionType = Literal["verified", "rejected", "pending"]
DisputeReasonType = Literal["overcharge", "no_show", "quality_issue", "incomplete_work", "safety_concern"]
DisputeResolutionType = Literal["under_review", "resolved_customer", "resolved_provider", "dismissed"]


class ZoneOut(BaseModel):
    city: str
    zone: str
    latitude: float
    longitude: float


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["customer", "provider"] = "customer"
    city: str = Field(default="Austin", min_length=2, max_length=80)
    zone: str = Field(default="Downtown", min_length=2, max_length=80)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Invalid email address format")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    city: str
    zone: str
    latitude: float
    longitude: float
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ProviderProfileUpsert(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=140)
    category: CategoryType
    skills: list[str] = Field(default_factory=list, max_length=15)
    bio: str = Field(default="", max_length=1200)
    years_experience: int = Field(default=1, ge=0, le=70)
    base_callout_fee: float = Field(..., gt=0, le=1000)
    hourly_rate: float = Field(..., gt=0, le=1000)
    city: str = Field(default="Austin", min_length=2, max_length=80)
    zone: str = Field(default="Downtown", min_length=2, max_length=80)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    license_number: str = Field(..., min_length=3, max_length=80)


class ProviderSummaryOut(BaseModel):
    id: int
    user_id: int
    provider_name: str
    business_name: str
    category: str
    skills: list[str]
    bio: str
    years_experience: int
    base_callout_fee: float
    hourly_rate: float
    city: str
    zone: str
    latitude: float
    longitude: float
    distance_km: float | None = None
    verified: bool
    verification_status: str
    license_number: str
    verification_notes: str
    verified_at: datetime | None = None
    avg_rating: float
    weighted_rating: float
    reliability_score: float
    total_reviews: int
    completed_jobs: int
    disputes_total: int
    disputes_upheld: int


class ReviewOut(BaseModel):
    id: int
    booking_id: int
    customer_id: int
    customer_name: str
    provider_id: int
    rating: int
    on_time: bool
    price_matched_quote: bool
    comment: str
    verified_booking: bool
    created_at: datetime


class ProviderDetailOut(ProviderSummaryOut):
    reviews: list[ReviewOut] = Field(default_factory=list)


class PriceEstimateRequest(BaseModel):
    provider_id: int | None = None
    category: CategoryType = "electrician"
    scope_tier: ScopeTierType = "standard"
    urgency: UrgencyType = "scheduled"
    estimated_hours: float | None = Field(default=None, gt=0, le=40)
    materials_estimate: float = Field(default=0.0, ge=0, le=10000)
    customer_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    customer_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    customer_zone: str | None = None


class PriceEstimateOut(BaseModel):
    provider_id: int | None
    provider_name: str | None
    category: str
    scope_tier: str
    urgency: str
    estimated_hours: float
    base_callout_fee: float
    hourly_rate: float
    labor_subtotal: float
    urgency_multiplier: float
    urgency_surcharge: float
    distance_km: float | None
    travel_surcharge: float
    materials_estimate: float
    recommended_quote: float
    min_estimate: float
    max_estimate: float
    currency: str = "USD"
    breakdown_notes: list[str]


class BookingCreateRequest(BaseModel):
    provider_id: int = Field(..., gt=0)
    scope_tier: ScopeTierType = "standard"
    urgency: UrgencyType = "scheduled"
    estimated_hours: float | None = Field(default=None, gt=0, le=40)
    materials_estimate: float = Field(default=0.0, ge=0, le=10000)
    address_zone: str = Field(default="Downtown", min_length=2, max_length=80)
    customer_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    customer_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    issue_summary: str = Field(..., min_length=8, max_length=1000)


class BookingStatusUpdateRequest(BaseModel):
    status: Literal["accepted", "completed", "cancelled"]
    final_price: float | None = Field(default=None, gt=0, le=50000)


class ReviewCreateRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    on_time: bool = True
    price_matched_quote: bool = True
    comment: str = Field(default="", max_length=1000)


class BookingOut(BaseModel):
    id: int
    customer_id: int
    customer_name: str
    provider_id: int
    provider_business_name: str
    provider_verified: bool
    service_category: str
    scope_tier: str
    urgency: str
    estimated_hours: float
    materials_estimate: float
    estimated_min_price: float
    estimated_max_price: float
    quoted_price: float
    final_price: float | None
    address_zone: str
    customer_latitude: float
    customer_longitude: float
    issue_summary: str
    status: str
    created_at: datetime
    accepted_at: datetime | None = None
    completed_at: datetime | None = None
    has_review: bool = False
    has_dispute: bool = False


class DisputeCreateRequest(BaseModel):
    booking_id: int = Field(..., gt=0)
    reason: DisputeReasonType
    description: str = Field(..., min_length=10, max_length=1500)
    claimed_overcharge: float = Field(default=0.0, ge=0, le=50000)


class DisputeResolveRequest(BaseModel):
    status: DisputeResolutionType
    resolution_notes: str = Field(..., min_length=5, max_length=1500)
    refund_amount: float = Field(default=0.0, ge=0, le=50000)


class DisputeOut(BaseModel):
    id: int
    booking_id: int
    opened_by: int
    customer_name: str
    provider_id: int
    provider_business_name: str
    reason: str
    description: str
    claimed_overcharge: float
    status: str
    resolution_notes: str
    refund_amount: float
    resolved_by: int | None
    created_at: datetime
    resolved_at: datetime | None
    booking_quoted_price: float
    booking_final_price: float | None


class AdminVerifyProviderRequest(BaseModel):
    decision: Literal["verified", "rejected", "pending"]
    verification_notes: str = Field(default="", max_length=1000)


class AdminMetricsOut(BaseModel):
    total_users: int
    total_providers: int
    verified_providers: int
    pending_verification: int
    total_bookings: int
    completed_bookings: int
    open_disputes: int
    resolved_disputes: int
