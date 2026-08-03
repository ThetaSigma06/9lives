# 🐱 9lives — Feline Rescue & Adoption Management Engine

A production-ready system for tracking cats through their full shelter lifecycle, built with PostgreSQL, FastAPI, and psycopg3.

## System Overview

9lives manages cats through a strict 5-state lifecycle enforced at both the database and application level:

```
INTAKE → QUARANTINE → FOSTER_CARE → AVAILABLE → ADOPTED
```

### Key Features

- **State Machine Enforcement** — Application-level validation prevents invalid status transitions (e.g., `INTAKE → ADOPTED`)
- **Auto-Quarantine Trigger** — PL/pgSQL trigger automatically quarantines cats when flagged medical records are inserted
- **Foster Capacity Management** — Prevents foster parent overload and double-placements
- **Audit Trail** — Every status change is logged in `status_history` with actor and timestamp
- **Analytics Dashboard** — CTE + window function queries for shelter KPIs (avg stay duration, capacity utilization, adoption trends)
- **Partial Index Optimization** — Benchmark-proven 80% index size reduction for `AVAILABLE` cat queries

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Database | PostgreSQL 16 |
| Backend | Python 3.12 + FastAPI |
| DB Client | psycopg3 (sync) + connection pool |
| Validation | Pydantic v2 |
| Containers | Docker + Docker Compose |
| Testing | pytest + SQL test scripts |

## Quick Start

### 1. Start the infrastructure

```bash
docker compose up -d
```

This starts:
- **PostgreSQL 16** on port `5432` (schema auto-applied)
- **PgAdmin 4** on port `5050` (login: `admin@9lives.dev` / `admin`)
- **FastAPI** on port `8000`

### 2. Seed the database

```bash
pip install faker psycopg[binary]
python scripts/seed.py
```

Generates 500+ cats, 120 foster parents, 1,200 medical records, and 250 adoption applications.

### 3. Explore the API

Open [http://localhost:8000/docs](http://localhost:8000/docs) for the interactive Swagger UI.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/cats` | Intake a new cat |
| `GET` | `/cats` | List cats (filter by `?status=`) |
| `GET` | `/cats/{id}` | Cat detail + medical & status history |
| `PATCH` | `/cats/{id}/status` | Transition status (state machine enforced) |
| `POST` | `/foster-placements` | Place cat in foster (capacity validated) |
| `DELETE` | `/foster-placements/{id}` | End foster placement |
| `GET` | `/foster-parents` | List foster parents with utilization |
| `POST` | `/medical-records` | Add medical record (may trigger quarantine) |
| `GET` | `/analytics/shelter-stats` | Shelter performance dashboard |

## State Machine

```
┌─────────┐     ┌────────────┐     ┌─────────────┐
│  INTAKE │────▶│ QUARANTINE │────▶│  AVAILABLE  │
└─────────┘     └────────────┘     └──────┬──────┘
     │                                     │     │
     └────────────────────────────────────▶│     │
                                           ▼     ▼
                                    ┌──────────┐ ┌─────────┐
                                    │FOSTER_CARE│ │ ADOPTED │
                                    └─────┬────┘ └─────────┘
                                          │           ▲
                                          └───────────┘
```

## Database Architecture

### Tables (3NF)
- `breeds` — Breed lookup
- `cats` — Core entity with CHECK-constrained status
- `foster_parents` — Capacity-managed foster providers
- `foster_placements` — Active placement tracking
- `medical_records` — Vet records (drives auto-quarantine)
- `adoption_applications` — Adopter applications
- `status_history` — Immutable audit log

### PL/pgSQL Trigger
`trg_medical_auto_quarantine` — Fires `AFTER INSERT ON medical_records`. When `requires_quarantine = TRUE`, automatically transitions the cat to `QUARANTINE` and logs the audit entry.

### Indexes
- Standard B-Tree indexes on all foreign keys and frequently filtered columns
- **Partial index** on `cats WHERE current_status = 'AVAILABLE'` — ~80% smaller than equivalent full index

## Testing

### SQL Trigger Tests
```bash
psql -U ninelives -d ninelives_db -f scripts/test_triggers.sql
```

### API Integration Tests
```bash
pip install pytest httpx
pytest tests/test_api.py -v
```

### Performance Benchmark
```bash
psql -U ninelives -d ninelives_db -f scripts/benchmark.sql
```

## Project Structure

```
9lives/
├── db/
│   └── schema.sql              # All DDL, constraints, trigger, indexes
├── scripts/
│   ├── seed.py                 # Faker-based data population
│   ├── test_triggers.sql       # SQL trigger test cases
│   └── benchmark.sql           # EXPLAIN ANALYZE comparison
├── app/
│   ├── main.py                 # FastAPI entry point
│   ├── core/
│   │   ├── config.py           # Pydantic Settings
│   │   └── database.py         # psycopg3 connection pool
│   ├── models/
│   │   └── models.py           # Pydantic schemas
│   ├── routers/
│   │   ├── cats.py             # Cat CRUD + status transitions
│   │   ├── foster.py           # Foster placement management
│   │   ├── medical.py          # Medical record insertion
│   │   └── analytics.py        # Shelter performance metrics
│   └── services/
│       ├── cat_service.py      # State machine + audit logging
│       ├── foster_service.py   # Capacity validation
│       └── analytics_service.py # CTE + window function queries
├── tests/
│   └── test_api.py             # API integration tests
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── README.md
```

## License

MIT
