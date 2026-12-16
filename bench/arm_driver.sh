#!/bin/bash
# arm_driver.sh PROFILE_JSON PARALLEL SERVE_LOG_LABEL
# Published version lightly sanitized (loopback bind/health-check addresses);
# logic unchanged from the Dec 15, 2026 maintenance-window run version.
# Stops current strata, starts variant, waits for health. Prints timestamps.
set -u
PROFILE="$1"; PAR="$2"; LABEL="$3"
echo "STOP_START $(date -u +%Y-%m-%dT%H:%M:%SZ)"
pkill -f "[m]ax serve" 2>/dev/null; sleep 1
pkill -f "[l]lama-server" 2>/dev/null; sleep 1
pkill -f "[s]trata.py serve" 2>/dev/null; sleep 1
pkill -f "bin/[s]trata serve" 2>/dev/null; sleep 1
pkill -f "[s]trata --serve" 2>/dev/null; sleep 2
pkill -f "[s]trata-vision" 2>/dev/null; sleep 2
setsid nohup /root/strata-test/bin/strata serve \
  --profile "$PROFILE" \
  --host 127.0.0.1 --port 8080 --offline --parallel "$PAR" \
  > "/root/qwen4/strata-server-${LABEL}.log" 2>&1 < /dev/null &
echo "LAUNCHED $(date -u +%Y-%m-%dT%H:%M:%SZ) profile=$PROFILE parallel=$PAR"
for i in $(seq 1 90); do
  sleep 5
  if curl -s -m 5 http://127.0.0.1:8080/v1/models >/dev/null 2>&1; then
    echo "HEALTHY $(date -u +%Y-%m-%dT%H:%M:%SZ) after $((i*5))s"
    exit 0
  fi
  if ! pgrep -f "[s]trata.py serve" >/dev/null && ! pgrep -f "bin/[s]trata serve" >/dev/null; then
    echo "PROCESS_DIED $(date -u +%Y-%m-%dT%H:%M:%SZ) after $((i*5))s"
    exit 2
  fi
done
echo "HEALTH_TIMEOUT $(date -u +%Y-%m-%dT%H:%M:%SZ)"
exit 3
