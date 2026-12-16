# INSTALL-PROMPT — deploy this recipe with an AI agent

Copy everything between the rules below and paste it to your AI agent
(any AI agent with shell access to the target machine).
It is written to the agent, in the second person, with the production
values filled in. Review the "stop and ask" rules before you paste — they
are the whole point.

---

# PROMPT BEGINS

You are deploying a local LLM serving stack on this machine for me:
**Qwen4-35B-A3B-Uncensored (Q4_K_M)** served by the **Strata** engine on a
single **RTX 4080 Super 16 GB**. A reference deployment of this exact
configuration is measured at ~130–157 tok/s chat decode with two parallel
131,072-token context slots. Follow these instructions exactly. Where a
step says STOP, stop and ask me — do not improvise around it.

## Ground rules

1. **Pinned versions only.** Strata **0.2.29** (Control 0.1.78), q4-lite
   engine **0.1.74**. Do not install "latest" of anything. If a pinned
   version is unavailable from the official source, STOP and tell me.
2. **Official sources only, hashes before execution.** Download model
   files and components only from the sources in the recipe's
   PROVENANCE.md. SHA-256-verify every model file against the publisher's
   stated hash / LFS object id **before** loading or converting it. If a
   hash does not match, STOP — do not use the file, and show me both hashes.
3. **Record before you change.** Before modifying any existing config,
   save a byte-exact copy with a dated name and record its checksum. If
   another inference server is already running on this machine, do not
   kill it until the new stack has passed verification on a side port —
   and then only with my explicit go-ahead.
4. **STOP AND ASK ME before:** anything destructive or irreversible
   (deleting files, reformatting, overwriting an existing install without
   a backup), changing system-level settings (drivers, NUMA/kernel
   settings, firewall), exposing any port beyond the LAN, substituting a
   different model file or engine version than specified, or spending
   money. When in doubt, ask.
5. **Report as you go.** After each phase, tell me what you did, what you
   verified, and the evidence (command output, checksums, health checks) —
   not just "done."

## Phase 0 — Pre-flight (mandatory, read-only)

Run the recipe's pre-flight script and show me its full output:

```bash
bash preflight/preflight.sh
```

- If any check is **FAIL**: STOP. Show me the failures and your proposed
  fixes, and wait for my decision. Do not deploy around a FAIL.
- If there are **WARN**s: list them, state in one line each what they will
  cost (e.g. "unpinned NUMA on a dual-socket box — expect lower tok/s"),
  and proceed only if I accept them.
- Note the GPU's NUMA node from the output. If this machine has more than
  one NUMA node, plan to pin the server process (CPUs **and** memory) to
  the GPU's node — via the container/systemd cpuset or `numactl` — and
  tell me how you'll do it before Phase 3.

## Phase 1 — Install Strata, pinned

1. Install Strata **0.2.29** from its official release channel, following
   the project's own instructions. Confirm with `strata --version` — it
   must report `0.2.29 (build 0.1.78)`.
2. Install the q4-lite component through Strata's own chain, then **pin
   the engine**: `strata components use 0.1.74`, and verify with
   `strata components engines` that **0.1.74** is marked "in use".
   ⚠️ `strata install` can silently re-point the shared engine to the
   newest version. Re-check `strata components engines` after **every**
   install command in later phases, and re-pin if it moved.

## Phase 2 — Model files and the pack

Fetch and hash-verify, in this order (see PROVENANCE.md for sources):

1. `Qwen4-35B-A3B-Uncensored-Q4_K_M.gguf` and
   `mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf` (OpenUncensored release).
2. The Unsloth `UD-Q4_K_XL` prepared assets for Qwen4-35B-A3B
   (`trunk40.gguf`, `expert-profile-40x256.bin`).
3. Build the Strata pack with Strata's own prep chain, producing the pack
   named **`qwen4-35b-a3b-custom-production-q4-k-m`**.
   **Do NOT use Strata's "compact" pack** — it is a different, lower-quality
   ~2.1-bit configuration with documented repetition problems. If the prep
   chain offers the compact pack as a shortcut, STOP and ask me.
