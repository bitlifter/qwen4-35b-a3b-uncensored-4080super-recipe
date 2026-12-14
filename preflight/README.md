# Pre-flight check — read this first

`preflight.sh` answers one question before you change anything on your
machine: **will this hardware run the recipe, and if not, what exactly will
hurt?**

It is **strictly read-only**. It runs `nvidia-smi`, reads `/proc`, `/sys`,
`/etc/os-release`, and checks free disk with `df`. It installs nothing,
writes nothing, and starts nothing.

```bash
./preflight.sh
echo $?   # 0 = no hard blockers, 1 = at least one FAIL
```

## What it checks

| Check | PASS | WARN | FAIL |
|---|---|---|---|
| GPU present + VRAM | RTX 4080 Super, 16 GB | Other 16 GB Ada (SM89) card, or 16 GB on another architecture | No NVIDIA GPU, or <16 GB |
| Host RAM | 64 GB class (≥60 GiB visible) | 32–64 GB | <32 GB |
| NUMA topology | Single node (nothing to do) | Multi-socket — prints which node the GPU is on and tells you to pin the server to it | — |
| PCIe link to GPU | ≥ x8 and ≥ Gen3 | Below x8 Gen3 (expert streaming rides this link) | — |
| Free disk | ≥150 GB | 80–150 GB | <80 GB |
| OS | Ubuntu 22.04 / 24.04 | Anything else | — |
| CPU | Informational (model, cores, AVX flags) | — | — |

## How to read the result

- **FAIL** = a hard blocker. The recipe as published will not work; fix the
  item (or consciously choose a different configuration, e.g. the 12 GB
  compact pack — a different, lower-quality recipe, not this one).
- **WARN** = it will run, but expect less than the published numbers, for the
  stated reason. The most common real-world warning is the NUMA one: on a
  dual-socket machine, an unpinned server streams experts across the socket
  interconnect and silently loses speed. The script tells you which node the
  GPU lives on so you can pin correctly (cpuset for both CPUs *and* memory).
- The GPU's NUMA node and PCIe state are read from sysfs; if the script
  can't determine them it says so and tells you the manual command
  (`nvidia-smi topo -m`) instead of guessing.

If you're deploying with an AI agent, [../INSTALL-PROMPT.md](../INSTALL-PROMPT.md)
already instructs the agent to run this first and stop if anything FAILs.
