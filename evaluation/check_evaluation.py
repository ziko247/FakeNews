"""Contrôles à lancer après evaluate.py depuis la racine."""
import json
import unittest

import mlflow
import yaml

from evaluate import HERE, measure


class EvaluationTest(unittest.TestCase):
    def test_ambiguous_and_out_of_scope(self):
        queries = [{"expected_ids": ids} for ids in [["a", "b"], ["c"], [], []]]
        results = [[("b", 1)], [], [("a", 1)], []]
        metrics, details = measure(queries, results)
        self.assertEqual(metrics, {"recall_at_3": 0.25, "hit_at_1": 0.5, "false_positive_rate": 0.5})
        self.assertEqual(details[0]["missed"], ["a"])
        self.assertEqual(details[2]["unexpected"], ["a"])

    def test_last_two_runs(self):
        mlflow.set_tracking_uri("sqlite:///evaluation/mlflow.db")
        runs = mlflow.search_runs(experiment_names=["FakeNews"], max_results=2, output_format="list")
        self.assertCountEqual([run.info.run_name for run in runs], ["PostgreSQL", "E5"])
        lock = yaml.safe_load((HERE / "dvc.lock").read_text(encoding="utf-8"))
        queries = json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))["queries"]
        for run in runs:
            self.assertEqual(run.info.status, "FINISHED")
            self.assertEqual(run.data.params["dvc_md5"], lock["stages"]["corpus"]["outs"][0]["md5"])
            uri = f"runs:/{run.info.run_id}/"
            rows = mlflow.artifacts.load_dict(uri + "results.json")["queries"]
            self.assertEqual([row["text"] for row in rows], [q["text"] for q in queries])
            metrics, _ = measure(queries, [row["ranking"] for row in rows])
            self.assertEqual(metrics, run.data.metrics)
            drift = mlflow.artifacts.load_dict(uri + "drift_simulated.json")
            changed = {m["config"]["column"] for m in drift["metrics"]
                       if "column" in m["config"] and m["value"] >= m["config"]["threshold"]}
            self.assertEqual(changed, {"language", "media_country"})
            self.assertIn("observations simulées", mlflow.artifacts.load_text(uri + "drift.html"))


if __name__ == "__main__":
    unittest.main()
