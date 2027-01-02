import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import pandera.pandas as pa
import psycopg
from psycopg.types.json import Jsonb

def is_article_url(value):
    if not isinstance(value, str) or any(character.isspace() for character in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and parsed.username is None
    except ValueError:
        return False


TIMESTAMP = pa.Column(object, pa.Check(lambda value: isinstance(value, datetime), element_wise=True), nullable=True)
OPTIONAL_TEXT = pa.Column(object, pa.Check(lambda value: isinstance(value, str), element_wise=True), nullable=True)
CANDIDATE_SCHEMA = pa.DataFrameSchema({
    "provider": pa.Column(object, pa.Check.isin(["event_registry", "gdelt_doc_2", "manual_review", "global_voices", "newsapi"])),
    "event_key": pa.Column(object, pa.Check(lambda value: isinstance(value, str) and bool(value.strip()), element_wise=True)),
    "url": pa.Column(object, pa.Check(is_article_url, element_wise=True)),
    "article_uri": OPTIONAL_TEXT,
    "title": OPTIONAL_TEXT,
    "language": OPTIONAL_TEXT,
    "source_uri": OPTIONAL_TEXT,
    "source_name": OPTIONAL_TEXT,
    "reporting_credit": OPTIONAL_TEXT,
    "source_location": pa.Column(object, pa.Check(lambda value: isinstance(value, dict), element_wise=True), nullable=True),
    "published_at": TIMESTAMP,
    "observed_at": TIMESTAMP,
    "is_duplicate": pa.Column(object, pa.Check(lambda value: isinstance(value, bool), element_wise=True), nullable=True),
    "original_article_uri": OPTIONAL_TEXT,
}, unique=["provider", "event_key", "url"], strict=True)


def timestamp(value):
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Un horodatage doit indiquer son fuseau horaire.")
    return parsed.astimezone(timezone.utc)


def records(value):
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("Le lot doit contenir une liste d’objets JSON.")
    return value


def event_registry_rows(batch):
    event_key = batch["event_uri"]
    for article in records(batch["articles"]):
        source = article["source"]
        yield {
            "provider": "event_registry",
            "event_key": event_key,
            "url": article["url"],
            "article_uri": article["uri"],
            "title": article.get("title"),
            "language": article.get("language"),
            "source_uri": source.get("uri"),
            "source_name": source.get("name"),
            "source_location": source.get("location"),
            "published_at": timestamp(article.get("published_at")),
            "observed_at": timestamp(article.get("indexed_at")),
            "is_duplicate": article.get("is_duplicate"),
            "original_article_uri": article.get("original_article_uri"),
        }


def discovery_rows(batch):
    for case in records(batch["cases"]):
        for result in records(case["results"]):
            label = result["review_label"]
            if label in {"topic_page", "related_episode"}:
                continue
            if label not in {"same_episode", "candidate"}:
                raise ValueError("Étiquette de contrôle inconnue dans le lot de recherche.")

            country = result.get("provider_source_country")
            if country is not None and not isinstance(country, str):
                raise ValueError("Le pays du média doit être du texte.")
            original_url = result.get("original_url")
            if original_url is not None and (not is_article_url(original_url) or original_url == result["url"]):
                raise ValueError("Le lien de la dépêche doit être une autre URL d’article.")
            yield {
                "provider": batch["provider"],
                "event_key": case["id"],
                "url": result["url"],
                "title": result.get("title"),
                "source_uri": result.get("source_uri"),
                "language": result.get("language"),
                "source_name": result.get("source_name"),
                "reporting_credit": result.get("reporting_credit"),
                "source_location": {"type": "country", "label": {"eng": country}} if country else None,
                "published_at": timestamp(result.get("published_at")),
                "observed_at": timestamp(result.get("seen_at")),
                "is_duplicate": True if original_url else None,
                "original_article_uri": original_url,
            }


def normalize_batch(batch):
    if not isinstance(batch, dict):
        raise ValueError("Le lot doit être un objet JSON.")
    if batch.get("provider") in {"gdelt_doc_2", "manual_review", "global_voices", "newsapi"}:
        rows = list(discovery_rows(batch))
    else:
        rows = list(event_registry_rows(batch))

    frame = pd.DataFrame(rows, columns=list(CANDIDATE_SCHEMA.columns), dtype=object)
    frame = frame.where(frame.notna(), None)
    CANDIDATE_SCHEMA.validate(frame, lazy=True)
    return frame.to_dict("records")


def import_batch(connection, batch):
    rows = normalize_batch(batch)
    if not rows:
        return 0

    for row in rows:
        if row["source_location"] is not None:
            row["source_location"] = Jsonb(row["source_location"])
    rows.sort(key=lambda row: (row["provider"], row["event_key"], row["url"]))

    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        cursor.executemany("""
            INSERT INTO coverage_candidates (
                provider, event_key, url, article_uri, title, language, source_uri, source_name,
                source_location, published_at, observed_at, is_duplicate, original_article_uri, reporting_credit
            ) VALUES (
                %(provider)s, %(event_key)s, %(url)s, %(article_uri)s, %(title)s, %(language)s, %(source_uri)s,
                %(source_name)s, %(source_location)s, %(published_at)s, %(observed_at)s,
                %(is_duplicate)s, %(original_article_uri)s, %(reporting_credit)s
            )
            ON CONFLICT (provider, event_key, url) DO UPDATE SET
                article_uri = excluded.article_uri, title = excluded.title, language = excluded.language,
                source_uri = excluded.source_uri, source_name = excluded.source_name,
                source_location = excluded.source_location, published_at = excluded.published_at,
                observed_at = excluded.observed_at, is_duplicate = excluded.is_duplicate,
                original_article_uri = excluded.original_article_uri,
                reporting_credit = COALESCE(excluded.reporting_credit, coverage_candidates.reporting_credit)
        """, rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description="Importer un lot de couvertures candidates.")
    parser.add_argument("lot", type=Path)
    args = parser.parse_args()

    try:
        batch = json.loads(args.lot.read_text(encoding="utf-8-sig"))
        with psycopg.connect() as connection:
            count = import_batch(connection, batch)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, pa.errors.SchemaErrors, psycopg.Error) as error:
        print(f"Échec de l’import candidat. {error}", file=sys.stderr)
        return 1

    print(f"Import terminé. {count} rattachement(s) candidat(s) traité(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
