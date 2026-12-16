# Qwen4-35B-A3B-Uncensored on a single RTX 4080 Super — the 150+ tok/s recipe

A tested, reproducible configuration for serving **Qwen4-35B-A3B-Uncensored
(Q4_K_M)** on **one RTX 4080 Super 16 GB** with the **Strata** inference engine —
at speeds most published results for this model/card combination don't reach,
with two parallel 131K-context slots and vision input.

Everything here was measured on the reference machine described below, with the
exact files in `config/`. The configuration as originally published was
**Part 1** of a series; the follow-up testing is documented as Part 2
(linked below), adopted only on measured improvement, with the data
published either way. One Part 2 change is already reflected in
`config/`: the expert cache was raised from 3100 to 5120 MiB on measured
improvement (see the headline-results note below). The losing variants
we tested are documented in
[GRAVEYARD.md](GRAVEYARD.md) so you don't have to repeat them. Sources and
pinned versions are in [PROVENANCE.md](PROVENANCE.md). If you use an AI agent
to deploy this, hand it [INSTALL-PROMPT.md](INSTALL-PROMPT.md) — and run
[`preflight/preflight.sh`](preflight/) first either way.

The Five Nines Life article that accompanies this recipe — the full
narrative write-up of the results below — is
[Part 1 — The configuration](blog/part-1.md).
[Part 2](blog/part-2.md) covers the Dec 15, 2026 follow-up testing: the
expert-cache A/B and the 5120 adoption, decode at depths out to ~2M
tokens, this host's context ceiling, and a quality battery at and past
the model's rated 1M context — negative results included.

## Headline results (measured, not theoretical)

| Metric | Result | Conditions |
|---|---|---|
| Solo chat decode | **~157 tok/s** (± ~9) | Live production server, temp 0, ~15K-token system prefix, follow-up turns |
| Solo chat decode (controlled A/B bench) | 132–148 tok/s | Temp 0, ~9.3K-token prefix, 8 measured follow-ups × 192 tok |
| Decode at ~74K context | **~135 tok/s** | Live production server |
| Decode at ~128K context | **~132 tok/s** (131.8 ± 3.8) | Live production server, Dec 15, 2026: 5 follow-up turns × 256 tok at 127.8K–129K prompt depth, no KV OVERFLOW (full run in [bench/BENCH.md](bench/BENCH.md)) |
| Decode at 45K / 69K / 91K context (A/B) | 138 / 131 / 128 tok/s | Temp 0, follow-up turns at depth |
| Decode at ~256K context | **120.0 ± 6.6 tok/s** | Dec 15, 2026 maintenance window: `--parallel 1`, 262,144 window, fill to 256,181 tok, retrieval probe passed at depth (full run in [bench/BENCH.md](bench/BENCH.md)) |
| Decode at ~512K context | **108.8 ± 3.8 tok/s** | Same window: `--parallel 1`, 524,288 window, fill to 512,082 tok, retrieval probe passed at depth |
| Decode at ~2.05M context | **66.8 ± 6.6 tok/s** | Same window: `--parallel 1`, 2,097,152 window filled to 97.8% (2,050,132 tok in 28.4 min), retrieval probe passed at depth |
| Context ceiling on this host | **2M window loads; 4M does not** | Load-step test, `--parallel 1`: 768K / 1M / 1.5M / 2M all load; 4M wedges in init at the guest's 64 GiB RAM cap (not VRAM) — full failure detail in [bench/BENCH.md](bench/BENCH.md) |
| Two-stream concurrency | ~57 + ~47 tok/s (~104 aggregate) | `--parallel 2`, both slots active |
| Context | 131,072 tokens **per slot** × 2 slots | Over-window requests are refused (HTTP 400), never truncated |
| VRAM | ~14.8 GB idle in the adopted 5120-cache production shape; dual-128K-fill peak 14,942 MiB | Of 16,376 MiB — 1,434 MiB headroom at peak fill. (The original 3100-cache shape idled at ~11.0 GB; the Dec 15 benches below were measured on it.) |
| Capability baselines | GSM8K **0.868**, HumanEval pass@1 **0.8293** | Generation-based scoring (see note below) |

