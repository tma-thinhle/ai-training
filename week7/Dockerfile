FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/reporting

COPY week7/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --no-create-home reporting

COPY week7/ ./week7/
COPY data/documents/ ./data/documents/
COPY data/jira/issues.json ./data/jira/issues.json

USER reporting
CMD ["python", "-m", "uvicorn", "week7.api:app", "--host", "0.0.0.0", "--port", "8007", "--no-access-log"]
