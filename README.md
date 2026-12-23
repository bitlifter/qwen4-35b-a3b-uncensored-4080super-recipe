# Qwen4-35B-A3B-Uncensored on a single RTX 4080 Super — the 201+ tok/s recipe

A tested, reproducible configuration for serving **Qwen4-35B-A3B-Uncensored
(Q4_K_M)** on **one RTX 4080 Super 16 GB** with the **Strata** inference engine —
at speeds most published results for this model/card combination don't reach,
with a single 512K-context slot (parallel 1) and vision input.

Everything here was measured on the reference machine described below, with the
exact files in `config/`. The configuration as originally published was
**Part 1** of a series; the follow-up testing is documented as Part 2
(linked below), adopted only on measured improvement, with the data
published either way. One Part 2 change is already reflected in
`config/`: the expert cache was raised from 3100 to 5120 MiB on measured
improvement (see the headline-results note below). **As of Dec 18, 2026,
`config/` reflects a bigger change — Part 3: production moved to the
JetBrains Strata fork engine in a single-slot 512K shape (see "Current
production" below). On Dec 21, 2026 the expert cache was raised once
more — 5120 → 6144 MiB — after a full vetting on the fork (same-engine
A/B plus a 3 h 10 min soak), and `config/` reflects that too.** The losing variants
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
[Part 3](blog/part-3.md) covers the Dec 18, 2026 engine change: the
JetBrains Strata fork A/B, the vision and quality gates, and the adoption
of the single-slot 512K shape that `config/` now ships.

## Headline results (measured, not theoretical)

Current production shape: JetBrains-Hardware/Strata fork engine 0.1.77,
`--parallel 1`, a single 524,288-token window, expert-cache 6144 MiB,
DFlash2 speculative decoding (spec 6) — the shape `config/` ships.
Full A/B and soak data: [bench/BENCH.md](bench/BENCH.md) and
[Part 3](blog/part-3.md).

| Metric | Result | Conditions |
|---|---|---|
| Solo chat decode | **201.0 tok/s** | Dec 21, 2026 vetting battery at cache 6144 (post-adoption production smoke: 197.0 tok/s; same battery, 5120 control arm: 187.5) |
| Cold prefill | **5,789 tok/s** @ 24.5K · **5,699 tok/s** @ 124.3K | Dec 21, 2026 vetting battery, TTFT 4.22 s / 21.7 s |
| Decode at ~74K context | **163.1 ± 8.4 tok/s** | Dec 21, 2026 vetting battery (5120 control: 148.9 ± 7.5) |
| Decode at ~128K context | **156.9 ± 11.1 tok/s** | Dec 18, 2026 cache-6144 arm of the fork A/B, staged fill |
| Decode at ~505K context | **121.2 ± 4.4 tok/s** | Dec 21, 2026 vetting battery, retrieval passed at depth; dual fill 2× ~505K also passed (5120 control: 121.4 ± 9.2 — a tie at depth) |
| Structured battery | **16/16 @ 2.06 s/task** | Dec 21, 2026 vetting battery (5120 control: 15/16 @ 2.21) |
| Quality | GSM8K-40 **38/40** · GSM8K-200 **195/200 (97.5%)** | GSM8K-40: Dec 21, 2026 vetting (5120 control 39/40 — the one-question noise band seen in every arm). GSM8K-200: Dec 18, 2026 fork adoption gate (retired shape 196/200 in the same window) |
| Sustained soak | **78/78 cycles, retrieval all-pass** | Dec 21, 2026: 3 h 10 min, two concurrent streams looping staged fills to ~503K tokens; zero OOM, zero no-memory or engine-error lines |
| Context | **524,288 tokens, single slot** | `--parallel 1`; over-window requests are refused (HTTP 400), never truncated |
| VRAM | **15,840 MiB, flat in serve** | Peak = mean across all 2,264 samples of the Dec 21 soak — 536 MiB headroom of 16,376 MiB |
| Capability baselines | GSM8K **0.868**, HumanEval pass@1 **0.8293** | Dec 5, 2026 generation-based baselines for the Q4_K_M weights (see note below) |

**The same configuration, measured in-guest — a different instrument.**
On Dec 22, 2026, Hermes — the local agent whose gateway is this
endpoint's main consumer — measured the production serve from inside its
own environment, through its own gateway and session path, on agent
workloads. These are a different instrument from the harness battery
above and are not interchangeable with it: the workloads are the agent's
own, and in-guest timing carries the ~2% self-measurement overhead
quantified in [Part 4](blog/part-4.md). They are published alongside the
harness figures, each with its conditions, rather than merged into them.

| In-guest measurement (Dec 22, 2026) | Result | Conditions |
|---|---|---|
| Sustained speed test — creative workload | **median 183 tok/s** (range 158–193) | 4-hour run, 17 rounds, 34 samples; no sag or degradation across the run |
| Sustained speed test — highly predictable text | **median 497 tok/s**, peak 516 | Same run. Speculative acceptance is workload-dependent (see Caveats): predictable text accepts far more drafts, so this is a workload figure, not a like-for-like decode rate |
| Time to first token | **0.09–0.14 s** warm · 1.75 s cold | Warm steady state vs the run's cold first round (which decoded at 157.9 tok/s) |
| Depth check — varied-text prompts | 198.9 tok/s warm shallow · **171.4** @ 74K · **172.4** @ 250K · **137.6** @ ~505K | Varied prompts chosen to avoid prefix-cache flattery from repeated text; the shallow repeat was noisy (cold start dominates), and the deep points are n=2 on synthetic fills — an independent replication check under its own conditions, not a replacement for the harness depth figures above |
| Depth probe at 20K tokens | 211 tok/s decode | Tiny 34-token sample — directional only |

The in-guest shallow figure (198.9) reproduces the harness's 201.0
within noise. The in-guest depth check reads higher than the harness at
depth (171.4 vs 163.1 at 74K; 137.6 vs 121.2 at ~505K) under its own
conditions — both instruments are reported as measured, and neither is
averaged into the other.

How the cache got to 6144: **5120 MiB** was adopted Dec 15, 2026 on the
retired 0.1.74 engine — 6144 had been tested the same day and rejected
there (734 MiB headroom at dual 128K fill, under the pre-set 1 GiB safety
margin). The fork engine adopted Dec 18, 2026 carried 5120 forward. On
Dec 21, 2026, 6144 was vetted properly on the fork — the same-engine A/B
and the 3 h 10 min soak in the table above — and **adopted**, the 1 GiB
headroom gate explicitly waived by the operator at 536 MiB: three hours
of sustained worst-case load without a single memory event was judged
better evidence than the static margin. The 5120 profile is the one-step
rollback (see [config/CONFIG-NOTES.md](config/CONFIG-NOTES.md)).

Earlier-engine results — the Dec 15, 2026 depth curve out to ~2M tokens,
this host's 2M context ceiling, and the retired two-slot shape's figures
— are the Part 1/2 record for the 0.1.74 engine (retired Dec 18, 2026),
kept in full in [bench/BENCH.md](bench/BENCH.md).

## Current production — the fork shape (adopted Dec 18, 2026)

Production — and the `config/` files in this package — now run the
**JetBrains-Hardware/Strata fork** (engine 0.1.77, local component 0.1.78,
commit `0385cd90c`) under Strata Control 0.1.78, in a **single-slot**
(`--parallel 1`) shape with a **524,288-token** window, DFlash2
speculative decoding (spec 6), expert-cache **6144 MiB** (raised from
5120 on Dec 21, 2026 — see the update note below), and `--ple-io
direct`. Measured at the fork adoption (full data in
[Part 3](blog/part-3.md)) and re-measured in the Dec 21, 2026 cache
vetting:

| Metric | Result | Conditions |
|---|---|---|
| Short-context chat decode | **201.0 tok/s** | Dec 21, 2026 vetting battery at cache 6144, single slot (post-adoption production smoke: 197.0 tok/s; the same battery on the 5120 control arm: 187.5) |
| Cold prefill | **5,789 tok/s** @ 24.5K · **5,699 tok/s** @ 124.3K | Dec 21, 2026 vetting battery, TTFT 4.22 s / 21.7 s |
| Decode at ~74K context | **163.1 ± 8.4 tok/s** | Dec 21, 2026 vetting battery (5120 control: 148.9 ± 7.5) |
| Decode at ~505K context | **121.2 ± 4.4 tok/s** | Dec 21, 2026 vetting battery, retrieval passed at depth; dual fill 2× ~505K also passed (5120 control: 121.4 ± 9.2 — a tie at depth) |
| Structured battery | **16/16 @ 2.06 s/task** | Dec 21, 2026 vetting battery (5120 control: 15/16 @ 2.21) |
| VRAM in serve | **15,840 MiB peak, flat** | Peak = mean across all 2,264 samples of the 3 h 10 min soak — 536 MiB headroom of 16,376 MiB (at 5120: 13,762 MiB idle, 13,848 peak) |
| Engine RSS | **~28.6 GB** | vs ~43 GB for the retired shape — `--ple-io direct` removed the host-RAM wall at depth |
| Quality gate | GSM8K-200 **97.5%** | Fork adoption gate, vs 98.0% for the retired shape in the same window — a one-question difference. GSM8K-40 in the Dec 21 vetting: 38/40 at 6144 vs 39/40 at 5120 — the same one-question noise band seen in every arm |

**Update — Dec 21, 2026 (expert-cache 6144 adoption).** 6144 was first
tested on Dec 15, 2026 on the old engine and *not* adopted: it left
734 MiB of headroom, under the pre-set 1 GiB safety margin. On Dec 21 it
was vetted properly on the fork: a fresh 5120 control arm vs 6144 on the
same engine and harness (chat +7.2%, 74K decode +9.5%, prefill better at
both depths, ~505K decode a tie, structured 16/16 vs 15/16), then a
**3 h 10 min soak** — two concurrent streams looping staged fills to
~503K tokens, **78/78 cycles with retrieval passing, zero OOM, zero
no-memory or error lines, and VRAM flat at 15,840 MiB** (peak = mean, no
drift). The 1 GiB headroom gate was not met — headroom is 536 MiB — and
was **explicitly waived by the operator**: three hours of sustained
worst-case load without a single memory event was judged better evidence
than the static margin. 6144 is production as of Dec 21, 2026; the 5120
profile is the one-step rollback (see
[config/CONFIG-NOTES.md](config/CONFIG-NOTES.md)).

The retired 0.1.74 shape (`--parallel 2` × 131,072, MTP-3) remains
installed on the reference machine as the one-sequence rollback — see
[config/CONFIG-NOTES.md](config/CONFIG-NOTES.md), which also documents
the shape-pin gotcha that any engine switch on this stack has to respect.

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
| Engine memory | The Strata engine process holds ~28.6 GiB RSS inside the container's RAM in the current fork shape — that is the expert pool plus runtime state; the rest of the container's 64 GiB is headroom and page cache. (The retired 0.1.74 shape held ~42 GiB.) |
| Software | Strata 0.2.29 (Control 0.1.78) with the q4-lite engine built from the JetBrains-Hardware/Strata fork (engine 0.1.77, local component 0.1.78, commit `0385cd90c`), selected via the shape pin — full pins in [PROVENANCE.md](PROVENANCE.md), the pin mechanics in [config/CONFIG-NOTES.md](config/CONFIG-NOTES.md) |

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
- **Software:** Strata 0.2.29 (Control 0.1.78) with the q4-lite engine
  built from the JetBrains-Hardware/Strata fork at the pinned commit
  (engine 0.1.77, registered as local component 0.1.78) and selected via
  the shape pin (see [config/CONFIG-NOTES.md](config/CONFIG-NOTES.md) —
  the pin matters, and it is *not* the `components use` command).

## Why it works

Qwen4-35B-A3B is a mixture-of-experts model: ~35B parameters total, only ~3B
active per token. This configuration leans into that:

1. **Expert streaming from host RAM.** Strata keeps a **6144 MiB expert cache**
   in VRAM (3100 in the original publication; 5120 adopted Dec 15, 2026
   after the A/B in [bench/BENCH.md](bench/BENCH.md); 6144 adopted
   Dec 21, 2026 after the battery-plus-soak vetting above) and streams the remaining
   experts from host RAM on demand. The full model never has to fit in
   VRAM — the server runs at ~15.8 GB VRAM in the current fork shape, and the
   cache size is a measured trade against VRAM headroom, not a guess.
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
4. **Speculative decoding — DFlash2 (fork build).** The current shape
   drafts with the JetBrains fork's shrunken DFlash2 (spec 6, draft
   confidence 0.35) — a different implementation from the upstream
   DFlash2 pack evaluated and rejected on the old engine. The retired
   shape used **MTP depth 3** instead (drafter built from the official
   Qwen model's own `mtp.*` tensors, pinned revision, hash-checked — see
   PROVENANCE.md; measured acceptance ~58% on chat, 88–90% on structured
   output; worth +34% solo decode over MTP-off in A/B). Either way, the
   point stands: on this model/card, a good drafter is worth more than
   any other single knob after the expert cache.
5. **One slot, the whole window** (`--parallel 1`, 524,288 tokens). The
   retired shape ran two parallel 131,072-token slots; two 512K windows
   don't fit a 16 GB card, and the single slot measured fastest for the
   single-stream work this machine actually does. Requests serialize —
   a waiting conversation's KV sits in the host-RAM conversation store
   and resumes when the slot frees.

## Caveats — read these before you deploy

- **Speed is workload-dependent.** Speculative-decoding acceptance varies
  by workload (on the retired MTP shape: ~58% on free-form chat, 88–90%
  on structured text). Your tok/s will move with your prompts;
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
