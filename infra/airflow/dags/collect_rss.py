import subprocess
from datetime import datetime, timezone

from airflow.sdk import DAG, task


with DAG("collect_rss", start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
         schedule="@hourly", catchup=False, max_active_runs=1, is_paused_upon_creation=True):
    @task(retries=0)
    def ingest():
        subprocess.run(["/home/airflow/import-env/bin/python", "/import/feeds.py"], check=True, timeout=120)

    ingest()
