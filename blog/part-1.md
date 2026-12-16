**Part 1 — The configuration: a 35B model at 157 tok/s on one RTX 4080 Super**

Sharing a set of benchmark results from a local inference setup, in case they are useful to anyone running similar hardware.

**System:** a single RTX 4080 Super (16 GB) serving Qwen4-35B-A3B — a 35B mixture-of-experts model, ~3B active parameters per token — in the uncensored Q4_K_M build, on the Strata engine. Two concurrent streams, 131,072 tokens of context per stream, int8 KV cache.

**Test environment, in full:** the GPU is hosted in an HP Z8 G4 workstation (2× Intel Xeon Gold 6144, 16 cores / 32 threads total; 184 GB DDR4-2666 ECC RDIMM) running Proxmox VE 9.3.1. Inference runs in a Linux container allocated 16 vCPUs and 64 GB RAM, NUMA-pinned to the CPU socket that hosts the GPU's PCIe root. The engine process itself uses ~42 GB of that RAM, most of it the expert pool. One note on the memory configuration: the host runs 23 of its 24 DIMM slots — one RDIMM was lost, leaving a channel on the GPU's socket unpopulated — so host memory throughput is slightly below this platform's peak. The results below were measured in that state; with a full complement they could be marginally better, not worse.

Donations welcome, incidentally: the two modules that would restore this machine to full memory bandwidth are ordinary 8 GB DDR4-2666 ECC RDIMMs — one to fill the empty slot, one to retire the stick currently accumulating corrected ECC errors. Anyone who throws them at the project gets the full benchmark suite re-run on a complete memory complement, with the delta published here. Ubuntu 24.04 guest, NVIDIA driver 595.112.07, Strata 0.2.29 (engine 0.1.74). The host and hypervisor details are included because two of the results below — expert streaming from host RAM and the NUMA pinning — depend on them; the same card in a single-socket desktop should expect the cache and bandwidth behavior to differ.

**Measured results** (server-reported token counts over wall-clock time, temperature 0):

- Controlled A/B benchmarks: 131–148 tok/s single-stream decode, depending on workload
- Live production traffic: up to ~157 tok/s on chat workloads with a large cached system prefix; ~135 tok/s at 74K context
- Two streams concurrently: ~57 and ~47 tok/s per stream, ~104 tok/s aggregate
- VRAM in production: ~11 GB of 16 GB
- Vision: image input enabled, served by a CPU-side reader (~1 GB host RAM, zero VRAM) — at 16 GB, this card sits under the engine's threshold for a GPU-side reader
- Capability checks, generation-based: GSM8K 0.87, HumanEval pass@1 0.83

**Configuration choices the data supported:**

- MTP speculative decoding at depth 3: 107 → 143 tok/s in A/B testing (+34%); draft acceptance 55–65% on chat workloads
- KV-resident window raised from 4096 to 8192: eliminated KV-streaming overflow above ~45K context; decode +3.5 to +8.8% at 45–91K context
- A 3,100 MiB on-card expert cache, with the expert pool in host RAM and the workload NUMA-pinned to the GPU's CPU socket

**Alternatives measured and not adopted:**

- DFlash2 speculative decoding: 46.1% draft acceptance vs 57.6% for MTP on chat; net decode 131.0 vs 133.4 tok/s
- A published kernel patch set: generation at 40K context fell from 62.8 to 8.0 tok/s
- KV cache offloaded to host RAM: generation fell ~75% at 8K context and ~83% at 32K
- IQ4_XS quantization: +3.1% over Q4_K_M, within measurement noise. IQ2_XS showed a clear quality drop (KL divergence 0.21 vs 0.05–0.07 for Q4_K_M)
- Engine version 0.1.77 vs 0.1.74: performance-neutral in A/B; not adopted, as the switch would require re-pointing the vision component for no measured gain

For context, most public reports for this model on 4080-class cards fall between 45 and 108 tok/s, generally on llama.cpp; the figures at or above ~150 tok/s typically involve 2–3-bit quantizations. The results above are at 4-bit-class quality with the full context configuration described.

One caution for anyone shopping for packs for this engine: a ~2.1-bit "compact" pack exists for 12 GB cards. The vendor's own notes describe a quality trade at that size, and independent reports describe repetition failures. It was not tested here; noted so the trade-off is visible before purchase.

The complete configuration — pinned versions, launch parameters, benchmark methodology, and the full A/B data behind every figure above — is published as a deployable recipe, including a read-only pre-flight check for hardware suitability and an installation prompt for agent-assisted setup. Link in the comments.

Replication results and corrections are welcome. The methodology is documented specifically so the numbers can be checked.

Part 2 will cover the next round of optimizations as they are tested, held to the same standard as everything above: adopted only on a measured improvement, and published with the data either way.

— Mr. E

**References — the third-party packages named above:**
- Strata (inference engine): https://github.com/Niko1221/Strata — the pinned 0.2.29 release: https://github.com/Niko1221/Strata/releases/tag/v0.2.29
- Qwen4-35B-A3B (base model; source of the MTP tensors): https://huggingface.co/Qwen/Qwen4-35B-A3B
- OpenUncensored build (the serving GGUF used here): https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF
- Unsloth (prepared model files): https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF
- DFlash2 drafter by RadixArk (tested, not adopted): https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2
- llama.cpp (comparison and rollback engine): https://github.com/ggml-org/llama.cpp
- Proxmox VE (hypervisor): https://www.proxmox.com

#FiveNinesLife #LocalLLM #LLM #AI #MachineLearning #Qwen #RTX4080Super #NVIDIA #CUDA #SelfHosted #HomeLab #Proxmox #OpenSource #AIInference #MixtureOfExperts #CDC

**Credits:** This post was inspired by AZisk — https://www.youtube.com/@AZisk — and Cole Medin — https://www.youtube.com/@ColeMedin

**Addendum — Dec 15, 2026:** The depth table now goes all the way to the top of the window. In a dedicated run against the live production server, one slot was filled to ~128K tokens (129,209 total by the end) and measured with five follow-up turns at depth: **131.8 ± 3.8 tok/s decode** — about 84% of the short-context solo rate, with no KV-streaming overflow and no additional VRAM (flat 11,014 MiB). Prefill of a fresh ~118K prompt ran at ~3,066 tok/s (~39 s to first token). The full run — fill stages, per-turn numbers, and the raw results file — is in [bench/BENCH.md](../bench/BENCH.md).

**Part 2 — Dec 16, 2026:** The follow-up testing is published as [Part 2 — Better than 150 tok/s: 162.6 tok/s chat decode, the expert-cache curve, and speed that holds at depth](part-2.md).
