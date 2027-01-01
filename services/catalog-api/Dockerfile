FROM python:3.12-slim

WORKDIR /app
COPY ingestion/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY catalog-api/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY ingestion/import_demo.py ingestion/schema.sql ingestion/groups.py ./
COPY catalog-api/*.py catalog-api/*.html catalog-api/*.js ./
COPY catalog-api/demo_comparisons.json ./

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
