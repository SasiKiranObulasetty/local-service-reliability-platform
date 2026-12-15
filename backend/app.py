"""FastAPI application entrypoint, lifespan startup, static UI mount, and REST API routes."""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend import db as db_module
from backend.config import FRONTEND_DIR
from backend.models import Booking, Dispute, ProviderProfile, User
from backend.schemas import (
    AdminMetricsOut,
    AdminVerifyProviderRequest,
    AuthResponse,
    BookingCreateRequest,
    BookingOut,
    BookingStatusUpdateRequest,
    DisputeCreateRequest,
    DisputeOut,
    DisputeResolveRequest,
    LoginRequest,
    PriceEstimateOut,
    PriceEstimateRequest,
    ProviderDetailOut,
    ProviderProfileUpsert,
    ProviderSummaryOut,
    RegisterRequest,
    ReviewCreateRequest,
    ReviewOut,
    UserOut,
    ZoneOut,
)
from backend.seed import seed_if_empty
from backend.services.auth_service import (
    authenticate_user,
    get_current_user,
    register_user,
    require_role,
    to_user_out,
)
from backend.services.booking_service import (
    create_booking,
    create_verified_review,
    list_bookings_for_user,
    update_booking_status,
)
from backend.services.dispute_service import file_dispute, list_disputes_for_user, resolve_dispute
from backend.services.geo_service import load_zones
from backend.services.pricing_service import compute_price_estimate
from backend.services.provider_service import (
    get_provider_detail,
    list_verification_queue,
    search_providers,
    upsert_provider_profile,
    verify_provider_badge,
)


def startup_init(force_seed: bool = False) -> None:
    """Idempotent startup helper invoked by FastAPI lifespan and test fixtures."""
    db_module.init_db()
    with db_module.SessionLocal() as session:
        seed_if_empty(session, force=force_seed)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    startup_init()
    yield


