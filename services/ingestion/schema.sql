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
