-- Only pointers to existing, protected ingestion output. No public write route.
-- A binding cannot authorize an import or manufacture a native scan timestamp.
CREATE TABLE advisor_auctionator_bindings (
    id UUID PRIMARY KEY, market_key TEXT NOT NULL,
    export_id BIGINT NOT NULL REFERENCES partial_exports(id),
    native_market_id BIGINT NOT NULL REFERENCES partial_markets(id),
    source_sha256 TEXT NOT NULL CHECK(source_sha256 ~ '^[0-9a-f]{64}$'),
    native_item_key TEXT NOT NULL, api_item_key TEXT NOT NULL,
    body JSONB NOT NULL,
    UNIQUE(market_key,export_id,native_market_id,native_item_key,source_sha256)
);
