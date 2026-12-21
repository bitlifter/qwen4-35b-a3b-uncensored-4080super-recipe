**Part 2 — Better than 150 tok/s: 162.6 tok/s chat decode, the expert-cache curve, and speed that holds at depth**

Part 1 published the configuration: Qwen4-35B-A3B (uncensored Q4_K_M build) on one RTX 4080 Super (16 GB) under the Strata engine, two 131K-context slots in parallel, at 131–157 tok/s depending on workload. This part publishes the Dec 15, 2026 follow-up testing. One tuning parameter accounts for nearly all of it: the expert cache. Production now runs an expert cache of 5,120 MiB in place of Part 1's 3,100 MiB, and at that setting the measured numbers are 162.6 tok/s chat decode and better than 150 tok/s sustained across most workloads — including at the full depth of the production window — with a 216 tok/s peak when the prefix is fully resident. What follows is the data behind those numbers and what the speed is like to use.

**1. The expert cache: one setting, measured end to end**

The expert cache is the slice of the model's expert pool kept resident in VRAM; the rest streams from host RAM on demand. Part 1 shipped 3,100 MiB because that is what had been measured. The untested question was what the card's idle VRAM headroom would buy if it were given to the cache. A same-session, back-to-back A/B (temperature 0, production shape, only `--expert-cache` changed) first spotted the answer: going from 3,100 to 5,120 MiB, chat decode rose +21.9% (133.4 → 162.6 tok/s), two-stream aggregate +23.7%, and structured-battery time fell 21.2% — with MTP draft acceptance unchanged (~55.6% in both arms), so the gain is expert-fetch stalls removed, not a drafting artifact. A 6,144 MiB arm ran higher still (chat decode 170.7 tok/s) and marks the performance ceiling of this configuration as measured; an 8,192 MiB arm was not run — at the allocation ratio the smaller steps measured (~1.5–1.9× nominal), it projects past the card.

Because the picture rested on separate sessions, all four cache sizes were then re-run back to back under one uniform protocol: three cycles per size, a fresh engine restart per cycle, each cycle opening with three time-to-first-token probes on ~5.1K-token prompts — the first request after the restart (cold engine), the identical request immediately repeated (warm prefix), and a different prompt on the warm engine (fresh prompt) — followed by the warm battery. Every figure in the table comes from that one session, so every cell is comparable with every other. Means of three cycles, except where footnoted:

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
| KV overflow (all cycles) | 0 | 0 | 0 | 0 |

† Mean excludes one transient-affected sample; see the notes below. ‡ Two clusters, no representative mean; see below.

![Expert-cache curve across four cache sizes (3100 / 4096 / 5120 / 6144 MiB): decode and time to first token](../bench/charts/expert-cache-ab.png)

What the curve says:

- **The knee is at 5120.** TTFT, structured time, and 128K decode keep improving toward 6144, but the gains flatten hard after 5120 — and the fastest single-stream number measured anywhere in the session sits at 5120: 216 tok/s warm-prefix decode. Production runs 5120.
- **Cold-start cost is prefill.** Cold-engine TTFT and fresh-prompt TTFT are nearly identical at every size: a cold engine costs no more than a warm engine meeting a new prompt. Warm-prefix TTFT is ~0.10 s at every size — when the prefix is resident, cache size does not matter to TTFT.
- **Two measures peak at 5120, not 6144** — warm-prefix decode (216 vs 184 tok/s) and decode at ~74K (160 vs 154). The gaps repeat in every cycle, so they are real effects in this measurement, not noise; the data collected does not establish a mechanism, and none is claimed.
- **Two-stream at 6144 is bimodal.** Across four cycles it split into a ~164 cluster (161.4, 165.9) and a ~137 cluster (136.0, 137.3), while every other size's cycles agree within ~1%. No mean is published for that cell; VRAM pressure at that size (dual-fill peak 15,642 MiB of 16,376 MiB) is a plausible mechanism, labeled a hypothesis — the saved data does not isolate it.
- **The anomalies are disclosed, not averaged away.** One 6144 cycle showed a corroborated transient in its short measurements (fresh-prompt decode 127.7 tok/s, warm-prefix TTFT 0.148 s, while its long tests stayed in line); a replacement cycle landed in line, and the transient values are excluded from the means and recorded with the session's raw results. One 4096 fresh-prompt decode sample dipped in isolation (158.6, against 177.3 / 175.2); the table's 176 is the mean of the two consistent reps, and the all-three mean would be 170. KV overflow was zero in every cycle at every size.

