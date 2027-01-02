"""Lancer depuis la racine du dépôt, après restauration du corpus DVC."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from statistics import mean

import mlflow
import pandas as pd
import yaml
from evidently import DataDefinition, Dataset, Report
from evidently.presets import DataDriftPreset

import embeddings


HERE = Path(__file__).resolve().parent


def measure(queries, results):
    recalls, hits, false_hits, details = [], [], [], []
    for query, ranking in zip(queries, results, strict=True):
        expected = set(query["expected_ids"])
        found = [event_id for event_id, score in ranking[:3]]
        if expected:
            recalls.append(len(expected.intersection(found)) / len(expected))
            hits.append(bool(found) and found[0] in expected)
        else:
            false_hits.append(bool(found))
        details.append({**query, "ranking": ranking[:3], "missed": sorted(expected.difference(found)),
                        "unexpected": [event_id for event_id in found if event_id not in expected]})
    return {"recall_at_3": mean(recalls), "hit_at_1": mean(hits),
            "false_positive_rate": mean(false_hits)}, details


def drift_report(corpus):
    countries = {m["id"]: m["country_code"] for m in corpus["media"]}
    reference = pd.DataFrame([{"language": a["language"], "media_country": countries[a["media_id"]]}
                              for a in corpus["articles"]])
    # Lot synthétique pour la démonstration, sans nouvel article ni appel fournisseur.
    current = pd.DataFrame({"language": ["fr", "fr", "ar", "en"], "media_country": ["FR", "FR", "MA", "US"]})
    definition = DataDefinition(categorical_columns=["language", "media_country"])
    report = Report([DataDriftPreset(method="jensenshannon", threshold=0.1)])
    snapshot = report.run(current_data=Dataset.from_pandas(current, data_definition=definition),
                          reference_data=Dataset.from_pandas(reference, data_definition=definition))
    heading = (
        '<header lang="fr" style="font:16px sans-serif;padding:16px">'
        '<h1>FakeNews · Langues et pays des médias</h1>'
        f'<p>Le rapport compare {len(reference)} articles de référence à {len(current)} observations simulées.</p>'
        '<p>Distance de Jensen-Shannon, seuil de démonstration de 0,1. '
        'Ce test ne mesure aucune évolution réelle de la presse.</p></header>'
    )
    html = snapshot.get_html_str(as_iframe=False)
    (HERE / "drift.html").write_text(html.replace("<body>", "<body>" + heading, 1), encoding="utf-8")
    return snapshot.dict()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-search-titles", action="store_true", help="Ignorer les variantes EN et AR.")
    args = parser.parse_args()
    data = (HERE / "corpus.json").read_bytes()
    lock = yaml.safe_load((HERE / "dvc.lock").read_text(encoding="utf-8"))
    version = lock["stages"]["corpus"]["outs"][0]["md5"]
    if hashlib.md5(data).hexdigest() != version:
        raise ValueError("Le corpus diffère de dvc.lock. Restaurer la version DVC avant l’évaluation.")
    corpus = json.loads(data)
    if args.without_search_titles:
        for event in corpus["events"]:
            event.pop("search_titles", None)
    postgres = json.loads(subprocess.check_output(
        ["docker", "compose", "exec", "-T", "search", "python", "-c",
         (HERE / "postgres_rank.py").read_text(encoding="utf-8")], input=json.dumps(corpus).encode()))
    semantic, threshold = embeddings.rank(corpus)
    drift = drift_report(corpus)
    for metric in drift["metrics"]:
        if "column" in metric["config"]:
            print("Lot simulé", metric["config"]["column"], round(metric["value"], 3))

    mlflow.set_tracking_uri("sqlite:///evaluation/mlflow.db")
    mlflow.set_experiment("FakeNews")
    commit = (subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
              if (HERE.parent / ".git").exists() else "archive-sans-git")
    for name, ranking, params in [
        ("PostgreSQL", postgres["results"], {"config": "french", "title_bonus": 3}),
        ("E5", semantic, {"model": embeddings.MODEL, "revision": embeddings.REVISION,
                          "weights": embeddings.WEIGHTS, "cosine_threshold": threshold}),
    ]:
        metrics, details = measure(corpus["queries"], ranking)
        with mlflow.start_run(run_name=name) as run:
            mlflow.log_params({"dvc_md5": version, "git_base": commit, "k": 3,
                               "search_titles": "none" if args.without_search_titles else "en,ar",
                               "queries": len(details), "events": len(corpus["events"]), **params})
            mlflow.log_metrics(metrics)
            mlflow.log_dict({"queries": details}, "results.json")
            for file in ["dvc.lock", "evaluate.py", "requirements.txt",
                         "postgres_rank.py" if name == "PostgreSQL" else "embeddings.py"]:
                mlflow.log_artifact(str(HERE / file), "source")
            if name == "PostgreSQL":
                mlflow.log_text(postgres["sql"], "source/search.sql")
            mlflow.log_dict(drift, "drift_simulated.json")
            mlflow.log_artifact(str(HERE / "drift.html"))
            print(name, run.info.run_id, metrics, params)


if __name__ == "__main__":
    main()
