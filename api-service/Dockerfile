FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd --system appgroup && useradd --system --gid appgroup appuser
RUN mkdir -p /app && mkdir -p /var/log/paypulse  && chown -R appuser:appgroup /app /var/log/paypulse
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appgroup . .

COPY . .

USER appuser

EXPOSE 8000

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "app:app"]
