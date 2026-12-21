from dataclasses import replace
import re
import time

import psycopg
from psycopg.types.json import Jsonb

from app.db.connection import connect
from app.db.trial import TrialDatabase
from app.ingestion.partial_contracts import Auctionator341Batch, PartialBatch
from app.ingestion.auctionator357 import Auctionator357Batch
from app.local_capture.decoder import CaptureEvidence
from app.ingestion.adapters.auctionator import PartialAdapterResult
from app.ingestion.partial_contracts import PartialImportResult
from app.ingestion.native_exports import NativeExportEvidence
from app.ingestion.local_lineage import local_export_identity, validate_local_binding


class PartialIngestionService:
    deadlock_attempts = 3

    def __init__(self, connection_factory=None, *, redact_errors=False, trial_target=None, authorized_capture_sha256=None):
        if trial_target is not None and (not isinstance(trial_target, TrialDatabase) or connection_factory is not None):
            raise ValueError("a TrialDatabase must exclusively own the trial connection")
        if authorized_capture_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", authorized_capture_sha256):
            raise ValueError("authorization must select one full capture SHA-256")
        self._authorized_capture_sha256 = authorized_capture_sha256
        self._connection_factory = connection_factory
        self._trial_target = trial_target
        self._redact_errors = redact_errors or trial_target is not None

    def _connect(self):
        if self._trial_target is not None:
            return self._trial_target.connection()
        return (self._connection_factory or connect)()

    def import_batch(self, result: PartialAdapterResult) -> PartialImportResult:
        extended = result.local_capture is not None or result.batch.source_version != "340" or result.batch.dataset in ("stress_test", "launch") or (
            result.native is not None and (
                result.native.decoder_version != "auctionator340-v1"
                or result.native.input_format not in ("lua_tables", "libcbor", "mixed")
                or result.native.provenance is not None
            )
        )
        if extended:
            if self._trial_target is None:
                raise ValueError("offline-only without verified metadata and a TrialDatabase target")
            if result.native is None or result.native.provenance is None:
                raise ValueError("verified capture provenance and native evidence are required")
            if result.native.decoder_version != "auctionator-v8-v2":
                raise ValueError("extended profiles require the versioned v8 decoder")
        # Pydantic trusts existing model instances, including the wider local
        # CaptureObservation subclass. Rebuild *every* batch from dictionaries
        # before a connection, retry or failed-run writer can be reached.
        if (result.batch.source_version == "357" and result.batch.dataset != "simulated"
                and self._authorized_capture_sha256 != result.source_hash):
            raise ValueError("specific_authentic_capture_authorization_required")
        batch_type = {"341": Auctionator341Batch, "357": Auctionator357Batch}.get(result.batch.source_version, PartialBatch)
        batch = batch_type.model_validate(result.batch.model_dump())
        result = replace(result, batch=batch)
        if not re.fullmatch(r"[0-9a-f]{64}", result.source_hash):
            raise ValueError("source_hash must be SHA-256")
        if result.native is not None:
            native_type = CaptureEvidence if batch.source_version == "357" else NativeExportEvidence
            native = native_type.model_validate(result.native.model_dump())
            result = replace(result, native=native)
            if native.provenance is not None:
                native.provenance.validate_context(result.batch, result.source_hash, native.markets, native.input_format)
            def identities(observations):
                return sorted((o.market_key, o.ruleset, o.item_key, o.external_item_id, o.key_kind,
                               -1 if o.scan_day is None else o.scan_day, o.statistic, o.value)
                              for o in observations)
            if identities(native.projected_observations()) != identities(result.batch.observations):
                raise ValueError("native evidence and normalized batch disagree")
        if result.local_capture is not None:
            result = replace(result, local_capture=validate_local_binding(result))
        elif result.batch.source_version in ("341", "357"):
            raise ValueError("format 341 requires verified local market identity and capture lineage")
        for attempt in range(self.deadlock_attempts):
            try:
                return self._import_batch(result)
            except psycopg.Error as error:
                if error.sqlstate == "40P01" and attempt + 1 < self.deadlock_attempts:
                    # Entire transaction (including the run) has rolled back.
                    time.sleep(0.01 * (2 ** attempt))
                    continue
                self._record_failure(result, error)
                raise

    def _record_failure(self, result, error):
        # Data and the attempted completed run have already rolled back.
        try:
            with self._connect() as connection:
                message = "Trial import failed; database details withheld." if self._redact_errors else str(error)
                self._create_run(connection, result, "failed", message)
        except psycopg.Error:
            pass

    @staticmethod
    def _basis(batch):
        return batch.scan_day_zero.isoformat() if batch.scan_day_zero else "unknown"

    def _create_run(self, connection, result, status, error=None):
        b = result.batch
        if b.source_version == "357":
            ready = connection.execute("SELECT 1 FROM public.schema_migrations WHERE id='007_auctionator_357_bigint.sql'").fetchone()
            if not ready:
                raise ValueError("trial destination requires migration 007 for 357")
        if result.local_capture is not None:
            try:
                ready = connection.execute(
                    "SELECT 1 FROM public.schema_migrations WHERE id='006_verified_local_lineage.sql'"
                ).fetchone()
            except psycopg.Error:
                raise ValueError("trial destination is not prepared for verified local lineage") from None
            if not ready:
                raise ValueError("trial destination is not prepared for verified local lineage")
        if b.source_version == "341" or (result.native and result.native.decoder_version == "auctionator-v8-v2"):
            try:
                ready = connection.execute(
                    "SELECT 1 FROM public.schema_migrations WHERE id='005_auctionator_341_provenance.sql'"
                ).fetchone()
            except psycopg.Error:
                raise ValueError("trial destination is not prepared for extended Auctionator metadata") from None
            if not ready:
                raise ValueError("trial destination is not prepared for extended Auctionator metadata")
        row = connection.execute(
            """INSERT INTO partial_import_runs
               (source_type, source_id, source_version, database_version, dataset,
                region, temporal_basis, source_hash, raw_reference, status,
                observations_seen, observations_changed, error_message)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,0,%s) RETURNING id""",
            (b.source_type, b.source_id, b.source_version, b.database_version, b.dataset,
             b.region, self._basis(b), result.source_hash, result.raw_reference, status,
             len(b.observations), error),
        ).fetchone()
        return row["id"]

    def _import_batch(self, result):
        b = result.batch
        with self._connect() as connection:
            with connection.transaction():
                run_id = self._create_run(connection, result, "completed")
                # Global phases: items, markets, native export, observations, link.
                # Market-dependent item order can invert locks between batches.
                items = {}
                item_entries = {o.item_key: o for o in b.observations}
                market_entries = {o.market_key: o for o in b.observations}
                if result.native is not None:
                    for market in result.native.markets:
                        market_entries[market.market_key] = market
                        for item in market.items:
                            item_entries[item.item_key] = item
                for key, o in sorted(item_entries.items()):
                    items[key] = self._lock_item(connection, o)
                markets = {}
                local_identities = result.local_capture.context.identities() if result.local_capture else {}
                for key, o in sorted(market_entries.items()):
                    markets[key] = (self._lock_market(connection, b, o, local_identities[key]) if local_identities
                                    else self._lock_market(connection, b, o))
                export_id, export_created = self._persist_export(connection, result, markets, items, run_id)
                changed = 0
                evidence_hash = result.evidence_hash if result.local_capture is None else None
                # Stable ordering also reduces deadlocks across overlapping imports.
                observations = sorted(b.observations, key=lambda o: (
                    o.market_key, o.item_key, -1 if o.scan_day is None else o.scan_day, o.statistic,
                ))
                if result.local_capture is not None:
                    # Local v2 persists immutable native facts once per economic
                    # state. Do not multiply accumulated 003 rows per observer or
                    # feed an unsupported 341 series into analytics.
                    binding = result.local_capture
                    connection.execute(
                        """INSERT INTO partial_capture_receipts
                           (import_id,export_id,source_sha256,market_sha256,acquired_at,archive_metadata,capture_context)
                           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                        (run_id,export_id,result.source_hash,binding.metadata.market_sha256,
                         binding.metadata.captured_at,Jsonb(binding.metadata.model_dump(mode="json")),
                         Jsonb(binding.context.model_dump(mode="json"))),
                    )
                else:
                    for o in observations:
                        changed += self._persist_observation(
                            connection, result, o, markets[o.market_key], items[o.item_key], run_id, evidence_hash,
                        )
                    self._validate_daily_coherence(connection, b, markets, items)
                status = "completed" if changed or export_created else "duplicate"
                connection.execute(
                    "UPDATE partial_import_runs SET status=%s, observations_changed=%s WHERE id=%s",
                    (status, changed, run_id),
                )
                if export_id is not None:
                    connection.execute(
                        """INSERT INTO partial_export_imports(import_id,export_id,input_format,decoder_version)
                           VALUES (%s,%s,%s,%s)""",
                        (run_id, export_id, result.native.input_format, result.native.decoder_version),
                    )
                return PartialImportResult(import_id=run_id, status=status,
                                           observations_seen=len(observations), observations_changed=changed,
                                           export_id=export_id,
                                           evidence_status="created" if export_created else "reused" if export_id else "unavailable",
                                           native_facts_seen=len(result.native.facts) if result.native else 0)

    def _persist_export(self, connection, result, markets, items, run_id):
        native, b = result.native, result.batch
        if native is None:
            return None, False
        local = result.local_capture is not None
        state_hash, manifest = local_export_identity(result) if local else (native.state_hash(b), native.manifest())
        canonical_version = 2 if local else native.canonical_version
        inserted = connection.execute(
            """INSERT INTO partial_exports
               (source_type,source_id,source_version,database_version,dataset,region,temporal_basis,
                canonical_version,state_hash,structure_manifest,native_fact_count,first_import_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (canonical_version,state_hash) DO NOTHING RETURNING id""",
            (b.source_type,b.source_id,b.source_version,b.database_version,b.dataset,b.region,self._basis(b),
             canonical_version,state_hash,Jsonb(manifest),len(native.facts),run_id),
        ).fetchone()
        columns = ("market_key", "ruleset", "item_key", "external_item_id", "key_kind",
                   "original_item_key", "native_field", "scan_day", "original_day_key", "value")
        facts = sorted(native.facts, key=lambda f: (f.market_key,f.item_key,
                       -1 if f.scan_day is None else f.scan_day,f.native_field))
        if inserted is None:
            header = connection.execute(
                "SELECT * FROM partial_exports WHERE canonical_version=%s AND state_hash=%s FOR UPDATE",
                (canonical_version,state_hash),
            ).fetchone()
            stored = connection.execute(
                """SELECT market_key,ruleset,item_key,external_item_id,key_kind,original_item_key,
                          native_field,scan_day,original_day_key,value FROM partial_export_facts
                   WHERE export_id=%s ORDER BY market_key COLLATE "C",item_key COLLATE "C",
                   scan_day NULLS FIRST,native_field""",
                (header["id"],),
            ).fetchall()
            expected = [{key: getattr(f,key) for key in columns} for f in facts]
            context = (b.source_type,b.source_id,b.source_version,b.database_version,b.dataset,b.region,self._basis(b))
            stored_context = tuple(header[key] for key in ("source_type","source_id","source_version",
                                   "database_version","dataset","region","temporal_basis"))
            stored_manifest = header["structure_manifest"]
            if local:
                # v2 is shared by observers; keep the first header intact and
                # preserve every observer's full provenance on its receipt.
                context = context[:1] + context[2:]
                stored_context = stored_context[:1] + stored_context[2:]
                stored_manifest = {k: v for k, v in stored_manifest.items() if k != "provenance"}
                manifest = {k: v for k, v in manifest.items() if k != "provenance"}
            if (not header["sealed"] or stored_manifest != manifest or stored != expected
                    or header["native_fact_count"] != len(facts) or stored_context != context):
                raise psycopg.errors.CheckViolation("canonical export identity collision or corrupt evidence")
            return header["id"], False
        export_id = inserted["id"]
        if b.source_version == "357":
            # Keep every COPY bounded by the existing statement timeout. All
            # chunks still share the one transaction and normal row triggers.
            for start in range(0,len(facts),10000):
                with connection.cursor().copy("""COPY partial_export_facts
                    (export_id,market_id,item_id,market_key,ruleset,item_key,external_item_id,key_kind,
                     original_item_key,native_field,scan_day,original_day_key,value) FROM STDIN""") as copy:
                    for f in facts[start:start+10000]:
                        copy.write_row((export_id,markets[f.market_key],items[f.item_key],
                                        *(getattr(f,key) for key in columns)))
        else:
            for f in facts:
                connection.execute(
                    """INSERT INTO partial_export_facts
                       (export_id,market_id,item_id,market_key,ruleset,item_key,external_item_id,key_kind,
                        original_item_key,native_field,scan_day,original_day_key,value)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (export_id,markets[f.market_key],items[f.item_key],*(getattr(f,key) for key in columns)),
                )
        connection.execute("UPDATE partial_exports SET sealed=TRUE WHERE id=%s", (export_id,))
        return export_id, True

    def _lock_item(self, connection, o):
        connection.execute(
            """INSERT INTO partial_items(item_key,external_item_id,key_kind)
               VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
            (o.item_key, o.external_item_id, o.key_kind),
        )
        return connection.execute(
            "SELECT id FROM partial_items WHERE item_key=%s FOR UPDATE", (o.item_key,),
        ).fetchone()["id"]

    def _lock_market(self, connection, batch, o, economic_identity=None):
        if economic_identity is not None:
            connection.execute(
                """INSERT INTO partial_markets(market_key,ruleset,region,dataset,economic_identity)
                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (o.market_key,o.ruleset,batch.region,batch.dataset,Jsonb(economic_identity)),
            )
            row = connection.execute(
                "SELECT id,ruleset FROM partial_markets WHERE economic_identity=%s FOR UPDATE",
                (Jsonb(economic_identity),),
            ).fetchone()
            if row["ruleset"] != o.ruleset:
                raise psycopg.IntegrityError("Verified economy conflicts with its existing ruleset")
            return row["id"]
        connection.execute(
            """INSERT INTO partial_markets(market_key,ruleset,region,dataset)
               VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (o.market_key, o.ruleset, batch.region, batch.dataset),
        )
        row = connection.execute(
            """SELECT id,ruleset FROM partial_markets
               WHERE market_key=%s AND region=%s AND dataset=%s
                 AND to_jsonb(partial_markets)->>'economic_identity' IS NULL FOR UPDATE""",
            (o.market_key, batch.region, batch.dataset),
        ).fetchone()
        if row["ruleset"] != o.ruleset:
            raise psycopg.IntegrityError("Market ruleset conflicts with previously imported evidence")
        return row["id"]

    def _validate_daily_coherence(self, connection, batch, markets, items):
        # Catalog item locks are held until commit, including when one statistic
        # did not exist yet. Row locks on observations alone cannot cover that gap.
        pairs = {(o.market_key, o.item_key, o.scan_day) for o in batch.observations if o.scan_day is not None}
        for market, item, day in sorted(pairs):
            values = dict((row["statistic"], row["value"]) for row in connection.execute(
                """SELECT statistic,value FROM partial_observations
                   WHERE market_id=%s AND item_id=%s AND source_id=%s AND source_type=%s
                     AND temporal_basis=%s AND scan_day=%s AND evidence_key='daily'""",
                (markets[market], items[item], batch.source_id, batch.source_type, self._basis(batch), day),
            ).fetchall())
            low, high = values.get("daily_minimum"), values.get("daily_highest_minimum")
            if low is not None and high is not None and low > high:
                raise psycopg.errors.CheckViolation("daily_minimum exceeds persisted daily_highest_minimum")

    def _persist_observation(self, connection, result, o, market_id, item_id, run_id, evidence_hash):
        b = result.batch
        # These are extrema across imported evidence, not GetPriceHistory of the
        # latest export. Native export evidence is persisted independently.
        # Never assign m to the most recent historical day.
        row = connection.execute(
            """INSERT INTO partial_observations
               (market_id,item_id,source_id,source_type,temporal_basis,scan_day,statistic,
                value,evidence_key,first_import_id,last_import_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (market_id,item_id,source_id,source_type,temporal_basis,
                            (COALESCE(scan_day,-1)),statistic,evidence_key)
               DO UPDATE SET value = CASE
                   WHEN EXCLUDED.statistic='daily_minimum'
                   THEN LEAST(partial_observations.value,EXCLUDED.value)
                   ELSE GREATEST(partial_observations.value,EXCLUDED.value) END,
                   last_import_id=EXCLUDED.last_import_id
               WHERE (EXCLUDED.statistic='daily_minimum' AND EXCLUDED.value<partial_observations.value)
                  OR (EXCLUDED.statistic<>'daily_minimum' AND EXCLUDED.value>partial_observations.value)
               RETURNING id""",
            (market_id, item_id, b.source_id, b.source_type, self._basis(b), o.scan_day,
             o.statistic, o.value, evidence_hash if o.scan_day is None else "daily", run_id, run_id),
        ).fetchone()
        return int(row is not None)
