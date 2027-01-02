"""Actualités NewsAPI pour le développement local."""
import subprocess
from datetime import datetime, timezone

from airflow.sdk import DAG, task


with DAG("collect_news", start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
         schedule="15 */6 * * *", catchup=False, max_active_runs=1, is_paused_upon_creation=True):
    @task(retries=0)
    def collect():
        command = ["/home/airflow/import-env/bin/python", "/import/feeds.py", "--news"]
        # Deux des quatre créneaux ciblent les domaines choisis, sans appel supplémentaire.
        if datetime.now(timezone.utc).hour % 12 < 6:
            command.append("--domains")
        subprocess.run(command, check=True, timeout=120)

    collect()
