# CONFIG-NOTES — what every non-default knob does

The two files in this directory are the production configuration as of
**Dec 21, 2026**, sanitized only for the bind address (`<MODEL_HOST_IP>`)
and comments. Paths are the reference machine's layout (`/root/...`);
adjust them to your install, but keep the *values* unless you have a
reason — they are A/B-tested (see [../bench/BENCH.md](../bench/BENCH.md)
and [../GRAVEYARD.md](../GRAVEYARD.md)).

**What changed since the original publication:** production no longer runs
the upstream q4-lite engine 0.1.74. It runs a locally built engine from the
**JetBrains-Hardware/Strata fork** (the engine behind JetBrains' Junie
local mode): release `junie-0385cd90c`, commit
`0385cd90ced2c14380711f66916cf59e5f7c157d`, engine reports **0.1.77**,
registered on the reference machine as local component **0.1.78** under
Strata Control 0.1.78. The serving shape changed with it: **one slot**
(`--parallel 1`) with the full **524,288-token** window, **DFlash2**
speculative decoding instead of MTP, and the fork's direct per-layer-
embedding I/O. Measured at adoption: ~175.9 tok/s short-context chat
decode, ~122 tok/s decode at ~511K depth with retrieval passing, idle
VRAM 13,762 MiB, engine RSS ~28.6 GB (vs ~43 GB on the retired shape).
The full story is Part 3 of the series ([../blog/part-3.md](../blog/part-3.md)).

**One further change, Dec 21, 2026:** the expert cache was raised from
5120 to **6144 MiB** after a dedicated vetting (next section). The
profile in this directory is the adopted 6144 profile — SHA-256
`4217108f48624127ffe6cb8f2e17554d13e14f22b992ba8ba71862c15730badb`,
byte-identical to the live production profile apart from the bind-address
sanitization in the launcher.

## Expert-cache 6144 adoption (Dec 21, 2026)

6144 was first measured on Dec 15, 2026 on the retired 0.1.74 engine and
**not** adopted then: at dual 128K fill it peaked at 15,642 MiB — 734 MiB
of headroom, under the pre-set 1 GiB safety margin. On Dec 21, 2026 it
was vetted on the fork engine with a same-engine control arm and a
sustained soak, and adopted under an explicit operator rule (below).

**Battery — 5120 control vs 6144, same engine, same harness, fresh serve
per arm:**

| Metric | 5120 control | 6144 | Δ |
|---|---|---|---|
| Chat decode | 187.5 tok/s | 201.0 tok/s | +7.2% |
| Warm TTFT | 0.161 s | 0.112 s | better |
| Structured-16 | 15/16 @ 2.21 s/task | 16/16 @ 2.06 s/task | better |
| GSM8K-40 | 39/40 | 38/40 | one question (noise band) |
| Cold prefill 24.5K | 5,294 tok/s | 5,789 tok/s | better |
| Cold prefill 124.3K | 5,150 tok/s | 5,699 tok/s | better |
| Decode at 74K depth | 148.9 ± 7.5 tok/s | 163.1 ± 8.4 tok/s | +9.5% |
| Decode at ~505K depth | 121.4 ± 9.2 tok/s | 121.2 ± 4.4 tok/s | tie |
| Two-stream per-stream | 183.6 / 180.0 tok/s | 208.9 / 199.7 tok/s | better, no bimodality |
| Peak VRAM | 13,848 MiB | 15,840 MiB | headroom 2,528 → 536 MiB |

**Soak (6144):** two concurrent streams looping staged fills to ~503K
prompt tokens with retrieval probes — **3 h 10 min (11,403 s), 78/78
cycles, 78/78 retrieval PASS, zero OOM, zero no-memory/CUDA lines, zero
error-class log lines**. VRAM was **flat at 15,840 MiB** — peak = mean
across all 2,264 samples (every 5 s), no drift, no spikes. Post-adoption
smoke on the production serve: 197.0 tok/s chat, TTFT 0.118 s, VRAM
15,818 MiB.

**Adoption rule:** the plan's static gate (peak ≤ 15,352 MiB, i.e.
≥1,024 MiB headroom) was **not met** — 6144 runs at 536 MiB headroom —
and was **explicitly waived by the operator** in favor of the soak
result: survival under 3+ hours of sustained worst-case load was the
deciding evidence, over the static margin. Know what you're accepting if
you copy this value: the margin is thin by design, and it was earned by
the soak, not assumed. 5120 remains the conservative choice and the
rollback.

**Rollback of this change only:** restore the pre-vetting profile
`/root/expert-cache-6144-backup-20261221/profile-tuned.json` (cache 5120,
SHA-256 `8af639f31e994b3dcc211ba24a18587b500f9d47e02e9ae0ebe0c1d8579483c9`)
over `/root/strata-test/profile-tuned.json` and re-run
`/root/qwen4/strata-on.sh`. No shape-pin change — the engine is the same
fork build either way.

