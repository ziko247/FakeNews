import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEMO = HERE.parent / "data" / "demo"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_corpus():
    corpus = read(DEMO / "events.json")
    amu = read(DEMO / "approved_amu_coverage.json")
    followup = read(DEMO / "coverage_followup.json")
    benchmark = read(DEMO / "source_benchmark.json")
    references = read(HERE / "references.json")

    corpus["media"].append(amu["media"])
    corpus["articles"].append(amu["article"])
    corpus["coverages"].append(amu["coverage"])
    media = {m["id"]: m for m in corpus["media"]}
    for filename in ("baltimore_bridge.json", "paris_opening.json"):
        dossier = read(DEMO / "targeted" / filename)
        for table in ("events", "articles", "coverages"):
            corpus[table].extend(dossier[table])
        media.update({m["id"]: m for m in dossier["media"]})
    corpus["media"] = list(media.values())
    originals = {row["url"]: row["original_url"] for case in followup["cases"]
                 for row in case["results"] if "original_url" in row}
    for article in corpus["articles"]:
        if article["url"] in originals:
            article["original_url"] = originals[article["url"]]

    # Les autres épisodes servent uniquement à départager les résultats de recherche.
    cases = {case["id"]: case for case in benchmark["cases"]}
    related = {row["url"] for case in cases.values() for row in case["results"]
               if row["review_label"] == "related_episode"}
    for event in references["evaluation_only"]:
        if event["id"] in cases:
            event["reference_urls"] = cases[event["id"]]["reference_urls"]
        elif not event["reference_urls"] or not set(event["reference_urls"]) <= related:
            raise ValueError(f"Épisode sans référence vérifiée dans le lot : {event['id']}")
        event["evaluation_only"] = True
        corpus["events"].append(event)
    corpus["queries"] = references["queries"]
    corpus["origin"] = references["origin"]
    return corpus


def validate(corpus):
    events = {event["id"] for event in corpus["events"]}
    published = {event["id"] for event in corpus["events"] if not event.get("evaluation_only")}
    articles = {article["id"]: article for article in corpus["articles"]}
    if len(events) != len(corpus["events"]) or len(articles) != len(corpus["articles"]):
        raise ValueError("Identifiant en double.")
    sources = set()
    for link in corpus["coverages"]:
        article = articles[link["article_id"]]
        key = (link["event_id"], article.get("original_url", article["url"]))
        if link["event_id"] not in published or key in sources:
            raise ValueError(f"Rattachement invalide ou dépêche répétée : {key}")
        sources.add(key)

    queries = corpus["queries"]
    for query in queries:
        ids = query["expected_ids"]
        if not query["text"].strip() or len(ids) != len(set(ids)) or not set(ids) <= events:
            raise ValueError(f"Requête invalide : {query}")
    if len({q["language"] for q in queries}) < 2 or not {0, 1, 2} <= {len(q["expected_ids"]) for q in queries}:
        raise ValueError("Prévoir plusieurs langues et des requêtes sans réponse, simples et ambiguës.")


if __name__ == "__main__":
    corpus = build_corpus()
    validate(corpus)
    (HERE / "corpus.json").write_text(json.dumps(corpus, ensure_ascii=False, indent=2) + "\n",
                                     encoding="utf-8", newline="\n")