4. Build the **MTP drafter** with Strata's own chain
   (`mtp_fetch.py` → `mtp_pack.py --experts q8_0` → `mtp_rt.py`), which
   takes only the `mtp.*` tensors from the official **Qwen/Qwen4-35B-A3B**
   repo at the pinned revision
   **`e45bb9529f2e6c3f4c2c91984926a3e1619f296d`**. Do not build it from a
   moving branch or a third-party re-upload. The fetch tool SHA-256-checks
   the tensors — if it reports a mismatch, STOP.

## Phase 3 — Apply the configuration

1. Install the recipe's `config/profile-tuned.json` as the serving
   profile, adjusting only the filesystem paths to where you placed the
   files in Phase 2. **Do not change values.** The load-bearing ones:
   `--expert-cache 5120`, `--prefill 8192`, `--kv int8`,
   `--kv-resident 8192`, `--max-context 131072`, `--pool-workers 4`,
   and the profile fields `qwen4_mtp_mode: "on"`, `qwen4_mtp_spec: 3`,
   `drafting: "off"`, `thinking: "off"`, vision with `gpu: false`.
   ⚠️ Two traps, both documented in `config/CONFIG-NOTES.md`: the
   profile's `args` array is what runs (ignore the stale `args_written`
   snapshot), and the vision reader path names the **0.1.74** engine
   directory — make sure it points at the real 0.1.74 component path.
2. Install `config/strata-on.sh` as the launcher. Set `<MODEL_HOST_IP>`
   to this host's LAN IP (or `127.0.0.1` if all clients are local — ask
   me if you're unsure which). The launcher serves with
   `--parallel 2 --offline` on port 8080.
3. If the machine is multi-socket, apply the NUMA pinning from Phase 0
   now (container cpuset or equivalent) and show me the evidence
   (effective cpuset + the process's memory locality once running).
4. First start: bring the server up on the **side port 18081** (same
   profile), not on 8080. Confirm `GET /health` returns ok with
   `"images": true`, `GET /v1/models` lists
   `qwen4-35b-a3b-custom-production-q4-k-m`, and `nvidia-smi` shows
   ~14.8 GB VRAM used (the adopted 5120 MiB expert-cache shape). Confirm the running engine binary path contains
   `0.1.74`. If any of these differ, STOP and show me.

## Phase 4 — Verification bench

Run the recipe's bench client against the side port:

```bash
python3 bench/bench.py --base-url http://127.0.0.1:18081/v1
python3 bench/bench.py --base-url http://127.0.0.1:18081/v1 --streams 2
```

Expected on a 4080 Super (see bench/BENCH.md for methodology):
- Solo chat decode in the **~130–160 tok/s** band (controlled-bench shape
  ~130–148; realistic long-prefix traffic up to ~157).
- Two-stream: roughly **45–60 tok/s per stream** (~104 tok/s aggregate measured live — below the solo rate; the slots timeshare one GPU).
- No `OVERFLOW` lines in the engine log during a long-context run.
- Greedy sanity: ask it the capital of France and a two-step discount
  problem ($80 jacket, 25% off, then 10% off → $54) — answers must be
  correct and coherent.

If decode is more than ~15% below the band, STOP and diagnose with me
(check in this order: engine really 0.1.74? expert-cache really 5120?
NUMA pinning actually applied? PCIe link width/generation from the
pre-flight? another process holding VRAM?) — do not tune values at random.

## Phase 5 — Cutover and rollback readiness

Only with my explicit go-ahead:

1. Stop the side-port instance and start via `strata-on.sh` on port 8080.
2. Re-run the Phase 4 checks against 8080, plus one streaming request and
   one tool-calling request.
3. Show me the rollback path and prove it's intact: the pre-change config
   backups from the ground rules, and (if this machine had a previous
   backend) its untouched launcher. Rollback = stop Strata, restore the
   recorded prior config, start the previous backend, verify `/health`.
4. Final report to me: versions in use (`strata --version`,
   `strata components engines`), VRAM idle, bench numbers vs the
   published band, where the backups live, and anything you had to deviate
   from in these instructions — or "no deviations."

## Standing warnings

- Strata does **not** enforce its API key: the endpoint answers with or
  without an `Authorization` header. Never bind it to a public interface
  or port-forward it. LAN or loopback only.
- Generation is not bit-exact vs llama.cpp. Different tokens on the same
  prompt across engines are expected, not a fault.
- Reasoning is off in this profile; per-request control is the API's
  `reasoning_effort` parameter.

# PROMPT ENDS