The 256K / 512K / 2M rows and the ceiling note are **maintenance-window
tests** (Dec 15, 2026) on a single-stream test profile shape — measured to
map the depth curve and find this host's context ceiling, **not** adopted:
the production configuration this recipe ships is unchanged
(`--parallel 2` × 131,072, restored checksum-identical after the window).

A further same-day test — expert-cache 6144 MiB vs the production 3100 —
measured +21–52% decode across workloads but was **not adopted**: it left
only 734 MiB of VRAM headroom at dual 128K fill, under the pre-set 1 GiB
safety margin (full A/B, with charts, in [bench/BENCH.md](bench/BENCH.md)).
The intermediate **5120 MiB** value was then tested the same day and
**adopted**: +15–24% over the 3100 baseline across workloads, dual-fill
peak 14,942 MiB with 1,434 MiB headroom — inside the margin. The speed
rows above were measured on the 3100-cache production of Dec 12–15; the
production configuration this recipe ships now runs expert-cache 5120
(`config/` reflects the adopted value).

Methodology is written up in [bench/BENCH.md](bench/BENCH.md) so you can
reproduce — or refute — these numbers. A runnable bench client is in `bench/`.

> **A note on the capability numbers:** they are *generation-based* (the model
> actually generates answers, which are then scored). Loglikelihood-style
> multiple-choice probes (the way ARC/MMLU are often run) behave degenerately
> on this model/engine combination and are not meaningful here — don't compare
> these figures against loglikelihood numbers from other setups.

## Test environment (the reference machine)

Every number in this package was measured on this exact machine. If your
hardware differs, expect your numbers to differ — the preflight script flags
the differences that matter most.

| Component | Specification |
|---|---|
| Host | HP Z8 G4 workstation |
| CPUs | 2× Intel Xeon Gold 6144 @ 3.50 GHz — 8 cores / 16 threads per socket; 16 cores / 32 threads total; 2 NUMA nodes (one per socket) |
| Host RAM | 184 GiB installed: 23× 8 GiB DDR4-2666 ECC RDIMMs (one of 24 slots unpopulated), all running at their full rated 2666 MT/s |
| Hypervisor | Proxmox VE 9.3.1 (pve-manager 9.3.1, kernel 7.0.14-28-pve) |
| GPU | NVIDIA GeForce RTX 4080 Super, 16,376 MiB, driver 595.112.07 — attached to NUMA node 0's PCIe root |
| Guest | Ubuntu 24.04 LTS in an LXC container: 16 vCPUs, 64 GiB RAM, 150 GB root disk, GPU passed through |
| NUMA pinning | The container's CPUs and memory are pinned to NUMA node 0 — the GPU's socket (cpuset CPUs 0–7 and 16–23, memory restricted to node 0) |
| Engine memory | The Strata engine process holds ~42 GiB RSS inside the container's RAM — that is the expert pool plus runtime state; the rest of the container's 64 GiB is headroom and page cache |
| Software | Strata 0.2.29 (Control 0.1.78) with the q4-lite engine pinned to 0.1.74 — full pins in [PROVENANCE.md](PROVENANCE.md) |

**A note on the reference machine's RAM:** the unpopulated slot is not a
configuration choice — one RDIMM was lost (failed and removed), leaving one
memory channel on the GPU's socket unpopulated, so host memory throughput is
slightly below this platform's peak. Every number in this package was
measured in that state; with a full 24-DIMM complement the results could be
marginally better, not worse. (Donations of matching 8 GiB DDR4-2666 ECC
RDIMMs are cheerfully accepted: one would fill the slot, and a second would
retire the module currently accumulating corrected ECC errors. The full
benchmark suite would be re-run and the delta published.)

## What you need

- **GPU:** RTX 4080 Super, 16 GB (Ada, SM89). Other 16 GB Ada cards should
  work with lower results; below 16 GB this shape does not fit.
- **Host RAM:** 64 GB. This is load-bearing, not a comfort spec — the expert
  pool lives in host RAM (see "Why it works").
- **CPU:** the reference host is a dual-socket Xeon workstation (full specs
  in "Test environment" above); a modern desktop CPU with fast RAM works
  too. What matters is RAM bandwidth and PCIe
  generation to the GPU (the preflight script checks both).
- **Disk:** ≥150 GB free for the model files, prepared assets and packs.
- **OS:** Ubuntu 24.04 (22.04 should also work).
- **Software:** Strata 0.2.29 with the q4-lite engine pinned to 0.1.74
  (see [PROVENANCE.md](PROVENANCE.md) — the pin matters).