Absolute levels drift between sessions on this stack (the same workload's baseline has read 122.9–142.4 tok/s across sessions); the claims are the within-session differences and the curve's shape.

**2. What the speed is like to use**

- **Follow-ups feel instant.** With a conversation's prefix resident, the next question starts answering in ~0.10 s at the production window and ~0.36 s at a full ~128K depth. The wait in an interactive session is the generation itself, not the startup.
- **Two streams at once stay fast.** The two production slots serve two workloads concurrently; measured aggregate decode at 5120 was 159 tok/s — two simultaneous users or agents do not halve the experience into unusability.
- **Structured work answers sooner.** The 16-task structured battery — the shape of the agent workloads this stack actually runs — fell from 4.26 s/task at 3100 to 3.17 s/task at 5120, with output volume slightly *up*; the win is speed, not brevity.
- **Speculative decoding is stable across the tuning.** MTP acceptance held in a narrow 53–59% band at every cache size and depth measured, so the cache gains stack on top of the drafting gains from Part 1 rather than trading against them.

**3. Context at speed**

Speed at short context is the easy number. The same stack was measured at depth, in single-stream test windows (`--parallel 1`, only the window size changed):

| Depth | Decode (tok/s) | Configuration |
|---|---|---|
| ~128K (full production window) | 131.8 ± 3.8 | Production shape, live server, cache 3100 |
| ~256K | 141 | Cache 5120 (at 3100: 120.0 ± 6.6) |
| ~512K | 121 | Cache 5120 (at 3100: 108.8 ± 3.8) |
| ~1M | 102 (n=2) | Cache 5120 |
| ~2.05M | 66.8 ± 6.6 | Cache 3100 |

There is no cliff; the curve declines gradually, and a fact planted at the start of the context was retrieved exactly at every depth tested. Windows up to 2M tokens load and serve on this host; a 4M window does not — its initialization runs into the host's 64 GiB RAM allocation, not VRAM. (Going single-stream bought nothing at short context, 129.4 ± 6.5 vs a controlled 132.2: the second slot costs a solo stream nothing measurable.)

![Decode speed vs context depth (3100-cache session points)](../bench/charts/decode-vs-depth.png)

Prefill is what depth taxes hardest. In staged fills, the engine's prefill rate on new tokens declined as each fill deepened: 3,130 → 2,556 tok/s across a 256K fill, 3,086 → 2,100 across a 512K fill, 2,992 → 1,340 across a 1M fill (1,044,272 tokens in 18 stages, ~10 minutes), and 2,815 → 753 across a 2M fill (2,050,132 tokens in 36 stages, 28.4 minutes). A fresh ~118K prompt at the production window prefills at ~3,066 tok/s (~39 s to first token). The practical reading: deep context is cheap to *use* once resident — warm follow-ups at ~1M answered in ~0.9 s — and expensive to *load* cold; a single-shot request carrying the full ~1.04M tokens took 520 s to first token.

![Prefill rate vs fill depth, staged fills at cache 3100](../bench/charts/prefill-vs-depth.png)

Quality held at depth, measured on distinct, non-repeating content (a planted-fact battery over procedurally generated records, temperature 0, on the 5120 cache): **12/12 at the model's rated 1M limit**, and **19/21 at 2.0M tokens**, twice the rated limit. The only failures at 2M were one near-duplicate distractor pair — two planted facts about near-identical names (Lindqvist / Lindgren), each retrieved but bound to the other's name; recall, synthesis, and table questions were otherwise exact at both depths.

One datapoint bounds the deepest windows on this host: the server retains deep conversations in host RAM, so repeated ~1M-token conversations accumulate — available memory fell from 27.5 GiB after a first 1M fill to 16.0 GiB after a second (the 1M window's engine RSS at load was 48,592 MiB ≈ 47.5 GiB of the host's 64 GiB), and a third fill was stopped by the bench's own RAM guard. VRAM was never the constraint (peak 15,594 MiB at the 1M window); on this host, cycling 1M-token conversations is a RAM budget, not a GPU one.

**4. The host: a 2017 workstation with more memory bandwidth than a modern desktop**

The numbers above rest on the host feeding the card: Strata streams experts from host RAM through the expert cache (section 1), so host memory bandwidth is part of the recipe. The host is a 2017 HP Z8 G4 — two Intel Xeon Gold 6144 sockets with six memory channels each, twelve in total, populated with 23 × 8 GiB DDR4-2666 ECC RDIMMs (184 GiB). One slot on the GPU's socket sits empty; every one of its six channels still carries a DIMM, so that socket's channels are all active.

![Theoretical peak memory bandwidth: this host's GPU socket (6 DDR4-2666 channels, ~128 GB/s) and both sockets (~256 GB/s) vs a dual-channel DDR5 desktop (~90–96 GB/s)](../bench/charts/ram-bandwidth.png)

Bandwidth is channels × per-channel rate, and that arithmetic favors the older machine. A DDR4-2666 channel delivers ~21.3 GB/s, so one socket peaks at ~128 GB/s and the pair at ~256 GB/s. A modern desktop's DDR5 channels are individually about twice as fast — ~44.8 GB/s at DDR5-5600, ~48.0 at DDR5-6000 — but a desktop has only two of them: ~90–96 GB/s in total, less than this host's GPU-side socket alone. Slots are not channels — a desktop board with four DIMM slots still runs two channels, two DIMMs sharing each; the extra slots buy capacity, not bandwidth, and fully populating them often forces a lower memory clock besides. (The comparison class is the desktop someone would build for local inference today; server DDR5 parts with eight to twelve channels are a different league.) The engine is NUMA-pinned to the GPU's socket, so that socket's ~128 GB/s is the relevant feed rate. These are theoretical peaks from channel math, not measurements — no RAM bandwidth benchmark was run.

**5. Where production ended up**

| Setting | Value |
|---|---|
| Expert cache | **5,120 MiB** (Part 1: 3,100 MiB) |
| KV-resident window | 8,192 cells |
| KV cache format | int8 |
| MTP speculative decoding | Depth 3 (acceptance ~55–59%) |
| Serving shape | `--parallel 2` × 131,072-token slots |
| Vision | Enabled, CPU reader (no VRAM cost) |
| Engine | Strata 0.2.29 / engine 0.1.74 |
| VRAM | 14,796 MiB idle; 14,942 MiB peak with both slots filled to ~128K (of 16,376 MiB) |

Measured at that configuration: chat decode 162.6 tok/s, decode at ~128K 154 tok/s, two-stream aggregate 159 tok/s, structured battery 3.17 s/task, warm-prefix TTFT ~0.10 s, and a 216 tok/s warm-prefix decode peak; zero KV overflow in every test. That is the configuration the recipe in this repository now ships.

**Methods**

Every figure is server-reported token counts over client wall-clock at temperature 0. Comparisons rest on same-session, back-to-back A/B deltas and on the four-size curve (three cycles per size, fresh restart per cycle); anomalies the protocols surfaced — one excluded transient, one bimodal cell — are disclosed in section 1 rather than averaged away. Full methodology, raw results, and the bench clients are in [bench/BENCH.md](../bench/BENCH.md); the raw results published alongside include `bench/results-128k-20261215.json`, `bench/results-256k-512k-20261215.json`, `bench/results-expert-cache-curve-20261215.json`, `bench/results-prefill-1m-20261216.json`, and `bench/results-quality-beyond-1m-20261215.json`.

Replication results and corrections are welcome. The methodology is documented specifically so the numbers can be checked.

— Mr. E

**References — the third-party packages and sources named above:**
- Strata (inference engine): https://github.com/Niko1221/Strata — the pinned 0.2.29 release: https://github.com/Niko1221/Strata/releases/tag/v0.2.29
- Qwen4-35B-A3B (base model; source of the MTP tensors): https://huggingface.co/Qwen/Qwen4-35B-A3B
- OpenUncensored build (the serving GGUF used here): https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF
- Part 1 of this series: [blog/part-1.md](part-1.md) — also at https://github.com/bitlifter/qwen4-35b-a3b-uncensored-4080super-recipe

#FiveNinesLife #LocalLLM #LLM #AI #MachineLearning #Qwen #RTX4080Super #NVIDIA #CUDA #SelfHosted #HomeLab #Proxmox #OpenSource #AIInference #MixtureOfExperts #CDC

**Credits:** This post was inspired by AZisk — https://www.youtube.com/@AZisk — and Cole Medin — https://www.youtube.com/@ColeMedin

**Part 3 — Dec 21, 2026:** The follow-up testing is published as [Part 3 — One slot, half a million tokens: 175.9 tok/s chat decode, a single 512K window, and the JetBrains Strata fork in production](part-3.md).