## ⚠️ The shape-pin gotcha — read this before switching engines

A locally built engine component is **only ever selected through the
shape pin**: the `engine.pinned` value in
`~/.local/share/strata/components/shapes/q4_lite/.updates/state.json`.
Strata's resolver never auto-picks an unsigned local build, and
`strata components use 0.1.78` is **ambiguous** from the CLI (the generic
and shape components share a folder name) — the state-file pin is the
reliable route.

This cost real downtime during the fork adoption: the first serve attempt
left the pin at `0.1.74-linux-x86_64-cuda-cuda13`, so the **0.1.74 engine
started against the fork profile and died on
`unknown argument: --exchange-rotate`** (~8 minutes of hard downtime
before the pin was corrected). Rule: **whenever you change engine
versions, set the shape pin in the same step and verify which binary
actually started** (the engine log prints the resolved path) before
declaring the serve up. The rollback below is the same lever in reverse.

## strata-on.sh (the launcher)

| Setting | Value | Why |
|---|---|---|
| `--profile` | `/root/strata-test/profile-tuned.json` | The tuned engine profile below. |
| `--host` | `<MODEL_HOST_IP>` | Production binds to the host's **LAN IP**, not `0.0.0.0` — the endpoint is reachable on the LAN but not on every interface. Remember Strata does **not** enforce its API key; bind deliberately. `127.0.0.1` is the safe choice if all your clients are local. |
| `--port` | `8080` | OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`, `/health`). |
| `--offline` | on | No network fetch at serve time; everything resolves from local components. |
| `--parallel` | `1` | **One** request slot with the full 524,288-token window. Requests serialize: a second conversation waits, its KV held in the server's host-RAM conversation store, and resumes when the slot frees. This shape was chosen over `--parallel 2` because two 512K windows don't fit the card, and the single slot is the fastest single-stream configuration measured. (The retired 0.1.74 shape ran `--parallel 2` × 131,072.) |

The `pkill` lines at the top stop any previous backend (llama.cpp / other
Strata invocations) before launching — keep them if you switch backends
with scripts like we do; remove them if Strata is your only server.

## profile-tuned.json (the engine profile)

Strata profiles have **two** argument lists, and this trips everyone up:

- **`args`** — the list the engine actually runs with. This is the tuned,
  A/B-verified set. **This is the one to copy.**
- **`args_written`** — an older snapshot written by the Strata UI
  (`expert-cache: auto`, `prefill: 4096`, `kv-resident: 4096`,
  `max-context: 131072`). It is *not* what runs. We ship it only because
  the production file contains it; if you regenerate the profile through
  the UI, re-check `args` afterwards.

### Effective engine arguments (`args`)

| Argument | Value | What it does / what happens if you change it |
|---|---|---|
| `--pack` | `…/qwen4-35b-a3b-custom-production-q4-k-m` | The Strata pack built from the Q4_K_M GGUF (see PROVENANCE.md). **Not** the compact pack — see the README caveat. |
| `--native`, `--native-dense-gguf` | `…/UD-Q4_K_XL/trunk40.gguf` | The prepared dense trunk the q4-lite engine runs. |
| `--ple-gguf` | `…/Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf` | The per-layer-embedding (engram) GGUF — this is where the uncensored model's weights enter. |
| `--expert-profile` | `…/expert-profile-40x256.bin` | Expert layout profile produced by Strata's prep chain (40 layers × 256 experts). |
| `--expert-cache` | `6144` (MiB) | VRAM reserved for cached experts; the rest of the expert pool streams from host RAM. A/B-tested (see [../bench/BENCH.md](../bench/BENCH.md)): 5120 was the knee of the curve on the old engine; **6144 is the adopted value as of Dec 21, 2026**, after the battery + 3 h 10 min soak vetting in the adoption section above (536 MiB headroom, explicitly accepted). 5120 is the conservative fallback and the rollback profile. **Do not raise it to 8192 on the fork** — at 8192 the fork engine fails long prefills ("no memory for the activations") and has to restart; 5120–6144 are clean. |
| `--prefill` | `8192` | Prefill chunk size. 4096 (UI snapshot) works but slows long-prompt ingestion. |
| `--vram-reserve-mib` | `512` | VRAM held back from the engine for safety margin. |
| `--kv` | `int8` | KV cache quantization. int8 is the production setting; fp16 KV costs substantial VRAM at 512K for no measured quality need here. |
| `--spec` | `2` | **Placeholder — see the DFlash2 note below.** With `drafting: "dflash2"` set, serve rewrites this at launch (resolved value: `--spec 6`). |
| `--max-context` | `524288` | The single slot's context cap. Over-window requests are refused with HTTP 400, never silently truncated. |
| `--kv-resident` | `8192` | Tokens of KV pinned resident in VRAM. **A/B-tested:** at 4096 the engine logged KV-streaming OVERFLOW and lost decode speed at depth; at 8192, zero overflow — verified on the fork out to a ~522K-token fill. |
| `--pool-workers` | `4` | Worker threads for the expert-streaming pool. |
| `--suffix-draft` | `0` | Suffix drafting off. |
| `--exchange-rotate` | `on` | Fork feature: rotates the expert-exchange buffers so prefill and decode overlap better. **Fork-only** — the 0.1.74 engine refuses this flag (see the shape-pin gotcha). |
| `--resident-shadow-mb` | `1024` | Fork feature: size of the resident shadow copy used by the background expert-backup path. |
| `--shadow-bg-d2h` | `32` | Fork feature: background device-to-host shadow transfer chunking for the non-duplicated expert store. |
| `--ple-io` | `direct` | Fork feature: reads the per-layer-embedding (engram) table directly instead of through the staged buffer. This is the change that cut engine RSS from ~43 GB to ~28.6 GB and removed the host-RAM wall that capped sustained very-long-context work on the old engine. |
| `--prefill-warm-cache` | `on` | Fork feature: reuses prefill memory / keeps the warm-prefix cache hot — warm-prefix time-to-first-token is ~0.1 s regardless of cache size. |
| `--kv-early-pf` | `on` | Fork feature: starts KV block prefetch one layer early (sparse-KV prefetch). |

### Top-level profile fields that matter

| Field | Value | Notes |
|---|---|---|
| `drafting` | `"dflash2"` | **This is how speculative decoding is enabled in the fork shape.** The fork's DFlash2 is a shrunken re-implementation (index-read draft head, dynamic prompt tokens, selector codebook in RAM) — **not** the upstream/RadixArk DFlash2 pack that was tested and rejected on Dec 12, 2026 (GRAVEYARD.md); that rejection does not carry over. At serve time Control resolves the profile to `--draft dflash2 --draft-model …/qwen4-35b-a3b-dflash2.q4_0-selq4.pack --draft-fallback none --spec 6 --draft-conf 0.35 --draft-tap block-input` (plus `--conversation-cache-mib 14592` for the single slot's conversation store). |
| `qwen4_mtp_mode` / `qwen4_mtp_spec` | `"on"` / `3` | **Inert leftovers from the retired shape.** The fields remain in the file because production contains them, but the fork shape drafts with DFlash2 — the resolved engine line carries no `--mtp` runtime. On the 0.1.74 shape these fields were how MTP-3 was enabled (+34% solo decode there); don't read them as active here. |
| `thinking` / `effort` | `"off"` | Reasoning off by default; per-request control is the API's `reasoning_effort` parameter. `/think` typed in a chat message does nothing on this stack (tested). |
| `vision.exe` | `…/engine/0.1.78-linux-x86_64-cuda-local/strata-vision` | The vision reader binary, shipped inside the fork engine component. **The path hardcodes the component version** — if you switch engine versions you must repoint this path or vision breaks. See also the CUDA-libs note below. |
| `vision.gpu` | `false` | CPU picture reader. Strata's rule: cards under 23.5 GB VRAM get the CPU reader. Costs ~1 GB of host RAM, zero VRAM, no measured text-speed impact. |
| `vision.mmproj` | `…/mmproj-…-BF16.gguf` | The model's multimodal projector file. |
| `exe` | `component:strata-q4-lite` | Resolves through the **shape pin** (see the gotcha at the top of this file) — currently `0.1.78-linux-x86_64-cuda-local`. Check the pin after any install or component change. |
| `model_name` | `qwen4-35b-a3b-custom-production-q4-k-m` | The id reported by `/v1/models`. Clients may request any model name — Strata routes all names to the loaded model. |

### Vision: the CUDA 13 libraries note

The fork component's `strata-vision` binary is the CUDA-13-lineage build
(byte-identical to the 0.1.74 component's reader), but the fork component
directory ships only CUDA 12 libraries for its engine binaries — so the
reader crashes at startup with exit 127 ("error while loading shared
libraries"). Fix, applied on the reference machine: copy
`libcublas.so.13`, `libcublasLt.so.13`, and `libcudart.so.13` from the
0.1.74 component into the fork component (the shape dir, the generic dir,
and any staged component copy), then regenerate each manifest's file
list/hashes. `ldd` on the reader should come back clean before you serve.

## Rollback to the 0.1.74 shape

The 0.1.74 component was never removed, and the pre-switch profile and
launcher were snapshotted before adoption. Rollback is one sequence
(~2 minutes):

1. Restore the snapshotted `profile-tuned.json` and `strata-on.sh` over
   the production files.
2. Set `engine.pinned` in
   `~/.local/share/strata/components/shapes/q4_lite/.updates/state.json`
   back to `0.1.74-linux-x86_64-cuda-cuda13`.
3. Run `bash /root/qwen4/strata-on.sh` (the restored launcher serves
   `--parallel 2`), then verify: smoke chat, a vision request, and idle
   VRAM back at ~14.8 GB.

Do **not** treat a llama.cpp fallback as the rollback for this stack —
the Strata 0.1.74 shape above is the supported revert path.
