"""Chercher dans les dossiers et les titres RSS, puis publier sur commande."""
import argparse
import json
import logging
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb


SOURCES = Path("/data/targeted")
# Les autres fichiers, dont les JO de Paris, servent uniquement aux expériences DVC.
REVIEW_FILES = ("baltimore_bridge.json", "notre_dame.json")


def enqueue_local(db, corpus):
    """Un dossier de démonstration demandé suit la même validation que les flux."""
    from import_demo import validate_corpus
    _, tables = validate_corpus(corpus)
    event, = tables["events"]
    db.execute("LOCK TABLE reviews IN SHARE ROW EXCLUSIVE MODE")
    if db.execute("SELECT 1 FROM events WHERE id=%s", (event["id"],)).fetchone():
        return
    media = {m["id"]: m for m in tables["media"]}
    annotations = {c["article_id"]: c for c in tables["coverages"]}
    sources = []
    for article in tables["articles"]:
        url = article["url"]
        if db.execute("""SELECT 1 FROM reviews, jsonb_array_elements(draft->'sources') s
                         WHERE s->>'url'=%s""", (url,)).fetchone():
            continue
        outlet = media[article["media_id"]]
        coverage = annotations[article["id"]]
        sources.append(dict(url=url, title=article["title"], name=outlet["name"],
                            language=article["language"], date=article["publication_date"],
                            credit=article.get("reporting_credit") or "", country=outlet.get("country_code") or "",
                            original=corpus.get("original_urls", {}).get(url),
                            angle=coverage["angle"], basis=coverage["annotation_basis"]))
    if sources:
        draft = dict(title=event["title"], category=event["category"], summary=event["summary"],
                     city=event["city"], date=event["date"], country=event["country_code"],
                     countries=", ".join(event["concerned_country_codes"]), sources=sources)
        db.execute("INSERT INTO reviews (draft) VALUES (%s)", (Jsonb(draft),))


def collect(connection, query, country):
    from import_candidates import import_batch

    if not SOURCES.is_dir():
        raise FileNotFoundError(SOURCES)
    if country:
        # Un lien repéré pour un pays peut attendre la revue sans fiche déjà rédigée.
        batch = json.loads((SOURCES / "local_sources.json").read_text(encoding="utf-8"))
        for case in batch["cases"]:
            if case["id"] == query:
                case["results"] = [r for r in case["results"] if r["provider_source_country"] == country]
                if import_batch(connection, {"provider": batch["provider"], "cases": [case]}):
                    return query
    for filename in REVIEW_FILES:
        path = SOURCES / filename
        corpus = json.loads(path.read_text(encoding="utf-8"))
        event, = corpus["events"]
        if country:
            if event["id"] != query:
                continue
        else:
            document = " ".join([event["title"], event["location"]["city"], event["summary"],
                                 event.get("search_titles", "")])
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
            if not country and connection.execute("SELECT 1 FROM editor_account").fetchone():
                enqueue_local(connection, corpus)
            return event["id"]
    return None


def publish_local_sources(connection, *, diversity=False):
    """Ajouter les angles relus aux fiches existantes, même sans demande du lecteur."""
    from import_candidates import import_batch
    from publish_coverage import publish_coverage

    private = connection.execute("SELECT 1 FROM editor_account").fetchone()
    if diversity and not private:
        raise ValueError("Initialisez la rédaction avant de proposer ces publications.")
    filename = "diversity.json" if diversity else "local_sources.json"
    batch = json.loads((SOURCES / filename).read_text(encoding="utf-8"))
    if diversity:
        import_batch(connection, batch)
    for case in batch["cases"]:
        event_id = case["id"]
        with connection.transaction():
            event = connection.execute("""SELECT title,category,event_date,city,country_code,summary
                                          FROM events WHERE visible AND id=%s""", (event_id,)).fetchone()
            if not event:
                continue
            for row in case["results"]:
                if row["review_label"] != "same_episode" or not row.get("angle"):
                    continue
                if connection.execute("""
                    SELECT 1 FROM coverages c JOIN articles a ON a.id=c.article_id
                    WHERE c.event_id=%s AND a.url=%s
                """, (event_id, row["url"])).fetchone():
                    continue
                if private:
                    connection.execute("LOCK TABLE reviews IN SHARE ROW EXCLUSIVE MODE")
                    if connection.execute("""SELECT 1 FROM reviews, jsonb_array_elements(draft->'sources') s
                                             WHERE s->>'url'=%s""", (row["url"],)).fetchone():
                        continue
                    source = dict(url=row["url"], title=row["title"], language=row["language"],
                                  name=row["source_name"], country=row.get("provider_source_country", ""),
                                  genre=row.get("genre", "unknown"), media_type=row.get("media_type", "unknown"),
                                  credit=row.get("reporting_credit") or "", date=row["publication_date"],
                                  basis="excerpt", angle=row["angle"], original=row.get("original_url"))
                    draft = dict(attachment=event_id, title=event[0], category=event[1] or "",
                                 date=event[2].isoformat(), city=event[3], country=event[4],
                                 summary=event[5], sources=[source])
                    connection.execute("INSERT INTO reviews (draft) VALUES (%s)", (Jsonb(draft),))
                    continue
                import_batch(connection, {"provider": batch["provider"],
                                          "cases": [{"id": event_id, "results": [row]}]})
                article = {key: row[key] for key in ("media_id", "title", "url", "language",
                                                     "publication_date", "reporting_credit")}
                publish_coverage(connection, {
                    "provider": batch["provider"],
                    "media": {"id": row["media_id"], "name": row["source_name"],
                              "country_code": row["provider_source_country"]},
                    "article": dict(article, id=row["article_id"]),
                    "coverage": {"event_id": event_id, "article_id": row["article_id"],
                                 "angle": row["angle"], "annotation_basis": "excerpt"},
                })
                print("Couverture ajoutée", event_id, row["source_name"])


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
                    if not event_key and not country:
                        # On ne déduit jamais le pays du média de la langue du flux.
                        matches = connection.execute("""
                            INSERT INTO feed_matches (request_id, url)
                            SELECT %s, c.url FROM coverage_candidates c
                            LEFT JOIN news_groups g ON g.url=c.url
                            WHERE (provider='global_voices' OR (provider='newsapi' AND g.url IS NOT NULL))
                              AND observed_at > now() - interval '7 days'
                              AND (to_tsvector('simple', title) @@ plainto_tsquery('simple', %s)
                                   OR g.anchor_url IN (
                                     SELECT n.anchor_url FROM news_groups n JOIN coverage_candidates a ON a.url=n.url
                                     WHERE a.provider IN ('newsapi','global_voices')
                                       AND to_tsvector('simple', a.title) @@ plainto_tsquery('simple', %s)))
                            ORDER BY published_at DESC LIMIT 10 ON CONFLICT DO NOTHING
                        """, (request_id, query, query))
                        if matches.rowcount:
                            status = "review"
                    if event_key and not country:
                        connection.execute("""INSERT INTO feed_matches (request_id,url)
                            SELECT %s,url FROM coverage_candidates WHERE provider='manual_review'
                            AND event_key=%s ON CONFLICT DO NOTHING""", (request_id, event_key))
                        existing = connection.execute("""SELECT e.id FROM events e JOIN coverages c ON c.event_id=e.id
                            JOIN articles a ON a.id=c.article_id JOIN feed_matches f ON f.url=a.url
                            WHERE f.request_id=%s AND e.visible LIMIT 1""", (request_id,)).fetchone()
                        if existing:
                            status, event_key = "published", existing[0]
            except Exception:
                logging.exception("Échec de la collecte %s", request_id)
                status, event_key = "failed", None
                failures += 1
            connection.execute("UPDATE collection_requests SET status = %s, event_key = %s WHERE id = %s",
                               (status, event_key, request_id))
            print(request_id, status, event_key)
    return failures


