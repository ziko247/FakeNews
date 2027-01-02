from contextlib import contextmanager
from datetime import date
from json import load
from typing import Annotated, Literal
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

import psycopg
from fastapi import FastAPI, HTTPException, Query
from prometheus_fastapi_instrumentator import Instrumentator
from psycopg.rows import dict_row
from pydantic import BaseModel, Field
from admin import router
from comparisons import Comparison, read_comparison


Category = Literal["conflits", "catastrophes", "accidents", "incendies"]


class Location(BaseModel):
    city: str
    country_code: str


class EventSummary(BaseModel):
    id: str
    category: Category | None
    title: str
    date: date
    location: Location
    summary: str


class FeedItem(EventSummary):
    media_names: list[str]


class EventPage(BaseModel):
    events: list[FeedItem]
    next_offset: int | None


class SearchResults(BaseModel):
    events: list[FeedItem]


class Phrase(BaseModel):
    q: str = Field(min_length=1, max_length=250)


class MissingCountry(BaseModel):
    event_id: str = Field(min_length=1, max_length=250)
    country_code: str = Field(pattern="^[A-Z]{2}$")


class Media(BaseModel):
    id: str
    name: str
    media_type: str
    country_code: str | None


class Coverage(BaseModel):
    article_id: str
    title: str
    url: str
    publication_date: date
    language: str
    reporting_credit: str | None
    genre: str
    original_url: str | None
    media: Media
    angle: str
    annotation_basis: Literal["article_body", "excerpt", "title"]


class SourcedSummary(BaseModel):
    summary: str
    article_ids: list[str]


class Statement(SourcedSummary):
    attributed_to: str


class DisputedClaim(BaseModel):
    topic: str
    statements: list[Statement]


class EventDetail(EventSummary):
    concerned_country_codes: list[str]
    missing_coverage_country_codes: list[str]
    annotation_language: str
    reported_in_common: list[SourcedSummary]
    disputed_claims: list[DisputedClaim]
    coverages: list[Coverage]
    comparison: Comparison


app = FastAPI(title="FakeNews · Catalogue")
app.include_router(router)
Instrumentator(excluded_handlers=["/metrics", "/openapi.json"]).instrument(app).expose(app, include_in_schema=False)


@contextmanager
def read_catalog():
    try:
        with psycopg.connect(row_factory=dict_row, connect_timeout=3) as connection:
            # La fiche et ses couvertures doivent venir du même état du catalogue.
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            yield connection
    except (psycopg.OperationalError, psycopg.errors.UndefinedTable) as error:
        raise HTTPException(status_code=503, detail="Catalogue temporairement indisponible.") from error


FEED_SELECT = """
    SELECT id, category, title, event_date AS date, summary,
           jsonb_build_object('city', city, 'country_code', country_code) AS location,
           ARRAY(SELECT DISTINCT m.name FROM coverages c
                 JOIN articles a ON a.id = c.article_id JOIN media m ON m.id = a.media_id
                 WHERE c.event_id = events.id ORDER BY m.name) AS media_names
    FROM events
"""


@app.get("/events", response_model=EventPage)
def list_events(limit: Annotated[int, Query(ge=1, le=100)] = 20,
                offset: Annotated[int, Query(ge=0)] = 0, category: Category | None = None):
    with read_catalog() as connection:
        rows = connection.execute(FEED_SELECT + """
            WHERE visible AND (%s::text IS NULL OR category = %s)
            ORDER BY event_date DESC, id
            LIMIT %s OFFSET %s
        """, (category, category, limit + 1, offset)).fetchall()
    return {"events": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}


def clean_query(q):
    query = q.strip()
    if not query or "\x00" in query:
        raise HTTPException(status_code=422, detail="Saisissez une phrase ou des mots-clés.")
    return query


