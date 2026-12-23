**Part 4 — Closing the table: 201.0 tok/s at cache 6144, a three-hour soak at 536 MiB of headroom, and what the logs actually said**

Part 3 ended with the JetBrains Strata fork in production at expert-cache 5120, and with two cells in its A/B table marked "not run at this size": the structured battery and GSM8K at cache 6144, the faster arm in that test. 6144 had been left out of the adoption on headroom discipline alone — Part 2's rule, set after a dual-fill peak left 734 MiB free on the old engine, was that a production configuration keeps at least 1 GiB of VRAM in reserve. On Dec 21 the open cells were run properly: a full control-versus-candidate battery on the same engine and the same harness as Part 3, then a sustained soak under the worst load this stack is ever asked to carry, with the adoption question settled by the soak rather than by the battery. 6144 is production now. This part is the record of that test, of the three methodology findings it produced — one of which changes how a log line in every earlier part should be read — and of a second evaluation, run the next day, on what it costs an agent to benchmark itself through the endpoint it depends on.

**1. The vetting battery**

Protocol matched Part 3: fresh serve per arm, one warmup battery discarded, one measured battery, temperature 0. Arm A is the production configuration as adopted (fork engine 0.1.77, parallel 1, 524,288-token window, DFlash2 spec 6, cache 5120). Arm B changes exactly one value: cache 6144. Before either arm ran, a baseline smoke on production as it stood measured 185.9 tok/s chat and 13,848 MiB idle VRAM — the control arm's own starting point, recorded so the swap itself is not a hidden variable.

| Metric | Arm A — cache 5120 | Arm B — cache 6144 |
|---|---|---|
| Chat decode | 187.5 tok/s | **201.0 tok/s** |
| Warm TTFT | 0.161 s | **0.112 s** |
| Cold prefill, 24.5K prompt | 5,294 tok/s (TTFT 4.62 s) | **5,789 tok/s (TTFT 4.22 s)** |
| Cold prefill, 124.3K prompt | 5,150 tok/s (TTFT 24.0 s) | **5,699 tok/s (TTFT 21.7 s)** |
| Decode at 74K depth | 148.9 ± 7.5 tok/s | **163.1 ± 8.4 tok/s** |
| Decode at ~505K depth | 121.4 ± 9.2 tok/s | 121.2 ± 4.4 tok/s |
| Structured battery (16 tasks) | 15/16 @ 2.21 s/task | **16/16 @ 2.06 s/task** |
| GSM8K-40 | **39/40** (1.06 s/question) | 38/40 (0.98 s/question) |
| Dual fill, 2 × ~505K | both complete, retrieval PASS | both complete, retrieval PASS |
| Peak VRAM in battery | 13,848 MiB | 15,840 MiB |
| Headroom at peak (of 16,376 MiB) | 2,528 MiB | 536 MiB |

Three readings. First, the battery closed the two open cells from Part 3, and at 6144 the structured battery ran clean — 16/16, where the 5120 control arm missed one task (a grid-plan answer) that every fork arm before it had passed. Single-task deltas at n=16 are not signal in either direction; the point of running the control arm the same evening is that both numbers exist under identical conditions. Second, GSM8K-40 split 39/40 against 38/40, the same one-question band every fork arm has landed in since Dec 18 (38–39/40 across all of them); at 6144 the questions were also faster, 0.98 s against 1.06 s. Third, the regression the plan most expected did not appear: on the old engine in Part 2's testing, the largest cache had cost speed at depth on some measures. Here 6144 is ahead everywhere except the ~505K decode, which is a tie — and the two-stream bimodality seen on the old engine on Dec 15 (per-stream clusters near 164 and 136 tok/s) did not recur. Under parallel 1 the two streams queue on one slot, so the honest two-stream figure is wall-clock aggregate: ~118 tok/s at 5120 against ~128 tok/s at 6144 across the same dual-fill work.

