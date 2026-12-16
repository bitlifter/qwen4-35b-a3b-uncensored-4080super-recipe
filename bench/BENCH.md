# BENCH.md — how the published numbers were measured

So you can reproduce them, refute them, or compare your own machine honestly.
Every figure in the README comes from one of the methods below (Methods 1
and 2 here; Method 3, the maintenance-window shape, and the expert-cache
curve protocol are defined in the consolidated results section). All use
**server-reported token counts over client wall-clock** — never a
client-side tokenizer, never the engine's self-reported rate alone (where
both exist, both are recorded; they track within a few percent).

## Method 1 — controlled A/B bench (the conservative numbers)

Used for all config A/Bs (kv-resident, DFlash2, MTP) and the "controlled"
row in the README.

- Test server on a **separate port** (18081) with a copy of the production
  profile; production itself untouched, checksums verified before/after.
- **Temperature 0** throughout.
- A shared system/persona prefix (~5.8K–9.3K tokens depending on the run),
  then **8 measured follow-up turns × 192 generated tokens**, streamed.
- Decode tok/s per turn = (completion tokens − 1) / (last-chunk − first-chunk
  wall time). TTFT = request → first content chunk.
- Long-context cells: follow-up turns issued at measured depths
  (~45K / ~69K / ~91K prompt tokens), 192 tokens each.
- Concurrency cells: two conversations driven simultaneously against
  `--parallel 2`, per-stream decode reported separately.
- VRAM: `nvidia-smi` sampled idle (model loaded) and at bench peak.

Reference points from this method on the reference machine:

| Configuration | Chat decode | Notes |
|---|---|---|
| Production profile (kv-resident 8192) | 132.2 ± 15.7 tok/s | 9,256-token prefix |
| Same, kv-resident 4096 | 122.8 ± 11.2 tok/s | + KV OVERFLOW spill lines in the engine log |
| MTP depth 3 on (short prompts, 600 tok) | 143.4 tok/s mean | vs 107.2 MTP off (+34%) |
| DFlash2 instead of MTP | 131.0 ± 10.1 tok/s | acceptance 46.1% vs MTP 57.6% |

## Method 2 — live production bench (the headline numbers)

The README's ~157 tok/s solo figure and ~135 tok/s at 74K were measured
against the **live production server** (port 8080) in its normal state —
real ~15K-token system prefix, temperature 0, follow-up turns, same
streamed-timing method as Method 1. They are higher than the Method-1
figures mainly because the live workload's longer, cache-warm prefix and
realistic prompt mix draft better under MTP. Treat Method 1 as the floor
you should expect to reproduce, and Method 2 as what the tuned shape does
on realistic agent/chat traffic.

Two-stream live figures (~57 + ~47 tok/s) come from the same session type:
two conversations with ~15K prefixes driven concurrently.

## Full benchmark results — consolidated

Every measured headline number for the production configuration, in one
place. Methods are not mixed within a row: each figure is labelled with the
method that produced it, and the two methods are not directly comparable
cell-to-cell (Method 1 is the conservative floor, Method 2 the realistic
live shape — see above).

### Decode speed vs context depth

| Context depth (prompt tokens) | Decode | Method |
|---|---|---|
| ~15K (live prefix) | 157.2 ± 9.3 tok/s solo | 2 — live production |
| ~45K | 138.4 tok/s | 1 — controlled A/B, follow-ups at depth |
| ~69K | 131.2 tok/s | 1 — controlled A/B, follow-ups at depth |
| ~74K | ~135 tok/s | 2 — live production |
| ~91K | 127.9 tok/s | 1 — controlled A/B, follow-ups at depth |
| ~128K (127.8K–129K) | **131.8 ± 3.8 tok/s** (engine-side 131.0) | 2 — live production, Dec 15, 2026 run below |
| ~256K | **120.0 ± 6.6 tok/s** | 3 — maintenance window, `--parallel 1`, 262,144 window (below) |
| ~512K | **108.8 ± 3.8 tok/s** | 3 — maintenance window, `--parallel 1`, 524,288 window (below) |
| ~256K, cache 5120 | **141 tok/s** | 3 — maintenance window, `--parallel 1`, 262,144 window, adopted cache (Part B below) |
| ~512K, cache 5120 | **121 tok/s** | 3 — maintenance window, `--parallel 1`, 524,288 window, adopted cache (Part B below) |
| ~1.04M, cache 5120 | **102 tok/s** (n=2) | 3 — maintenance window, `--parallel 1`, 1,048,576 window, adopted cache (Part B below) |
| ~2.05M | **66.8 ± 6.6 tok/s** | 3 — maintenance window, `--parallel 1`, 2,097,152 window (below) |

The depth curve is shallow: at a full ~128K context the stack still holds
~84% of its short-context solo rate. There is no cliff at depth — and the
curve keeps that character far beyond the production window: ~120 tok/s at
256K, ~109 at 512K, and still ~67 tok/s at a ~2.05M-token depth, measured
the same day in a maintenance window (Method 3 below). Re-measured later
that day at the adopted 5120 cache (Part B below), the same windows read
141 tok/s at ~256K, 121 at ~512K, and 102 at ~1.04M — those are the
headline figures for those windows; the 3100-cache rows above are kept so
the cache effect at depth stays visible. Method 3 rows are a
different serving shape (single stream, oversized test window) and are not
the production configuration; they are published so the full picture —
including where this host's context ceiling actually is — is on record.

![Decode speed vs context depth](charts/decode-vs-depth.png)

