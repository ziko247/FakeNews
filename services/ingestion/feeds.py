"""Collecte des métadonnées de Global Voices et NewsAPI."""
import html
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

import psycopg
from defusedxml import ElementTree

from import_candidates import import_batch, is_article_url
from groups import DOMAINS, media_type, regroup


FEEDS = {"en": "https://globalvoices.org/feed/", "fr": "https://fr.globalvoices.org/feed/",
         "ar": "https://ar.globalvoices.org/feed/"}
API = "https://globalvoices.org/wp-json/wp/v2/posts?per_page=100&_fields=id,date_gmt,link,title"
NEWS = "https://newsapi.org/v2/everything?" + urlencode({
    "q": "earthquake OR floods OR bombing OR airstrike OR propaganda OR disinformation OR war OR crash",
    "language": "en", "sortBy": "publishedAt", "pageSize": 100})
SELECTED_NEWS = NEWS + "&" + urlencode({"domains": ",".join(DOMAINS)})


def parse_news(data, selected=False):
    payload = json.loads(data)
    if payload.get("status") != "ok":
        raise ValueError("Réponse NewsAPI invalide")
    results = {}
    now = datetime.now(timezone.utc).isoformat()
    for post in payload["articles"]:
        url, title = post.get("url"), post.get("title")
        name = (post.get("source") or {}).get("name")
        if not is_article_url(url) or not name or not title or title == "[Removed]":
            continue
        if selected and media_type(url) == "unknown":
            continue
        credit = post.get("author")
        if not isinstance(credit, str) or credit.strip() in ("", "[Removed]"):
            credit = None
        results[url] = dict(url=url, title=title, source_name=name, language="en",
                            reporting_credit=credit,
                            seen_at=now, published_at=post["publishedAt"], review_label="candidate")
    return {"provider": "newsapi", "cases": [{"id": "news:en", "results": list(results.values())}]}


def parse_api(data):
    posts = json.loads(data)
    if not isinstance(posts, list) or not posts:
        raise ValueError("Réponse Global Voices invalide")
    results = {}
    now = datetime.now(timezone.utc).isoformat()
    for post in posts:
        url = post["link"].strip()
        title = html.unescape(re.sub("<[^>]+>", "", post["title"]["rendered"])).strip()
        if not title or not is_article_url(url) or urlsplit(url).hostname != "globalvoices.org":
            continue
        results[url] = dict(url=url, title=title, source_name="Global Voices", language="en",
                            source_uri=API, seen_at=now, published_at=post["date_gmt"] + "Z",
                            review_label="candidate")
    if not results:
        raise ValueError("Aucun article exploitable")
    # Même clé que le RSS anglais pour éviter de doubler les articles communs.
    return {"provider": "global_voices", "cases": [{"id": "rss:en", "results": list(results.values())}]}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    request = Request(url, headers={"User-Agent": "FakeNewsStudent/1.0 (local RSS reader)"})
    if url in (NEWS, SELECTED_NEWS):
        request.add_unredirected_header("X-Api-Key", os.environ["NEWSAPI_KEY"])
    with build_opener(NoRedirect).open(request, timeout=15) as response:
        return response.read(3_000_000)


def parse_feed(language, data):
    channel = ElementTree.fromstring(data).find("channel")
    if channel is None:
        raise ValueError("Canal RSS absent")
    results = {}
    now = datetime.now(timezone.utc).isoformat()
    for item in channel.findall("item")[:30]:
        url = item.findtext("link", "").strip()
        title = item.findtext("title", "").strip()
        if not title or not is_article_url(url) or urlsplit(url).hostname != urlsplit(FEEDS[language]).hostname:
            continue
        results[url] = {"url": url, "title": title, "source_name": "Global Voices",
                        "reporting_credit": item.findtext("{http://purl.org/dc/elements/1.1/}creator") or item.findtext("author"),
                        "source_uri": FEEDS[language], "language": language, "seen_at": now,
                        "published_at": parsedate_to_datetime(item.findtext("pubDate")).isoformat(),
                        "review_label": "candidate"}
    if not results:
        raise ValueError("Aucun article RSS exploitable")
    # Une édition linguistique est un lot de découverte, jamais un événement publié.
    return {"provider": "global_voices", "cases": [{"id": "rss:" + language, "results": list(results.values())}]}


def retry_after(error):
    value = error.headers.get("Retry-After", "").strip() if isinstance(error, HTTPError) and error.headers else ""
    now = datetime.now(timezone.utc)
    try:
        if value.isdecimal():
            return now + timedelta(seconds=int(value))
        if value:
            return parsedate_to_datetime(value)
    except (ValueError, OverflowError, TypeError):
        pass
    return now


def refresh(db, language, *, api=False, selected=False):
    # Même créneau pour les deux requêtes NewsAPI, y compris après un HTTP 429.
    url = NEWS if language == "news" else FEEDS[language]
    # Réserver et valider le créneau avant le réseau, même si le processus échoue ensuite.
    with db.transaction():
        slot = db.execute("""
            INSERT INTO feed_state (url, attempted_at, next_attempt)
            VALUES (%s, now(), now() + interval '6 hours')
            ON CONFLICT (url) DO UPDATE SET attempted_at = now(), next_attempt = excluded.next_attempt
            WHERE feed_state.next_attempt <= now() RETURNING url
        """, (url,)).fetchone()
    if not slot:
        print(language, "créneau déjà consommé")
        return
    try:
        if language == "news":
            batch = parse_news(fetch(SELECTED_NEWS if selected else NEWS), selected)
        else:
            batch = parse_api(fetch(API)) if api else parse_feed(language, fetch(url))
        with db.transaction():
            count = import_batch(db, batch)
            regroup(db)
            db.execute("UPDATE feed_state SET last_success=now(), item_count=%s, error=NULL WHERE url=%s",
                       (count, url))
        print(language, count, "candidats traités")
    except Exception as error:
        with db.transaction():
            db.execute("""UPDATE feed_state SET error=%s, next_attempt=greatest(next_attempt, %s)
                          WHERE url=%s""", (str(error)[:250], retry_after(error), url))
        raise


if __name__ == "__main__":
    failures = []
    with psycopg.connect(autocommit=True) as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        api = "--api" in sys.argv
        if "--domains" in sys.argv and "--news" not in sys.argv:
            raise SystemExit("--domains nécessite --news")
        if "--news" in sys.argv and not os.getenv("NEWSAPI_KEY"):
            raise SystemExit("NEWSAPI_KEY absente")
        for language in (["news"] if "--news" in sys.argv else ["en"] if api else FEEDS):
            try:
                refresh(db, language, api=api, selected="--domains" in sys.argv)
            except Exception:
                logging.exception("Échec RSS %s", language)
                failures.append(language)
    if failures:
        raise SystemExit(f"Flux en échec : {failures}")
