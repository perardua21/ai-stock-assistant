#!/bin/bash

set -e
set -o pipefail

cd "$(dirname "$0")/.."

export PATH="/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"

mkdir -p logs

TODAY=$(date +%Y%m%d)
LOG="logs/run_daily_${TODAY}.log"

exec >> "$LOG" 2>&1

echo "========================================"
echo "Start: $(date)"

if ! docker info > /dev/null 2>&1; then
    echo "ERROR: Docker is not running"
    echo "exit code 1"
    exit 1
fi

export DAILY_INGEST_MODE=fast
export CHRONOS_DEVICE=cpu
export CHRONOS_BATCH_SIZE=8
export CHRONOS_CODES_PER_BATCH=5

STATUS=0

caffeinate -i .venv/bin/python -u \
    -m ai.pipeline.run_daily_macos \
    --agent-variant all "$@" || STATUS=$?

echo "End: $(date)"
echo "exit code $STATUS"

exit "$STATUS"
