"""Dynamic price estimation engine: base callout + scope hours + urgency + travel + materials."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.models import ProviderProfile
from backend.schemas import PriceEstimateOut, PriceEstimateRequest
from backend.services.geo_service import haversine_km, resolve_coordinates

CATEGORY_BASELINES: dict[str, tuple[float, float]] = {
    "electrician": (70.0, 110.0),
    "plumber": (75.0, 112.0),
    "mechanic": (60.0, 95.0),
    "hvac": (85.0, 125.0),
    "appliance": (55.0, 85.0),
}

SCOPE_DEFAULT_HOURS: dict[str, float] = {
    "diagnostic": 1.0,
    "standard": 2.0,
    "complex": 4.0,
    "major": 7.0,
}

SCOPE_VARIANCE_PCT: dict[str, float] = {
    "diagnostic": 0.08,
    "standard": 0.12,
    "complex": 0.18,
    "major": 0.22,
}

URGENCY_MULTIPLIERS: dict[str, float] = {
    "scheduled": 1.0,
    "same_day": 1.25,
    "emergency": 1.60,
}

FREE_TRAVEL_RADIUS_KM = 10.0
TRAVEL_RATE_PER_EXTRA_KM = 1.50


def compute_price_estimate(db: Session, req: PriceEstimateRequest) -> PriceEstimateOut:
    """Compute an itemized transparent price estimate for a provider or category baseline."""
    provider: ProviderProfile | None = None
    if req.provider_id is not None:
        provider = db.query(ProviderProfile).filter(ProviderProfile.id == req.provider_id).first()
        if not provider:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider profile not found")
        category = provider.category
        base_callout = float(provider.base_callout_fee)
        hourly_rate = float(provider.hourly_rate)
        provider_name = provider.business_name
    else:
        category = req.category
        base_callout, hourly_rate = CATEGORY_BASELINES[category]
        provider_name = None

    hours = float(req.estimated_hours) if req.estimated_hours is not None else SCOPE_DEFAULT_HOURS[req.scope_tier]
    urgency_mult = URGENCY_MULTIPLIERS[req.urgency]

    distance_km: float | None = None
    travel_surcharge = 0.0
    if provider is not None and (
        req.customer_zone is not None or (req.customer_latitude is not None and req.customer_longitude is not None)
    ):
        cust_lat, cust_lon = resolve_coordinates(
            req.customer_zone,
            req.customer_latitude,
            req.customer_longitude,
            fallback_lat=provider.latitude,
            fallback_lon=provider.longitude,
        )
        distance_km = haversine_km(cust_lat, cust_lon, provider.latitude, provider.longitude)
        if distance_km > FREE_TRAVEL_RADIUS_KM:
            travel_surcharge = round((distance_km - FREE_TRAVEL_RADIUS_KM) * TRAVEL_RATE_PER_EXTRA_KM, 2)

    labor_subtotal = round(hours * hourly_rate, 2)
    base_service_total = base_callout + labor_subtotal
    urgency_surcharge = round(base_service_total * (urgency_mult - 1.0), 2)
    materials = round(float(req.materials_estimate), 2)

    recommended_quote = round(base_service_total + urgency_surcharge + travel_surcharge + materials, 2)
    variance = SCOPE_VARIANCE_PCT[req.scope_tier]
    # Minimum cannot fall below callout + 50% of base service + materials + travel
    min_floor = round(base_callout + (labor_subtotal * 0.65) + urgency_surcharge + travel_surcharge + materials, 2)
    min_estimate = round(max(min_floor, recommended_quote * (1.0 - variance * 0.6)), 2)
    max_estimate = round(recommended_quote * (1.0 + variance), 2)

    notes = [
        f"Base callout fee: ${base_callout:.2f}",
        f"Labor ({hours:.1f}h @ ${hourly_rate:.2f}/hr): ${labor_subtotal:.2f}",
        f"Urgency tier '{req.urgency}' ({urgency_mult:.2f}x): +${urgency_surcharge:.2f}",
    ]
    if distance_km is not None:
        if travel_surcharge > 0:
            notes.append(
                f"Distance {distance_km:.2f} km (> {FREE_TRAVEL_RADIUS_KM:.0f} km free zone): +${travel_surcharge:.2f}"
            )
        else:
            notes.append(f"Distance {distance_km:.2f} km (within {FREE_TRAVEL_RADIUS_KM:.0f} km free zone): $0.00")
    if materials > 0:
        notes.append(f"Estimated parts/materials: ${materials:.2f}")

    return PriceEstimateOut(
        provider_id=provider.id if provider else None,
        provider_name=provider_name,
        category=category,
        scope_tier=req.scope_tier,
        urgency=req.urgency,
        estimated_hours=round(hours, 2),
        base_callout_fee=round(base_callout, 2),
        hourly_rate=round(hourly_rate, 2),
        labor_subtotal=labor_subtotal,
        urgency_multiplier=urgency_mult,
        urgency_surcharge=urgency_surcharge,
        distance_km=distance_km,
        travel_surcharge=travel_surcharge,
        materials_estimate=materials,
        recommended_quote=recommended_quote,
        min_estimate=min_estimate,
        max_estimate=max_estimate,
        breakdown_notes=notes,
    )
