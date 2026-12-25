import json
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen


BASE_URL = "http://127.0.0.1:8000"
PILOT = "reko-diq-briefing-2026-12-21"


def get_json(path):
    with urlopen(BASE_URL + path, timeout=5) as response:
        return json.load(response)


class CatalogAPITest(unittest.TestCase):
    def test_search_returns_shared_event(self):
        query = "Le Pakistan accuse l’Inde après une attaque contre une mine"
        results = get_json(f"/search?{urlencode({'q': query})}")["events"]
        self.assertEqual([event["id"] for event in results], [PILOT])
        self.assertEqual(results[0]["location"]["city"], "Islamabad")
        self.assertEqual(len(get_json(f"/events/{PILOT}")["coverages"]), 3)

    def test_search_without_match(self):
        for query in ["éclipse solaire au Brésil", "une mine sur Mars", "le et ou"]:
            with self.subTest(query=query):
                self.assertEqual(get_json(f"/search?{urlencode({'q': query})}")["events"], [])

    def test_pilot_is_available_from_feed_and_detail(self):
        first_page = get_json("/events?limit=1")
        self.assertEqual(first_page["events"][0]["id"], PILOT)
        self.assertIsNone(first_page["next_offset"])
        self.assertEqual(get_json("/events?offset=1")["events"], [])

        event = get_json(f"/events/{PILOT}")
        self.assertEqual(event["date"], "2026-12-21")
        self.assertEqual(event["missing_coverage_country_codes"], ["AF"])
        self.assertEqual({item["media"]["country_code"] for item in event["coverages"]}, {"PK", "IN", "AU"})
        self.assertEqual(len(event["coverages"]), 3)
        self.assertTrue(all(item["url"].startswith("https://") and item["angle"] for item in event["coverages"]))
        article_ids = {item["article_id"] for item in event["coverages"]}
        statements = event["disputed_claims"][0]["statements"]
        self.assertEqual(len(statements), 2)
        self.assertTrue(all(item["attributed_to"] and article_ids.issuperset(item["article_ids"]) for item in statements))

    def test_invalid_queries(self):
        for path, status in [
            ("/events/missing", 404), ("/events?limit=0", 422), ("/events?offset=-1", 422),
            ("/search?q=%20%20", 422), ("/search?q=%00", 422), ("/search?q=" + "x" * 251, 422),
        ]:
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    get_json(path)
                self.assertEqual(error.exception.code, status)
