# System Architecture — Local Service Reliability Platform

## 1. Domain Overview
ReliableServe solves asymmetric trust and opaque pricing in local home and auto trades (electricians, plumbers, mechanics, HVAC, appliance repair) by coupling credential verification, geospatial proximity, itemized upfront price estimation, milestone-gated bookings, and dispute-adjusted reliability scoring.

## 2. Layered Component Architecture

```mermaid
flowchart LR
    UI["Frontend SPA (/static/app.js)"] -->|REST + Bearer JWT| API["FastAPI App (backend/app.py)"]
    API --> AUTH["auth_service (PBKDF2 + HS256)"]
    API --> GEO["geo_service (Haversine + Zones)"]
    API --> PRICE["pricing_service (Dynamic Estimator)"]
    API --> PROV["provider_service (Search + Verification)"]
    API --> BOOK["booking_service (Workflow + Reviews)"]
    API --> DISP["dispute_service (Resolution)"]
    BOOK --> REL["reliability_service (Weighted Score)"]
    DISP --> REL
    PROV --> REL
    AUTH & PROV & BOOK & DISP & REL --> DB[("SQLite + SQLAlchemy ORM")]
```

## 3. Relational Data Model

- `users`: `id`, `email` (unique), `full_name`, `role` (`customer` | `provider` | `admin`), `password_hash` (`pbkdf2_sha256`), `city`, `zone`, `latitude`, `longitude`.
- `provider_profiles`: `id`, `user_id` (unique FK), `business_name`, `category`, `skills_json`, `base_callout_fee`, `hourly_rate`, `verified`, `verification_status` (`pending` | `verified` | `rejected`), `license_number`, `verified_by`, `verified_at`, `avg_rating`, `weighted_rating`, `reliability_score`, `total_reviews`, `completed_jobs`, `disputes_total`, `disputes_upheld`.
- `bookings`: `id`, `customer_id`, `provider_id`, `scope_tier`, `urgency`, `estimated_hours`, `materials_estimate`, `estimated_min_price`, `estimated_max_price`, `quoted_price`, `final_price`, `address_zone`, `customer_latitude`, `customer_longitude`, `status` (`requested` | `accepted` | `completed` | `cancelled`).
- `reviews`: `id`, `booking_id` (unique FK), `customer_id`, `provider_id`, `rating` (1–5), `on_time`, `price_matched_quote`, `comment`, `verified_booking`.
- `disputes`: `id`, `booking_id` (unique FK), `opened_by`, `provider_id`, `reason`, `description`, `claimed_overcharge`, `status` (`open` | `under_review` | `resolved_customer` | `resolved_provider` | `dismissed`), `refund_amount`, `resolution_notes`, `resolved_by`.

## 4. Core Algorithms & State Machines

### 4.1 Haversine Proximity Ranking
Computes great-circle distance $d$ in kilometers ($R = 6371.0\text{ km}$) between the customer's selected zone or coordinates and each provider's coordinates, enabling radius filtering (`max_distance_km`) and distance-first sorting.

### 4.2 Dynamic Price Estimation
$$\text{Base Service} = \text{Base Callout Fee} + (\text{Hours} \times \text{Hourly Rate})$$
$$\text{Urgency Surcharge} = \text{Base Service} \times (\text{Multiplier} - 1.0)$$
$$\text{Travel Surcharge} = \max(0, d - 10.0) \times \$1.50/\text{km}$$
$$\text{Recommended Quote} = \text{Base Service} + \text{Urgency Surcharge} + \text{Travel Surcharge} + \text{Materials}$$
Urgency multipliers: `scheduled` (1.00x), `same_day` (1.25x), `emergency` (1.60x).

### 4.3 Booking & Review State Machine
- `requested -> accepted` (assigned provider or admin only)
- `accepted -> completed` (assigned provider or admin only; records `final_price`)
- `requested | accepted -> cancelled` (customer owner, assigned provider, or admin)
- **Verified Reviews**: Permitted strictly when `booking.status == "completed"`, strictly by `booking.customer_id`, and strictly once per booking.

### 4.4 Weighted Rating & Reliability Score (0–100)
- **Bayesian Weighted Rating**: $(3 \times 4.2 + \sum r_i) / (3 + n)$ prevents a single 5-star review from beating an established 4.9-star track record.
- **Reliability Score (0–100)**:
  - Weighted rating: up to **45 pts**
  - Verified on-time rate: up to **20 pts**
  - Verified quote-match rate: up to **20 pts**
  - Admin-verified badge: **10 pts**
  - Completed jobs track record: up to **5 pts**
  - Penalties: **-12 pts** per upheld customer dispute, **-2 pts** per active (`open`/`under_review`) dispute.

### 4.5 Security & Verification Enforcement
- Passwords hashed with `PBKDF2-HMAC-SHA256` (120,000 iterations + per-user random 16-byte salt).
- Bearer tokens signed with `HMAC-SHA256` and validated with constant-time `hmac.compare_digest`.
- Providers cannot self-verify; modifying `license_number` resets `verified=False` and `verification_status="pending"` until re-approved by an admin.
