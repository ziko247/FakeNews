import json
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row
from pydantic import ValidationError

from comparisons import Declaration, Rating, Revision, analyse, read_comparison, save_comparison
from test_api import BASE_URL, PILOT


def declaration(**kwargs):
    return Declaration(country="FR", author="Autorité de test", form="citation",
                       summary="Déclaration fictive", **kwargs)


class ComparisonTest(unittest.TestCase):
    def test_public_cannot_publish(self):
        payload = json.dumps({"revision": 0, "declarations": []}).encode()
        for headers, code in [({}, 403), ({"X-FakeNews": "editor"}, 401)]:
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(BASE_URL + "/admin/comparisons/" + PILOT, payload,
                                {"Content-Type": "application/json", **headers}), timeout=4)
            self.assertEqual(err.exception.code, code)

    def test_reference_and_reasons_required(self):
        for options in [{}, {"official_url": "javascript:alert(1)", "official_date": "2026-01-01"},
                        {"source_article_id": "a", "official_url": "https://example.org"},
                        {"source_article_id": "a", "ratings": {"a": {"stance": "support", "reason": "  "}}}]:
            with self.assertRaises(ValidationError):
                declaration(**options)

    def test_count_media_and_keep_articles(self):
        ref = declaration(official_url="https://example.org", official_date="2026-01-01")
        articles = {key: {"media": {"id": "one"}} for key in ("a", "b")}
        self.assertEqual(analyse(ref, articles).media_positions, {})
        ref.ratings["a"] = Rating(stance="support", kind="opinion", reason="Tribune signée")
        ref.ratings["b"] = Rating(stance="support", reason="Accord explicite")
        self.assertEqual(analyse(ref, articles).counts["support"], 1)
        ref.ratings["b"] = Rating(stance="oppose", reason="Contestation explicite")
        result = analyse(ref, articles)
        self.assertEqual(result.media_positions, {"one": "unknown"})
        self.assertEqual(result.ratings["a"].kind, "opinion")
        self.assertEqual(len(result.ratings), 2)

    def test_revision_and_removal(self):
        with psycopg.connect() as db, db.transaction(force_rollback=True):
            db.execute("CREATE TEMP TABLE event_comparisons (LIKE public.event_comparisons INCLUDING ALL)")
            event = {"id": PILOT, "disputed_claims": []}
            body = Revision(revision=0, declarations=[declaration(source_article_id="other-event")])
            with self.assertRaises(HTTPException) as error:
                save_comparison(db, PILOT, body)
            self.assertEqual(error.exception.status_code, 422)
            body.declarations[0].source_article_id = "dawn-2052793"
            save_comparison(db, PILOT, body)
            with self.assertRaises(HTTPException) as error:
                save_comparison(db, PILOT, body)
            self.assertEqual(error.exception.status_code, 409)
            db.row_factory = dict_row
            result = read_comparison(db, event, [{"article_id": "dawn-2052793"}])
            self.assertEqual(result.validated_by, "Rédaction locale")
            self.assertEqual(len(result.declarations), 1)
            self.assertFalse(read_comparison(db, event, []).declarations)

    def test_demo_counts_and_attributions(self):
        with psycopg.connect(row_factory=dict_row) as db, db.transaction(force_rollback=True):
            db.execute("CREATE TEMP TABLE event_comparisons (LIKE public.event_comparisons INCLUDING ALL)")
            for key, expected in [(PILOT, ["PK", "IN"]), ("minab-2026-02-28", ["US"]),
                                  ("kakhovka-2023-06-06", ["RU", "UA"]), ("gaza-2023-10-17", ["PS", "IL"]),
                                  ("haouz-2023-09-08", [])]:
                event = db.execute("SELECT id,disputed_claims FROM events WHERE id=%s", (key,)).fetchone()
                articles = db.execute("""
                    SELECT article_id, jsonb_build_object('id',media_id) AS media
                    FROM coverages JOIN articles ON article_id=id WHERE event_id=%s
                """, (key,)).fetchall()
                result = read_comparison(db, event, articles)
                self.assertEqual([d.country for d in result.declarations], expected)
                if key == PILOT:
                    pk, india = result.declarations
                    self.assertEqual(pk.ratings["abc-news-107527212"].kind, "wire")
                    self.assertEqual(pk.ratings["dawn-2052793"].stance, "report")
                    self.assertEqual(india.ratings["dawn-2052793"].stance, "unknown")
                    self.assertEqual(pk.counts, {"report": 2, "support": 0, "oppose": 0, "unknown": 2})