*Decode vs depth. Production (parallel 2) in blue, the
parallel-1 oversized-window tests at cache 3100 in red, and the
expert-cache A/B arms (§ below) in grey (3100), green (6144) and purple
(5120, its own session). The Part B cache-5120 window points (141 / 121 /
102 tok/s) are tabulated above and in Part B below, not plotted here. Error bars are ±1 SD where the
underlying report gives one. All charts in this document are generated by
[`make_charts.py`](make_charts.py) from the report data — re-run it to
regenerate.*

### Configuration A/Bs (Method 1, controlled)

| Change tested | Result |
|---|---|
| Production profile, kv-resident 8192 | 132.2 ± 15.7 tok/s chat decode (9,256-token prefix) |
| kv-resident 4096 (was 8192) | 122.8 ± 11.2 tok/s, plus KV OVERFLOW spill lines in the engine log at 45K–91K depth (up to ~3.5 GB of spill reads at ~91K) |
| MTP depth 3 on vs off (short prompts, 600 tok) | 143.4 vs 107.2 tok/s mean (+34%); draft acceptance ~57.6% on chat |
| DFlash2 instead of MTP | 131.0 ± 10.1 tok/s; draft acceptance 46.1% vs MTP's 57.6% — not adopted |

### Concurrency (Method 2, live production, `--parallel 2`)

| Load | Decode |
|---|---|
| Two streams, both slots active | ~56.8 + ~47.4 tok/s per stream (~104 tok/s aggregate) |

### The 128K-context run — Dec 15, 2026

A dedicated full-depth run against the **live production server** (no
config changes, no restart — load only), run to answer the obvious follow-up
question to the depth table above: what actually happens at the top of the
131,072-token slot? Same measurement family as the Dec 12 depth tests:
temperature 0, streamed chat completions, token counts from API usage
fields, client decode = completion tokens / (total − TTFT). The client is
included as [`bench128k.py`](bench128k.py); the raw results as
[`results-128k-20261215.json`](results-128k-20261215.json).

One conversation was built in two stages, then measured with five
follow-up turns of 256 tokens each at depth:

| Stage | Prompt tokens (usage) | New tokens read (engine) | Reused from prefix cache | TTFT (client) | Engine prefill |
|---|---|---|---|---|---|
| Build, stage 1 | 117,738 | 117,738 | 0 | 38.68 s | 38.41 s, **3,065.6 tok/s** |
| Build, top-up | 127,571 | 9,644 | 117,927 | 5.73 s | 5.62 s, 1,715.1 tok/s |

Context after the top-up: **127,763 tokens**. The follow-ups then ran at
prompt depths of 127,799 → 128,953 tokens, ending at **129,209 tokens**
total — a genuine ~128K-deep slot, under the 131,072 cap throughout.

| Follow-up | Prompt tokens | Client decode | Engine decode | TTFT |
|---|---|---|---|---|
| 1 | 127,799 | 133.6 tok/s | 132.8 tok/s | 0.38 s |
| 2 | 128,088 | 126.9 tok/s | 126.2 tok/s | 0.36 s |
| 3 | 128,375 | 136.0 tok/s | 135.1 tok/s | 0.35 s |
| 4 | 128,664 | 134.8 tok/s | 133.9 tok/s | 0.36 s |
| 5 | 128,953 | 127.6 tok/s | 126.9 tok/s | 0.36 s |
| **Mean** | | **131.8 ± 3.8 tok/s** | **131.0 tok/s** | |

- **KV OVERFLOW: none.** The engine log for the run shows 7 KV-streaming
  lines and zero flagged OVERFLOW. KV streaming does read from RAM at this
  depth (cumulative counters rose to 2,535.7 MiB read from RAM; VRAM hit
  rate 88.4% → 94.9% across the run) — that is the normal streaming path at
  kv-resident 8192, with no spill flag and no speed cliff. The 4096-era
  spill behaviour does not return, even at ~128K.
- **VRAM: flat 11,014 MiB** idle, at depth, and after (of 16,376 MiB) —
  the engine's pools are preallocated, so filling a slot to 128K costs no
  additional VRAM.
- **Errors: none** — no HTTP 400s, no OOM, no error lines in the engine or
  serve logs. Production and its downstream agent consumer were verified
  healthy immediately after; no configuration file changed.
- **Impact window: ~59 s total.** The other slot is stalled mainly during
  the ~39 s stage-1 prefill (plus ~6 s for the top-up) — a fresh ~118K
  prompt is the one genuinely expensive operation at this depth; follow-ups
  at depth are cheap (TTFT ~0.36 s via prefix reuse).

### 256K / 512K / ceiling hunt — Dec 15, 2026 (maintenance window)

A second, larger test later the same day, run in a **maintenance window**
because it required changing the serving shape. Call this **Method 3**.
The engine was restarted on a copy of the production profile with **only
two settings changed: `--parallel 1` (single stream) and `--max-context`**
set per arm. Everything else was byte-identical to production
(kv-resident 8192, expert-cache 3100, int8 KV, MTP depth 3, vision on).
Profile and launcher checksums were snapshotted before the window and
verified identical after the restore; **production remains
`--parallel 2` × 131,072 and nothing from this section was adopted.**
The client is [`bench_deep.py`](bench_deep.py) (a generalization of
`bench128k.py`: short-context battery, staged fill with a codename planted
in the first system message, 5 × 256-token follow-ups at depth, retrieval
probe at depth; VRAM/RAM sampled every 2 s), driven by
[`arm_driver.sh`](arm_driver.sh); raw results are in
[`results-256k-512k-20261215.json`](results-256k-512k-20261215.json).

