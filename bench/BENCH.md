# BENCH.md — how the published numbers were measured

So you can reproduce them, refute them, or compare your own machine honestly.
Every figure in the README comes from one of the two methods below. Both use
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

The depth curve is shallow: at a full ~128K context the stack still holds
~84% of its short-context solo rate. There is no cliff at depth.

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
