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
