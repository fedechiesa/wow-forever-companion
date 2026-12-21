-- Manual migration; apply only to a separately authorized destination.
-- Widen immutable native v2 facts only. Legacy 003/3A/3B remain INTEGER.
ALTER TABLE partial_export_facts ALTER COLUMN value TYPE BIGINT;
ALTER TABLE partial_export_facts ADD CONSTRAINT partial_native_availability_int32
    CHECK (native_field <> 'a' OR value <= 2147483647);
ALTER TABLE partial_exports DROP CONSTRAINT partial_exports_native_fact_count_check;
ALTER TABLE partial_exports ADD CONSTRAINT partial_exports_native_fact_count_check
    CHECK (native_fact_count BETWEEN 1 AND CASE WHEN source_version='357' THEN 1000000 ELSE 200000 END);
ALTER TABLE partial_exports DROP CONSTRAINT partial_exports_source_version_check;
ALTER TABLE partial_exports ADD CONSTRAINT partial_exports_source_version_check CHECK(source_version IN ('340','341','357'));
ALTER TABLE partial_exports DROP CONSTRAINT partial_exports_dataset_check;
ALTER TABLE partial_exports ADD CONSTRAINT partial_exports_dataset_check CHECK(dataset IN ('real','simulated','stress_test','launch') AND (dataset NOT IN ('stress_test','launch') OR source_version IN ('341','357')));
ALTER TABLE partial_import_runs DROP CONSTRAINT partial_import_runs_source_version_check;
ALTER TABLE partial_import_runs ADD CONSTRAINT partial_import_runs_source_version_check CHECK(source_version IN ('340','341','357'));
ALTER TABLE partial_import_runs DROP CONSTRAINT partial_import_runs_dataset_check;
ALTER TABLE partial_import_runs ADD CONSTRAINT partial_import_runs_dataset_check CHECK(dataset IN ('real','simulated','stress_test','launch') AND (dataset NOT IN ('stress_test','launch') OR source_version IN ('341','357')));
ALTER TABLE partial_exports DROP CONSTRAINT partial_local_export_manifest_check;
ALTER TABLE partial_exports ADD CONSTRAINT partial_local_export_manifest_check CHECK (
    (canonical_version=1 AND dataset <> 'launch') OR
    (canonical_version=2 AND source_version IN ('341','357') AND temporal_basis='unknown'
     AND COALESCE(jsonb_typeof(structure_manifest->'market_identities')='object', FALSE)));
ALTER TABLE partial_exports ADD CONSTRAINT partial_357_native_only CHECK(source_version <> '357' OR canonical_version=2);
-- Avoid detoasting the full item manifest for every native fact. This small
-- cache is derived once, CHECKed against the manifest and sealed with its parent.
-- Existing sealed headers retain NULL; there is no historical evidence rewrite.
ALTER TABLE partial_exports ADD COLUMN market_identity_cache JSONB;
ALTER TABLE partial_exports ADD CONSTRAINT partial_market_identity_cache_check CHECK (
    (market_identity_cache IS NULL AND source_version <> '357') OR
    COALESCE(market_identity_cache=structure_manifest->'market_identities',FALSE));
CREATE FUNCTION partial_initialize_identity_cache() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.market_identity_cache := NEW.structure_manifest->'market_identities';
    RETURN NEW;
END;
$$;
CREATE TRIGGER partial_identity_cache BEFORE INSERT ON partial_exports
    FOR EACH ROW EXECUTE FUNCTION partial_initialize_identity_cache();
CREATE OR REPLACE FUNCTION partial_guard_export_child() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE parent partial_exports%ROWTYPE; run partial_import_runs%ROWTYPE; identity JSONB;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'export facts and import links are append-only' USING ERRCODE='23514';
    END IF;
    SELECT * INTO parent FROM partial_exports WHERE id=NEW.export_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'export parent not found' USING ERRCODE='23503';
    END IF;
    IF TG_TABLE_NAME='partial_export_facts' THEN
        IF NEW.value > 2147483647 AND (parent.source_version <> '357' OR NEW.native_field='a') THEN
            RAISE EXCEPTION '64-bit prices require 357; availability remains int32' USING ERRCODE='23514';
        END IF;
        IF parent.sealed THEN
            RAISE EXCEPTION 'cannot append facts to sealed export' USING ERRCODE='23514';
        END IF;
        IF parent.canonical_version=2 THEN
            SELECT economic_identity INTO identity FROM partial_markets WHERE id=NEW.market_id;
            IF identity IS NULL OR identity IS DISTINCT FROM COALESCE(parent.market_identity_cache,parent.structure_manifest->'market_identities')->NEW.market_key THEN
                RAISE EXCEPTION 'native fact market disagrees with verified economy' USING ERRCODE='23514';
            END IF;
        END IF;
    ELSE
        IF NOT parent.sealed THEN
            RAISE EXCEPTION 'import link requires sealed export' USING ERRCODE='23514';
        END IF;
        SELECT * INTO run FROM partial_import_runs WHERE id=NEW.import_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'import run not found' USING ERRCODE='23503';
        END IF;
        IF parent.canonical_version=1 THEN
            IF run.status='failed' OR
               ROW(run.source_type,run.source_id,run.source_version,run.database_version,run.dataset,run.region,run.temporal_basis)
                 IS DISTINCT FROM
               ROW(parent.source_type,parent.source_id,parent.source_version,parent.database_version,parent.dataset,parent.region,parent.temporal_basis) THEN
                RAISE EXCEPTION 'import/export context mismatch' USING ERRCODE='23514';
            END IF;
        ELSIF run.status='failed' OR NOT EXISTS (
            SELECT 1 FROM partial_capture_receipts r WHERE r.import_id=NEW.import_id AND r.export_id=NEW.export_id
              AND r.archive_metadata->>'input_format'=NEW.input_format
              AND NEW.decoder_version='auctionator-v8-v2'
        ) THEN
            RAISE EXCEPTION 'verified local receipt required for shared export reception' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE INDEX partial_export_item_page ON partial_export_facts(export_id,market_id,item_key COLLATE "C",scan_day);
