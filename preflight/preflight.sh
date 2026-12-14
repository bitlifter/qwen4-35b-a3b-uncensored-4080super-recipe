#!/usr/bin/env bash
# preflight.sh — READ-ONLY readiness check for the Qwen4-35B-A3B / Strata recipe.
#
# This script changes NOTHING on your machine. It only reads system
# information (nvidia-smi, /proc, /sys, df, /etc/os-release) and prints a
# PASS / WARN / FAIL report with plain-language explanations.
#
# Usage:  ./preflight.sh
# Exit:   0 = no FAILs (warnings are OK to proceed past, deliberately)
#         1 = at least one FAIL — fix it before deploying.

set -u

PASS=0; WARN=0; FAIL=0
ok()   { PASS=$((PASS+1)); printf 'PASS  %s\n' "$1"; }
warn() { WARN=$((WARN+1)); printf 'WARN  %s\n' "$1"; }
fail() { FAIL=$((FAIL+1)); printf 'FAIL  %s\n' "$1"; }
info() { printf 'INFO  %s\n' "$1"; }

echo "=== Qwen4-35B-A3B / Strata recipe — pre-flight check ==="
echo "(read-only: nothing on this machine will be changed)"
echo

# ---------------------------------------------------------------- GPU ------
echo "--- GPU ---"
if ! command -v nvidia-smi >/dev/null 2>&1; then
  fail "nvidia-smi not found. This recipe needs an NVIDIA GPU with a working driver. Install the NVIDIA driver first."
  GPU_OK=0
else
  GPU_OK=1
  GPU_NAME=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)
  GPU_VRAM=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1)
  GPU_DRV=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>/dev/null | head -1)
  GPU_CC=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -1)
  GPU_BUS=$(nvidia-smi --query-gpu=pci.bus_id --format=csv,noheader 2>/dev/null | head -1)
  info "GPU: ${GPU_NAME:-unknown} | VRAM: ${GPU_VRAM:-?} MiB | compute capability: ${GPU_CC:-?} | driver: ${GPU_DRV:-?}"
  if [ "${GPU_VRAM:-0}" -ge 16000 ] 2>/dev/null; then
    if echo "$GPU_NAME" | grep -qi "4080 SUPER"; then
      ok "RTX 4080 Super with ${GPU_VRAM} MiB — the exact reference card. Published numbers should reproduce."
    elif [ "${GPU_CC}" = "8.9" ]; then
      warn "16 GB-class Ada card (SM89) but not a 4080 Super. The recipe should run; expect somewhat lower tok/s than published."
    else
      warn "${GPU_VRAM} MiB VRAM but compute capability ${GPU_CC} (recipe is tuned for Ada SM89). It may run; speeds and kernel support will differ."
    fi
  elif [ "${GPU_VRAM:-0}" -ge 11000 ] 2>/dev/null; then
    fail "Only ${GPU_VRAM} MiB VRAM. This configuration needs a 16 GB card — the production pack + KV at 131K x 2 slots idles at ~10.9 GB before any headroom. (A smaller 'compact' pack exists for 12 GB cards; it is a different, lower-quality configuration — see the recipe README.)"
  else
    fail "Only ${GPU_VRAM:-0} MiB VRAM. A 16 GB card is required for this recipe."
  fi
  [ -n "${GPU_DRV:-}" ] && info "Driver ${GPU_DRV}: any recent production driver works; the reference machine runs 595.x."
fi
echo

# ---------------------------------------------------------------- RAM ------
echo "--- Host RAM (the expert pool lives here — this matters) ---"
MEM_KB=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo 2>/dev/null)
MEM_GIB=$(( ${MEM_KB:-0} / 1024 / 1024 ))
info "Host RAM visible to the OS: ~${MEM_GIB} GiB"
# A "64 GB" machine reports slightly under 64 GiB after kernel/hardware reservations.
if [ "$MEM_GIB" -ge 60 ]; then
  ok "RAM is in the 64 GB class. The full expert pool + KV spill headroom fits comfortably."
elif [ "$MEM_GIB" -ge 30 ]; then
  warn "Only ~${MEM_GIB} GiB RAM. The recipe was tuned on 64 GB; with 32 GB the expert pool competes with the OS and your clients. It may work, but expect more cache pressure and lower speeds."
else
  fail "Only ~${MEM_GIB} GiB RAM. The expert-streaming design needs the model's expert pool resident in RAM; 32 GB is the practical floor and 64 GB is recommended."
fi
echo

# ---------------------------------------------------------------- NUMA -----
echo "--- NUMA topology (expert fetches should not cross sockets) ---"
NODE_COUNT=$(ls -d /sys/devices/system/node/node[0-9]* 2>/dev/null | wc -l)
info "NUMA nodes: ${NODE_COUNT}"
GPU_NODE="?"
if [ "$GPU_OK" = "1" ] && [ -n "${GPU_BUS:-}" ]; then
  # pci.bus_id comes back like 00000000:2D:00.0 — normalise to sysfs form 0000:2d:00.0
  BUS_LC=$(echo "$GPU_BUS" | tr 'A-F' 'a-f')
  BUS_SHORT=$(echo "$BUS_LC" | sed 's/^00000000://')
  for cand in "/sys/bus/pci/devices/0000:${BUS_SHORT}" "/sys/bus/pci/devices/${BUS_LC#0000}"; do
    if [ -e "$cand/numa_node" ]; then GPU_NODE=$(cat "$cand/numa_node"); break; fi
  done