def check_feed_review(connection, request_id, tables):
    event, = tables["events"]
    media, = tables["media"]
    article, = tables["articles"]
    coverage, = tables["coverages"]
    if (article["media_id"] != media["id"] or coverage["article_id"] != article["id"]
            or coverage["event_id"] != event["id"]):
        raise ValueError("Rattachement Global Voices invalide.")
    match = connection.execute("""
        SELECT c.title, c.language, c.source_name, c.provider FROM collection_requests r
        JOIN feed_matches m ON m.request_id=r.id
        JOIN coverage_candidates c ON c.url=m.url AND c.provider IN ('global_voices','newsapi')
        WHERE r.id=%s AND r.status='review' AND r.event_key IS NULL AND m.url=%s FOR UPDATE OF r
    """, (request_id, article["url"])).fetchone()
    if not match or match[:3] != (article["title"], article["language"], media["name"]):
        raise ValueError("La revue doit reprendre le candidat RSS de la demande.")
    if match[3] == "global_voices" and (media["id"] != "global-voices" or media["country_code"] is not None):
        raise ValueError("Rattachement Global Voices invalide.")
    # write_catalog sait aussi mettre à jour les dossiers de démo. Ici, création uniquement.
    connection.execute("LOCK TABLE events, media, articles IN SHARE ROW EXCLUSIVE MODE")
    if connection.execute("""
        SELECT 1 FROM events WHERE id=%s
        UNION ALL SELECT 1 FROM articles WHERE id=%s OR url=%s
        UNION ALL SELECT 1 FROM media WHERE id=%s AND (name<>%s OR country_code IS NOT NULL)
    """, (event["id"], article["id"], article["url"], media["id"], media["name"])).fetchone():
        raise ValueError("La revue RSS ne peut pas remplacer une publication existante.")


def publish(connection, path, request_id=None):
    from import_demo import validate_corpus, write_catalog

    corpus = json.loads(path.read_text(encoding="utf-8"))
    event, = corpus["events"]
    with connection.transaction():
        if request_id:
            language, tables = validate_corpus(corpus)
            check_feed_review(connection, request_id, tables)
            write_catalog(connection, language, tables)
            connection.execute("UPDATE collection_requests SET status='published', event_key=%s WHERE id=%s",
                               (event["id"], request_id))
            return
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", type=Path, help="Dossier relu à publier")
    mode.add_argument("--diversity", action="store_true", help="Proposer deux sources de Minab à la rédaction")
    parser.add_argument("--request", type=UUID, help="Identifiant de la demande RSS relue")
    args = parser.parse_args()
    if args.request and not args.publish:
        parser.error("--request nécessite --publish")
    with psycopg.connect() as connection:
        if args.diversity:
            publish_local_sources(connection, diversity=True)
        elif args.publish:
            publish(connection, args.publish, args.request)
            print("Dossier publié.")
        else:
            failures = process_pending(connection)
            publish_local_sources(connection)
            if failures:
                raise RuntimeError("Au moins une collecte a échoué.")
