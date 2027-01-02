import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

import psycopg

from feeds import SELECTED_NEWS, refresh
from groups import cluster
from datetime import datetime, timedelta, timezone
from targeted import process_pending, publish


ITEM = b"""<item><title>Festival de Tanger</title><link>https://fr.globalvoices.org/2026/12/29/1/</link>
<pubDate>Tue, 29 Dec 2026 11:34:25 +0000</pubDate></item>"""


class FeedTest(unittest.TestCase):
    @patch("feeds.fetch")
    def test_selected_domains_share_budget_and_keep_credit(self, fetch):
        posts = [{"title": "Earthquake damages central Tokyo station",
                  "source": {"name": domain}, "url": "https://" + domain + "/story",
                  "author": "Test Author", "publishedAt": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}
                 for domain in ("www.newlinesmag.com", "www.newlinesmag.com", "bellingcat.com", "notbbc.com")]
        fetch.return_value = json.dumps({"status": "ok", "articles": posts}).encode()
        refresh(self.db, "news", selected=True)
        refresh(self.db, "news")
        fetch.assert_called_once_with(SELECTED_NEWS)
        self.assertIn("domains=", SELECTED_NEWS)
        draft, = self.db.execute("SELECT draft FROM reviews").fetchone()
        self.assertCountEqual([(s["media_type"], s["credit"]) for s in draft["sources"]],
                              [("independent", "Test Author"), ("magazine", "Test Author")])
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverage_candidates").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM articles").fetchone(), (0,))

    @patch("feeds.fetch")
    def test_rss_creator(self, fetch):
        creator = b'<dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/">Auteur</dc:creator>'
        fetch.return_value = b"<rss><channel>" + ITEM.replace(b"<title>", creator+b"<title>") + b"</channel></rss>"
        refresh(self.db, "fr")
        self.assertEqual(self.db.execute("SELECT reporting_credit FROM coverage_candidates").fetchone(), ("Auteur",))

    @patch("feeds.fetch")
    def test_newsapi_group_request(self, fetch):
        posts = [{"title": "Earthquake damages central Tokyo station " + word,
                  "url": f"https://example.org/{word}", "source": {"name": word},
                  "publishedAt": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()}
                 for word in ("morning", "today")]
        fetch.return_value = json.dumps({"status": "ok", "articles": posts}).encode()
        refresh(self.db, "news")
        refresh(self.db, "news")
        fetch.assert_called_once()
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('tokyo morning')")
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM feed_matches").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))

    def test_groups(self):
        t = datetime.now(timezone.utc)
        title = "Earthquake damages central Tokyo station"
        rows = [("a", title, t), ("b", title + " today", t),
                ("c", "Earthquake damages central Lima airport", t),
                ("d", title, t + timedelta(days=3)), ("e", "Football championship", t)]
        self.assertEqual([anchor for _, anchor, _ in cluster(rows)], ["a", "a", "c", "d"])
        rows = [("x", "President Silva discusses Luma strikes", t),
                ("y", "New poll on Silva and the Luma attack", t),
                ("z", "Stocks crash after elections", t)]
        self.assertEqual([anchor for _, anchor, _ in cluster(rows)], ["x", "x"])

    @patch("feeds.fetch")
    def test_api(self, fetch):
        post = {"title": {"rendered": "Earthquake in Tokyo &amp; Kyoto"},
                "link": "https://globalvoices.org/example/", "date_gmt": "2026-12-29T08:00:00"}
        fetch.return_value = json.dumps([post, post]).encode()
        refresh(self.db, "en", api=True)
        refresh(self.db, "en")
        fetch.assert_called_once()
        self.assertEqual(self.db.execute("SELECT title FROM coverage_candidates").fetchall(),
                         [("Earthquake in Tokyo & Kyoto",)])

    def setUp(self):
        self.db = psycopg.connect()
        self.addCleanup(self.db.close)
        self.db.execute("CREATE SCHEMA feeds_test")
        self.db.execute("SET LOCAL search_path TO feeds_test")
        self.db.execute(Path("schema.sql").read_text(encoding="utf-8"))

    @patch("feeds.fetch", return_value=b"<rss><channel>" + ITEM * 2 + b"</channel></rss>")
    def test_budget_duplicate_and_review(self, fetch):
        refresh(self.db, "fr")
        refresh(self.db, "fr")
        fetch.assert_called_once()
        self.db.execute("UPDATE feed_state SET next_attempt=now()")
        refresh(self.db, "fr")
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverage_candidates").fetchone(), (1,))
        self.db.execute("INSERT INTO collection_requests (query) VALUES ('festival tanger')")
        self.assertEqual(process_pending(self.db), 0)
        self.assertEqual(self.db.execute("SELECT status FROM collection_requests").fetchone(), ("review",))
        self.assertEqual(self.db.execute("SELECT count(*) FROM feed_matches").fetchone(), (1,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone(), (0,))

    @patch("feeds.fetch", side_effect=HTTPError("url", 429, "limit", {"Retry-After": "86400"}, None))
    def test_rate_limit(self, fetch):
        with self.assertRaises(HTTPError):
            refresh(self.db, "ar")
        refresh(self.db, "ar")
        fetch.assert_called_once()
        self.assertTrue(self.db.execute("SELECT next_attempt >= now()+interval '23h' FROM feed_state").fetchone()[0])

    @patch("feeds.fetch", return_value=b"<rss><channel>" + ITEM + b"</channel></rss>")
    def test_manual_review(self, fetch):
        refresh(self.db, "fr")
        request_id, = self.db.execute(
            "INSERT INTO collection_requests (query) VALUES ('festival tanger') RETURNING id").fetchone()
        self.assertEqual(process_pending(self.db), 0)
        dossier = {
            "annotation_language": "fr",
            "events": [{"id": "festival", "title": "Incendie au festival", "date": "2026-12-29", "category": "incendies",
                        "location": {"city": "Tanger", "country_code": "MA"}, "concerned_country_codes": ["MA"],
                        "summary": "Exemple fictif", "disputed_claims": [], "reported_in_common": []}],
            "media": [{"id": "global-voices", "name": "Global Voices", "country_code": None}],
            "articles": [{"id": "gv-1", "media_id": "global-voices", "title": "Festival de Tanger",
                          "url": "https://example.org/1", "language": "fr", "publication_date": "2026-12-29",
                          "reporting_credit": None}],
            "coverages": [{"event_id": "festival", "article_id": "gv-1", "angle": "Annonce du festival",
                           "annotation_basis": "title"}],
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "revue.json"
            path.write_text(json.dumps(dossier), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "candidat"):
                publish(self.db, path, request_id)
            dossier["articles"][0]["url"], = self.db.execute("SELECT url FROM feed_matches").fetchone()
            path.write_text(json.dumps(dossier), encoding="utf-8")
            publish(self.db, path, request_id)
            self.assertEqual(self.db.execute("SELECT status,event_key FROM collection_requests").fetchone(),
                             ("published", "festival"))
            self.db.execute("UPDATE collection_requests SET status='review', event_key=NULL")
            with self.assertRaisesRegex(ValueError, "remplacer"):
                publish(self.db, path, request_id)
