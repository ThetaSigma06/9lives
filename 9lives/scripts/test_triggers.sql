-- ============================================================================
-- 9lives — Trigger Test Cases
--
-- Tests the auto-quarantine trigger (trg_medical_auto_quarantine).
-- Run after seeding: psql -U ninelives -d ninelives_db -f scripts/test_triggers.sql
-- ============================================================================

\echo '============================================'
\echo '  9lives — Trigger Test Suite'
\echo '============================================'

BEGIN;

-- ============================================================================
-- TEST 1: Medical record with requires_quarantine = TRUE should auto-quarantine
-- ============================================================================
\echo ''
\echo 'TEST 1: Auto-quarantine trigger fires on quarantine-flagged medical record'

-- Insert a test cat in AVAILABLE status
INSERT INTO cats (name, age_years, weight_kg, sex, current_status)
VALUES ('TestCat_Trigger1', 3, 4.5, 'MALE', 'AVAILABLE')
RETURNING id AS test_cat_id;

-- Store the cat ID (we use the last inserted)
\set test_cat_1 '(SELECT id FROM cats WHERE name = ''TestCat_Trigger1'' LIMIT 1)'

-- Insert a quarantine-flagging medical record
INSERT INTO medical_records (cat_id, condition, requires_quarantine)
VALUES (:test_cat_1, 'Feline calicivirus detected', TRUE);

-- VERIFY: cat should now be in QUARANTINE
SELECT
    CASE
        WHEN current_status = 'QUARANTINE' THEN '✅ PASS — Cat auto-quarantined'
        ELSE '❌ FAIL — Expected QUARANTINE, got ' || current_status
    END AS test_1_result
FROM cats WHERE id = :test_cat_1;

-- VERIFY: status_history should have the auto-quarantine entry
SELECT
    CASE
        WHEN COUNT(*) > 0 THEN '✅ PASS — Audit log entry created'
        ELSE '❌ FAIL — No audit log entry found'
    END AS test_1_audit
FROM status_history
WHERE cat_id = :test_cat_1
  AND new_status = 'QUARANTINE'
  AND changed_by = 'auto_quarantine_trigger';


-- ============================================================================
-- TEST 2: Medical record with requires_quarantine = FALSE should NOT change status
-- ============================================================================
\echo ''
\echo 'TEST 2: Non-quarantine medical record does not change status'

INSERT INTO cats (name, age_years, weight_kg, sex, current_status)
VALUES ('TestCat_Trigger2', 2, 3.8, 'FEMALE', 'AVAILABLE')
RETURNING id AS test_cat_id;

\set test_cat_2 '(SELECT id FROM cats WHERE name = ''TestCat_Trigger2'' LIMIT 1)'

INSERT INTO medical_records (cat_id, condition, requires_quarantine)
VALUES (:test_cat_2, 'Routine vaccination', FALSE);

SELECT
    CASE
        WHEN current_status = 'AVAILABLE' THEN '✅ PASS — Status unchanged (still AVAILABLE)'
        ELSE '❌ FAIL — Expected AVAILABLE, got ' || current_status
    END AS test_2_result
FROM cats WHERE id = :test_cat_2;


-- ============================================================================
-- TEST 3: Quarantine record for ADOPTED cat should NOT change status
-- ============================================================================
\echo ''
\echo 'TEST 3: Quarantine flag on ADOPTED cat is safely ignored'

INSERT INTO cats (name, age_years, weight_kg, sex, current_status)
VALUES ('TestCat_Trigger3', 5, 5.0, 'MALE', 'ADOPTED')
RETURNING id AS test_cat_id;

\set test_cat_3 '(SELECT id FROM cats WHERE name = ''TestCat_Trigger3'' LIMIT 1)'

INSERT INTO medical_records (cat_id, condition, requires_quarantine)
VALUES (:test_cat_3, 'Post-adoption ringworm scare', TRUE);

SELECT
    CASE
        WHEN current_status = 'ADOPTED' THEN '✅ PASS — ADOPTED status preserved (trigger skipped)'
        ELSE '❌ FAIL — Expected ADOPTED, got ' || current_status
    END AS test_3_result
FROM cats WHERE id = :test_cat_3;


-- ============================================================================
-- TEST 4: Quarantine record for already-QUARANTINE cat is a no-op
-- ============================================================================
\echo ''
\echo 'TEST 4: Quarantine flag on already-QUARANTINE cat is a no-op'

INSERT INTO cats (name, age_years, weight_kg, sex, current_status)
VALUES ('TestCat_Trigger4', 1, 2.5, 'FEMALE', 'QUARANTINE')
RETURNING id AS test_cat_id;

\set test_cat_4 '(SELECT id FROM cats WHERE name = ''TestCat_Trigger4'' LIMIT 1)'

-- Count status_history entries before
SELECT COUNT(*) AS history_before
FROM status_history WHERE cat_id = :test_cat_4;

INSERT INTO medical_records (cat_id, condition, requires_quarantine)
VALUES (:test_cat_4, 'Additional URI symptoms', TRUE);

SELECT
    CASE
        WHEN current_status = 'QUARANTINE' THEN '✅ PASS — Already QUARANTINE, no change'
        ELSE '❌ FAIL — Expected QUARANTINE, got ' || current_status
    END AS test_4_result
FROM cats WHERE id = :test_cat_4;


\echo ''
\echo '============================================'
\echo '  All trigger tests completed.'
\echo '============================================'

-- Rollback test data to keep the database clean
ROLLBACK;
