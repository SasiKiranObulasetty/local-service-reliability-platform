# Local Service Reliability Platform (ReliableServe)

A full-stack FastAPI + SQLite + responsive vanilla JS web platform for discovering verified local tradespeople (electricians, plumbers, mechanics, HVAC, and appliance specialists) with transparent dynamic pricing, milestone-gated bookings, verified customer reviews, Bayesian reliability scoring, and admin-enforced dispute accountability.

---

## Overview & Problem

Homeowners and vehicle owners face two persistent failures in local service marketplaces:

1. **Unverified Credentials & Asymmetric Trust**: Anyone can claim to be licensed or inflate star ratings with fake or unverified reviews.
2. **Opaque Pricing & Surprise Invoices**: Customers often receive vague phone quotes followed by unexpected callout fees, emergency markups, or unapproved add-on charges after work begins.

**ReliableServe** addresses both problems through role-based credential verification, Haversine proximity discovery, itemized dynamic price estimation, strict booking state transitions, verified-booking-only reviews, and dispute-penalized reliability scoring.

---

## Motivation & Objectives

- **Enforce Verified Accountability**: Only platform administrators can grant or revoke `verified` license badges; updating a license number automatically resets verification to `pending`.
- **Make Pricing Transparent Upfront**: Compute itemized quotes (`base callout + scope labor × urgency multiplier + travel surcharge + materials`) before booking.
- **Prevent Fake Reviews & Unfair Ranking**: Gate reviews strictly to the booking customer after `completed` status, and compute a Bayesian weighted rating plus a composite 0–100 reliability score.
- **Close the Loop With Dispute Resolution**: Allow customers to file disputes on accepted/completed bookings and enable admins to issue refunds and apply reliability penalties when customer claims are upheld.

---

## Key Features

- **Role-Based Authentication & Security (`PBKDF2-SHA256` + `HS256` Bearer Tokens)**:
  - Customer, Provider, and Admin roles with strict endpoint authorization (`401`/`403`).
  - Passwords hashed with 120,000-iteration `PBKDF2-HMAC-SHA256` and per-user random salts.
- **Geospatial Provider Discovery (`Haversine`)**:
  - Filter by trade category (`electrician`, `plumber`, `mechanic`, `hvac`, `appliance`), skill/name query, city/zone, `verified_only`, minimum reliability score, max callout fee, and max distance (km).
  - Sort by Haversine distance (km), reliability score, weighted rating, or base callout fee.
- **Dynamic Price Estimator**:
  - Uses provider-specific rates or category baselines across scope tiers (`diagnostic`, `standard`, `complex`, `major`) and urgency tiers (`scheduled` 1.0x, `same_day` 1.25x, `emergency` 1.60x).
  - Adds transparent travel surcharges beyond a 10 km free zone (`$1.50/km`) and protected min/max estimate ranges.
- **Stateful Booking & Verified Review Workflow**:
  - Enforced lifecycle: `requested` -> `accepted` -> `completed` (or `cancelled` prior to completion).
  - One verified review per completed booking capturing star rating, on-time arrival, and quote accuracy.
- **Weighted Rating & Reliability Score Engine**:
  - Bayesian weighted rating: $(3 \times 4.2 + \sum r_i) / (3 + n)$.
  - Composite 0–100 score combining weighted rating (45 pts), on-time rate (20 pts), quote accuracy (20 pts), verified badge (10 pts), completed job volume (up to 5 pts), minus penalties for upheld (`-12` pts) and active (`-2` pts) disputes.
- **Dispute Filing & Admin Resolution Panel**:
  - Dedicated Admin tab for license credential queue (`verified` / `rejected`) and dispute resolution (`resolved_customer` with refund, `resolved_provider`, `dismissed`).

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend API | FastAPI (`>=0.115.0`), Pydantic v2 (`>=2.7.0`), Uvicorn |
| Database & ORM | SQLite with foreign-key enforcement, SQLAlchemy 2.x (`>=2.0.30`) |
| Auth & Crypto | Python stdlib `hashlib.pbkdf2_hmac` + `hmac` HS256 bearer tokens |
| Frontend UI | Vanilla HTML5, CSS3 (responsive grid/flex), ES6 Fetch SPA served at `/` |
| Testing | `pytest`, `fastapi.testclient.TestClient` (`httpx`) with isolated `tmp_path` SQLite DBs |
| Deployment | Docker (`deploy/Dockerfile`), Docker Compose (`deploy/docker-compose.yml`), Render (`deploy/render.yaml`) |

---

## Architecture

```mermaid
flowchart LR
    UI["Frontend SPA (/)"] -->|REST + Bearer JWT| API["FastAPI App (backend/app.py)"]
    API --> AUTH["auth_service"]
    API --> GEO["geo_service (Haversine)"]
    API --> PRICE["pricing_service"]
    API --> PROV["provider_service"]
    API --> BOOK["booking_service"]
    API --> DISP["dispute_service"]
    PROV & BOOK & DISP --> REL["reliability_service"]
    AUTH & PROV & BOOK & DISP & REL --> DB[("SQLite via SQLAlchemy")]
```

Detailed schema, formulas, and state transitions are documented in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Directory Structure

