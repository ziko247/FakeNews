from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query
from prometheus_fastapi_instrumentator import Instrumentator
from psycopg.rows import dict_row


app = FastAPI(title="FakeNews · Recherche")
Instrumentator(excluded_handlers=["/metrics", "/openapi.json"]).instrument(app).expose(app, include_in_schema=False)

SEARCH_EVENTS = """
    WITH query AS (
        SELECT tsvector_to_array(to_tsvector('french', translate(%s, '’', chr(39)))) AS terms
    ), documents AS (
        SELECT id, event_date,
               tsvector_to_array(to_tsvector('french', translate(title || ' ' || city, '’', chr(39)))) AS heading,
               tsvector_to_array(to_tsvector('french', translate(summary || ' ' || search_titles, '’', chr(39)))) AS body
        FROM events
        WHERE visible AND (%s::text IS NULL OR category = %s)
    )
    SELECT id, matches.total + 3 * matches.heading AS score
    FROM documents CROSS JOIN query
    CROSS JOIN LATERAL (
        SELECT count(*) FILTER (WHERE term = ANY(documents.heading) OR term = ANY(documents.body)) AS total,
               count(*) FILTER (WHERE term = ANY(documents.heading)) AS heading
        FROM unnest(query.terms) AS term
    ) AS matches
    WHERE matches.total >= LEAST(2, cardinality(query.terms))
      AND 2 * matches.total >= cardinality(query.terms)
      AND cardinality(query.terms) > 0
    ORDER BY score DESC, event_date DESC, id
    LIMIT 10
"""


@app.get("/search")
def search_events(q: Annotated[str, Query(min_length=1, max_length=250)],
                  category: Literal["conflits", "catastrophes", "accidents", "incendies"] | None = None):
    query = q.strip()
    if not query or "\x00" in query:
        raise HTTPException(status_code=422, detail="Saisissez une phrase ou des mots-clés.")

    try:
        with psycopg.connect(row_factory=dict_row, connect_timeout=2) as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute("SET LOCAL statement_timeout = '2s'")
            matches = connection.execute(SEARCH_EVENTS, (query, category, category)).fetchall()
    except (psycopg.OperationalError, psycopg.errors.UndefinedTable, psycopg.errors.QueryCanceled) as error:
        raise HTTPException(status_code=503, detail="Recherche temporairement indisponible.") from error

    return {"matches": matches}
