"""Reliability & Bayesian weighted rating recalculation engine."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.models import Booking, Dispute, ProviderProfile, Review

PRIOR_RATING_MEAN = 4.2
PRIOR_REVIEW_WEIGHT = 3.0


def recalculate_provider_metrics(db: Session, provider_id: int) -> ProviderProfile | None:
    """Recompute raw avg rating, Bayesian weighted rating, and 0-100 reliability score."""
    provider = db.query(ProviderProfile).filter(ProviderProfile.id == provider_id).first()
    if not provider:
        return None

    reviews = db.query(Review).filter(Review.provider_id == provider_id).all()
    completed_jobs = (
        db.query(Booking)
        .filter(Booking.provider_id == provider_id, Booking.status == "completed")
        .count()
    )
    disputes = db.query(Dispute).filter(Dispute.provider_id == provider_id).all()
    disputes_total = len(disputes)
    disputes_upheld = sum(1 for d in disputes if d.status == "resolved_customer")

    n_reviews = len(reviews)
    if n_reviews > 0:
        avg_rating = sum(r.rating for r in reviews) / n_reviews
        weighted_rating = (PRIOR_REVIEW_WEIGHT * PRIOR_RATING_MEAN + sum(r.rating for r in reviews)) / (
            PRIOR_REVIEW_WEIGHT + n_reviews
        )
        on_time_rate = sum(1 for r in reviews if r.on_time) / n_reviews
        quote_accuracy_rate = sum(1 for r in reviews if r.price_matched_quote) / n_reviews
    else:
        avg_rating = 0.0
        weighted_rating = PRIOR_RATING_MEAN
        # Neutral baseline before verified reviews accumulate
        on_time_rate = 0.80
        quote_accuracy_rate = 0.80

    # Composite 0-100 reliability score:
    # - 45 pts from Bayesian weighted rating (1..5 normalized)
    # - 20 pts from verified on-time arrival rate
    # - 20 pts from verified quote accuracy rate
    # - 10 pts for admin-verified credential badge
    # - up to 5 pts for completed job track record (1 pt per completed job, capped at 5)
    # - minus 12 pts per upheld customer dispute (and 2 pts per open/under-review dispute)
    rating_component = (weighted_rating / 5.0) * 45.0
    on_time_component = on_time_rate * 20.0
    quote_component = quote_accuracy_rate * 20.0
    verified_component = 10.0 if provider.verified else 0.0
    volume_component = min(5.0, float(completed_jobs))

    active_disputes = sum(1 for d in disputes if d.status in {"open", "under_review"})
    dispute_penalty = (disputes_upheld * 12.0) + (active_disputes * 2.0)

    raw_score = rating_component + on_time_component + quote_component + verified_component + volume_component - dispute_penalty
    reliability_score = round(max(0.0, min(100.0, raw_score)), 1)

    provider.avg_rating = round(avg_rating, 2)
    provider.weighted_rating = round(weighted_rating, 2)
    provider.reliability_score = reliability_score
    provider.total_reviews = n_reviews
    provider.completed_jobs = completed_jobs
    provider.disputes_total = disputes_total
    provider.disputes_upheld = disputes_upheld

    db.add(provider)
    db.commit()
    db.refresh(provider)
    return provider
