#!/bin/bash
# Qwen4-35B-A3B-Uncensored (production GGUF Q4_K_M) via Strata 0.2.29.
# Reference launcher from the production machine, sanitized for publication:
#   - <MODEL_HOST_IP>  — the LAN IP the server binds to on the reference host.
#                        Use your own host's LAN IP, or 127.0.0.1 for local-only.
# Rollback: kill Strata (patterns below), then start your previous backend.
set -u
pkill -f "[m]ax serve" 2>/dev/null; sleep 1
pkill -f "[l]lama-server" 2>/dev/null; sleep 1
pkill -f "[s]trata.py serve" 2>/dev/null; sleep 1
pkill -f "bin/[s]trata serve" 2>/dev/null; sleep 1
pkill -f "[s]trata --serve" 2>/dev/null; sleep 2
setsid nohup /root/strata-test/bin/strata serve \
  --profile /root/strata-test/profile-tuned.json \
  --host <MODEL_HOST_IP> --port 8080 --offline --parallel 2 \
  > /root/qwen4/strata-server.log 2>&1 < /dev/null &
echo "qwen4 strata-server starting (profile-tuned, parallel 2), log: /root/qwen4/strata-server.log"
