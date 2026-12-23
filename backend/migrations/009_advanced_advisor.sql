CREATE TABLE advisor_market_selections (
    request_id UUID PRIMARY KEY, selected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    body JSONB NOT NULL CHECK(jsonb_typeof(body)='object')
);
CREATE TABLE advisor_market_snapshots (
    id UUID PRIMARY KEY, market_key TEXT NOT NULL, content_hash TEXT NOT NULL,
    listing_as_of TIMESTAMPTZ NOT NULL, commodity_as_of TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(), body JSONB NOT NULL,
    UNIQUE(market_key,content_hash,listing_as_of,commodity_as_of)
);
CREATE INDEX advisor_market_snapshot_time ON advisor_market_snapshots(market_key,commodity_as_of DESC,listing_as_of DESC);
CREATE TABLE advisor_order_books (
    snapshot_id UUID NOT NULL REFERENCES advisor_market_snapshots(id), item_key TEXT NOT NULL,
    body JSONB NOT NULL, PRIMARY KEY(snapshot_id,item_key)
);
CREATE TABLE advisor_operations (
    id UUID PRIMARY KEY, request_id UUID NOT NULL, market_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('reserved','executed','settled','cancelled')),
    body JSONB NOT NULL
);
CREATE INDEX advisor_operations_status ON advisor_operations(status);
CREATE TABLE advisor_operation_events (
    id BIGSERIAL PRIMARY KEY, operation_id UUID NOT NULL REFERENCES advisor_operations(id),
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(), body JSONB NOT NULL
);