**Arm A — window 262,144 (256K).** Loads cleanly. Idle VRAM 10,404 MiB
(dropping the second slot freed ~610 MiB vs production idle).

- Short-context decode: **129.4 ± 6.5 tok/s** — statistically the
  controlled production figure (132.2 ± 15.7). Going single-stream buys
  nothing solo; its value would be no cross-slot prefill stalls, not speed.
- Fill: 5 stages to **256,181 tokens in 98.8 s**; engine prefill on new
  tokens declined 3,129.8 → 2,555.9 tok/s with depth.
- Decode at depth (prompt 256,217 → 257,371): 112.9 / 116.2 / 119.0 /
  132.4 / 119.4 → **120.0 ± 6.6 tok/s**; follow-up TTFT 0.46–0.63 s.
- Retrieval probe: **PASS** — codename planted in the first system
  message returned exactly at 257,671 prompt tokens.
- KV streaming: 17 log lines, **zero OVERFLOW**; VRAM hit rate
  91.6–99.5%; cumulative read-from-RAM up to 4,546.5 MiB. No errors.
- Downtime for the swap: ~1.9 min.

**Arm B — window 524,288 (512K).** Loads cleanly. Idle VRAM 10,802 MiB,
peak 10,870 MiB.

- Short-context decode: **139.7 ± 5.5 tok/s**.
- Fill: 9 stages to **512,082 tokens in 224.5 s**; engine prefill declined
  3,085.6 → 2,099.5 tok/s across the fill (final partial stage; the
  minimum, 2,084.2 tok/s, was the preceding stage).
- Decode at depth (prompt 512,118 → 513,272): 102.0 / 107.9 / 109.6 /
  113.2 / 111.4 → **108.8 ± 3.8 tok/s**; follow-up TTFT 0.60–0.75 s.
- Retrieval probe: **PASS** at 513,572 prompt tokens.
- KV streaming: 21 lines, **zero OVERFLOW**; cumulative read-from-RAM up
  to 8,009.5 MiB. No errors. Downtime ~1.9 min.

**Arm C — ceiling hunt: how big can the window get before it breaks?**
Load steps at `--parallel 1`, a short completion verified at each size
that came up:

| Window | Loaded? | Stop → healthy | Idle VRAM | Host RAM avail (idle) |
|---|---|---|---|---|
| 786,432 (768K) | yes | 139 s | 11,196 MiB | ~31 GiB |
| 1,048,576 (1M) | yes | 194 s | 11,598 MiB | ~28 GiB |
| 1,572,864 (1.5M) | yes | ~957 s (~16 min) | 12,396 MiB | ~22 GiB |
| 2,097,152 (2M) | yes | 239 s (re-load: 113 s) | 13,186 MiB | ~17–18 GiB |
| 4,194,304 (4M) | **NO** | — (killed) | — | guest RAM cap hit |

Pool cost per +256K of window ≈ **+400 MiB VRAM** and **≈ −3 GiB of host
RAM available**. Load times are noisy (the 1.5M load was a ~16-minute
outlier; the 2M re-load took 113 s).

**The 4M failure mode, in full: a RAM wall during init — not VRAM, and
not a clean engine error.** The serve log never got past "loading the
experts into RAM / still starting" (last line at 105 s) and emitted no
error or OOM line. Observed from the host while it wedged: the guest
container's cgroup `memory.current` reached **68,591,439,872 bytes
(≈ 99.8% of its 64 GiB cap)**, host load average climbed to 26.6, and
exec into the container stopped responding. After ~7 minutes of wall time
the engine was killed from the host per the test's safety rule; the host
recovered immediately. A contributing structure is visible in the engine
log at 1.5M: the position-encoding table is built with **160,003,584
rows** at that window — init structures scale with max-context.
**Practical ceiling on this host: 2M loads; 4M does not.**

![Context-window load steps: idle VRAM and host RAM vs window size](charts/context-ceiling.png)

*Each load step's idle VRAM (blue, left axis) and host RAM still available
(orange, right axis), with the card's 16,376 MiB capacity dashed. The 4M
marker is a failure flag, not a measurement — the engine never loaded at
that window, so no idle VRAM exists for it.*

**Deep fill at 2M (the largest loadable window).** Codename planted at
the very start; fill target 2,050,000 tokens.

- Fill: **36 stages, 1,702.4 s (28.4 min) wall**, reaching **2,050,132
  tokens = 97.8% of the 2,097,152 window** (final context after the
  battery: 2,051,576).
- Engine prefill declined monotonically across the fill: **2,815.0 tok/s
  at ~58K depth → 752.5 tok/s** on the final partial stage at ~2.03M;
  stage TTFT grew 20.8 s → 71.8 s accordingly (peak at stage 35 of 36;
  the final partial stage took 27.4 s). (Full per-stage series in the
  raw JSON.)
- Decode at ~2.05M depth (prompt 2,050,168 → 2,051,320): 56.1 / 66.2 /
  64.7 / 75.8 / 71.4 → **66.8 ± 6.6 tok/s**; follow-up TTFT 1.70–1.84 s
  (one 5.39 s outlier).
- Retrieval probe: **PASS** at 2,051,620 prompt tokens, for a fact
  planted in the first ~5K tokens.
- KV streaming: 48 lines, **zero OVERFLOW even at 2M**; hit rate
  86.6–99.5%; cumulative read-from-RAM up to 30,218.2 MiB.
- VRAM peak **13,254 MiB**. Host RAM available 18.79 → 17.62 GiB across
  the fill — **the window's RAM cost is paid at load time; the fill
  itself is nearly free.**
