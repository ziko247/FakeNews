import subprocess
from datetime import datetime, timezone

from airflow.sdk import DAG, task


with DAG(
    "collect_requests",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="* * * * *",
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
):
    @task
    def collect():
        subprocess.run(["/home/airflow/import-env/bin/python", "/import/targeted.py"], check=True)

    collect()
