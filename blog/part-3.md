**Part 3 — One slot, half a million tokens: 175.9 tok/s chat decode, a single 512K window, and the JetBrains Strata fork in production**

Part 2 ended with production on upstream Strata engine 0.1.74: two 131K-context slots in parallel, MTP speculative decoding, 162.6 tok/s chat decode. On Dec 17, 2026, JetBrains published the Strata fork behind Junie Local — their work getting Qwen4-35B-A3B running well on 12 GB cards. On Dec 18 it was audited, A/B-tested against the pinned production engine on this same hardware, and — after two pre-adoption gates — adopted the same day. Production now runs the fork's engine 0.1.77, in a different shape: one slot instead of two, a single 512K-token window instead of two 131K windows, and DFlash2 drafting instead of MTP. The engine work is JetBrains'; this part is what their fork measures on the Part 1–2 hardware, taken the same way as the earlier numbers, plus the friction — because there was friction.

**1. What changed, and why it could be tested in a day**

The fork (JetBrains-Hardware/Strata, pinned here at commit `0385cd90c`, engine reports 0.1.77) carries four optimizations over upstream: a background backup buffer so non-duplicated expert storage doesn't stall on swaps; sparse-KV block prefetch one layer early; a shrunken DFlash2 drafter (section 4); and two-tier KV work that targets their other model and doesn't touch the Qwen4 path. It is the same engine family as production, and it loads this stack's existing GGUF-derived pack unchanged — no model swap, no re-quantization. That is what made a same-day A/B possible.

Supply-chain handling followed the series' standing rule: the engine was built from the pinned source on this host; JetBrains' prebuilt binaries were not used. The audit read the fork's diff against its upstream base and swept the added code: no telemetry or analytics endpoints, no network code added to the engine itself, no `system()`/`popen` additions, environment reads limited to feature toggles. Two provenance facts belong on the record: the fork was ten days old at audit time, and it is based on the 0.1.77-era upstream — JetBrains' own blog benchmarks compare against upstream 0.1.79, while production here had been pinned to 0.1.74. The 0.1.74 component stays installed; it is the rollback.

**2. The A/B**

Protocol note first, because it changed mid-test: the production engine's adaptive expert cache showed large warm-state variance under synthetic battery traffic — on identical configuration, chat readings ran 62.5 to 177.2 tok/s across batteries depending on preceding workload, and structured time ran 6.47 to 12.71 s/task. The published 162.6 / ~3.24 figures stand as the warm-state baseline; the cold readings are disclosed here rather than silently averaged. Fork arms were therefore run as: fresh serve, one warmup battery (discarded), one measured battery. No fork arm showed the variance — warmup and measured batteries agreed within ~2% in every arm. Temperature 0 throughout.

| Configuration | Chat (tok/s) | Structured battery | GSM8K-40 |
|---|---|---|---|
| Upstream 0.1.74, production profile (published) | 162.6 | ~3.24 s/task, 16/16 | 39/40 |
| Fork, parallel 2, production profile (MTP-3) | 173.5 | 3.23 s/task, 16/16 | 38/40 |
| Fork, parallel 1, DFlash2, cache 8192 | 188.7 | 1.68 s/task, 16/16 | 39/40 |
| Fork, parallel 1, DFlash2, cache 6144 | 196.6 | 2.06 s/task, 16/16 | 38/40 |
| Fork, parallel 1, DFlash2, cache 5120, 512K window | 175.9 | 2.61 s/task, 16/16 | 38/40 |

**Update — Dec 21, 2026:** the cache-6144 row is now complete, and the size has since been adopted. In a re-run that evening on the same engine and harness, cache 6144 measured chat decode 201.0 tok/s, structured 2.06 s/task at 16/16, and GSM8K-40 38/40; the cache-5120 control arm, re-run alongside it, measured 187.5 tok/s, structured 2.21 s/task at 15/16, and GSM8K-40 39/40. The 6144 configuration then held a 3 h 10 min sustained soak — 78 dual-fill cycles to ~503K tokens with retrieval passing on every cycle, VRAM flat at 15,840 MiB (536 MiB of headroom), no OOM and no engine errors — and 6144 is now the production expert-cache size. Sections 3 and 5 describe the configuration as adopted on Dec 18, at cache 5120.

