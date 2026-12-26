import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from event_registry import EventRegistryError, get_event_articles, search_events


class EventRegistryTest(unittest.TestCase):
    @patch("event_registry.urlopen")
    def test_search_returns_event_candidates(self, urlopen):
        urlopen.return_value = io.StringIO(json.dumps({"events": {"totalResults": 1, "results": [
            {"uri": "test-event", "title": {"fra": "Événement de test"}, "eventDate": "2026-12-21"},
        ]}}))

        result = search_events("test-key", "Reko Diq")

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://eventregistry.org/api/v1/event/getEvents")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data)["apiKey"], "test-key")
        self.assertEqual(json.loads(request.data)["keyword"], "Reko Diq")
        self.assertEqual(result["events"][0]["uri"], "test-event")
        self.assertEqual(result["total_results"], 1)

    @patch("event_registry.urlopen")
    def test_articles_keep_source_metadata_without_body(self, urlopen):
        source_location = {"type": "country", "label": {"eng": "Pakistan"}}
        urlopen.return_value = io.StringIO(json.dumps({"test-event": {"articles": {"results": [
            {"uri": "test-article", "title": "Article de test", "url": "https://media.example/test",
             "lang": "eng", "dateTime": "2026-12-22T11:00:00Z", "isDuplicate": True,
             "originalArticle": "test-original", "body": "Texte qui doit rester hors de la sortie",
             "source": {"uri": "media.example", "title": "Média de test", "location": source_location}},
        ]}}}))

        result = get_event_articles("test-key", "test-event", ["http://en.wikipedia.org/wiki/Pakistan"])

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://eventregistry.org/api/v1/event/getEvent")
        payload = json.loads(request.data)
        self.assertEqual(payload["eventUri"], "test-event")
        self.assertEqual(payload["sourceLocationUri"], ["http://en.wikipedia.org/wiki/Pakistan"])
        self.assertFalse(payload["includeArticleBody"])
        article = result["articles"][0]
        self.assertEqual(article["source"]["location"], source_location)
        self.assertEqual(article["original_article_uri"], "test-original")
        self.assertIsNone(article["published_at"])
        self.assertNotIn("body", article)

    @patch("event_registry.urlopen")
    def test_empty_page_and_malformed_response_are_distinct(self, urlopen):
        urlopen.side_effect = [io.StringIO('{"events":{"results":[]}}'), io.StringIO('{"events":{}}')]

        self.assertEqual(search_events("test-key", "Reko Diq")["events"], [])
        with self.assertRaisesRegex(EventRegistryError, "Page events absente"):
            search_events("test-key", "Reko Diq")

    @patch("event_registry.urlopen")
    def test_provider_error_does_not_echo_response_body(self, urlopen):
        urlopen.side_effect = HTTPError("https://eventregistry.org", 429, "quota", {}, io.BytesIO(b"test-key"))

        with self.assertRaisesRegex(EventRegistryError, r"^Event Registry a répondu avec le code HTTP 429\.$"):
            search_events("test-key", "Reko Diq")
