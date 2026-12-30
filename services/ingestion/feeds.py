"""Collecte locale des métadonnées RSS de Global Voices."""
import logging
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import psycopg
from defusedxml import ElementTree

from import_candidates import import_batch, is_article_url


FEEDS = {"en": "https://globalvoices.org/feed/", "fr": "https://fr.globalvoices.org/feed/",
         "ar": "https://ar.globalvoices.org/feed/"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    request = Request(url, headers={"User-Agent": "FakeNewsStudent/1.0 (local RSS reader)"})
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


def refresh(db, language):
    url = FEEDS[language]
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
        batch = parse_feed(language, fetch(url))
        with db.transaction():
            count = import_batch(db, batch)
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
        for language in FEEDS:
            try:
                refresh(db, language)
            except Exception:
                logging.exception("Échec RSS %s", language)
                failures.append(language)
    if failures:
        raise SystemExit(f"Flux en échec : {failures}")
