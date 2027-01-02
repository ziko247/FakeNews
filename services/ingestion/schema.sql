CREATE TABLE IF NOT EXISTS events (
    id text PRIMARY KEY,
    title text NOT NULL,
    event_date date NOT NULL,
    city text NOT NULL,
    country_code text NOT NULL,
    concerned_country_codes text[] NOT NULL,
    summary text NOT NULL,
    annotation_language text NOT NULL,
    reported_in_common jsonb NOT NULL,
    disputed_claims jsonb NOT NULL
);

ALTER TABLE events ADD COLUMN IF NOT EXISTS search_titles text NOT NULL DEFAULT '';
ALTER TABLE events ADD COLUMN IF NOT EXISTS visible boolean NOT NULL DEFAULT true;
ALTER TABLE events ADD COLUMN IF NOT EXISTS category text
    CHECK (category IN ('conflits', 'catastrophes', 'accidents', 'incendies'));

CREATE TABLE IF NOT EXISTS media (
    id text PRIMARY KEY,
    name text NOT NULL,
    country_code text
);

CREATE TABLE IF NOT EXISTS articles (
    id text PRIMARY KEY,
    media_id text NOT NULL REFERENCES media(id),
    title text NOT NULL,
    url text NOT NULL UNIQUE,
    publication_date date NOT NULL,
    language text NOT NULL,
    reporting_credit text
);

CREATE TABLE IF NOT EXISTS coverages (
    event_id text NOT NULL REFERENCES events(id),
    article_id text NOT NULL REFERENCES articles(id),
    angle text NOT NULL,
    annotation_basis text NOT NULL CHECK (annotation_basis IN ('article_body', 'excerpt', 'title')),
    PRIMARY KEY (event_id, article_id)
);

CREATE TABLE IF NOT EXISTS coverage_candidates (
    provider text NOT NULL,
    event_key text NOT NULL,
    url text NOT NULL,
    article_uri text,
    title text,
    language text,
    source_uri text,
    source_name text,
    source_location jsonb,
    published_at timestamptz,
    observed_at timestamptz,
    is_duplicate boolean,
    original_article_uri text,
    PRIMARY KEY (provider, event_key, url)
);

CREATE TABLE IF NOT EXISTS collection_requests (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    requested_at timestamptz NOT NULL DEFAULT now(),
    query text NOT NULL,
    country_code text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'review', 'published', 'empty', 'failed')),
    event_key text,
    UNIQUE (query, country_code)
);

ALTER TABLE coverage_candidates ADD COLUMN IF NOT EXISTS reporting_credit text;
ALTER TABLE media ADD COLUMN IF NOT EXISTS media_type text
    CHECK (media_type IN ('broadcast','newspaper','magazine','independent','agency','unknown'));
ALTER TABLE articles ADD COLUMN IF NOT EXISTS genre text
    CHECK (genre IN ('news','analysis','editorial','opinion','verification','unknown'));
ALTER TABLE articles ADD COLUMN IF NOT EXISTS original_url text;

CREATE TABLE IF NOT EXISTS feed_state (
    url text PRIMARY KEY,
    attempted_at timestamptz NOT NULL,
    next_attempt timestamptz NOT NULL,
    last_success timestamptz,
    item_count integer,
    error text
);

CREATE TABLE IF NOT EXISTS feed_matches (
    request_id uuid REFERENCES collection_requests ON DELETE CASCADE,
    url text NOT NULL,
    PRIMARY KEY (request_id, url)
);

CREATE TABLE IF NOT EXISTS news_groups (
    url text PRIMARY KEY,
    anchor_url text NOT NULL,
    topic text NOT NULL
);

CREATE TABLE IF NOT EXISTS editor_account (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    salt bytea NOT NULL,
    password_hash bytea NOT NULL,
    session_hash bytea,
    expires_at timestamptz,
    failures integer NOT NULL DEFAULT 0,
    blocked_until timestamptz
);

CREATE TABLE IF NOT EXISTS reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parent uuid REFERENCES reviews,
    created_at timestamptz NOT NULL DEFAULT now(),
    version integer NOT NULL DEFAULT 1,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','draft','rejected','published','withdrawn','merged')),
    draft jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS review_log (
    review_id uuid NOT NULL REFERENCES reviews,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    action text NOT NULL,
    reason text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS event_comparisons (
    event_id text NOT NULL REFERENCES events(id),
    revision integer NOT NULL,
    validated_by text NOT NULL,
    validated_at timestamptz NOT NULL DEFAULT now(),
    declarations jsonb NOT NULL,
    PRIMARY KEY (event_id, revision)
);
