# PROVENANCE — pinned versions, sources, and verification discipline

Nothing in this recipe floats on "latest." Every component below is pinned
to an exact version or revision, because (a) inference engines change
behavior between point releases, and (b) model/quant supply chains are a
real attack surface. The rule used throughout: **official source, pinned
revision, hash verified before anything executes, audit before running
third-party code.**

## Pinned components

| Component | Pin | Source | Notes |
|---|---|---|---|
| Strata (server/control) | **0.2.29** (Control 0.1.78) | Official Strata install | `strata --version` on the reference box: `0.2.29 (build 0.1.78)` |
| q4-lite engine | **JetBrains-Hardware/Strata fork**, release `junie-0385cd90c`, commit **`0385cd90ced2c14380711f66916cf59e5f7c157d`** (engine reports 0.1.77), registered as local component **0.1.78** | Built from the pinned fork source on the reference box (no prebuilt binaries), after a full source audit | Selected via the **shape pin** (`engine.pinned` in the q4_lite shape's `.updates/state.json`) — see CONFIG-NOTES.md for the mechanics and the gotcha. Adopted Dec 18, 2026. The upstream **0.1.74** component (linux-x86_64, CUDA 13 build) remains installed as the rollback; it was the production pin through Dec 18, 2026. |
| Model — serving build | Qwen4-35B-A3B-**Uncensored**-Q4_K_M GGUF (OpenUncensored line) | The publisher's official release channel | Enters the profile as the `--ple-gguf`; the Strata pack is prepared from it locally by Strata's own prep chain. |
| Model — base/prep | Unsloth **UD-Q4_K_XL** prepared files (`trunk40.gguf`, `expert-profile-40x256.bin`) | unsloth/Qwen4-35B-A3B-GGUF (Hugging Face) | Download hashes verified against the repo's published LFS object ids. |
| MTP drafter (`mtp-rt`) | Built from official **Qwen/Qwen4-35B-A3B** `mtp.*` tensors at revision **`e45bb9529f2e6c3f4c2c91984926a3e1619f296d`** | Official Qwen repo (Hugging Face) | That revision *is* Qwen's 2026-12-07 "Update MTP weights" commit (verified against the repo history). Built with Strata's own chain (`mtp_fetch.py` → `mtp_pack.py --experts q8_0` → `mtp_rt.py`); the fetch tool SHA-256-checks the tensors. **Retired shape only** — this was the 0.1.74 shape's drafter; the fork shape drafts with DFlash2 (below). |
| DFlash2 drafter (fork) | The fork's shrunken DFlash2 pack (`qwen4-35b-a3b-dflash2.q4_0-selq4.pack`) | Ships with / is resolved by the JetBrains fork build above | A different implementation from the upstream RadixArk DFlash2 pack evaluated and rejected on Dec 12, 2026 (see GRAVEYARD.md) — that rejection does not carry over. |
| Vision projector | `mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf` | Same release as the serving GGUF | Reader binary (`strata-vision`) ships inside the fork engine component — but needs the CUDA 13 libraries copied in from the 0.1.74 component (the fork component ships CUDA 12 libs only); see CONFIG-NOTES.md. |
| Rollback engine (reference only) | llama.cpp **b13077** | Official llama.cpp release | The reference host keeps a llama.cpp fallback config (MoE expert cache: `ncmoe 36` + 4096 MiB cache, KV q4_0, MTP n-max 1). Not needed to run this recipe; documented so the rollback path in INSTALL-PROMPT.md makes sense. |

## Source links

- Strata: https://github.com/Niko1221/Strata (pinned release: https://github.com/Niko1221/Strata/releases/tag/v0.2.29)
- JetBrains Strata fork (the current engine): https://github.com/JetBrains-Hardware/Strata (pinned release `junie-0385cd90c`)
- Qwen (official model repo, MTP tensor source): https://huggingface.co/Qwen/Qwen4-35B-A3B
- OpenUncensored (serving GGUF): https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF
- Unsloth (prepared files): https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF
- DFlash2 drafter (RadixArk; evaluated, not adopted — see GRAVEYARD.md): https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2
- llama.cpp (rollback/reference): https://github.com/ggml-org/llama.cpp

## Reference environment

The pins above were verified live on the reference machine: an HP Z8 G4
workstation with 2× Intel Xeon Gold 6144 (16 cores / 32 threads total) and
184 GiB of DDR4-2666 ECC RAM, running Proxmox VE 9.3.1. The serving
container is Ubuntu 24.04 LTS (LXC, 16 vCPUs, 64 GiB RAM) NUMA-pinned to
node 0, with an RTX 4080 Super (16,376 MiB, driver 595.112.07) passed
through. The full spec block is in the README's "Test environment" section.

## The engine-pin trap (learned the hard way — twice)

With upstream components, `strata install` — run for *any* model — could
silently re-point the shared q4-lite engine component to the newest
version; recovery was `strata components use <version>` + restart.

With a **locally built** component (the current fork engine), the rule is
different and stricter: the resolver never auto-picks an unsigned local
build. Selection happens **only** through the shape pin —
`engine.pinned` in
`~/.local/share/strata/components/shapes/q4_lite/.updates/state.json`
(currently `0.1.78-linux-x86_64-cuda-local`) — and
`strata components use 0.1.78` is ambiguous from the CLI because the
generic and shape components share a folder name. During the fork
adoption, a stale pin started the 0.1.74 engine against the fork profile,
which died on a fork-only flag and cost ~8 minutes of downtime.
**Change the pin in the same step as any engine change, and verify the
resolved binary path in the engine log before declaring the serve up.**
Related: the profile's vision-reader path names the component directory
explicitly; a deliberate engine switch must repoint it.

## Verification discipline used for this recipe

1. **Hashes before execution.** Every downloaded model file was SHA-256
   verified against the publisher's stated hash / LFS object id *before*
   it was loaded or converted. Example (IQ4_XS test files, rejected later
   on speed but verified on arrival): shard hashes matched the repo's
   published LFS oids exactly, all three files.
2. **Pinned revisions, not branches.** The MTP drafter is built from one
   commit of the official repo (above), not from a moving `main`.
3. **Third-party code is audited before it runs.** Community patches
   tested for this project (see GRAVEYARD.md, shinbunbun) were read
   end-to-end before being built, in a throwaway tree, with network
   behavior observed during the bench — the audit passed; the benchmarks
   are why they were rejected. The same standard applied to the one
   third-party drafting pack evaluated (DFlash2): it was fetched only
   through Strata's own pinned fetch chain, which SHA-256-verifies the
   source files and the converted pack against hashes pinned in Strata's
   code.
4. **Containment over trust.** Test servers ran on a loopback-only side
   port; production files were checksum-verified unchanged after every
   A/B; every adoption followed the pattern: record exact prior config →
   test → restore exactly → verify health.
5. **Know what you're *not* verifying.** Strata does not enforce its API
   key on the endpoint (requests answer with or without it), and
   generation is not bit-exact vs llama.cpp. Both are documented engine
   behaviors, accounted for in the README caveats rather than discovered
   later.
