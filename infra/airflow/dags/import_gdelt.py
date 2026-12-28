import subprocess
from datetime import datetime, timedelta, timezone

from airflow.sdk import DAG, Param, task


with DAG(
    "import_gdelt",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    params={"simuler_echec": Param(False, type="boolean", title="Simuler un lot absent")},
):
    @task(retries=1, retry_delay=timedelta(seconds=10))
    def importer(params):
        lot = "absent.json" if params["simuler_echec"] else "source_benchmark.json"
        subprocess.run([
            "/home/airflow/import-env/bin/python",
            "/import/import_candidates.py",
            f"/data/{lot}",
        ], check=True)

    importer()
