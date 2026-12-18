#!/bin/sh
# Scheduled jobs for the staging server (see docs/11-DEPLOYMENT-GUIDE.md, "Scheduled jobs").
# A database advisory lock stops two copies of a job overlapping, so a restart mid-run is safe.
set -u
job() { python -m app.cli run-job "$1" || echo "job $1 failed; will retry on its next turn" >&2; }
minute=0
while true; do
  job pause-stale-recordings                      # every minute
  [ $((minute % 60)) -eq 0 ] && job purge-audio   # hourly
  if [ $((minute % 1440)) -eq 0 ]; then           # daily
    job purge-refresh-tokens
    job purge-idempotency-keys
  fi
  minute=$((minute + 1))
  sleep 60
done
