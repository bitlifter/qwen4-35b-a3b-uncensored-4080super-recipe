# CONFIG-NOTES — what every non-default knob does

The two files in this directory are the production configuration, sanitized
only for the bind address (`<MODEL_HOST_IP>`) and comments. Paths are the
reference machine's layout (`/root/...`); adjust them to your install, but
keep the *values* unless you have a reason — most of them are A/B-tested
(see [../GRAVEYARD.md](../GRAVEYARD.md)).

## strata-on.sh (the launcher)

| Setting | Value | Why |
|---|---|---|
| `--profile` | `/root/strata-test/profile-tuned.json` | The tuned engine profile below. |
| `--host` | `<MODEL_HOST_IP>` | Production binds to the host's **LAN IP**, not `0.0.0.0` — the endpoint is reachable on the LAN but not on every interface. Remember Strata does **not** enforce its API key; bind deliberately. `127.0.0.1` is the safe choice if all your clients are local. |
| `--port` | `8080` | OpenAI-compatible API (`/v1/chat/completions`, `/v1/models`, `/health`). |
| `--offline` | on | No network fetch at serve time; everything resolves from local components. |
| `--parallel` | `2` | Two request slots, each with the full 131,072-token context. Dynamic sharing: one stream gets essentially the whole GPU; two streams share the GPU (measured live aggregate ~104 tok/s, ~57 + ~47 per stream — below the solo rate, as the slots timeshare one GPU). Wart: a very large prefill on one slot can stall the other slot's time-to-first-token. Drop to `1` if you only ever run one stream and want zero cross-talk. |

The `pkill` lines at the top stop any previous backend (llama.cpp / other
Strata invocations) before launching — keep them if you switch backends with
scripts like we do; remove them if Strata is your only server.

## profile-tuned.json (the engine profile)

Strata profiles have **two** argument lists, and this trips everyone up:

- **`args`** — the list the engine actually runs with. This is the tuned,
  A/B-verified set. **This is the one to copy.**
- **`args_written`** — an older snapshot written by the Strata UI
  (`expert-cache: auto`, `prefill: 4096`, `kv-resident: 4096`). It is *not*
  what runs. We ship it only because the production file contains it; if you
  regenerate the profile through the UI, re-check `args` afterwards.

### Effective engine arguments (`args`)

| Argument | Value | What it does / what happens if you change it |
|---|---|---|
| `--pack` | `…/qwen4-35b-a3b-custom-production-q4-k-m` | The Strata pack built from the Q4_K_M GGUF (see PROVENANCE.md). **Not** the compact pack — see the README caveat. |
| `--native`, `--native-dense-gguf` | `…/UD-Q4_K_XL/trunk40.gguf` | The prepared dense trunk the q4-lite engine runs. |
| `--ple-gguf` | `…/Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf` | The per-layer-embedding (engram) GGUF — this is where the uncensored model's weights enter. |
| `--expert-profile` | `…/expert-profile-40x256.bin` | Expert layout profile produced by Strata's prep chain (40 layers × 256 experts). |
| `--expert-cache` | `5120` (MiB) | VRAM reserved for cached experts; the rest of the expert pool streams from host RAM. Larger = fewer RAM fetches but less room for KV. A/B-tested Dec 15, 2026 (see [../bench/BENCH.md](../bench/BENCH.md)): 5120 beat the original 3100 by +15–24% across workloads and passed the pre-set safety gate (dual ~128K fill peak 14,942 MiB, 1,434 MiB headroom); 6144 was faster still but left only 734 MiB headroom and was not adopted. `auto` (the UI default) is *not* what production runs. |
| `--prefill` | `8192` | Prefill chunk size. 4096 (UI snapshot) works but slows long-prompt ingestion. |
| `--vram-reserve-mib` | `512` | VRAM held back from the engine for safety margin. |
| `--kv` | `int8` | KV cache quantization. int8 is the production setting; fp16 KV costs substantial VRAM at 131K×2 for no measured quality need here. |
| `--spec` | `2` | **Misleading — see MTP note below.** Serve rewrites this at launch when MTP is on. |
| `--max-context` | `131072` | Per-slot context cap. Over-window requests are refused with HTTP 400, never silently truncated. |
| `--kv-resident` | `8192` | Tokens of KV pinned resident in VRAM. **A/B-tested:** at 4096 the engine logged KV-streaming OVERFLOW (spill reads from RAM up to ~3.5 GB at 91K context) and lost 3.5–8.8% decode at depth; at 8192, zero overflow to at least 91K for +126 MiB peak VRAM, and zero overflow verified at a full ~128K context on Dec 15, 2026. |
| `--pool-workers` | `4` | Worker threads for the expert-streaming pool. |
| `--suffix-draft` | `0` | Suffix drafting off. |

### Top-level profile fields that matter

| Field | Value | Notes |
|---|---|---|
| `qwen4_mtp` | `…/UD-Q4_K_XL/mtp-rt` | The MTP drafter runtime, built from the official model's `mtp.*` tensors at the pinned revision in PROVENANCE.md. |
| `qwen4_mtp_mode` | `"on"` | **This** (with the field below) is how MTP is actually enabled. When on, serve replaces the args' `--spec 2` with `--mtp <rt> --spec 3 --spec-min-p 0.5` at launch. |
| `qwen4_mtp_spec` | `3` | MTP draft depth 3. A/B: +34% solo decode vs MTP off; neutral under 2-stream concurrency. Depth 3 is also Strata's own per-card value for the RTX 4080 Super. |
| `drafting` | `"off"` | The *separate* block-drafting feature (DFlash2 etc.). Off in production — DFlash2 was tested and rejected (GRAVEYARD.md). Do not confuse with MTP. |
| `thinking` / `effort` | `"off"` | Reasoning off by default; per-request control is the API's `reasoning_effort` parameter. `/think` typed in a chat message does nothing on this stack (tested). |
| `vision.exe` | `…/engine/0.1.74-…/strata-vision` | The vision reader binary, shipped inside the engine component. **The path hardcodes engine 0.1.74** — if you switch engine versions you must repoint this path or vision breaks. |
| `vision.gpu` | `false` | CPU picture reader. Strata's rule: cards under 23.5 GB VRAM get the CPU reader. Costs ~1 GB of host RAM, zero VRAM, no measured text-speed impact. |
| `vision.mmproj` | `…/mmproj-…-BF16.gguf` | The model's multimodal projector file. |
| `exe` | `component:strata-q4-lite` | Resolves to whichever engine version is pinned. **Pin it:** `strata components use 0.1.74`. Note `strata install` can silently re-point the shared engine component — check `strata components engines` after any install (this bit us once; see PROVENANCE.md). |
| `model_name` | `qwen4-35b-a3b-custom-production-q4-k-m` | The id reported by `/v1/models`. Clients may request any model name — Strata routes all names to the loaded model. |
