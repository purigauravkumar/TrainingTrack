FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000 \
    TRAININGTRACK_DB=/data/trainingtrack.db

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /data \
    && useradd --system --uid 10001 --create-home appuser \
    && chown -R appuser:appuser /app /data

USER appuser

EXPOSE 5000
CMD ["sh", "-c", "gunicorn --workers 2 --threads 4 --timeout 30 --bind 0.0.0.0:${PORT:-5000} --access-logfile - --error-logfile - app:app"]