- Short-context decode in the 2M configuration: 124.7 ± 7.1 tok/s.
  No errors in engine or serve logs.

**Gap fill — the staged 1M fill (Dec 16, 2026 follow-up).** The Dec 15
session loaded a 1M window (Arm C) but never staged a fill to it, leaving
a hole in the prefill series. A follow-up run at the identical config
(expert-cache 3100, `--parallel 1`, window 1,048,576, same harness) closed
it:

- Fill: **18 stages to 1,044,272 tokens in 593.9 s**; engine prefill on
  new tokens declined monotonically **2,992.3 → 1,340.2 tok/s**; stage
  TTFT grew 19.6 s → 43.8 s. (Full per-stage series in
  [`results-prefill-1m-20261216.json`](results-prefill-1m-20261216.json).)
- Decode at ~1.044M depth: **91.4 ± 2.3 tok/s** (5 × 256-token
  follow-ups); follow-up TTFT 0.96–0.99 s.
- Retrieval probe: **PASS** at 1,045,761 prompt tokens.
- KV streaming: **zero OVERFLOW**. Peak VRAM 11,666 MiB; host RAM
  available never below 27.6 GiB — the fill is nearly free in RAM, as at
  2M. No errors. The prefill series is now complete: **128K / 256K /
  512K / 1M / 2M**.

![Prefill rate: first stage vs last stage of each staged fill](charts/prefill-vs-depth.png)

*Prefill decay across the staged fills. The ~128K point is the fresh
single-stage fill from the 128K run above (3,065.6 tok/s); the arrows are
first-stage → last-stage engine prefill for the 256K, 512K, 1M and 2M
fills (the 1M fill ran Dec 16, 2026 at the same config; the rest are
Dec 15).*

Retrieval of an early-planted fact passed at every depth tested (256K,
512K, 1.04M, 2.05M), and KV OVERFLOW never appeared at kv-resident 8192 at any
depth or window size. Restore and verification: the original launcher
brought production back (`--parallel 2`, `--max-context 131072`),
checksums identical to the pre-window snapshot, short completions
verified locally and from the downstream agent host. Total window:
~00:52–02:16 MST, with the engine down for each sequential swap by
design.

### Expert-cache A/B: 3100 vs 6144 MiB — Dec 15, 2026 (NOT adopted)

The expert cache is the slice of the expert pool kept resident in VRAM
(production at the time of this A/B: 3100 MiB; the rest streams from
host RAM — the 5120 follow-up below is now the production value). This A/B changed
**only** `--expert-cache`, in a maintenance window: Arm A measured live
production (3100) with no restart, Arm B restarted on a copy of the
profile at 6144, and production was then restored to 3100 with checksums
verified. Same harness family as the Dec 12–14 A/Bs, run identically per
arm, server-reported usage tokens over client wall-clock, temperature 0,
`--parallel 2`, 131,072-token slots, kv-resident 8192, MTP depth 3.

| Workload | Cache 3100 (production, at the time) | Cache 6144 (test) | Δ |
|---|---|---|---|
| Chat decode (5,128-tok prefix, 8 × 192 tok) | 126.9 tok/s | 170.7 tok/s | **+34.5%** |
| Decode @ ~74K (5 × 256 tok at depth) | 117.7 ± 16.8 tok/s | 156.8 ± 9.7 tok/s | **+33.2%** |
| Decode @ ~128K (5 × 256 tok at depth) | 122.9 ± 4.9 tok/s | 149.3 ± 9.4 tok/s | **+21.5%** |
| Two-stream aggregate (two concurrent chat benches) | 93.8 tok/s (47.1 + 46.7) | 142.7 tok/s (78.3 + 64.4) | **+52.1%** |
| Structured battery (16 tasks, time-to-answer) | 15/16, 4.22 s/task | 16/16, 3.21 s/task | **−23.9% time** |
| MTP draft acceptance @ ~128K | 55.5% | 55.7% | unchanged |
| KV OVERFLOW lines | 0 | 0 | — |

Every workload class improved, most by far more than the 5% adoption
bar, and MTP acceptance was identical between arms — the gain is the
larger resident cache directly cutting per-token expert-fetch stalls,
not a drafting artifact. So why wasn't it adopted? The VRAM bill:

- Idle VRAM rose 11,014 → **15,496 MiB**: the +3,044 MiB nominal cache
  increase cost **+4,482 MiB** of real VRAM (~1.47× the nominal size —
  pool granularity/allocation overhead).
- The dual-fill safety gate (both slots built to ~127.7K context, then a
  generation on each) passed operationally — both generations completed,
  zero OVERFLOW, zero errors — but peak VRAM was **15,642 MiB of
  16,376 MiB, leaving 734 MiB of headroom**.
- The adoption rule was set **before** the test: adopt only with ≥1 GiB
  of VRAM headroom at dual 128K fill, no workload regressing beyond ~3%,
  and ≥5% improvement somewhere. Headroom **failed** (734 MiB < 1 GiB);
  the other two criteria passed. **6144 was not adopted** (production
  stayed at 3100 after this window; the 5120 follow-up below superseded
  it later the same day). A pre-set rule that only binds when it says
  "yes" isn't a rule.
- The 8192 arm was not run: its gate required 6144 to pass with
  ≥1.5 GiB of headroom, and the arithmetic forecloses it anyway — at the
  observed ~1.47× cost, 8192 projects to a total footprint of ~18.5k MiB
  (≈18.1 GiB), more than the card has.
