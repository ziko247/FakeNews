"""Traiter les demandes sur les dossiers enregistrés, puis publier sur commande."""
import argparse
import json
import logging
from pathlib import Path

import psycopg


SOURCES = Path("/data/targeted")


def collect(connection, query, country):
    from import_candidates import import_batch

    if not SOURCES.is_dir():
        raise FileNotFoundError(SOURCES)
    for path in sorted(SOURCES.glob("*.json")):
        corpus = json.loads(path.read_text(encoding="utf-8"))
        event, = corpus["events"]
        if country:
            if event["id"] != query:
                continue
        else:
            document = " ".join([event["title"], event["location"]["city"], event["summary"]])
            matches, = connection.execute(
                "SELECT to_tsvector('french', %s) @@ plainto_tsquery('french', %s)", (document, query)
            ).fetchone()
            if not matches:
                continue

        media = {m["id"]: m for m in corpus["media"]}
        linked = {c["article_id"] for c in corpus["coverages"] if c["event_id"] == event["id"]}
        results = []
        for article in corpus["articles"]:
            source = media[article["media_id"]]
            if article["id"] not in linked or (country and source["country_code"] != country):
                continue
            results.append({"url": article["url"], "title": article["title"], "language": article["language"],
                            "source_name": source["name"], "provider_source_country": source["country_code"],
                            "original_url": corpus.get("original_urls", {}).get(article["url"]),
                            "review_label": "candidate"})
        if results:
            import_batch(connection, {"provider": "manual_review",
                                      "cases": [{"id": event["id"], "results": results}]})
            return event["id"]
    return None


def process_pending(connection):
    failures = 0
    for _ in range(10):
        with connection.transaction():
            job = connection.execute("""
                SELECT id, query, country_code FROM collection_requests
                WHERE status = 'queued' ORDER BY requested_at LIMIT 1 FOR UPDATE SKIP LOCKED
            """).fetchone()
            if not job:
                break
            request_id, query, country = job
            try:
                with connection.transaction():
                    event_key = collect(connection, query, country)
                    status = "review" if event_key else "empty"
                    if event_key and not country and connection.execute(
                        "SELECT 1 FROM events WHERE id = %s", (event_key,)
                    ).fetchone():
                        status = "published"
            except Exception:
                logging.exception("Échec de la collecte %s", request_id)
                status, event_key = "failed", None
                failures += 1
            connection.execute("UPDATE collection_requests SET status = %s, event_key = %s WHERE id = %s",
                               (status, event_key, request_id))
            print(request_id, status, event_key)
    return failures


def publish(connection, path):
    from import_demo import validate_corpus, write_catalog

    corpus = json.loads(path.read_text(encoding="utf-8"))
    event, = corpus["events"]
    with connection.transaction():
        jobs = connection.execute("""
            SELECT id FROM collection_requests
            WHERE event_key = %s AND country_code = '' AND status = 'review' FOR UPDATE
        """, (event["id"],)).fetchall()
        candidates = connection.execute("""
            SELECT COALESCE(original_article_uri, url) FROM coverage_candidates
            WHERE provider = 'manual_review' AND event_key = %s AND url = ANY(%s)
        """, (event["id"], [a["url"] for a in corpus["articles"]])).fetchall()
        if not jobs or len(set(candidates)) != len(corpus["articles"]):
            raise ValueError("Collecte absente, candidat manquant ou dépêche répétée.")
        write_catalog(connection, *validate_corpus(corpus))
        connection.execute("UPDATE collection_requests SET status = 'published' WHERE id = ANY(%s)",
                           ([row[0] for row in jobs],))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", type=Path, help="Dossier relu à publier")
    args = parser.parse_args()
    with psycopg.connect() as connection:
        if args.publish:
            publish(connection, args.publish)
            print("Dossier publié.")
        elif process_pending(connection):
            raise RuntimeError("Au moins une collecte a échoué.")
