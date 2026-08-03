-- ============================================================================
-- 9lives — EXPLAIN ANALYZE Benchmark
--
-- Compares query performance WITH and WITHOUT the partial index on
-- cats WHERE current_status = 'AVAILABLE'.
--
-- Run after seeding: psql -U ninelives -d ninelives_db -f scripts/benchmark.sql
-- ============================================================================

\echo '============================================================'
\echo '  9lives — Partial Index Performance Benchmark'
\echo '============================================================'

-- Force stats refresh
ANALYZE cats;

-- ============================================================================
-- STEP 1: Measure index sizes BEFORE dropping partial index
-- ============================================================================
\echo ''
\echo '--- Index sizes BEFORE ---'

SELECT
    indexname,
    pg_size_pretty(pg_relation_size(indexname::regclass)) AS index_size
FROM pg_indexes
WHERE tablename = 'cats'
ORDER BY indexname;


-- ============================================================================
-- STEP 2: Query using the PARTIAL index (idx_cats_available)
-- ============================================================================
\echo ''
\echo '--- EXPLAIN ANALYZE: Query AVAILABLE cats WITH partial index ---'
\echo ''

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT id, name, breed_id, age_years, weight_kg, sex, current_status
FROM cats
WHERE current_status = 'AVAILABLE';


-- ============================================================================
-- STEP 3: Drop the partial index
-- ============================================================================
\echo ''
\echo '--- Dropping partial index idx_cats_available ---'

DROP INDEX IF EXISTS idx_cats_available;
ANALYZE cats;


-- ============================================================================
-- STEP 4: Query WITHOUT partial index (relies on full B-Tree or seq scan)
-- ============================================================================
\echo ''
\echo '--- EXPLAIN ANALYZE: Query AVAILABLE cats WITHOUT partial index ---'
\echo ''

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT id, name, breed_id, age_years, weight_kg, sex, current_status
FROM cats
WHERE current_status = 'AVAILABLE';


-- ============================================================================
-- STEP 5: Recreate the partial index
-- ============================================================================
\echo ''
\echo '--- Recreating partial index ---'

CREATE INDEX idx_cats_available ON cats(id, name, breed_id)
    WHERE current_status = 'AVAILABLE';

ANALYZE cats;


-- ============================================================================
-- STEP 6: Verify the index is used again
-- ============================================================================
\echo ''
\echo '--- EXPLAIN ANALYZE: Query after re-creating partial index ---'
\echo ''

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT id, name, breed_id, age_years, weight_kg, sex, current_status
FROM cats
WHERE current_status = 'AVAILABLE';


-- ============================================================================
-- STEP 7: Compare index sizes
-- ============================================================================
\echo ''
\echo '--- Final index sizes ---'

SELECT
    indexname,
    pg_size_pretty(pg_relation_size(indexname::regclass)) AS index_size
FROM pg_indexes
WHERE tablename = 'cats'
ORDER BY indexname;

\echo ''
\echo '============================================================'
\echo '  Benchmark complete.'
\echo ''
\echo '  KEY OBSERVATIONS TO NOTE:'
\echo '  1. Partial index should be significantly smaller than full B-Tree'
\echo '  2. Partial index query should show "Index Scan" or "Bitmap Index Scan"'
\echo '  3. Without partial index, planner may use Seq Scan or idx_cats_status'
\echo '  4. Compare "Buffers: shared hit" values for cache efficiency'
\echo '============================================================'