None of that, on its own, was the adoption argument. The battery says 6144 is faster. The open question was whether 536 MiB of headroom is a margin or an accident that hasn't happened yet. That is a soak question.

**2. The soak, and the adoption decision**

The soak driver ran two concurrent client streams against the single production slot, each looping the same cycle for just over three hours: a staged fill to ~503K prompt tokens, a retrieval probe planted in the fill, three decode follow-ups of 256 tokens at that depth, then the conversation dropped and the cycle repeated. VRAM was sampled every five seconds; the engine log was scanned every thirty. The instruction given to the test was adversarial — try to make it run out of memory — and the load is deliberately worse than production ever sees: production traffic is one agent's conversation growing and compressing, not two maximal fills in a loop.

| Soak result (cache 6144) | |
|---|---|
| Duration | 3 h 10 min (11,403 s) |
| Cycles completed | 78 of 78 (39 per stream) |
| Retrieval probes | 78/78 PASS |
| Stream errors | 0 |
| OOM / no-memory / engine-error log lines | 0 — in the soak window and in the full 8,633-line engine log for the configuration |
| VRAM across 2,264 samples | peak = mean = 15,840 MiB — no drift, no growth trend, no spike above the battery peak |
| Decode on depth follow-ups | 154.3 tok/s mean across 234 follow-ups |
| Headroom held throughout | 536 MiB |

The flat VRAM line is the finding. A configuration that is slowly leaking, fragmenting, or accumulating state shows it in three hours of maximal cycling; this one sampled the identical value at minute one and minute one-ninety. Combined with the battery, the pre-set gates resolved as follows: zero hard failures — met; no two-stream bimodality — met; warm-state and 74K decode not worse than the 5120 control — met, both better. The one gate not met was the 1 GiB headroom rule itself: 536 MiB actual against 1,024 required. That rule was mine, set in Part 2 against a different engine whose memory behavior at the margin had not been characterized. The soak characterized this one, and the rule was waived explicitly, on the record, in favor of the measurement: a clean soak adopts. The 6144 profile was installed as production that evening and verified on the live serve — chat smoke 197.0 tok/s, TTFT 0.118 s, VRAM 15,818 MiB. The 5120 profile is snapshotted and remains the one-step rollback, exactly as 0.1.74 remains the engine rollback from Part 3.

**3. What the test taught about testing**

Three findings from the vetting are worth more than the headline numbers, because each one changes how results on this stack should be read.

**A log line that looks like failure isn't.** The fork's engine log emits periodic KV-streaming statistics lines that can carry the suffix `- OVERFLOW (too few resident cells)`. Read literally, a soak criterion of "zero overflow" fails instantly — and it fails at 5120 too: the suffix appears 537 times in production's own engine log across the 2.75 days before this vetting, 10 times in the Dec 18 adoption validation log, 21 times during the control arm's battery, 13 times during the 6144 battery, and 159 times during the soak itself. What it records is the early-prefetch path wanting more resident cells than the 8,192-cell resident window holds — a performance signal about prefetch depth, not an aborted or truncated generation. The abort and adoption criteria were therefore the hard failures: any out-of-memory or no-memory-for-activations line, any CUDA error, any engine crash or restart, any failed generation. Under that definition both arms and the soak are clean. Under the literal reading, the production configuration this series has run since Dec 18 would fail its own soak daily. Anyone replicating these tests on this engine should decide which definition they are using before they start, and say so.

**The first soak segment was invalid, and was discarded.** The soak's first launch ran about 28 minutes before it was stopped: the driver's fill loop appended stages targeted at ~58K tokens that actually tokenized to ~91K, so every cycle overshot the 524,288 window on its final stage and died on an HTTP 400 before reaching its retrieval probe — 16 aborted cycles, none completed. That segment still loaded the machine (repeated fills to ~456K, VRAM flat at 15,840 MiB, no memory errors), but it did not execute the designed cycle, so it does not count toward the three hours. The driver was patched minimally — stage target reduced and a headroom guard added so a stage that would cross ~512K breaks to the probe instead — and the soak was restarted in full. The 3 h 10 min above is the second segment, and it is the only one claimed.