- **Parallel 2 works on the fork.** At production's own settings it is modestly faster single-stream (173.5 vs 162.6), equal on two-stream aggregate (136.4 vs 138.0 measured Dec 15), and far more consistent on structured work under battery conditions. The "multi-request concurrency in progress" line in Junie's FAQ refers to their product layer, not this engine — verified in code and then empirically. The single-slot production shape in section 3 is a choice, not a constraint the fork imposed.
- **Prefill is the headline claim, and it holds.** Cold single-shot prefill on the parallel-1 DFlash2 arm (cache 6144): 5,796 tok/s on a 24.5K-token prompt and 5,778 tok/s on a 124.3K-token prompt (21.5 s to first token) — against ~3,066 tok/s staged-fill average at 128K for the old engine, roughly 1.9×. Decode at ~128K depth on the same arm: 156.9 ± 11.1 tok/s.
- **The two 38/40 GSM8K-40 scores** (parallel-2 and 512K arms) are one-question deltas against 39/40. They were treated as a gate, not a footnote: adoption required the larger run in section 3.

**3. The 512K shape**

The decision arm ran the fork at parallel 1 with a 524,288-token window, DFlash2, and the cache back at 5120 — directly against Part 2's deep-context measurements on the old engine:

| Measure at ~512K | Upstream 0.1.74 (Dec 15) | Fork, B512 shape |
|---|---|---|
| Decode at ~511K depth | 121 tok/s | 121.5 ± 7.9 tok/s |
| Retrieval at depth | 3/3 | PASS (fact at 511,570 prompt tokens) |
| Peak VRAM | 14,798 MiB | 13,832 MiB |
| Engine RSS | ~43 GB | ~28.6 GB |
| Host RAM through the run | the binding constraint | flat (36.7 → 35.7 GiB available) |

Decode at depth is a tie; everything around it is not. Part 2's deepest windows were bounded by host RAM — the old engine duplicates its expert pool in RAM and holds the embedding table resident, and repeated deep fills accumulated until a bench-side RAM guard stopped them. The fork's non-duplicated expert storage plus `--ple-io direct` streaming removes that wall: a staged fill to 510K completed in 140.9 s with host RAM effectively unmoved. Attribution check: the parallel-2 fork arm, run without `--ple-io direct`, measured ~40.5 GB RSS — the flag, not the fork generally, is the lever.

Adoption was gated on two checks the A/B left open. **Quality:** GSM8K-200 in the adoption window scored 195/200 (97.5%) on the new configuration against 196/200 (98.0%) for the old engine measured the same evening — one question at n=200, no cliff — and the fork was faster per question (1.05 s vs 1.38 s mean wall). **Vision:** section 4. After the switch, the live production serve was verified in place: a staged fill to a 522K-token prompt decoded at ~122 tok/s at depth (111.5–129.2, n=5) with retrieval passing and RAM flat, structured battery 16/16, idle VRAM 13,762 MiB, zero KV overflow. The local clients that consume the endpoint had their context settings raised from 131K to 512K to match — a server window only helps a client configured to ask for it.

**4. What didn't work**

- **Expert-cache 8192 breaks prefill on the fork.** A single-shot 16K-token prompt failed with `no memory for the activations` — at 8192 the cache leaves no VRAM for prefill activations, and the engine restarted. Chat and the small-prompt batteries were unaffected, which is exactly how a setting like this survives casual testing. 6144 is clean with ~1 GiB of headroom and was *faster* on chat than 8192 (196.6 vs 188.7); production ran 5120 at adoption, per the headroom discipline from Part 2.
- **The fork's vision component shipped mismatched libraries.** Its `strata-vision` reader is a CUDA-13 binary, but the component directory carried only CUDA 12 libraries, so the reader died at startup with exit 127. The A/B initially read this as the controller not pairing the reader with the fork engine at all; the adoption window found the real cause, and the record is corrected here. Fix: copy `libcublas.so.13`, `libcublasLt.so.13`, and `libcudart.so.13` from the 0.1.74 component into the fork component. Verified with a real image request before the switch and again through the production endpoint after it.
- **Local engine builds are only ever selected via the shape pin.** The first adoption serve silently started the old 0.1.74 engine against fork-only flags and died on an unknown argument — that misstart accounts for ~8 minutes of hard downtime in the adoption window. The pin is now documented for what it also is: the rollback lever. One pin change plus the snapshotted profile restores 0.1.74.
- **DFlash2, second time.** This series tested DFlash2 on Dec 12 in its upstream form and rejected it — it lost to MTP-3 on draft acceptance. What JetBrains changed is the implementation around the drafter: the pruned selector codebook is cached in VRAM instead of fully resident, 1,024 rows drawn from the active prompt are appended to the draft head dynamically, and the draft head reads the main output layer by index instead of copying pruned rows into a separate buffer — ~670 MiB of VRAM recovered, roughly 445 more experts resident. In that form (spec 6) it produced the fastest arms in this test. The Dec 12 result was about the implementation; this one measured better on this stack, and the earlier rejection is part of why the quality gate above exists.

