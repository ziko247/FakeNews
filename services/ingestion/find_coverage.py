"""Rechercher des articles pour un pays encore absent du catalogue publié."""

import argparse
import json
import re
import sys
from datetime import timedelta
from urllib.parse import urlencode
from urllib.request import urlopen

import psycopg

from import_candidates import is_article_url, records


def find_coverage(connection, event_id, keywords, country_code, country_name):
    event = connection.execute(
        "SELECT event_date, concerned_country_codes FROM events WHERE id = %s", (event_id,)
    ).fetchone()
    if event is None:
        raise ValueError("Événement introuvable dans le catalogue publié.")
    event_date, concerned_countries = event
    if country_code not in concerned_countries:
        raise ValueError("Ce pays ne figure pas parmi les pays concernés par l’événement.")

    already_covered = connection.execute("""
        SELECT 1 FROM coverages AS c
        JOIN articles AS a ON a.id = c.article_id
        JOIN media AS m ON m.id = a.media_id
        WHERE c.event_id = %s AND m.country_code = %s
        LIMIT 1
    """, (event_id, country_code)).fetchone() is not None
    case = {"id": event_id, "country_code": country_code, "results": []}
    batch = {"provider": "gdelt_doc_2", "purpose": "coverage_discovery", "cases": [case]}
    if already_covered:
        case["status"] = "already_covered"
        return batch

    params = urlencode({
        "query": f'"{keywords}" sourcecountry:{country_name.lower().replace(" ", "")}',
        "mode": "artlist",
        "format": "json",
        "maxrecords": 20,
        "startdatetime": (event_date - timedelta(days=1)).strftime("%Y%m%d000000"),
        "enddatetime": (event_date + timedelta(days=4)).strftime("%Y%m%d000000"),
    })
    case["request_url"] = f"https://api.gdeltproject.org/api/v2/doc/doc?{params}"
    with urlopen(case["request_url"], timeout=15) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or (payload and "articles" not in payload):
        raise ValueError("Réponse GDELT inattendue.")

    seen_urls = set()
    for article in records(payload.get("articles", [])):
        url = article["url"]
        if not is_article_url(url):
            raise ValueError("URL d’article invalide dans la réponse GDELT.")
        if url in seen_urls:
            continue
        seen_urls.add(url)
        case["results"].append({
            "url": url,
            "title": article.get("title"),
            "language": article.get("language"),
            "provider_source_country": article.get("sourcecountry"),
            "seen_at": article.get("seendate"),
            "review_label": "candidate",
        })
    case["status"] = "candidates" if case["results"] else "no_results"
    return batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event_id")
    parser.add_argument("keywords", help="expression de recherche GDELT")
    parser.add_argument("country_code", help="code du pays dans la fiche, par exemple AF")
    parser.add_argument("country_name", help="nom anglais du même pays dans GDELT, par exemple Afghanistan")
    args = parser.parse_args()
    if not args.keywords.strip() or '"' in args.keywords or not re.fullmatch(r"[A-Za-z ]+", args.country_name.strip()):
        parser.error("Utiliser une expression sans guillemets internes et un nom de pays en anglais.")
    try:
        with psycopg.connect() as connection:
            batch = find_coverage(
                connection, args.event_id, args.keywords.strip(), args.country_code.upper(), args.country_name.strip()
            )
    except (OSError, KeyError, ValueError, psycopg.Error) as error:
        print(f"Recherche de couvertures interrompue. {error}", file=sys.stderr)
        return 1
    print(json.dumps(batch, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
