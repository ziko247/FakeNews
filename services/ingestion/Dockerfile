FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY import_demo.py schema.sql test_import_demo.py event_registry.py test_event_registry.py ./
COPY import_candidates.py test_import_candidates.py ./
COPY find_coverage.py test_find_coverage.py ./
COPY publish_coverage.py ./
COPY targeted.py test_targeted.py ./
COPY feeds.py groups.py test_feeds.py ./

CMD ["python", "import_demo.py", "/data/events.json"]