app = FastAPI(
    title="Local Service Reliability Platform",
    description=(
        "Verified local trades discovery (electricians, plumbers, mechanics, HVAC, appliance), "
        "transparent dynamic price estimation, stateful booking workflows, verified reviews, "
        "weighted reliability scoring, and admin dispute resolution."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Frontend bundle not found")
    return FileResponse(str(index_path))


@app.get("/health", tags=["System"])
def health_check(db: Session = Depends(db_module.get_db)) -> dict[str, object]:
    db.execute(text("SELECT 1"))
    provider_count = db.query(ProviderProfile).count()
    return {
        "status": "ok",
        "database": "connected",
        "providers_indexed": provider_count,
        "version": app.version,
    }


@app.get("/api/zones", response_model=list[ZoneOut], tags=["Discovery"])
def get_zones() -> list[ZoneOut]:
    return [ZoneOut(**z) for z in load_zones()]


# --- Authentication ---


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def api_register(req: RegisterRequest, db: Session = Depends(db_module.get_db)) -> AuthResponse:
    return register_user(db, req)


@app.post("/api/auth/login", response_model=AuthResponse, tags=["Auth"])
def api_login(req: LoginRequest, db: Session = Depends(db_module.get_db)) -> AuthResponse:
    return authenticate_user(db, req)


@app.get("/api/auth/me", response_model=UserOut, tags=["Auth"])
def api_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return to_user_out(current_user)


# --- Provider Discovery & Profiles ---


@app.get("/api/providers", response_model=list[ProviderSummaryOut], tags=["Providers"])
def api_list_providers(
    category: str | None = Query(default=None),
    zone: str | None = Query(default=None),
    city: str | None = Query(default=None),
    verified_only: bool = Query(default=False),
    min_reliability: float | None = Query(default=None, ge=0.0, le=100.0),
    max_callout: float | None = Query(default=None, gt=0.0),
    max_distance_km: float | None = Query(default=None, gt=0.0),
    query: str | None = Query(default=None),
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
    sort_by: str = Query(default="distance", pattern="^(distance|reliability|rating|price)$"),
    db: Session = Depends(db_module.get_db),
) -> list[ProviderSummaryOut]:
    return search_providers(
        db,
        category=category,
        zone=zone,
        city=city,
        verified_only=verified_only,
        min_reliability=min_reliability,
        max_callout=max_callout,
        max_distance_km=max_distance_km,
        query=query,
        latitude=latitude,
        longitude=longitude,
        sort_by=sort_by,
    )


@app.get("/api/providers/{provider_id}", response_model=ProviderDetailOut, tags=["Providers"])
def api_get_provider(
    provider_id: int,
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
    zone: str | None = Query(default=None),
    db: Session = Depends(db_module.get_db),
) -> ProviderDetailOut:
    return get_provider_detail(db, provider_id, latitude=latitude, longitude=longitude, zone=zone)


@app.post("/api/providers/profile", response_model=ProviderSummaryOut, tags=["Providers"])
def api_upsert_provider_profile(
    req: ProviderProfileUpsert,
    current_user: User = Depends(require_role("provider")),
    db: Session = Depends(db_module.get_db),
) -> ProviderSummaryOut:
    return upsert_provider_profile(db, current_user, req)


# --- Dynamic Price Estimator ---


@app.post("/api/estimate", response_model=PriceEstimateOut, tags=["Pricing"])
def api_estimate_price(req: PriceEstimateRequest, db: Session = Depends(db_module.get_db)) -> PriceEstimateOut:
    return compute_price_estimate(db, req)


# --- Bookings & Verified Reviews ---


@app.get("/api/bookings", response_model=list[BookingOut], tags=["Bookings"])
def api_list_bookings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(db_module.get_db),
) -> list[BookingOut]:
    return list_bookings_for_user(db, current_user)


@app.post("/api/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED, tags=["Bookings"])
def api_create_booking(
    req: BookingCreateRequest,
    current_user: User = Depends(require_role("customer", "admin")),
    db: Session = Depends(db_module.get_db),
) -> BookingOut:
    return create_booking(db, current_user, req)


@app.patch("/api/bookings/{booking_id}/status", response_model=BookingOut, tags=["Bookings"])
def api_update_booking_status(
    booking_id: int,
    req: BookingStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(db_module.get_db),
) -> BookingOut:
    return update_booking_status(db, current_user, booking_id, req)


@app.post(
    "/api/bookings/{booking_id}/reviews",
    response_model=ReviewOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Reviews"],
)
def api_create_review(
    booking_id: int,
    req: ReviewCreateRequest,
    current_user: User = Depends(require_role("customer")),
    db: Session = Depends(db_module.get_db),
) -> ReviewOut:
    return create_verified_review(db, current_user, booking_id, req)


# --- Disputes ---


@app.get("/api/disputes", response_model=list[DisputeOut], tags=["Disputes"])
def api_list_disputes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(db_module.get_db),
) -> list[DisputeOut]:
    return list_disputes_for_user(db, current_user)


@app.post("/api/disputes", response_model=DisputeOut, status_code=status.HTTP_201_CREATED, tags=["Disputes"])
def api_create_dispute(
    req: DisputeCreateRequest,
    current_user: User = Depends(require_role("customer")),
    db: Session = Depends(db_module.get_db),
) -> DisputeOut:
    return file_dispute(db, current_user, req)


@app.patch("/api/disputes/{dispute_id}/resolve", response_model=DisputeOut, tags=["Disputes", "Admin"])
def api_resolve_dispute(
    dispute_id: int,
    req: DisputeResolveRequest,
    admin_user: User = Depends(require_role("admin")),
    db: Session = Depends(db_module.get_db),
) -> DisputeOut:
    return resolve_dispute(db, admin_user, dispute_id, req)


# --- Admin Verification & Platform Metrics ---


@app.get("/api/admin/providers", response_model=list[ProviderSummaryOut], tags=["Admin"])
def api_admin_list_providers(
    status_filter: str | None = Query(default=None, pattern="^(pending|verified|rejected)$"),
    _admin: User = Depends(require_role("admin")),
    db: Session = Depends(db_module.get_db),
) -> list[ProviderSummaryOut]:
    return list_verification_queue(db, status_filter=status_filter)


@app.patch("/api/admin/providers/{provider_id}/verify", response_model=ProviderSummaryOut, tags=["Admin"])
def api_admin_verify_provider(
    provider_id: int,
    req: AdminVerifyProviderRequest,
    admin_user: User = Depends(require_role("admin")),
    db: Session = Depends(db_module.get_db),
) -> ProviderSummaryOut:
    return verify_provider_badge(db, admin_user, provider_id, req)


@app.get("/api/admin/metrics", response_model=AdminMetricsOut, tags=["Admin"])
def api_admin_metrics(
    _admin: User = Depends(require_role("admin")),
    db: Session = Depends(db_module.get_db),
) -> AdminMetricsOut:
    return AdminMetricsOut(
        total_users=db.query(User).count(),
        total_providers=db.query(ProviderProfile).count(),
        verified_providers=db.query(ProviderProfile).filter(ProviderProfile.verified.is_(True)).count(),
        pending_verification=db.query(ProviderProfile)
        .filter(ProviderProfile.verification_status == "pending")
        .count(),
        total_bookings=db.query(Booking).count(),
        completed_bookings=db.query(Booking).filter(Booking.status == "completed").count(),
        open_disputes=db.query(Dispute).filter(Dispute.status.in_(["open", "under_review"])).count(),
        resolved_disputes=db.query(Dispute)
        .filter(Dispute.status.in_(["resolved_customer", "resolved_provider", "dismissed"]))
        .count(),
    )
