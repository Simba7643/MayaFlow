
#!/bin/sh

set -e

echo "Running database migrations..."
alembic upgrade head

echo "Starting MayaFlow background worker..."
python -m app.worker &
WORKER_PID=$!

echo "Starting MayaFlow API..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*' --no-access-log &
API_PID=$!

shutdown() {
    echo "Stopping MayaFlow processes..."
    kill "$WORKER_PID" "$API_PID" 2>/dev/null || true
    wait "$WORKER_PID" 2>/dev/null || true
    wait "$API_PID" 2>/dev/null || true
}

trap shutdown INT TERM

while true; do
    if ! kill -0 "$WORKER_PID" 2>/dev/null; then
        echo "Background worker stopped unexpectedly."
        shutdown
        exit 1
    fi

    if ! kill -0 "$API_PID" 2>/dev/null; then
        echo "API stopped unexpectedly."
        shutdown
        exit 1
    fi

    sleep 2
done
