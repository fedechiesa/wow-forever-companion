-- Personal configuration and explicitly entered in-game observations.
-- No reads/writes of protected partial exports, captures or historical extrema.
CREATE TABLE advisor_profile (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    revision INTEGER NOT NULL CHECK (revision > 0),
    body JSONB NOT NULL CHECK (jsonb_typeof(body) = 'object'),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE advisor_quotes (
    id UUID PRIMARY KEY,
    market_key TEXT NOT NULL,
    item_key TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    body JSONB NOT NULL CHECK (jsonb_typeof(body) = 'object')
);
CREATE INDEX advisor_quotes_market_time ON advisor_quotes (market_key, observed_at DESC);

CREATE TABLE advisor_farm_sessions (
    id UUID PRIMARY KEY,
    market_key TEXT NOT NULL,
    ended_at TIMESTAMPTZ NOT NULL,
    body JSONB NOT NULL CHECK (jsonb_typeof(body) = 'object')
);
CREATE INDEX advisor_sessions_market_time ON advisor_farm_sessions (market_key, ended_at DESC);
