"""Publier une couverture candidate à partir d’une annotation éditoriale."""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import psycopg

from import_demo import SCHEMAS, write_coverages


def publish_coverage(connection, review):
    media = review["media"]
    article = review["article"]
    coverage = review["coverage"]
    tables = {"media": [media], "articles": [article], "coverages": [coverage]}
    for name, rows in tables.items():
        SCHEMAS[name].validate(pd.DataFrame(rows), lazy=True)
    if article["media_id"] != media["id"] or coverage["article_id"] != article["id"]:
        raise ValueError("Le média, l’article et la couverture doivent correspondre.")

    event_id, url = coverage["event_id"], article["url"]
    with connection.transaction(), connection.cursor() as cursor:
        if connection.execute("SELECT 1 FROM editor_account").fetchone():
            raise ValueError("Administration active. Publiez depuis /admin.")
        cursor.execute("SELECT id FROM events WHERE id = %s FOR NO KEY UPDATE", (event_id,))
        if cursor.fetchone() is None:
            raise ValueError("Événement introuvable dans le catalogue.")
        cursor.execute("""
            SELECT COALESCE(original_article_uri, article_uri, url)
            FROM coverage_candidates
            WHERE provider = %s AND event_key = %s AND url = %s
        """, (review["provider"], event_id, url))
        candidate = cursor.fetchone()
        if candidate is None:
            raise ValueError("Aucun candidat importé pour cet événement et cette URL.")

        cursor.execute("""
            SELECT 1
            FROM coverages AS c
            JOIN articles AS a ON a.id = c.article_id
            LEFT JOIN coverage_candidates AS existing
              ON existing.event_key = c.event_id AND existing.url = a.url
              AND existing.provider = %s
            WHERE c.event_id = %s AND a.url <> %s
              AND (a.url = %s OR COALESCE(existing.original_article_uri, existing.article_uri) = %s)
            LIMIT 1
        """, (review["provider"], event_id, url, candidate[0], candidate[0]))
        if cursor.fetchone() is not None:
            raise ValueError("Cette dépêche a déjà une couverture publiée sur la fiche.")

        cursor.execute("SELECT url FROM articles WHERE id = %s", (article["id"],))
        existing_article = cursor.fetchone()
        if existing_article is not None and existing_article[0] != url:
            raise ValueError("Cet identifiant appartient à une autre URL publiée.")
        write_coverages(cursor, tables)
        cursor.execute("""
            UPDATE collection_requests SET status = 'published'
            WHERE event_key = %s AND country_code = %s AND status = 'review'
        """, (event_id, media["country_code"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    try:
        review = json.loads(args.review.read_text(encoding="utf-8-sig"))
        with psycopg.connect() as connection:
            publish_coverage(connection, review)
    except (OSError, ValueError, KeyError, TypeError, pa.errors.SchemaErrors, psycopg.Error) as error:
        print(f"Publication interrompue. {error}", file=sys.stderr)
        return 1
    print(f"Couverture publiée. {review['article']['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