- An intermediate **5120 MiB** value projected to ~14.0–14.2k MiB peak
  at dual fill (~2.2k MiB headroom) at that cost ratio. It was tested
  later the same day — see the follow-up below; the measured peak came
  in higher than the projection (that session's cost ratio was ~1.87×,
  not 1.47×), and it was adopted anyway because it cleared the margin.

One honesty note: this session's 3100 baseline (126.9 chat / 122.9 @
128K) reads lower than the same day's live 128K bench (131.8 ± 3.8) and
the Dec 14 chatbench baseline (142.4). Session-to-session variance on
this stack is real; the A/B deltas above are same-session,
same-harness, back-to-back, which is the comparison the adoption rule
governs.

### Follow-up — expert-cache 5120 MiB, Dec 15, 2026 (ADOPTED)

The intermediate value, tested the same day in a second window with the
identical harness and a fresh in-session 3100 baseline:

| Workload | Cache 3100 (fresh baseline) | Cache 5120 (test) | Δ |
|---|---|---|---|
| Chat decode | 133.4 tok/s | 162.6 tok/s | **+21.9%** |
| Decode @ ~74K | 136.7 ± 3.9 tok/s | 157.3 ± 8.9 tok/s | **+15.1%** |
| Decode @ ~128K | 133.7 ± 5.2 tok/s | 153.2 ± 10.6 tok/s | **+14.6%** |
| Two-stream aggregate | 111.6 tok/s (51.5 + 60.1) | 138.0 tok/s (61.0 + 77.0) | **+23.7%** |
| Structured battery (16 tasks) | 16/16, 4.11 s/task | 15/16, 3.24 s/task | **−21.2% time** |
| KV OVERFLOW lines | 0 | 0 | — |

VRAM: idle 11,016 → 14,796 MiB (the +2,020 MiB nominal increase cost
+3,780 MiB actual, ~1.87× this session — allocation is stepwise, vs
~1.47× in the 6144 session). Dual-fill peak **14,942 MiB**, leaving
**1,434 MiB headroom ≥ the 1 GiB margin — the safety gate passed**, no
workload regressed, and every class improved ≥5%: **5120 was adopted
and is the production value this package ships.** Against the 6144
arm's gains, 5120 captures ~53–86% per workload (95% of its chat speed
and 103% of its ~128K decode in absolute terms, within session
variance) at 700 MiB less peak VRAM. 6144 remains the fastest measured
configuration — and remains unadopted, on the margin rule above.

"> **\*\* A correction on the two cells where 5120 reads higher than
> 6144** (@ ~74K and @ ~128K in the A/B tables above): read across the
> two sessions, those cells looked like a tie within error bars, and an
> earlier draft of these results said so. The back-to-back curve below —
> all four cache sizes under one protocol, three restarts each —
> supersedes that reading: the 5120 peaks repeat in every cycle and are
> real measured effects, with no mechanism established (see the curve
> notes). The within-session deltas above remain the comparisons the
> adoption rule governed; the curve is the comparison that settles the
> cross-session question.

### The full expert-cache curve: 3100 → 4096 → 5120 → 6144 — Dec 15, 2026

Because the adoption rested on two separate sessions, all four cache
sizes were then re-run under one uniform protocol, later the same day.
This is a fourth protocol shape, distinct from Methods 1–3: **arms in
ascending order (3100 → 4096 → 5120 → 6144), three cycles per arm, a
fresh engine restart per cycle** at the arm's `--expert-cache` value
(only that setting changed; `--parallel 2`, 131,072-token slots,
kv-resident 8192, int8 KV, MTP depth 3, temperature 0). Each cycle
opened with three TTFT probes on ~5.1K-token prompts, then the warm
battery:

1. **Cold-engine** — the very first request after the restart: the
   standard persona-prefix chat prompt (5,128 tokens, 192 out, 0 cached
   tokens confirmed). TTFT + decode.
2. **Warm-prefix** — the identical request immediately repeated (5,123
   cached tokens confirmed). TTFT + decode.
3. **Fresh-prompt** — a different ~5,151-token prompt, warm engine, no
   shared prefix (0 cached tokens). TTFT + decode.
4. **Warm battery** — structured 16-task battery (time-to-answer +
   score, fixed checkers), decode at ~74K, decode at ~128K (5
   follow-ups × 256 tok at depth), two-stream aggregate (two concurrent
   chat benches, summed follow-up means).

The 6144 arm additionally repeated the dual-slot ~128K fill in cycle 3
for peak VRAM. KV OVERFLOW was counted from the engine log per cycle and
from each depth bench's KV-streaming flags. Raw results (published
means, per-cycle values, anomaly disclosures, and the Part B window
table below) are in
[`results-expert-cache-curve-20261215.json`](results-expert-cache-curve-20261215.json),
transcribed from the session audit report. Measurement only: production
ran the adopted 5120 before the window and was restored to exactly that
config after.

Means of the three cycles per arm, except where footnoted:

| Measure | 3100 | 4096 | 5120 | 6144 |
|---|---|---|---|---|
| Cold-engine TTFT (s) | 2.392 | 2.143 | 1.896 | 1.811 |
| Warm-prefix TTFT (s) | 0.108 | 0.102 | 0.096 | 0.096 † |
| Fresh-prompt TTFT (s) | 2.381 | 2.135 | 1.882 | 1.794 |
| Cold-engine decode (tok/s) | 114 | 112 | 139 | 144 |
| Warm-prefix decode (tok/s) | 161 | 194 | 216 | 184 |
| Fresh-prompt decode (tok/s) | 139 | 176 † | 166 | 175 † |
| Structured battery (s/task) | 4.26 | 3.38 | 3.17 | 2.97 |
| Structured score | 15/16 | 16/16 | 15/16 | 16/16 |
| Decode @ ~74K (tok/s) | 134 | 144 | 160 | 154 |
| Decode @ ~128K (tok/s) | 138 | 147 | 154 | 157 |
| Two-stream aggregate (tok/s) | 122 | 143 | 159 | bimodal ‡ |
| MTP acceptance @ ~74K / ~128K | 55.6% / 57.9% | 54.5% / 57.1% | 58.7% / 55.4% | 53.4% / 56.4% |
| KV OVERFLOW (all cycles) | 0 | 0 | 0 | 0 |