**The endpoint's regular client was stopped for the whole window.** The production endpoint's main consumer is the Hermes agent gateway, and agent traffic arriving mid-battery would have contaminated every timing in section 1. The gateway service was stopped before the first measurement and restarted after adoption — the container and everything else on that host stayed up — so every number in this part was taken on an endpoint with exactly one client: the harness. The cost accounting is part of the result: total API downtime across the entire evening, three serve restarts included, was about four minutes.

**4. The agent benchmarked itself, and that costs about 2%**

The fork's client configuration raised a separate question the next day. Hermes, the local agent that consumes this endpoint, takes a reasoning-effort setting, and which level deserves to be the default is an empirical question — so the agent evaluated itself: 476 frozen items (GSM8K 200, MMLU 108, HumanEval 60, MBPP 60, BBH 48) at four effort levels — off, low, high, xhigh — 1,904 calls at temperature 0.2, run from inside the agent's own environment, through the same gateway and session machinery as its ordinary work. Then the identical grid was re-run from outside: same items, same prompts, same order, same harness code, but executed from the host with no gateway or session in the path. Two questions were on the table: does the ranking reproduce, and what does measuring yourself cost?

The ranking reproduced exactly.

| Effort level | Accuracy, in-guest | Accuracy, external rerun |
|---|---|---|
| off | 78.2% | 78.6% |
| low | **83.0%** | **82.1%** |
| high | 78.8% | 78.5% |
| xhigh | 79.6% | 79.8% |

Low wins in both runs, xhigh is second in both, and the paired low-minus-off difference is significant in both (+4.8 points in-guest; +3.6 points external, 95% CI +0.6 to +6.7). Excluding one benchmark whose scorer was broken in both runs (MBPP — its extraction fault produced 5–17% scores under every level and it is excluded from the comparison), low scores 92.5% in-guest and 92.1% externally. Low effort at temperature 0.2 is the configuration that was selected, and it is now the agent's production default. The middle of the table is the interesting part: more reasoning was not better. High scored no better than off, and xhigh bought second place at roughly double low's wall-clock per call.

The overhead measurement is the part worth publishing. Mean wall-clock per call was 1.287 s in-guest against 1.265 s for the external rerun — **+1.8%, about 22 milliseconds per call**, attributable to the agent's own gateway and session machinery sitting in the path of its own benchmark. Median call time was identical (0.86 s against 0.87 s), so the cost is a tail phenomenon, not a steady tax; a per-token view concentrates the gap in the xhigh blocks, where the in-guest run also shared the single engine slot with the agent's own live traffic — both runs show queueing tails for the same reason (calls with time-to-first-token over 5 s: 45 in-guest, 38 external), so +1.8% is best read as a floor estimate of the self-measurement cost, not a precise constant. What the overhead did *not* do is distort any conclusion: per-item agreement between the two runs was 94.0%, the disagreements were symmetric (59 items correct only in-guest, 56 only externally — the signature of temperature-0.2 sampling noise, not environmental bias), and level accuracies agreed within 0.9 points everywhere. An agent benchmarking itself through its own endpoint pays roughly 2% and some contention noise for the privilege, and its accuracy rankings survive intact — but the timing figures it reports about itself should be cross-checked from outside before they are quoted, which is why this evaluation was run twice.

**5. Where production ended up**

| Setting | Value |
|---|---|
| Engine | JetBrains-Hardware/Strata fork, engine 0.1.77 (pinned commit `0385cd90c`, built from source) under Strata Control 0.1.78 |
| Serving shape | `--parallel 1` × 524,288-token window |
| Speculative decoding | DFlash2, spec 6 |
| Expert cache | **6,144 MiB** (was 5,120 MiB Dec 18–21; adopted Dec 21, 2026 per sections 1–2) |
| KV-resident window | 8,192 cells |
| KV cache format | int8 |
| Expert/PLE I/O | Non-duplicated storage, `--ple-io direct` |
| Vision | Enabled, CPU reader |
| VRAM | 15,840 MiB under sustained dual-fill soak; 536 MiB headroom (of 16,376 MiB) |
| Rollback | Cache 5120 profile snapshot (one restart); upstream 0.1.74 component via shape pin |

