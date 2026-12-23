FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY import_demo.py schema.sql test_import_demo.py ./

CMD ["python", "import_demo.py", "/data/events.json"]