```text
Local_Service_Reliability_Platform/
├── backend/
│   ├── __init__.py
│   ├── app.py                     # FastAPI app, lifespan startup, static UI mount, REST routes, /health
│   ├── config.py                  # Environment configuration & path helpers
│   ├── db.py                      # SQLAlchemy engine, PRAGMA foreign_keys=ON, SessionLocal, init_db
│   ├── models.py                  # ORM models (User, ProviderProfile, Booking, Review, Dispute)
│   ├── schemas.py                 # Pydantic v2 validation & response models
│   ├── seed.py                    # Idempotent demo corpus loader from data/seed_data.json
│   └── services/
│       ├── __init__.py
│       ├── auth_service.py        # PBKDF2 hashing, HS256 tokens, RBAC dependencies
│       ├── booking_service.py     # Booking state machine & verified review creation
│       ├── dispute_service.py     # Dispute filing & admin resolution
│       ├── geo_service.py         # Haversine distance & zone coordinate resolver
│       ├── pricing_service.py     # Dynamic quote & variance calculator
│       ├── provider_service.py    # Search, ranking, profile upsert, admin verification
│       └── reliability_service.py # Bayesian weighted rating & 0-100 reliability engine
├── data/
│   └── seed_data.json             # Synthetic, zero-PII Austin metro zones, providers, bookings & dispute
├── deploy/
│   ├── .env.example               # Sample environment configuration
│   ├── Dockerfile                 # Production container image definition
│   ├── docker-compose.yml         # Local container orchestration with persistent volume
│   └── render.yaml                # Render web service blueprint
├── docs/
│   └── ARCHITECTURE.md            # System architecture, schema, math & security design
├── frontend/
│   ├── app.js                     # Interactive SPA wired to all /api endpoints
│   ├── index.html                 # Responsive 4-tab UI (Discovery, Estimator, Tracker, Admin)
│   └── styles.css                 # Modern responsive styling & modal/toast components
├── tests/
│   ├── conftest.py                # Isolated tmp_path SQLite DB per test & auth helpers
│   ├── test_auth_and_verification.py
│   ├── test_bookings_and_reviews.py
│   ├── test_discovery_and_geo.py
│   ├── test_disputes_and_resolution.py
│   └── test_pricing.py
├── .gitignore
├── README.md
└── requirements.txt
```

---

## Prerequisites & Setup

- **Python**: 3.11+ (verified on Python 3.14.0)
- Create/activate a virtual environment and install dependencies:

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

---

## Environment Variables

Copy `deploy/.env.example` to `.env` (or export variables in your shell):

| Variable | Default | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | Runtime environment label |
| `DATABASE_URL` | `sqlite:///./local_service_platform.db` | SQLAlchemy connection string |
| `AUTH_SECRET` | dev fallback key | HMAC-SHA256 signing secret (override in production) |
| `TOKEN_TTL_SECONDS` | `86400` | Access token lifetime in seconds (minimum 300) |
| `AUTO_SEED_DEMO_DATA` | `true` | Auto-populates `data/seed_data.json` when database is empty |
| `PORT` | `8000` | HTTP server port |

### Demo Accounts (Seeded When Database Is Empty)

All seeded demo accounts share the synthetic password `DemoUser123!` (also available via 1-click Demo login buttons in the top bar):

- **Customer**: `customer@reliableserve.local`
- **Provider (Verified Electrician)**: `provider@reliableserve.local`
- **Admin**: `admin@reliableserve.local`

---

## Verified Run & Test Commands

### Run the Full Application Locally

```bash
uvicorn backend.app:app --reload --port 8000
```

- Interactive UI: `http://127.0.0.1:8000/`
- API Docs (Swagger): `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/health`

### Run the Automated Test Suite

Verified locally with `pytest`:

```bash
python -m pytest tests -v
```

**Observed Test Result**: `15 passed` in 24.59s (`0` failed), covering Haversine distance ranking, category/verified filtering, dynamic pricing & surcharge edge cases, registration/login/RBAC, verified badge enforcement, booking transitions, verified review reliability recalculation, and dispute resolution penalties.

---

## Deployment (`deploy/`)

Ready-to-use deployment manifests are included under `deploy/`:

- **Docker**: `deploy/Dockerfile` and `deploy/docker-compose.yml` configure a Python 3.12 container exposing port `8000` with a `/health` check and persistent SQLite volume.
  ```bash
  docker compose -f deploy/docker-compose.yml up --build
  ```
- **Render**: `deploy/render.yaml` defines the Python web service build/start commands and environment variables.

> **Note**: `deploy/Dockerfile` and `deploy/docker-compose.yml` are ready for container environments; because a Docker daemon is not installed on the local Windows build host, container image builds were not executed locally.

---

## Limitations

- **Single-Node SQLite Default**: Designed for zero-setup local and small-scale deployment using SQLite; high-concurrency multi-worker production deployments should point `DATABASE_URL` to PostgreSQL.
- **Simulated Payments & Refunds**: Quote locking, final billing, and dispute refund amounts are tracked as ledger fields without an external payment gateway (e.g., Stripe) integration.
- **Zone Coordinate Lookup**: Uses predefined metro coordinates in `data/seed_data.json` unless explicit `latitude`/`longitude` coordinates are passed to the API.
