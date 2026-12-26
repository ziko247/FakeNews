"""Interroger les groupes d’articles proposés par NewsAPI.ai."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen


BASE_URL = "https://eventregistry.org/api/v1/event"


class EventRegistryError(Exception):
    pass


def request_json(endpoint, api_key, parameters):
    request = Request(
        f"{BASE_URL}/{endpoint}",
        data=json.dumps({**parameters, "apiKey": api_key}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except HTTPError as error:
        raise EventRegistryError(f"Event Registry a répondu avec le code HTTP {error.code}.") from None
    except OSError:
        raise EventRegistryError("Impossible de joindre Event Registry.") from None
    except ValueError:
        raise EventRegistryError("Event Registry a renvoyé une réponse JSON illisible.") from None

    if not isinstance(payload, dict) or payload.get("error"):
        raise EventRegistryError("Event Registry a renvoyé une erreur ou une réponse inattendue.")
    return payload


def read_page(payload, result_type):
    page = payload.get(result_type)
    if not isinstance(page, dict) or not isinstance(page.get("results"), list):
        raise EventRegistryError(f"Page {result_type} absente ou invalide dans la réponse.")
    for record in page["results"]:
        if not isinstance(record, dict) or not isinstance(record.get("uri"), str) or not record["uri"]:
            raise EventRegistryError(f"Identifiant manquant dans un résultat {result_type}.")
    return page


def search_events(api_key, keyword):
    payload = request_json("getEvents", api_key, {
        "keyword": keyword,
        "resultType": "events",
        "eventsCount": 5,
        "eventsSortBy": "rel",
        "forceMaxDataTimeWindow": 31,
    })
    page = read_page(payload, "events")
    return {
        "total_results": page.get("totalResults"),
        "events": [
            {
                "uri": event["uri"],
                "date": event.get("eventDate"),
                "titles": event.get("title"),
                "location": event.get("location"),
                "article_count": event.get("totalArticleCount"),
            }
            for event in page["results"]
        ],
    }


def get_event_articles(api_key, event_uri, source_locations=()):
    parameters = {
        "eventUri": event_uri,
        "resultType": "articles",
        "articlesCount": 20,
        "articlesIncludeDuplicates": True,
        "includeArticleOriginalArticle": True,
        "includeArticleBody": False,
        "includeSourceLocation": True,
    }
    if source_locations:
        parameters["sourceLocationUri"] = list(source_locations)
    payload = request_json("getEvent", api_key, parameters)
    event = payload.get(event_uri)
    if not isinstance(event, dict):
        raise EventRegistryError("Événement absent ou invalide dans la réponse.")
    page = read_page(event, "articles")

    articles = []
    for article in page["results"]:
        source = article.get("source") or {}
        if not isinstance(source, dict):
            raise EventRegistryError("Métadonnées du média invalides dans la réponse.")
        articles.append({
            "uri": article["uri"],
            "title": article.get("title"),
            "url": article.get("url"),
            "language": article.get("lang"),
            "published_at": article.get("dateTimePub"),
            "indexed_at": article.get("dateTime"),
            "is_duplicate": article.get("isDuplicate"),
            "original_article_uri": article.get("originalArticle"),
            "source": {"uri": source.get("uri"), "name": source.get("title"), "location": source.get("location")},
        })
    return {"event_uri": event_uri, "total_results": page.get("totalResults"), "articles": articles}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--keyword", help="Mot-clé pour chercher des événements")
    mode.add_argument("--event-uri", help="Identifiant Event Registry de l’événement choisi")
    parser.add_argument("--source-location", action="append", default=[], help="URI du pays du média")
    args = parser.parse_args()

    selector = (args.keyword if args.keyword is not None else args.event_uri).strip()
    if not selector:
        parser.error("Le mot-clé ou l’identifiant doit contenir du texte.")
    if args.source_location and args.event_uri is None:
        parser.error("--source-location s’utilise avec --event-uri.")

    api_key = os.getenv("NEWSAPI_AI_KEY", "").strip()
    if not api_key:
        parser.error("Définissez NEWSAPI_AI_KEY pour appeler Event Registry.")

    try:
        if args.keyword is not None:
            result = search_events(api_key, selector)
        else:
            result = get_event_articles(api_key, selector, args.source_location)
    except EventRegistryError as error:
        print(error, file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
