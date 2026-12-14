# GRAVEYARD — tested and rejected, with the numbers

Everything below was actually run on the reference machine (RTX 4080 Super,
Qwen4-35B-A3B-Uncensored Q4_K_M unless stated) and rejected on measured
evidence. Publishing the failures is the point: if you're tempted by any of
these, you can see what they did here first. Conditions were
production-shaped (temperature 0, ~9K-token prefix chat bench, structured
code/JSON battery, two-stream concurrency) unless noted.

## DFlash2 speculative decoding — REJECTED (2026-12-12)

Vendor-claimed +18–20% over MTP. Did not reproduce:

| Arm | Chat decode | Draft acceptance (chat) | Acceptance (structured) |
|---|---|---|---|
| Engine 0.1.74 + MTP-3 (production) | 133.4 ± 7.3 tok/s | 57.6% | 88–90% |
| Engine 0.1.77 + MTP-3 | 137.4 ± 17.2 tok/s | 57.6% | 88.3% |
| Engine 0.1.77 + **DFlash2** | 131.0 ± 10.1 tok/s | **46.1%** | **64.2%** |

DFlash2 proposes wider draft windows (spec 6 vs 3) but converts far fewer,
with the widest gap exactly on the code/JSON work it was claimed to favor.
Its one consistent edge was follow-up TTFT (0.29 s vs ~0.38 s) — not worth
the acceptance loss. Two-stream concurrency tied with MTP. Vendor numbers
came from catalog builds on 4090/PRO 6000 cards against an older MTP file.

## Engine 0.1.77 (vs production pin 0.1.74) — NEUTRAL, NOT ADOPTED

Same A/B as above: +3% client / +5% engine chat decode, acceptance
identical (57.6% both arms) — performance-neutral within noise. No reason
to churn a verified baseline for noise. Also note the operational trap:
`strata install` silently re-points the shared engine component, and the
profile's vision-reader path hardcodes 0.1.74 — a careless engine switch
breaks vision. Re-evaluate 0.1.77 only if a future release ships a fix you
need.

## kv-resident 4096 (the old default) — REJECTED (2026-12-12)

At 4096 the engine logged continuous **KV-streaming OVERFLOW** at
production depths: by 91K context, ~3,465.9 MiB of KV blocks had been read
back from host RAM ("too few resident cells"). Decode at depth suffered:

| Depth | 4096 | 8192 (adopted) |
|---|---|---|
| ~45K | 129.9 | 138.4 (+6.5%) |
| ~69K | 120.6 | 131.2 (+8.8%) |
| ~91K | 123.6 | 127.9 (+3.5%) |

8192 eliminated every overflow line in the identical run, for +126 MiB
peak VRAM. Chat decode also rose 122.8 → 132.2 tok/s.

## IQ4_XS quantization (llama.cpp) — REJECTED for speed (2026-12-10)

Tested in llama.cpp (the rollback engine): does a ~15%-smaller expert
stream beat Q4_K_M? Essentially no:

- Sequential generation: 67.5 vs 65.5 tok/s (**+3.1%, inside run-to-run noise**)
- Long generation: +4.3%; long prefill: +8.6% (a lower-expert-residency
  variant bought +20% prefill but zero generation gain and cost 1 GB headroom)
- Fidelity was *not* the problem: perplexity at parity (3.2299 vs 3.2749,
  overlapping error bars), published KL ~0.065 vs Q4_K_M's 0.052–0.069.

Verdict: a real quant, an honest ~3% — too small to justify swapping the
model line for.

## IQ2_XS quantization — REJECTED, quality cliff (2026-12-10)

KL divergence vs the full-precision reference: **0.211–0.223** for IQ2_XS
vs **0.052–0.069** for Q4_K_M — a different universe of drift. Whatever
speed a 2-bit file offers, the output quality cost is real and large.
Not tested further, deliberately.

## KV cache offloaded to host RAM — REJECTED, catastrophic (2026-12-08)

llama-bench, KV fully in RAM vs in VRAM:

- 8K-depth generation: **56.20 → 14.13 tok/s (−75%)**
- 32K-depth generation (tg128): **50.00 → 8.66 tok/s (−83%)**

The mirror image of the expert-streaming win: experts tolerate streaming
because they're read sparsely; KV is read *every token for every layer*.
Keep KV in VRAM (with the int8 + kv-resident tuning in the recipe).

## shinbunbun llama.cpp fusion patches (51–62) — REJECTED (2026-12-09)

Community CUDA fusion patches for llama.cpp, pre-audited clean, then benched:

- Chat generation: 59.33 vs 60.77 tok/s unpatched (−2.4%, noise)
- **40K-context generation: 8.02 vs 62.75 tok/s — a −87% collapse**
- One patch combination was outright unstable (23.0 ± 15.2 tok/s)

Perplexity was identical, so the patches weren't *wrong* — they were a
long-context performance disaster on this card. Also note 0/12 patches
applied cleanly to the production llama.cpp build; they only landed on the
author's own base version.

## Swift fine-tune (UkisAI Swift-Qwen4-35B-A3B) — REJECTED as production model (2026-12-12)

A reasoning-efficiency fine-tune of the *base* (safety-tuned) model. Its
"2.5× faster" claim means *fewer thinking tokens*, not faster decode:

- Thinking-on battery: Swift 15/16 correct vs production 14/16, and −25.8%
  tokens on the solvable set — real, but only where long thinking traces exist.
- Thinking-off chat (the production shape): **dead tie** (147.6 vs ~143–148 tok/s).
- **Refusal battery, decisive:** production (uncensored) answered 8/8 edge
  probes fully; Swift answered 2 fully, hedged 2, **refused 4** — including
  legitimate dual-use security help. It's the safety-tuned base; that was
  never going to fly as the production model.

If you run a dedicated thinking-heavy reasoning workload, Swift is
genuinely interesting. As a general local-agent model, no.

## Strata "compact" pack — DO NOT SUBSTITUTE (warning)

Strata offers a compact Qwen4 pack (~2.1-bit average experts) built to fit
12 GB cards. Publicly documented quality problems include output-quality
loss and repetition degeneration. Every number in this recipe is for the
**Q4_K_M production pack**. If you only have a 12 GB card, treat the
compact pack as a different recipe with different expectations — and
validate quality yourself before trusting it.
