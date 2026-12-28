import logging
import subprocess
from datetime import datetime, timedelta, timezone

from airflow.sdk import DAG, Param, task


def record_result(context):
    from prometheus_client import CollectorRegistry, Gauge, pushadd_to_gateway

    registry = CollectorRegistry()
    success = context["ti"].state == "success"
    Gauge("fakenews_import_success", "Résultat du dernier import", registry=registry).set(int(success))
    if success:
        Gauge("fakenews_import_last_success_timestamp_seconds", "Dernier import réussi",
              registry=registry).set_to_current_time()
    # POST conserve la date du dernier succès quand le lot suivant échoue.
    try:
        pushadd_to_gateway("pushgateway:9091", job="import_gdelt", registry=registry, timeout=3)
    except OSError:
        logging.exception("Envoi des métriques d’import impossible")


with DAG(
    "import_gdelt",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    params={"simuler_echec": Param(False, type="boolean", title="Simuler un lot absent")},
):
    @task(retries=1, retry_delay=timedelta(seconds=10),
          on_success_callback=record_result, on_failure_callback=record_result)
    def importer(params):
        lot = "absent.json" if params["simuler_echec"] else "source_benchmark.json"
        subprocess.run([
            "/home/airflow/import-env/bin/python",
            "/import/import_candidates.py",
            f"/data/{lot}",
        ], check=True)

    importer()