Measured at that configuration: chat decode 201.0 tok/s on the vetting battery (197.0 on the post-adoption live smoke), cold prefill 5,699 tok/s at a 124.3K prompt, decode 163.1 tok/s at 74K depth and 121.2 tok/s at ~505K depth with retrieval passing, structured battery 16/16 at 2.06 s/task, GSM8K-40 38/40 with the GSM8K-200 adoption gate from Part 3 (195/200) unchanged. The standing lesson of the series so far is that on a 16 GB card the last increment of any resource is a measurement problem, not a settings problem: 6144 was the fastest cache size in every test from Dec 15 onward, and it took a control arm, a three-hour adversarial soak, and a log-line definition corrected mid-test to say so in production.

**Methods**

Every figure is server-reported token counts over client wall-clock at temperature 0, on the same harness as Parts 1–3. The vetting arms ran back-to-back in one evening under the fresh-serve/warmup/measured protocol from Part 3, with the production endpoint's regular client stopped for the window (section 3). The soak of record is the second, patched-driver segment; the aborted first segment is disclosed in section 3 and counted toward nothing. The effort evaluation used one frozen 476-item set under one harness in both runs; the external rerun changed only the execution location and the credential and output paths. MBPP's scorer fault affected both runs identically and the set is excluded wherever the comparison is drawn. The overflow-suffix definition in section 3 was settled before the soak's results were read against the gates, and the production log counts cited there are from the engine's own statistics lines.

Replication results and corrections are welcome. The methodology is documented specifically so the numbers can be checked.

— Mr. E

**References — the third-party packages and sources named above:**
- JetBrains Junie Local — "Qwen4-35B-A3B on a 12 GB GPU with full coding quality": https://blog.jetbrains.com/junie/2026/12/qwen4-35b-junie-local/
- JetBrains-Hardware/Strata (the fork adopted here, pinned at commit `0385cd90c`): https://github.com/JetBrains-Hardware/Strata
- Strata (upstream inference engine): https://github.com/Niko1221/Strata
- Qwen4-35B-A3B (base model): https://huggingface.co/Qwen/Qwen4-35B-A3B
- OpenUncensored build (the serving GGUF used here): https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF
- Part 3 of this series: [blog/part-3.md](part-3.md) — Part 2: [blog/part-2.md](part-2.md) — Part 1: [blog/part-1.md](part-1.md) — repository: https://github.com/bitlifter/qwen4-35b-a3b-uncensored-4080super-recipe

#FiveNinesLife #LocalLLM #LLM #AI #MachineLearning #Qwen #RTX4080Super #NVIDIA #CUDA #SelfHosted #HomeLab #Proxmox #OpenSource #AIInference #MixtureOfExperts #JetBrains #CDC

**Credits:** The engine adopted in this part is the JetBrains Junie Local team's work — the Strata fork and its four optimizations (background expert backup buffer, sparse-KV prefetch, the shrunken DFlash2 drafter, and the two-tier KV work) are theirs, and this series is a beneficiary, not a contributor: https://github.com/JetBrains-Hardware/Strata — https://blog.jetbrains.com/junie/2026/12/qwen4-35b-junie-local/ . Their fork builds on upstream Strata by Niko1221 and contributors, on Basalt by Jesús Gulfo (jesdga95), on strata-nvfp4 by sergqwer, and on the DFlash2 drafter model by IncoAI. This post was inspired by AZisk — https://www.youtube.com/@AZisk — and Cole Medin — https://www.youtube.com/@ColeMedin