@app.post("/collections", status_code=202)
def request_collection(request: Phrase | MissingCountry):
    if isinstance(request, Phrase):
        query = " ".join(clean_query(request.q).casefold().split())
        country = ""
    else:
        query, country = clean_query(request.event_id), request.country_code
        if country not in get_event(query)["missing_coverage_country_codes"]:
            raise HTTPException(status_code=422, detail="Ce pays ne manque pas sur cette fiche.")
    try:
        with psycopg.connect(row_factory=dict_row, connect_timeout=3) as connection:
            return connection.execute("""
                INSERT INTO collection_requests (query, country_code) VALUES (%s, %s)
                ON CONFLICT (query, country_code) DO UPDATE
                SET status = CASE WHEN collection_requests.status = 'failed'
                                  OR (collection_requests.status = 'empty' AND (
                                      collection_requests.country_code <> '' OR EXISTS (
                                          SELECT 1 FROM feed_state WHERE last_success > collection_requests.requested_at)))
                                  THEN 'queued' ELSE collection_requests.status END,
                    requested_at = CASE WHEN collection_requests.status = 'queued'
                                        THEN collection_requests.requested_at ELSE now() END
                RETURNING id, status, CASE WHEN status='published' THEN event_key END AS event_id
            """, (query, country)).fetchone()
    except (psycopg.OperationalError, psycopg.errors.UndefinedTable) as error:
        raise HTTPException(status_code=503, detail="Collecte temporairement indisponible.") from error


@app.get("/collections/{request_id}")
def get_collection(request_id: UUID):
    with read_catalog() as connection:
        row = connection.execute("""
            SELECT id, status, CASE WHEN status='published' THEN event_key END AS event_id
            FROM collection_requests WHERE id = %s
        """, (request_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Collecte introuvable.")
        return row


@app.get("/search", response_model=SearchResults)
def search_catalog(q: Annotated[str, Query(min_length=1, max_length=250)], category: Category | None = None):
    params = {"q": clean_query(q)}
    if category:
        params["category"] = category

    try:
        with urlopen(f"http://search:8000/search?{urlencode(params)}", timeout=5) as response:
            event_ids = [match["id"] for match in load(response)["matches"]]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=503, detail="Recherche temporairement indisponible.") from error

    if not event_ids:
        return {"events": []}
    with read_catalog() as connection:
        events = connection.execute(FEED_SELECT + """
            WHERE visible AND id = ANY(%s)
            ORDER BY array_position(%s::text[], id)
        """, (event_ids, event_ids)).fetchall()
    return {"events": events}


@app.get("/events/{event_id}", response_model=EventDetail)
def get_event(event_id: str):
    with read_catalog() as connection:
        event = connection.execute("""
            SELECT id, category, title, event_date AS date, summary, concerned_country_codes,
                   jsonb_build_object('city', city, 'country_code', country_code) AS location,
                   annotation_language, reported_in_common, disputed_claims
            FROM events
            WHERE visible AND id = %s
        """, (event_id,)).fetchone()
        if event is None:
            raise HTTPException(status_code=404, detail="Événement introuvable.")

        coverages = connection.execute("""
            SELECT a.id AS article_id, a.title, a.url, a.publication_date, a.language, a.reporting_credit,
                   COALESCE(a.genre,'unknown') AS genre, a.original_url,
                   jsonb_build_object('id', m.id, 'name', m.name, 'country_code', m.country_code,
                                      'media_type', COALESCE(m.media_type,'unknown')) AS media,
                   c.angle, c.annotation_basis
            FROM coverages c
            JOIN articles a ON a.id = c.article_id
            JOIN media m ON m.id = a.media_id
            WHERE c.event_id = %s
            ORDER BY a.publication_date, a.id
        """, (event_id,)).fetchall()

        event["comparison"] = read_comparison(connection, event, coverages)

    covered_countries = {coverage["media"]["country_code"] for coverage in coverages}
    return dict(event, coverages=coverages, missing_coverage_country_codes=[
        country for country in event["concerned_country_codes"] if country not in covered_countries
    ])