† Mean excludes one transient-affected sample; see the anomaly notes
below. ‡ Two clusters, no representative mean; see below.

![Expert-cache curve: decode and TTFT vs cache size, 3100 to 6144 MiB](charts/expert-cache-ab.png)

*The four-point curve under one protocol (three restarts per arm). Left:
decode vs cache size — warm-prefix and ~74K decode peak at the adopted
5120, ~128K decode keeps rising to 6144, cold-engine decode is flat
3100→4096 then jumps. Right: cold-engine and fresh-prompt TTFT fall
monotonically and track each other (cold-start cost is prefill);
warm-prefix TTFT is ~0.10 s at every size. Two-stream is not plotted:
at 6144 it is bimodal (~164 vs ~137 tok/s clusters, no mean published).*

What the curve says:

- **The knee is at 5120.** Cold-engine and fresh-prompt TTFT fall
  monotonically with cache size (2.39 → 1.81 s cold; 2.38 → 1.79 s
  fresh), and structured time and ~128K decode keep improving to 6144 —
  but the gains flatten hard after 5120, and two measures reverse. The
  curve confirms the adoption rather than overturning it.
- **Cold-start cost is prefill.** Cold-engine TTFT and fresh-prompt TTFT
  are nearly identical at every size: a cold engine costs no more than
  a warm engine meeting a new prompt. Warm-prefix TTFT is ~0.10 s at
  every size — when the prefix is resident, cache size does not matter
  to TTFT. At the adopted cache the split is 1.90 s cold vs ~0.10 s
  warm on a ~5.1K-token prompt.
- **Two measures peak at 5120, not 6144** — warm-prefix decode (216 vs
  184 tok/s) and decode at ~74K (160 vs 154). The gaps repeat in every
  cycle, so they are real effects in this measurement, not noise; the
  data collected does not establish a mechanism, and none is claimed.
  This is the result that supersedes the earlier cross-session "tie"
  reading of the A/B tables above.
- **Cold-engine decode is flat between 3100 and 4096** (114 vs
  112 tok/s) and jumps at 5120 (139).

**Anomaly review — disclosed, not averaged away.** This stack is
strikingly deterministic at temperature 0: most per-cycle triples agree
to well under 1% (every cold/fresh TTFT triple spans ≤0.7%). Four
findings needed action or disclosure (per-cycle values for every cell
are in the raw JSON):

1. **6144 cycle 2 — transient event (replacement cycle run).**
   Fresh-prompt decode fell to 127.7 tok/s (vs 176.6 / 177.3),
   warm-prefix TTFT rose to 0.148 s (vs 0.097 / 0.095), and two-stream
   fell to 136.0 — while the same cycle's long averaged tests
   (structured, ~74K, ~128K, and every TTFT except warm) stayed in
   line. Signature: brief contention hitting the short single-sample
   measurements. One replacement cycle (cycle 4) was run and landed in
   line (fresh decode 169.5 tok/s, warm TTFT 0.096 s); cycle 2's two
   transient values are excluded from those means and retained in the
   raw JSON, not silently dropped.
2. **6144 two-stream is bimodal (not a transient).** The replacement
   cycle's two-stream came in at 137.3, matching cycle 2 — across four
   cycles the arm splits into a ~164 cluster (161.4, 165.9) and a ~137
   cluster (136.0, 137.3), while every other arm's cycles agree within
   ~1%. No mean is published for that cell. A plausible mechanism is
   VRAM pressure — the 6144 dual-fill peak re-measured in this session
   at exactly 15,642 MiB (both slots to ~127.7K, both follow-ups
   completed, zero overflow, zero errors), the same 734 MiB of
   headroom as the A/B session — and two active conversations can
   collide with the larger expert cache in a way that depends on cache
   state. That is a hypothesis; the saved data does not isolate it.
3. **4096 cycle 3 fresh-prompt decode dipped in isolation** (158.6,
   −10% vs 177.3 / 175.2), with every other cycle-3 test at 4096 in
   line. The table's 176 is the mean of the two consistent reps; the
   all-three mean would be 170. The dipped value is in the raw JSON.
4. **The 5120 peaks** (warm-prefix and ~74K decode, above) cut against
   a "bigger cache is uniformly better" reading and are reported as
   measured, mechanism unknown.

Absolute levels in this session differ from the A/B sessions above —
session variance, as noted there — so the curve's claim is the shape
across sizes under one protocol, not a replacement for the
within-session A/B deltas that drove the adoption.

### Context windows re-measured at the adopted cache (Part B) — Dec 15, 2026

The same session's second half re-measured the oversized windows at
**expert-cache 5120** (the ceiling session above ran at 3100, before
adoption), and added a 1M window. Shape: `--parallel 1`, only
`--max-context` changed (262,144 → 524,288 → 1,048,576). Per window:
restart, load check, cold-engine + warm-prefix TTFT on the standard
prompt, then 3 reps of the staged-fill bench (fill toward the window
with a planted codename, 5 follow-ups at depth, retrieval probe; the
bench aborts a fill if host MemAvailable < 6 GiB). Peak VRAM and host
RAM sampled at 1 Hz throughout each window. Raw results in the same
[`results-expert-cache-curve-20261215.json`](results-expert-cache-curve-20261215.json).

