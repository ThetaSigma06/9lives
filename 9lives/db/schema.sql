-- ============================================================================
-- 9lives: Feline Rescue & Adoption Management Engine
-- PostgreSQL Schema (v1.0)
--
-- Single-file DDL: tables, constraints, trigger, indexes
-- Designed for PostgreSQL 16+
-- ============================================================================

BEGIN;

-- ============================================================================
-- 1. BREEDS — Lookup table for cat breeds
-- ============================================================================
CREATE TABLE IF NOT EXISTS breeds (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE breeds IS 'Breed reference/lookup table';

-- ============================================================================
-- 2. CATS — Core entity tracking each animal through the lifecycle
--
-- Status lifecycle: INTAKE → QUARANTINE → FOSTER_CARE → AVAILABLE → ADOPTED
-- Valid transitions enforced in application layer (cat_service.py)
-- ============================================================================
CREATE TABLE IF NOT EXISTS cats (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    breed_id        INTEGER REFERENCES breeds(id) ON DELETE SET NULL,
    age_years       INTEGER NOT NULL CHECK (age_years >= 0),
    weight_kg       NUMERIC(5,2) NOT NULL CHECK (weight_kg > 0),
    sex             VARCHAR(10) NOT NULL CHECK (sex IN ('MALE', 'FEMALE')),
    color           VARCHAR(50),
    microchip_id    VARCHAR(50) UNIQUE,
    current_status  VARCHAR(20) NOT NULL DEFAULT 'INTAKE'
                    CHECK (current_status IN (
                        'INTAKE', 'QUARANTINE', 'FOSTER_CARE', 'AVAILABLE', 'ADOPTED'
                    )),
    intake_date     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE cats IS 'Core cat entity — tracks each animal through the 5-state lifecycle';
COMMENT ON COLUMN cats.current_status IS 'VARCHAR + CHECK used instead of ENUM for easier schema evolution';

-- ============================================================================
-- 3. FOSTER_PARENTS — Registered foster care providers
-- ============================================================================
CREATE TABLE IF NOT EXISTS foster_parents (
    id              SERIAL PRIMARY KEY,
    first_name      VARCHAR(100) NOT NULL,
    last_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    phone           VARCHAR(20) NOT NULL UNIQUE,
    address         TEXT,
    max_capacity    INTEGER NOT NULL DEFAULT 2 CHECK (max_capacity >= 1),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE foster_parents IS 'Registered foster care providers with capacity limits';
COMMENT ON COLUMN foster_parents.max_capacity IS 'Maximum number of cats this foster parent can house simultaneously';

-- ============================================================================
-- 4. FOSTER_PLACEMENTS — Junction table: cat ↔ foster parent assignments
--
-- Active placement = end_date IS NULL
-- Capacity validation & double-placement prevention in application layer
-- ============================================================================
CREATE TABLE IF NOT EXISTS foster_placements (
    id                  SERIAL PRIMARY KEY,
    cat_id              INTEGER NOT NULL REFERENCES cats(id) ON DELETE CASCADE,
    foster_parent_id    INTEGER NOT NULL REFERENCES foster_parents(id) ON DELETE CASCADE,
    start_date          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    end_date            TIMESTAMPTZ,
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- end_date must be after start_date when set
    CONSTRAINT chk_placement_dates CHECK (end_date IS NULL OR end_date >= start_date)
);

COMMENT ON TABLE foster_placements IS 'Tracks which cat is placed with which foster parent and when';

-- ============================================================================
-- 5. MEDICAL_RECORDS — Veterinary records linked to each cat
--
-- When requires_quarantine = TRUE, the auto-quarantine trigger fires
-- ============================================================================
CREATE TABLE IF NOT EXISTS medical_records (
    id                  SERIAL PRIMARY KEY,
    cat_id              INTEGER NOT NULL REFERENCES cats(id) ON DELETE CASCADE,
    record_date         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    condition           VARCHAR(200) NOT NULL,
    treatment           TEXT,
    veterinarian        VARCHAR(200),
    requires_quarantine BOOLEAN NOT NULL DEFAULT FALSE,
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE medical_records IS 'Veterinary medical history; requires_quarantine drives auto-quarantine trigger';

-- ============================================================================
-- 6. ADOPTION_APPLICATIONS — Prospective adopter applications
-- ============================================================================
CREATE TABLE IF NOT EXISTS adoption_applications (
    id              SERIAL PRIMARY KEY,
    cat_id          INTEGER NOT NULL REFERENCES cats(id) ON DELETE CASCADE,
    applicant_name  VARCHAR(200) NOT NULL,
    applicant_email VARCHAR(255) NOT NULL,
    applicant_phone VARCHAR(20),
    status          VARCHAR(20) NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'WITHDRAWN')),
    application_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decision_date   TIMESTAMPTZ,
    notes           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE adoption_applications IS 'Tracks adoption applications from prospective adopters';

-- ============================================================================
-- 7. STATUS_HISTORY — Audit log for cat status transitions
--
-- Populated by application layer (cat_service.py) on every status change
-- ============================================================================
CREATE TABLE IF NOT EXISTS status_history (
    id          SERIAL PRIMARY KEY,
    cat_id      INTEGER NOT NULL REFERENCES cats(id) ON DELETE CASCADE,
    old_status  VARCHAR(20) NOT NULL
                CHECK (old_status IN (
                    'INTAKE', 'QUARANTINE', 'FOSTER_CARE', 'AVAILABLE', 'ADOPTED'
                )),
    new_status  VARCHAR(20) NOT NULL
                CHECK (new_status IN (
                    'INTAKE', 'QUARANTINE', 'FOSTER_CARE', 'AVAILABLE', 'ADOPTED'
                )),
    changed_by  VARCHAR(100) NOT NULL DEFAULT 'system',
    changed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes       TEXT
);

COMMENT ON TABLE status_history IS 'Immutable audit log of every cat status transition';

-- ============================================================================
-- INDEXES
-- ============================================================================

-- Standard B-Tree indexes for common query patterns
CREATE INDEX idx_cats_status          ON cats(current_status);
CREATE INDEX idx_cats_breed           ON cats(breed_id);
CREATE INDEX idx_cats_intake_date     ON cats(intake_date);

CREATE INDEX idx_foster_placements_cat     ON foster_placements(cat_id);
CREATE INDEX idx_foster_placements_parent  ON foster_placements(foster_parent_id);

CREATE INDEX idx_medical_records_cat       ON medical_records(cat_id);
CREATE INDEX idx_medical_records_date      ON medical_records(record_date);

CREATE INDEX idx_adoption_apps_cat         ON adoption_applications(cat_id);
CREATE INDEX idx_adoption_apps_status      ON adoption_applications(status);

CREATE INDEX idx_status_history_cat        ON status_history(cat_id);
CREATE INDEX idx_status_history_changed_at ON status_history(changed_at);

-- ============================================================================
-- PARTIAL INDEX — Performance benchmark demo
--
-- WHY: At any given time, only ~10-20% of cats have status = 'AVAILABLE'.
-- A full B-Tree on current_status indexes ALL rows across all 5 states.
-- This partial index ONLY indexes the available subset:
--   • ~80% smaller than the full index
--   • Stays in PostgreSQL buffer cache longer → faster reads
--   • Reduced write overhead: only updated when a cat enters/leaves AVAILABLE
--   • The query planner uses it when WHERE current_status = 'AVAILABLE'
--
-- See scripts/benchmark.sql for EXPLAIN ANALYZE comparison.
-- ============================================================================
CREATE INDEX idx_cats_available ON cats(id, name, breed_id)
    WHERE current_status = 'AVAILABLE';

-- ============================================================================
-- TRIGGER: Auto-Quarantine on Medical Record Insert
--
-- PURPOSE: When a veterinary record is added with requires_quarantine = TRUE,
-- automatically move the cat to QUARANTINE status. This demonstrates
-- database-level business rule enforcement via PL/pgSQL triggers.
--
-- GUARD RAILS:
--   • Skips if cat is already in QUARANTINE (no-op)
--   • Skips if cat is ADOPTED (prevents invalid terminal-state transition)
--   • Also inserts an audit row into status_history for traceability
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_auto_quarantine()
RETURNS TRIGGER AS $$
DECLARE
    v_current_status VARCHAR(20);
BEGIN
    -- Only act when the medical record flags quarantine
    IF NEW.requires_quarantine = TRUE THEN
        -- Fetch the cat's current status
        SELECT current_status INTO v_current_status
        FROM cats
        WHERE id = NEW.cat_id;

        -- Guard: skip if already quarantined or adopted (terminal state)
        IF v_current_status IS NOT NULL
           AND v_current_status NOT IN ('QUARANTINE', 'ADOPTED') THEN

            -- Update the cat's status to QUARANTINE
            UPDATE cats
            SET current_status = 'QUARANTINE',
                updated_at = NOW()
            WHERE id = NEW.cat_id;

            -- Log the transition in the audit table
            INSERT INTO status_history (cat_id, old_status, new_status, changed_by, notes)
            VALUES (
                NEW.cat_id,
                v_current_status,
                'QUARANTINE',
                'auto_quarantine_trigger',
                'Triggered by medical record #' || NEW.id || ': ' || NEW.condition
            );
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_medical_auto_quarantine
    AFTER INSERT ON medical_records
    FOR EACH ROW
    EXECUTE FUNCTION fn_auto_quarantine();

COMMENT ON FUNCTION fn_auto_quarantine() IS
    'Automatically quarantines a cat when a medical record with requires_quarantine=TRUE is inserted';

-- ============================================================================
-- UPDATED_AT auto-refresh (lightweight helper triggers)
-- ============================================================================
CREATE OR REPLACE FUNCTION fn_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_cats_updated_at
    BEFORE UPDATE ON cats
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

CREATE TRIGGER trg_foster_parents_updated_at
    BEFORE UPDATE ON foster_parents
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

CREATE TRIGGER trg_adoption_apps_updated_at
    BEFORE UPDATE ON adoption_applications
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

COMMIT;
