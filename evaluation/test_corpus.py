import unittest

from build_corpus import HERE, build_corpus, read, validate


class CorpusTest(unittest.TestCase):
    def test_snapshot_matches_inputs(self):
        corpus = read(HERE / "corpus.json")
        self.assertEqual(corpus, build_corpus())
        validate(corpus)
        self.assertEqual(len(corpus["coverages"]), 8)
        self.assertEqual({m["country_code"] for m in corpus["media"]}, {"PK", "IN", "AU", "US", "GB", "FR"})
        self.assertEqual(sum(bool(a.get("original_url")) for a in corpus["articles"]), 1)

    def test_reference_queries(self):
        corpus = read(HERE / "corpus.json")
        queries = corpus["queries"]
        self.assertEqual(len({q["text"] for q in queries}), 20)
        self.assertEqual(sum(not q["expected_ids"] for q in queries), 4)
        ambiguous = [set(q["expected_ids"]) for q in queries if len(q["expected_ids"]) > 1]
        self.assertCountEqual(ambiguous, [
            {"reko-diq-briefing-2026-12-21", "reko-diq-diplomates"},
            {"tokyo-oshiage-derailment-2026-12-23", "tokyo-oshiage-travaux"},
        ])
        for pair in ambiguous:
            languages = {q["language"] for q in queries if len(q["expected_ids"]) == 1
                         and q["expected_ids"][0] in pair}
            self.assertEqual(languages, {"fr", "en", "ar"})

    def test_reject_unknown_target_and_duplicate_wire(self):
        corpus = build_corpus()
        corpus["queries"][0]["expected_ids"] = ["absent"]
        with self.assertRaises(ValueError):
            validate(corpus)

        corpus = build_corpus()
        abc = next(a for a in corpus["articles"] if a.get("original_url"))
        corpus["articles"].append(dict(abc, id="reprise", url="https://example.org/reprise"))
        corpus["coverages"].append({"event_id": "reko-diq-briefing-2026-12-21", "article_id": "reprise"})
        with self.assertRaises(ValueError):
            validate(corpus)