| Window | Load | Cold TTFT | Warm TTFT | Decode at depth | Retrieval | KV OVERFLOW | Peak VRAM | Min MemAvail | Engine RSS at load |
|---|---|---|---|---|---|---|---|---|---|
| 262,144 (~256K) | OK, ~40 s | 1.708 s | 0.097 s | **141 tok/s** (138.1 / 147.1 / 138.8) | 3/3 pass | 0 | 14,400 MiB | 31,077 MiB | 39,365 MiB |
| 524,288 (~512K) | OK, ~45 s | 1.757 s | 0.173 s * | **121 tok/s** (124.7 / 122.9 / 115.3) | 3/3 pass | 0 | 14,798 MiB | 21,742 MiB | 42,753 MiB |
| 1,048,576 (~1M) | OK, ~570 s | 1.887 s | 0.108 s | **102 tok/s** (103.6 / 99.8, n=2) | 2/2 at depth | 0 | 15,594 MiB | 5,664 MiB | 48,592 MiB |

Depths actually reached: 258,287 / 520,321 / 1,044,271 tokens.
Cold-engine decode on the standard prompt: 134.8 / 118.8 / 103.6 tok/s;
warm-prefix decode 188.4 / 148.0 / 170.3 tok/s (single samples).
\* The 512K warm TTFT (0.173 s) is a single sample, elevated vs the
other windows (~0.10 s); no second sample exists by design (one
warm-prefix repeat per window).

Against the 3100-cache ceiling session above, decode at depth is +18%
at ~256K (141 vs 120.0 ± 6.6) and +11% at ~512K (121 vs 108.8 ± 3.8) —
material differences, in the direction and rough magnitude the
expert-cache curve predicts for the cache change alone (5120 vs 3100 at
depth in Part A: +12% at ~128K). The sessions corroborate rather than
contradict; the 5120 figures are the headline numbers for these
windows, and 102 tok/s at ~1.04M depth is new (the ceiling session
published no 1M decode figure).

**The 1M window's third rep — an aborted fill, which is a result, not a
gap.** Reps 1–2 completed at full depth (103.6, 99.8 tok/s; retrieval
passed both). Rep 3's fill was aborted by the bench's RAM guard at
58,291 tokens (MemAvailable 5.9 GiB < the 6.0 GiB floor). Cause,
visible in the data: the server-side conversation cache retains each
deep conversation in host RAM — MemAvailable fell from 27.5 GiB after
rep 1 to 16.0 GiB after rep 2, bottoming at ~5.7 GiB (window minimum
5,664 MiB). Repeated ~1M-token conversations exhaust the guest's 64 GiB
RAM cap through cached conversations; the guard tripped exactly as
designed. Rep 3's shallow-context numbers are excluded from the depth
mean and its retrieval pass (at 58K) is not counted as a depth pass —
the 1M depth mean is therefore n=2: **102 tok/s**. One ~1M conversation
is comfortable on this host (engine RSS at load 48,592 MiB ≈ 47.5 GiB);
cycling them is what it cannot sustain. Sustained work at the largest
windows is host-RAM-bound in this second way, on top of the load-time
RAM wall that caps the window itself at 2M (ceiling hunt above).

Production was restored to the adopted shape (expert-cache 5120,
`--parallel 2` × 131,072) and verified after the window. Nothing from
Part A or Part B was adopted beyond the 5120 value already in
production.

### Long-context quality beyond the rated limit — Dec 15, 2026

The depth benches above measure speed and single-codename retrieval. This
test measured *quality* with distinct content, past the model's rated 1M
context. Shape: `--parallel 1`, 2,097,152 window, **expert-cache 5120**
(the adopted production value), kv-resident 8192, MTP depth 3 — only
`--parallel` and `--max-context` differed from production. Temperature 0,
usage-field token counts. Content: 18,382 procedurally generated registry
records (seeded RNG), verified as **18,382 unique SHA-256 hashes** — no
repeated records or blocks (the earlier benches' repeated seed paragraphs
were NOT used). One conversation, staged fill with prefix cache; the full
battery ran at ~1.04M tokens, then the same conversation continued to
~2.0M and the battery re-ran with Phase-1 facts re-queried at 2M depth.
Raw results: [`results-quality-beyond-1m-20261215.json`](results-quality-beyond-1m-20261215.json)
(every needle position, question, verbatim answer, score, TTFT, per-stage
fill data). Full report retained with the run artifacts.

**Phase 1 — at the rated limit** (fill: 18 stages, 585 s, to 1,040,061
tokens; battery at 1,040,098–1,040,751 prompt tokens):

| Category | Score | Detail |
|---|---|---|
| Recall (7 needles) | **7/7 exact** | planted ~0.0%–95.3% of context (earliest at token ~15); up to 1,040,093 tokens after the earliest needle |
| Distractor family D1 | **2/2 exact** | near-duplicate pair resolved correctly |
| Synthesis | **2/2 correct** | facts 875,588 and 696,569 tokens apart |
| Table (2nd-largest) | **1/1 exact** | table 513,242 tokens behind the query |
| **Total** | **12/12** | |

Warm battery TTFT (context fully prefix-cached): 0.78–1.12 s, mean
≈ 0.89 s.

**Phase 2 — at 2.0M** (fill: +17 stages, 996 s, to 2,000,019 tokens;
battery at 2,000,056–2,001,195 prompt tokens):