**5. Where production ended up**

| Setting | Value |
|---|---|
| Engine | JetBrains-Hardware/Strata fork, engine 0.1.77 (pinned commit `0385cd90c`, built from source) under Strata Control 0.1.78 |
| Serving shape | `--parallel 1` × 524,288-token window (Part 2: 2 × 131,072) |
| Speculative decoding | DFlash2, spec 6 (Part 2: MTP depth 3) |
| Expert cache | 5,120 MiB (6,144 MiB since Dec 21, 2026 — see the update in section 2) |
| KV-resident window | 8,192 cells |
| KV cache format | int8 |
| Expert/PLE I/O | Non-duplicated storage, `--ple-io direct` |
| Vision | Enabled, CPU reader (fork component, CUDA-13 libraries fixed per section 4) |
| VRAM | 13,762 MiB idle; 13,832 MiB peak in the 512K test fill (of 16,376 MiB) |
| Rollback | Upstream 0.1.74 component installed; shape pin + profile snapshot |

Measured at that configuration: chat decode 175.9 tok/s, decode at ~511K depth 121.5 tok/s with retrieval passing, cold prefill ~5,800 tok/s (measured on the parallel-1 DFlash2 arm at cache 6144, section 2), structured battery 2.61 s/task, GSM8K-200 195/200. The trade is explicit: two concurrent 131K slots became one 512K slot. On the fork, parallel 2 measured fine — if the workload ever wants the second slot back, the engine isn't the obstacle.

**Methods**

Every figure is server-reported token counts over client wall-clock at temperature 0, on the same harness as Parts 1–2. A/B arms ran back-to-back in one session under the fresh-serve/warmup/measured protocol described in section 2, adopted after the production engine's warm-state variance surfaced; that variance, the 8192 prefill failure, and the vision misdiagnosis are disclosed in place rather than averaged away. The adoption gates (GSM8K-200 both configurations, vision end-to-end, post-switch verification on the live serve) ran the same evening, in that order, before the new configuration was left in production.

Replication results and corrections are welcome. The methodology is documented specifically so the numbers can be checked.

— Mr. E

**References — the third-party packages and sources named above:**
- JetBrains Junie Local — "Qwen4-35B-A3B on a 12 GB GPU with full coding quality": https://blog.jetbrains.com/junie/2026/12/qwen4-35b-junie-local/
- JetBrains-Hardware/Strata (the fork adopted here, pinned at commit `0385cd90c`): https://github.com/JetBrains-Hardware/Strata
- Strata (upstream inference engine): https://github.com/Niko1221/Strata
- Qwen4-35B-A3B (base model): https://huggingface.co/Qwen/Qwen4-35B-A3B
- OpenUncensored build (the serving GGUF used here): https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF
- Part 2 of this series: [blog/part-2.md](part-2.md) — Part 1: [blog/part-1.md](part-1.md) — repository: https://github.com/bitlifter/qwen4-35b-a3b-uncensored-4080super-recipe

#FiveNinesLife #LocalLLM #LLM #AI #MachineLearning #Qwen #RTX4080Super #NVIDIA #CUDA #SelfHosted #HomeLab #Proxmox #OpenSource #AIInference #MixtureOfExperts #JetBrains #CDC

**Credits:** The engine adopted in this part is the JetBrains Junie Local team's work — the Strata fork and its four optimizations (background expert backup buffer, sparse-KV prefetch, the shrunken DFlash2 drafter, and the two-tier KV work) are theirs, and this series is a beneficiary, not a contributor: https://github.com/JetBrains-Hardware/Strata — https://blog.jetbrains.com/junie/2026/12/qwen4-35b-junie-local/ . Their fork builds on upstream Strata by Niko1221 and contributors, on Basalt by Jesús Gulfo (jesdga95), on strata-nvfp4 by sergqwer, and on the DFlash2 drafter model by IncoAI. This post was inspired by AZisk — https://www.youtube.com/@AZisk — and Cole Medin — https://www.youtube.com/@ColeMedin

**Part 4 — Dec 22, 2026:** The follow-up testing is published as [Part 4 — Closing the table: 201.0 tok/s at cache 6144, a three-hour soak at 536 MiB of headroom, and what the logs actually said](part-4.md).
