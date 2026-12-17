
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.lock ./requirements.lock

RUN pip install --no-cache-dir -r requirements.lock \
    && groupadd --gid 10001 mayaflow \
    && useradd --uid 10001 --gid mayaflow --create-home mayaflow

COPY --chown=mayaflow:mayaflow . .

RUN mkdir -p /app/data/uploads /app/data/dev-outbox \
    && chown -R mayaflow:mayaflow /app/data

USER mayaflow

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*' --no-access-log"]