fi
info "GPU is attached to NUMA node: ${GPU_NODE} (-1 means 'no locality / single node')"
if [ "${NODE_COUNT:-1}" -le 1 ]; then
  ok "Single NUMA node — no pinning needed; memory locality is automatic."
elif [ "$GPU_NODE" = "-1" ] || [ "$GPU_NODE" = "?" ]; then
  warn "Multi-socket machine (${NODE_COUNT} nodes) and the GPU's NUMA node could not be determined. Before deploying, find the GPU's node (nvidia-smi topo -m) and plan to pin the server's CPUs+memory to it."
else
  warn "Multi-socket machine (${NODE_COUNT} nodes); GPU is on node ${GPU_NODE}. PLAN TO PIN the serving process/container to node ${GPU_NODE} (cpuset CPUs + memory). Unpinned, expert fetches cross the socket interconnect and quietly cost real tok/s — the reference host pins its container to the GPU's node."
fi
echo

# ---------------------------------------------------------------- PCIe -----
echo "--- PCIe link to the GPU ---"
if [ "$GPU_OK" = "1" ] && [ -n "${GPU_BUS:-}" ]; then
  BUS_LC=$(echo "$GPU_BUS" | tr 'A-F' 'a-f')
  BUS_SHORT=$(echo "$BUS_LC" | sed 's/^00000000://')
  DEV=""
  for cand in "/sys/bus/pci/devices/0000:${BUS_SHORT}"; do [ -e "$cand/current_link_width" ] && DEV="$cand"; done
  if [ -n "$DEV" ]; then
    W=$(cat "$DEV/current_link_width" 2>/dev/null)
    S=$(cat "$DEV/current_link_speed" 2>/dev/null)
    info "Current link: x${W} at ${S}"
    GEN=0
    case "$S" in
      32.0*) GEN=5 ;; 16.0*) GEN=4 ;; 8.0*) GEN=3 ;; 5.0*) GEN=2 ;; 2.5*) GEN=1 ;;
    esac
    if [ "${W:-0}" -ge 8 ] && [ "$GEN" -ge 3 ]; then
      ok "PCIe x${W} Gen${GEN} — plenty for expert streaming."
    else
      warn "PCIe link is x${W} Gen${GEN}. Expert streaming rides this link; below x8 Gen3 it becomes the bottleneck. Check the slot (some boards bifurcate) and that the card is fully seated."
    fi
  else
    warn "Could not read the GPU's PCIe link state from sysfs. Verify manually (nvidia-smi -q | grep -A2 'Link Width') that the card runs at x8 Gen3 or better."
  fi
else
  warn "Skipped (no GPU detected)."
fi
echo

# ---------------------------------------------------------------- Disk -----
echo "--- Disk space ---"
TARGET_DIR="${PREFLIGHT_DIR:-$HOME}"
FREE_KB=$(df -Pk "$TARGET_DIR" 2>/dev/null | awk 'NR==2 {print $4}')
FREE_GB=$(( ${FREE_KB:-0} / 1024 / 1024 ))
info "Free space on the filesystem holding ${TARGET_DIR}: ~${FREE_GB} GB"
if [ "$FREE_GB" -ge 150 ]; then
  ok ">=150 GB free — room for the model files, prepared assets, packs and logs."
elif [ "$FREE_GB" -ge 80 ]; then
  warn "Only ~${FREE_GB} GB free. The core assets fit in ~80 GB, but you will have no room for extra model variants or A/B tests. 150 GB is recommended."
else
  fail "Only ~${FREE_GB} GB free. The model files + prepared assets + packs need roughly 80 GB minimum, 150 GB recommended. Free space or add storage first."
fi
echo

# ---------------------------------------------------------------- OS/CPU ---
echo "--- OS and CPU ---"
if [ -r /etc/os-release ]; then
  . /etc/os-release
  info "OS: ${PRETTY_NAME:-unknown}"
  case "${ID:-}:${VERSION_ID:-}" in
    ubuntu:24.04|ubuntu:22.04)
      ok "Ubuntu ${VERSION_ID} — matches the reference environment." ;;
    ubuntu:*)
      warn "Ubuntu ${VERSION_ID:-?} — the recipe was validated on 24.04 (and should work on 22.04). Other versions are untested." ;;
    *)
      warn "Not Ubuntu 22.04/24.04. The recipe targets Ubuntu; other distros are untested and Strata's prebuilt components may not match." ;;
  esac
else
  warn "Could not read /etc/os-release. The recipe targets Ubuntu 22.04/24.04."
fi
CPU_MODEL=$(awk -F: '/^model name/ {gsub(/^ +/,"",$2); print $2; exit}' /proc/cpuinfo 2>/dev/null)
CPU_FLAGS=$(awk -F: '/^flags/ {print $2; exit}' /proc/cpuinfo 2>/dev/null)
info "CPU: ${CPU_MODEL:-unknown} | cores visible: $(nproc 2>/dev/null)"
for f in avx2 avx512f; do
  case " $CPU_FLAGS " in *" $f "*) info "CPU flag $f: present" ;; *) info "CPU flag $f: absent (informational only — the vision reader and streaming pool are CPU-light)" ;; esac
done
echo

# ---------------------------------------------------------------- Summary --
echo "=== Summary: ${PASS} pass, ${WARN} warning(s), ${FAIL} failure(s) ==="
if [ "$FAIL" -gt 0 ]; then
  echo "Fix the FAIL items before deploying. Warnings mean 'proceed, but expect less than the published numbers'."
  exit 1
fi
echo "No hard blockers. Review any warnings, then deploy (see INSTALL-PROMPT.md)."
exit 0