## Why it works

Qwen4-35B-A3B is a mixture-of-experts model: ~35B parameters total, only ~3B
active per token. This configuration leans into that:

1. **Expert streaming from host RAM.** Strata keeps a **5120 MiB expert cache**
   in VRAM (adopted Dec 15, 2026 — raised from the original 3100 after the
   A/B in [bench/BENCH.md](bench/BENCH.md)) and streams the remaining
   experts from host RAM on demand. The full model never has to fit in
   VRAM — the server idles at ~14.8 GB with the adopted cache, vs ~14.1 GB
   for the fully-resident llama.cpp setup this replaced, and the cache
   size is a measured trade against VRAM headroom, not a guess.
2. **NUMA pinning.** On the reference host (dual-socket), the serving
   container is pinned — CPUs and memory — to the **same NUMA node the GPU is
   attached to**, so expert fetches and GPU DMA never cross the socket
   interconnect. On a single-socket machine this is automatic; on
   multi-socket hardware it is the difference between this recipe working
   and quietly underperforming. The preflight script tells you your topology.
3. **int8 KV cache** with **`--kv-resident 8192`** — 8,192 tokens of KV kept
   resident in VRAM. At 4096 the engine spilled KV blocks back to RAM above
   ~45K context (measured: up to ~3.5 GB of spill reads at 91K) and lost
   3.5–8.8% decode speed at depth. At 8192 no OVERFLOW is flagged up to a
   full ~128K context (verified Dec 15, 2026), for ~126 MiB of extra peak
   VRAM.
4. **MTP speculative decoding, depth 3.** The drafter is built from the
   official Qwen model's own `mtp.*` tensors (pinned revision, hash-checked —
   see PROVENANCE.md). Measured draft acceptance: **~58% on chat, 88–90% on
   structured output** (code/JSON/tool calls). MTP-3 was worth **+34%** solo
   decode over MTP-off in A/B (107 → 143 tok/s); it is neutral under
   two-stream concurrency, where the slots already share the verify pass.
5. **Two parallel slots** (`--parallel 2`), each with the full 131,072-token
   context. A single stream gets essentially the full GPU; two streams share
   on demand (measured live aggregate ~104 tok/s, ~57 + ~47 per stream —
   below the solo rate, since the slots timeshare one GPU).

## Caveats — read these before you deploy

- **Speed is workload-dependent.** MTP acceptance is ~58% on free-form chat
  and 88–90% on structured text. Your tok/s will move with your prompts;
  anyone quoting a single number for this model (including us) is quoting a
  workload, not a constant.
- **Strata does not enforce its API key** on the serving endpoint: requests
  are answered with or without the `Authorization` header. Run it on a
  trusted LAN only, or put an authenticating reverse proxy in front of it.
  Do not expose port 8080 to the internet.
- **Not bit-exact vs llama.cpp.** Strata's output can differ token-for-token
  from llama.cpp on identical prompts. This is documented engine behavior,
  not a bug.
- **Do not substitute Strata's "compact" pack** for the Q4_K_M production
  pack to save VRAM. The compact pack (~2.1-bit average experts, built for
  12 GB cards) has a documented quality/repetition risk. This recipe's
  numbers and quality baselines are for the Q4_K_M pack only.
- **Thinking is off in this profile.** Reasoning is controlled per-request
  with the API's `reasoning_effort` parameter; typing `/think` in a chat
  message does nothing on this stack (tested).

## Layout of this package

```
README.md            — this file
config/              — the production launcher + engine profile, sanitized,
                       with CONFIG-NOTES.md explaining every non-default knob
INSTALL-PROMPT.md    — paste-to-your-AI-agent deployment prompt
preflight/           — read-only pre-deployment checker (bash) + explanation
bench/               — BENCH.md methodology + bench clients and raw results
GRAVEYARD.md         — everything we tested and rejected, with the numbers
PROVENANCE.md        — pinned versions, sources, hash/audit discipline
```

## License / credit

Configuration and documentation: share freely with attribution. Model weights
and engine binaries are **not** included and remain under their own licenses —
obtain them from the sources listed in [PROVENANCE.md](PROVENANCE.md).
