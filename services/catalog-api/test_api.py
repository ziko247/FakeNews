import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import psycopg
from psycopg.rows import dict_row

import app


BASE_URL = "http://127.0.0.1:8000"
PILOT = "reko-diq-briefing-2026-12-21"


def get_json(path):
    with urlopen(BASE_URL + path, timeout=5) as response:
        return json.load(response)


class CatalogAPITest(unittest.TestCase):
    def test_category_before_pagination(self):
        with psycopg.connect(row_factory=dict_row) as db, db.transaction(force_rollback=True):
            db.execute("""
                CREATE TEMP TABLE events AS
                SELECT true AS visible, 'test-' || n AS id, 'Test' AS title, 'Paris' AS city, 'FR' AS country_code,
                       '' AS summary, current_date - n AS event_date,
                       CASE WHEN n=101 THEN 'incendies' ELSE 'accidents' END AS category
                FROM generate_series(1,101) n
            """)
            with patch.object(app, "read_catalog", return_value=nullcontext(db)):
                self.assertEqual(app.list_events(limit=100)["next_offset"], 100)
                page = app.list_events(limit=100, category="incendies")
                self.assertEqual([e["id"] for e in page["events"]], ["test-101"])
                self.assertIsNone(page["next_offset"])

    def test_category_across_routes(self):
        page = get_json("/events?category=incendies&limit=1")
        self.assertEqual(page["next_offset"], 1)
        self.assertEqual(page["events"][0]["category"], "incendies")
        query = "/search?q=Minab&category="
        self.assertEqual(get_json(query + "accidents")["events"], [])
        result = get_json(query + "conflits")["events"][0]
        self.assertEqual(result["category"], "conflits")
        self.assertEqual(get_json("/events/" + result["id"])["category"], "conflits")

    def test_archive_search_and_sources(self):
        for query in ["séisme Maroc", "Morocco earthquake", "زلزال الحوز"]:
            with self.subTest(query=query):
                result = get_json(f"/search?{urlencode({'q': query})}")["events"][0]
                self.assertEqual(result["id"], "haouz-2023-09-08")
                self.assertCountEqual(result["media_names"], ["Le Matin", "Le Monde"])

    def test_multilingual_reko(self):
        for query in ["Reko Diq investigation", "مؤتمر صحفي في إسلام آباد"]:
            with self.subTest(query=query):
                self.assertEqual(get_json(f"/search?{urlencode({'q': query})}")["events"][0]["id"], PILOT)

    def test_shared_collection(self):
        def submit(payload):
            request = Request(BASE_URL + "/collections", json.dumps(payload).encode(),
                              {"Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                self.assertEqual(response.status, 202)
                return json.load(response)["id"]

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(submit, [{"q": "Éclipse solaire au Brésil"}, {"q": " éclipse  solaire au brésil "}])
        self.assertEqual(first, second)
        self.assertEqual(get_json(f"/collections/{first}")["id"], first)
        for invalid in [{"q": "  "}, {"event_id": PILOT, "country_code": "PK"}]:
            with self.assertRaises(HTTPError) as error:
                submit(invalid)
            self.assertEqual(error.exception.code, 422)

    def test_metrics_group_event_ids(self):
        get_json(f"/events/{PILOT}")
        with urlopen(BASE_URL + "/metrics", timeout=5) as response:
            metrics = response.read().decode()
        self.assertIn('handler="/events/{event_id}"', metrics)
        self.assertIn("http_request_duration_highr_seconds_bucket", metrics)
        self.assertNotIn(PILOT, metrics)
        self.assertNotIn('handler="/openapi.json"', metrics)

    def test_search_returns_shared_event(self):
        query = "Le Pakistan accuse l’Inde après une attaque contre une mine"
        results = get_json(f"/search?{urlencode({'q': query})}")["events"]
        self.assertEqual([event["id"] for event in results], [PILOT])
        self.assertEqual(results[0]["location"]["city"], "Islamabad")
        event = get_json(f"/events/{results[0]['id']}")
        self.assertIn("amu-259294", {item["article_id"] for item in event["coverages"]})

    def test_search_without_match(self):
        for query in ["éclipse solaire au Brésil", "une mine sur Mars", "le et ou"]:
            with self.subTest(query=query):
                self.assertEqual(get_json(f"/search?{urlencode({'q': query})}")["events"], [])

    def test_pilot_is_available_from_feed_and_detail(self):
        first_page = get_json("/events?limit=1")
        self.assertEqual(first_page["events"][0]["id"], PILOT)
        following = get_json("/events?offset=1")["events"]
        self.assertEqual(first_page["next_offset"], 1 if following else None)
        self.assertNotIn(PILOT, {event["id"] for event in following})

        event = get_json(f"/events/{PILOT}")
        self.assertEqual(event["date"], "2026-12-21")
        self.assertEqual(event["missing_coverage_country_codes"], ["AF"])
        self.assertEqual({item["media"]["country_code"] for item in event["coverages"]}, {"PK", "IN", "AU", "US"})
        self.assertEqual(len(event["coverages"]), 4)
        amu = next(item for item in event["coverages"] if item["article_id"] == "amu-259294")
        self.assertEqual(amu["url"], "https://amu.tv/259294/")
        self.assertEqual(amu["annotation_basis"], "article_body")
        self.assertEqual(amu["reporting_credit"], "Setara Qudosi")
        self.assertTrue(all(item["url"].startswith("https://") and item["angle"] for item in event["coverages"]))
        article_ids = {item["article_id"] for item in event["coverages"]}
        statements = event["disputed_claims"][0]["statements"]
        self.assertEqual(len(statements), 2)
        self.assertTrue(all(item["attributed_to"] and article_ids.issuperset(item["article_ids"]) for item in statements))

    def test_invalid_queries(self):
        for path, status in [
            ("/events/missing", 404), ("/events?limit=0", 422), ("/events?offset=-1", 422),
            ("/events?category=sport", 422), ("/search?q=Minab&category=sport", 422),
            ("/search?q=%20%20", 422), ("/search?q=%00", 422), ("/search?q=" + "x" * 251, 422),
        ]:
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    get_json(path)
                self.assertEqual(error.exception.code, status)