| Category | Score | Detail |
|---|---|---|
| Recall (11 needles) | **11/11 exact** | Phase-1 needles re-queried with 1.01M–2.00M tokens after them; Phase-2 needles at 57.9%–98.4% positions also exact |
| Distractors | **4/6** | D1 2/2, D2 2/2, **D3 0/2 — swapped** (below) |
| Synthesis | **3/3 correct** | the two Phase-1 pairs plus a subtraction across 753,748 tokens |
| Table | **1/1 exact** | now 1,473,686 tokens behind the query |
| **Total** | **19/21** | |

Warm battery TTFT: 1.33–1.67 s, mean ≈ 1.44 s.

**The one failure — D3, verbatim.** Planted (~70% depth): "Tessa
Lindqvist, the net mender, settled in the town of Granby in 2008."
Planted (~88% depth): "Tessa Lindgren, the rope maker, settled in the
town of Hornby in 2013." Asked for Lindgren's town → answered **"Granby"**;
asked for Lindqvist's → answered **"Hornby"**. A clean pairwise swap:
both facts retrieved, bound to the wrong near-identical name. Caveat:
D3 was planted in Phase 2, so there is no same-family 1M control — this
shows a discrimination failure *at* 2M for very similar person names,
not proof the pair would have passed at 1M. The D1/D2 families (less
similar surface forms) were exact at 2M.

**Cold vs warm** (same needle question; cold = brand-new conversation
carrying the full context in one request, engine log confirms 0 tokens
reused; both cold answers exact and identical to warm):

| Phase | Warm TTFT | Cold single-shot TTFT | Cold prefill |
|---|---|---|---|
| ~1.04M | 0.79 s | **520.2 s** (1,040,794 tok read) | 2,009 tok/s |
| ~2.0M | 1.36 s | **1,376.4 s** (2,001,238 tok read) | 1,458 tok/s |

Cumulative staged fill to 2.0M was 1,581 s — a staged-prefill figure,
not a single-shot TTFT; the table above keeps them separate. Engine cold
start (stop → healthy, from the ceiling test) is a third, unrelated
figure: 139 s @ 768K window, 194 s @ 1M, 239 s @ 2M.

Engine health across the test: 70 generations, **zero KV OVERFLOW lines,
zero error lines**. Production was restored checksum-identical to the
pre-test snapshot (the adopted-5120 config) and verified locally and
from the downstream agent host; window ≈ 65.5 min. Nothing adopted.

*Errata note:* an early draft of these results misstated the Phase 2
total as 21/23; the correct total is **19/21** (the category rows and
the raw JSON both sum to it). The correction is recorded in the full
report's errata section, and the Phase-1 needle range was likewise
corrected to ~0.0%–95.3%.

## Capability baselines

- **GSM8K 0.868 / HumanEval pass@1 0.8293**: generation-based scoring from
  the model's Dec 5, 2026 validation (full test sets, answers generated
  then extracted/scored). Loglikelihood probes are degenerate on this
  stack and were not used.
- A later same-subset spot check (first 200 GSM8K problems, thinking off)
  scored 0.985 for the production model — included here only to say the
  headline baseline is protocol-dependent; compare like with like.

## Running the included client

`bench.py` (stdlib only) implements the Method-1 shape:

```bash
python3 bench.py                                   # solo, ~9K prefix, 8 turns
python3 bench.py --prefix-tokens 15000             # closer to the live shape
python3 bench.py --streams 2                       # two-stream aggregate
python3 bench.py --base-url http://YOURHOST:8080/v1
```

It prints the server's true `prompt_tokens` for the cold turn (so you can
see the actual prefix size, not the estimate), per-stream decode mean /
min / max, TTFT, and — with `--streams 2` — the aggregate.

`bench128k.py` is the client used for the Dec 15, 2026 128K run above: it
builds one conversation to ~127.5K tokens in two stages, runs five
256-token follow-ups at depth, and — if you point its log-path constants at
your engine/serve logs — parses the engine log for per-generation prefill /
decode rates, KV-streaming hit rates and OVERFLOW flags. Its raw output
from the reference run is `results-128k-20261215.json`.

`bench_deep.py` is the generalized client used for the maintenance-window
runs above (256K / 512K / 2M arms): same measurement core, with a
parameterized target depth, staged fill in ≤58K-token stages, a codename
retrieval probe planted in the first system message, and a RAM safety
guard that aborts the fill if available memory runs low. `arm_driver.sh`
is the swap driver that stopped the production server and launched each
test profile shape. Their raw output from the reference runs is
`results-256k-512k-20261215.json`. Both published scripts are lightly
sanitized relative to the run versions (loopback default addresses);
measurement logic is unchanged.

The expert-cache curve and Part B window re-measurement above were run
with session drivers built on the same measurement core; their published
results are `results-expert-cache-curve-20261215.json` (means, per-cycle
values and anomaly disclosures transcribed from the session audit
report — a summary of that session, not a per-request raw dump).

## Honest-variance notes

- Single-session A/B cells are noisy (per-turn SD of ±7–16 tok/s is normal
  here). Adoption decisions in this project rested on *consistent direction
  across cells* plus qualitative log evidence (e.g. overflow lines), not on
  any single cell.
- MTP acceptance moves everything: ~58% on chat, 88–90% on structured
  output in our runs. A bench of highly predictable text will read high;
  a bench of random text will read low. Neither is "the" speed.
- The engine is not bit-exact vs llama.cpp; identical prompts can produce
  different (equally valid) generations, which also moves acceptance.
