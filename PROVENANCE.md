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
| q4-lite engine | **0.1.74** (linux-x86_64, CUDA 13 build) | Official Strata component | Pin with `strata components use 0.1.74`, verify with `strata components engines` ("in use"). 0.1.77 exists and is performance-neutral (see GRAVEYARD.md) but is **not** the pin. |
| Model — serving build | Qwen4-35B-A3B-**Uncensored**-Q4_K_M GGUF (OpenUncensored line) | The publisher's official release channel | Enters the profile as the `--ple-gguf`; the Strata pack is prepared from it locally by Strata's own prep chain. |
| Model — base/prep | Unsloth **UD-Q4_K_XL** prepared files (`trunk40.gguf`, `expert-profile-40x256.bin`) | unsloth/Qwen4-35B-A3B-GGUF (Hugging Face) | Download hashes verified against the repo's published LFS object ids. |
| MTP drafter (`mtp-rt`) | Built from official **Qwen/Qwen4-35B-A3B** `mtp.*` tensors at revision **`e45bb9529f2e6c3f4c2c91984926a3e1619f296d`** | Official Qwen repo (Hugging Face) | That revision *is* Qwen's 2026-12-07 "Update MTP weights" commit (verified against the repo history). Built with Strata's own chain (`mtp_fetch.py` → `mtp_pack.py --experts q8_0` → `mtp_rt.py`); the fetch tool SHA-256-checks the tensors. `strata drafting refresh --check` reports the installed drafter current. |
| Vision projector | `mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf` | Same release as the serving GGUF | Reader binary (`strata-vision`) ships inside the pinned 0.1.74 engine component — nothing extra to fetch. |
| Rollback engine (reference only) | llama.cpp **b13077** | Official llama.cpp release | The reference host keeps a llama.cpp fallback config (MoE expert cache: `ncmoe 36` + 4096 MiB cache, KV q4_0, MTP n-max 1). Not needed to run this recipe; documented so the rollback path in INSTALL-PROMPT.md makes sense. |

## Source links

- Strata: https://github.com/Niko1221/Strata (pinned release: https://github.com/Niko1221/Strata/releases/tag/v0.2.29)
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

## The engine-pin trap (learned the hard way)

`strata install` — run for *any* model — can silently re-point the shared
q4-lite engine component to the newest version. This happened on the
reference machine during an unrelated model test: production briefly came
up on 0.1.77. Recovery was `strata components use 0.1.74` + restart.
**After any `strata install`, run `strata components engines` and confirm
0.1.74 is "in use" before serving.** Related: the profile's vision-reader
path names the 0.1.74 component directory explicitly; a deliberate engine
switch must repoint it.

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
