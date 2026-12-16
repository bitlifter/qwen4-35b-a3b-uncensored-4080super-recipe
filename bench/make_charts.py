#!/usr/bin/env python3
"""make_charts.py — regenerate the benchmark charts in bench/charts/.

Stdlib + matplotlib only. Every number plotted comes from the DATA section
below, which is transcribed from the dated bench reports listed in each
entry's source note (audit reports of Dec 15, 2026, and the Dec 12 depth
tests as consolidated in BENCH.md). If a number here disagrees with a
report, the report wins — fix the DATA entry.

    python3 make_charts.py            # writes charts/*.png (200 dpi)

5120 expert-cache arm: results landed Dec 15, 2026 (second window in
expert-cache-ab-20261215.md) and 5120 was ADOPTED as production. Its
A/B figures (chart 1) are plotted from its own session, against its own
same-session 3100 baseline (133.4 chat / 136.7 @74K / 133.7 @128K /
111.6 two-stream), NOT against the 6144 session's baseline.

Chart 2 is the four-point expert-cache curve (3100/4096/5120/6144) from
the later same-day back-to-back session (expert-cache-3way-20261215.md):
one protocol, three restarts per arm. It supersedes the earlier
two-session A/B bar chart, including that chart's superseded
cross-session footnote — under one protocol the 5120 peaks repeat in
every cycle.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charts")

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "axes.edgecolor": "#444444",
    "axes.labelcolor": "#111111",
    "text.color": "#111111",
    "xtick.color": "#333333",
    "ytick.color": "#333333",
    "axes.grid": True,
    "grid.color": "#dddddd",
    "grid.linewidth": 0.6,
    "font.size": 10,
})

CARD_CAPACITY_MIB = 16376  # RTX 4080 Super 16 GB, as reported by nvidia-smi

# ============================================================================
# DATA — transcribed from the source reports. (depth_tokens, decode_tok_s,
# plus_minus_or_None)
# ============================================================================

# --- Decode vs depth, production shape (--parallel 2, expert-cache 3100) ---
# Source: bench-128k-20261215.md (128K run + comparison figures it cites
# from the Dec 12 live bench) and BENCH.md Method 1 reference points.
DECODE_PROD_LIVE = [          # Method 2 — live production
    (15_000, 157.2, 9.3),     # Dec 12 live bench, ~15K prefix
    (74_200, 135.0, None),    # Dec 12 live bench, ~74.2K ("~135" in report)
    (128_400, 131.8, 3.8),    # Dec 15: follow-ups at 127,799–128,953 prompt tok
]
DECODE_PROD_CONTROLLED = [    # Method 1 — controlled A/B, follow-ups at depth
    (45_000, 138.4, None),
    (69_000, 131.2, None),
    (91_000, 127.9, None),
]

# --- Decode vs depth, --parallel 1 oversized-window tests (cache 3100) ---
# Source: bench-256k-512k-20261215.md, Arms A/B/C.
DECODE_PARALLEL1_DEEP = [
    (256_800, 120.0, 6.6),    # prompt 256,217–257,371, 262,144 window
    (512_700, 108.8, 3.8),    # prompt 512,118–513,272, 524,288 window
    (2_050_700, 66.8, 6.6),   # prompt 2,050,168–2,051,320, 2,097,152 window
]

# --- Expert-cache A/B, same session / same harness, --parallel 2, 131K ---
# Source: expert-cache-ab-20261215.md. Chat prefix 5,128 tokens; depth runs
# at ~74K and ~127.5K. Chat and two-stream figures carry no +/- in the
# report (single means); depth figures do.
EXPERT_CACHE_3100 = {
    "chat": (5_128, 126.9, None),
    "74k": (74_000, 117.7, 16.8),
    "128k": (127_500, 122.9, 4.9),
    "two_stream_agg": 93.8,   # 47.1 + 46.7
}
EXPERT_CACHE_6144 = {
    "chat": (5_128, 170.7, None),
    "74k": (74_000, 156.8, 9.7),
    "128k": (127_500, 149.3, 9.4),
    "two_stream_agg": 142.7,  # 78.3 + 64.4
}
# 5120 arm — measured Dec 15, 2026 (second window, expert-cache-ab
# report follow-up section); ADOPTED as production. Own-session 3100
# baseline: chat 133.4, @74K 136.7 ± 3.9, @128K 133.7 ± 5.2, two-stream
# 111.6 (51.5 + 60.1). Deltas vs that baseline: +21.9% / +15.1% /
# +14.6% / +23.7%.
EXPERT_CACHE_5120 = {
    "chat": (5_128, 162.6, None),
    "74k": (74_000, 157.3, 8.9),
    "128k": (127_500, 153.2, 10.6),
    "two_stream_agg": 138.0,  # 61.0 + 77.0
}

# --- Expert-cache curve, one protocol, 3 restarts/arm (chart 2) ---
# Source: expert-cache-3way-20261215.md Part A (means as published;
# per-cycle values in bench/results-expert-cache-curve-20261215.json).
# Arms ascending; each cycle: cold-engine / warm-prefix / fresh-prompt
# TTFT probes (~5.1K-token prompts), then warm battery. Footnoted means
# exclude one transient sample (6144 cycle 2; replacement cycle run).
# Two-stream at 6144 is bimodal (~164 vs ~137 clusters) and is NOT
# plotted as a mean anywhere.
CURVE_CACHE_MIB = [3100, 4096, 5120, 6144]
CURVE_DECODE = {  # tok/s, means of 3 cycles
    "warm_prefix": [161, 194, 216, 184],   # peaks at 5120
    "at_74k":      [134, 144, 160, 154],   # peaks at 5120
    "at_128k":     [138, 147, 154, 157],
    "cold_engine": [114, 112, 139, 144],
}
CURVE_TTFT = {  # seconds, means of 3 cycles (6144 warm excl. transient)
    "cold_engine": [2.392, 2.143, 1.896, 1.811],
    "fresh_prompt": [2.381, 2.135, 1.882, 1.794],
    "warm_prefix": [0.108, 0.102, 0.096, 0.096],
}

# --- Context-window load steps (--parallel 1) ---
# Source: bench-256k-512k-20261215.md Arm C table + Arms A/B idle VRAM.
# (window_tokens, idle_vram_mib_or_None, host_ram_avail_gib_or_None, loaded)
# 131K row is production --parallel 2 idle (11,014 MiB, bench-128k report);
# 256K/512K RAM figures are "at bench start" from Arms A/B.
WINDOW_STEPS = [
    (131_072,   11_014, None, True),
    (262_144,   10_404, 37.25, True),
    (524_288,   10_802, 34.37, True),
    (786_432,   11_196, 31.0, True),
    (1_048_576, 11_598, 28.0, True),
    (1_572_864, 12_396, 22.0, True),
    (2_097_152, 13_186, 17.5, True),   # report: ~17–18 GiB
    (4_194_304, None,   None, False),  # FAILS: guest 64 GiB RAM cap at init
]

# --- Prefill rate, start vs end of staged fills ---
# Source: bench-128k-20261215.md (stage-1 engine prefill 3,065.6 tok/s over
# a fresh 117,738-token fill — a single-stage rate, plotted as one point)
# and bench-256k-512k-20261215.md (per-stage engine prefill series; first
# and last stage rates used here), plus prefill-1m-fill-20261216.md
# (Dec 16, 2026 follow-up run at the same expert-cache 3100 config: the
# staged 1M fill the Dec 15 session skipped).
# (fill_depth_tokens, start_tok_s, end_tok_s_or_None, label)
PREFILL_FILLS = [
    (117_738,   3065.6, None,   "~128K fill (fresh, single stage)"),
    (256_181,   3129.8, 2555.9, "256K fill (5 stages)"),
    (512_082,   3085.6, 2099.5, "512K fill (9 stages)"),
    (1_044_272, 2992.3, 1340.2, "1M fill (18 stages)"),
    (2_050_132, 2815.0, 752.5,  "2M fill (36 stages)"),
]

DEPTH_TICKS = [5_000, 15_000, 45_000, 74_000, 128_000, 256_000, 512_000,
               1_000_000, 2_097_152, 4_194_304]
DEPTH_TICK_LABELS = ["5K", "15K", "45K", "74K", "128K", "256K", "512K",
                     "1M", "2M", "4M"]


def _depth_axis(ax):
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(FixedLocator(DEPTH_TICKS))
    ax.xaxis.set_major_formatter(FuncFormatter(
        lambda v, _pos: dict(zip(DEPTH_TICKS, DEPTH_TICK_LABELS)).get(v, "")))
    ax.xaxis.set_minor_locator(FixedLocator([]))


def _series(ax, points, **kw):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    errs = [p[2] if p[2] is not None else 0 for p in points]
    ax.errorbar(xs, ys, yerr=errs, capsize=3, **kw)


# ============================================================================
# Chart 1 — decode vs depth
# ============================================================================

def chart_decode_vs_depth():
    fig, ax = plt.subplots(figsize=(9.5, 5.6), dpi=200)
    _series(ax, DECODE_PROD_LIVE, marker="o", ms=6, lw=1.6, color="#1f77b4",
            label="Production (parallel 2, cache 3100) — live, Method 2")
    _series(ax, DECODE_PROD_CONTROLLED, marker="s", ms=5.5, lw=1.4,
            color="#4ea3d8", label="Production (parallel 2, cache 3100) — controlled, Method 1")
    _series(ax, DECODE_PARALLEL1_DEEP, marker="^", ms=6.5, lw=1.6,
            color="#d62728",
            label="Parallel 1, oversized test windows (cache 3100) — maintenance window")
    ec_base = [EXPERT_CACHE_3100[k] for k in ("chat", "74k", "128k")]
    ec_big = [EXPERT_CACHE_6144[k] for k in ("chat", "74k", "128k")]
    ec_5120 = [EXPERT_CACHE_5120[k] for k in ("chat", "74k", "128k")]
    _series(ax, ec_base, marker="D", ms=5, lw=1.2, color="#7f7f7f",
            label="Expert-cache A/B baseline 3100 (6144 session)")
    _series(ax, ec_big, marker="D", ms=5.5, lw=1.6, color="#2ca02c",
            label="Expert-cache 6144 (test — NOT adopted)")
    _series(ax, ec_5120, marker="D", ms=5.5, lw=1.6, color="#9467bd",
            label="Expert-cache 5120 (own session — ADOPTED as production)")
    _depth_axis(ax)
    ax.set_xlim(3_500, 3_200_000)
    ax.set_ylim(40, 200)
    ax.set_xlabel("Context depth (prompt tokens, log scale)")
    ax.set_ylabel("Decode speed (tokens / second)")
    ax.set_title("Qwen4-35B-A3B-Uncensored (Q4_K_M) on one RTX 4080 Super —\n"
                 "decode speed vs context depth (Strata, temp 0)")
    ax.legend(loc="lower left", fontsize=8, framealpha=0.95)
    fig.text(0.01, 0.005,
             "Sources: bench reports Dec 12–15, 2026 (see BENCH.md). Error bars = ±1 SD where the report gives one.\n"
             "Methods differ between series and are not directly comparable cell-to-cell; the 3100/6144 expert-cache pair is same-session/same-harness, 5120 is its own session.",
             fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(os.path.join(OUT, "decode-vs-depth.png"))
    plt.close(fig)


# ============================================================================
# Chart 2 — expert-cache curve (four arms, one protocol): decode + TTFT
# ============================================================================

def chart_expert_cache_ab():
    """Four-point curve, Dec 15, 2026 back-to-back session.

    Filename kept as expert-cache-ab.png so existing references in
    BENCH.md / blog/part-2.md keep resolving; content is now the curve,
    not the superseded two-session A/B bars.
    """
    x = CURVE_CACHE_MIB
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(10.0, 5.9), dpi=200)

    decode_series = [
        ("warm_prefix", "Warm-prefix decode", "#9467bd", "o", 1.9),
        ("at_74k", "Decode @ ~74K", "#1f77b4", "s", 1.6),
        ("at_128k", "Decode @ ~128K", "#2ca02c", "^", 1.6),
        ("cold_engine", "Cold-engine decode", "#7f7f7f", "D", 1.4),
    ]
    # label offsets (points) per series to keep close values legible
    offsets = {"warm_prefix": (0, 8), "at_74k": (-14, 7),
               "at_128k": (14, -14), "cold_engine": (0, -15)}
    for key, label, color, marker, lw in decode_series:
        ys = CURVE_DECODE[key]
        ax.plot(x, ys, marker=marker, ms=6, lw=lw, color=color, label=label)
        for xi, yi in zip(x, ys):
            ax.annotate(f"{yi}", (xi, yi), textcoords="offset points",
                        xytext=offsets[key], ha="center", fontsize=8.5,
                        color=color, fontweight="bold")
    ax.axvline(5120, color="#9467bd", lw=1.0, ls="--", alpha=0.6)
    ax.annotate("5120 ADOPTED\n(production)", (5120, 232),
                ha="center", fontsize=8, color="#6a3d9a", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{v:,}" for v in x])
    ax.set_xlim(2750, 6500)
    ax.set_ylim(90, 245)
    ax.set_xlabel("Expert cache (MiB)")
    ax.set_ylabel("Decode speed (tokens / second)")
    ax.set_title("Decode vs cache size\n(warm-prefix & ~74K peak at 5120)")
    ax.legend(loc="lower right", fontsize=8.5, framealpha=0.95)

    ttft_series = [
        ("cold_engine", "Cold-engine TTFT", "#d62728", "o"),
        ("fresh_prompt", "Fresh-prompt TTFT", "#ff7f0e", "s"),
        ("warm_prefix", "Warm-prefix TTFT", "#1f77b4", "^"),
    ]
    ttft_offsets = {"cold_engine": (0, 8), "fresh_prompt": (0, -15),
                    "warm_prefix": (0, 8)}
    for key, label, color, marker in ttft_series:
        ys = CURVE_TTFT[key]
        ax2.plot(x, ys, marker=marker, ms=6, lw=1.7, color=color,
                 label=label)
        for xi, yi in zip(x, ys):
            ax2.annotate(f"{yi:.3f}",
                         (xi, yi), textcoords="offset points",
                         xytext=ttft_offsets[key], ha="center",
                         fontsize=8.5, color=color, fontweight="bold")
    ax2.axvline(5120, color="#9467bd", lw=1.0, ls="--", alpha=0.6)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{v:,}" for v in x])
    ax2.set_xlim(2750, 6500)
    ax2.set_ylim(0, 2.75)
    ax2.set_xlabel("Expert cache (MiB)")
    ax2.set_ylabel("Time to first token (seconds)")
    ax2.set_title("TTFT vs cache size (~5.1K-token prompts)\n"
                  "(cold \u2248 fresh: cold-start cost is prefill)")
    ax2.legend(loc="upper right", fontsize=8.5, framealpha=0.95)

    fig.suptitle("Expert-cache curve: 3100 \u2192 4096 \u2192 5120 \u2192 6144 MiB "
                 "(one protocol, 3 restarts per arm)\n"
                 "Qwen4-35B-A3B-Uncensored, parallel 2, 131K slots, temp 0 "
                 "\u2014 Dec 15, 2026", fontsize=11.5)
    fig.text(0.5, 0.005,
             "Means of 3 cycles/arm (6144 warm TTFT excludes one transient sample; replacement cycle run \u2014 see BENCH.md).\n"
             "5120 ADOPTED: dual-128K-fill peak 14,942 MiB, 1,434 MiB headroom. 6144 not adopted: peak 15,642 MiB, 734 MiB headroom,\n"
             "below the pre-set \u22651 GiB margin \u2014 and its two-stream aggregate is bimodal (~164 vs ~137 tok/s clusters, no mean\n"
             "published; not plotted). Warm-prefix TTFT ~0.10 s at every size. Source: expert-cache curve session, Dec 15, 2026 (BENCH.md).",
             ha="center", fontsize=8, color="#555555")
    fig.tight_layout(rect=(0, 0.11, 1, 0.92))
    fig.savefig(os.path.join(OUT, "expert-cache-ab.png"))
    plt.close(fig)


# ============================================================================
# Chart 3 — context-window ceiling
# ============================================================================

def chart_context_ceiling():
    ok = [s for s in WINDOW_STEPS if s[3]]
    fail = [s for s in WINDOW_STEPS if not s[3]][0]
    xs = [s[0] for s in ok]
    vram = [s[1] for s in ok]

    fig, ax = plt.subplots(figsize=(9.5, 5.6), dpi=200)
    ax.plot(xs, vram, marker="o", ms=6, lw=1.8, color="#1f77b4",
            label="Idle VRAM at load (MiB)")
    ax.axhline(CARD_CAPACITY_MIB, color="#d62728", lw=1.4, ls="--",
               label=f"Card capacity: {CARD_CAPACITY_MIB:,} MiB")
    # 4M never loaded — no VRAM was measured. Dashed grey guide to an X so
    # the failure is visible without implying a data point.
    ax.plot([xs[-1], fail[0]], [vram[-1], vram[-1] + 500], color="#999999",
            lw=1.0, ls=":")
    ax.plot([fail[0]], [vram[-1] + 500], marker="X", ms=15, color="#d62728",
            ls="none", label="4M window: FAILS at init")
    ax.annotate("4M FAILS — guest 64 GiB RAM cap\nhit during engine init "
                "(not VRAM)", (fail[0], vram[-1] + 500),
                textcoords="offset points", xytext=(-168, 6), fontsize=9,
                color="#d62728", fontweight="bold")
    for x, y in zip(xs, vram):
        ax.annotate(f"{y:,}", (x, y), textcoords="offset points",
                    xytext=(0, 7), ha="center", fontsize=8)

    ram = [(s[0], s[2]) for s in ok if s[2] is not None]
    ax2 = ax.twinx()
    ax2.plot([r[0] for r in ram], [r[1] for r in ram], marker="s", ms=5,
             lw=1.4, color="#ff7f0e", label="Host RAM available (GiB)")
    ax2.set_ylabel("Host RAM available at idle / bench start (GiB)",
                   color="#cc6500")
    ax2.tick_params(axis="y", labelcolor="#cc6500")
    ax2.set_ylim(0, 45)
    ax2.grid(False)

    _depth_axis(ax)
    ax.set_xlim(90_000, 6_300_000)
    ax.set_ylim(8_000, 18_500)
    ax.set_xlabel("Configured context window (tokens per slot, log scale)")
    ax.set_ylabel("Idle VRAM (MiB)")
    ax.set_title("How large a context window loads on this host? (parallel 1 load steps)\n"
                 "Qwen4-35B-A3B-Uncensored on one RTX 4080 Super — Dec 15, 2026")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8.5)
    fig.text(0.01, 0.005,
             "Source: bench-256k-512k-20261215.md (Arm C load steps; 256K/512K idle VRAM and RAM from Arms A/B;\n"
             "131K point is production parallel-2 idle). Pool cost ≈ +400 MiB VRAM and −3 GiB RAM per +256K of window.",
             fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(os.path.join(OUT, "context-ceiling.png"))
    plt.close(fig)


# ============================================================================
# Chart 4 — prefill decay across staged fills
# ============================================================================

def _round_half_up(v):
    import decimal
    return int(decimal.Decimal(str(v)).quantize(
        decimal.Decimal("1"), rounding=decimal.ROUND_HALF_UP))


def chart_prefill_vs_depth():
    fig, ax = plt.subplots(figsize=(9.0, 5.4), dpi=200)
    colors = ["#1f77b4", "#2ca02c", "#ff7f0e", "#d62728", "#9467bd"]
    for (depth, start, end, label), c in zip(PREFILL_FILLS, colors):
        if end is None:
            ax.plot([depth], [start], marker="o", ms=7, color=c,
                    label=f"{label}: {_round_half_up(start):,} tok/s")
            ax.annotate(f"{_round_half_up(start):,}", (depth, start),
                        textcoords="offset points", xytext=(0, 8),
                        ha="center", fontsize=8.5, color=c)
        else:
            ax.annotate("", xy=(depth, end), xytext=(depth, start),
                        arrowprops=dict(arrowstyle="->", color=c, lw=1.8))
            ax.plot([depth], [start], marker="o", ms=7, color=c)
            ax.plot([depth], [end], marker="v", ms=7, color=c)
            ax.annotate(f"start {_round_half_up(start):,}", (depth, start),
                        textcoords="offset points", xytext=(0, 8),
                        ha="center", fontsize=8.5, color=c)
            ax.annotate(f"end {_round_half_up(end):,}", (depth, end),
                        textcoords="offset points", xytext=(0, -15),
                        ha="center", fontsize=8.5, color=c)
            ax.plot([], [], color=c, lw=1.8,
                    label=f"{label}: {_round_half_up(start):,} → {_round_half_up(end):,} tok/s")
    ax.set_xscale("log")
    ax.xaxis.set_major_locator(FixedLocator(
        [117_738, 256_181, 512_082, 1_044_272, 2_050_132]))
    ax.xaxis.set_major_formatter(FuncFormatter(
        lambda v, _pos: {117_738: "~128K", 256_181: "256K", 512_082: "512K",
                         1_044_272: "~1.04M",
                         2_050_132: "~2.05M"}.get(int(v), "")))
    ax.xaxis.set_minor_locator(FixedLocator([]))
    ax.set_xlim(70_000, 3_400_000)
    ax.set_ylim(400, 3_600)
    ax.set_xlabel("Fill depth reached (tokens, log scale)")
    ax.set_ylabel("Engine prefill rate (tokens / second)")
    ax.set_title("Prefill rate decays as the fill deepens\n"
                 "First-stage vs last-stage engine prefill, staged fills — Dec 15–16, 2026")
    ax.legend(loc="lower left", fontsize=8.5)
    fig.text(0.01, 0.005,
             "Sources: bench-128k-20261215.md; bench-256k-512k-20261215.md; prefill-1m-fill-20261216.md (1M fill). Prefill is the one expensive operation at depth:\n"
             "a fresh ~118K prompt took ~39 s to first token, while follow-ups at depth answer in ~0.4–1.8 s via prefix reuse.",
             fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(os.path.join(OUT, "prefill-vs-depth.png"))
    plt.close(fig)


# ============================================================================
# Chart 5 — theoretical peak memory bandwidth (host architecture)
# ============================================================================
# Channel math, NOT measurements: peak = channels x 8 bytes x MT/s.
# DDR4-2666 = 21.3 GB/s per channel; the Xeon Gold 6144 (Skylake-SP)
# carries 6 channels per socket, 12 across this dual-socket host
# (README "Test environment": 23x 8 GiB DDR4-2666 ECC RDIMMs, one of
# 24 slots unpopulated — on the GPU's socket, where every one of the
# six channels still carries a DIMM). DDR5-5600 = 44.8 GB/s per
# channel, DDR5-6000 = 48.0; a modern desktop runs 2 channels.
# (label, theoretical peak GB/s, color) — in display order, top first.
RAM_BANDWIDTH_BARS = [
    ("This host — GPU's socket (6 ch × DDR4-2666)", 128, "#9467bd"),
    ("This host — both sockets (12 ch × DDR4-2666)", 256, "#4ea3d8"),
    ("Modern desktop (2 ch × DDR5-6000)", 96, "#7f7f7f"),
    ("Modern desktop (2 ch × DDR5-5600)", 90, "#999999"),
]


def chart_ram_bandwidth():
    labels = [b[0] for b in RAM_BANDWIDTH_BARS][::-1]
    values = [b[1] for b in RAM_BANDWIDTH_BARS][::-1]
    colors = [b[2] for b in RAM_BANDWIDTH_BARS][::-1]
    fig, ax = plt.subplots(figsize=(9.0, 4.0), dpi=200)
    ax.barh(labels, values, color=colors, height=0.62)
    for i, v in enumerate(values):
        ax.annotate(f"≈{v} GB/s", (v, i), textcoords="offset points",
                    xytext=(6, 0), va="center", fontsize=10,
                    fontweight="bold")
    ax.set_xlim(0, 315)
    ax.set_xlabel("Theoretical peak memory bandwidth (GB/s)")
    fig.suptitle("Why a 2017 workstation still feeds the GPU: channels beat clock speed\n"
                 "Theoretical peak bandwidth: many-channel DDR4 vs two-channel desktop DDR5",
                 fontsize=11)
    ax.yaxis.grid(False)
    fig.text(0.01, 0.005,
             "Theoretical peaks only: channels × per-channel rate (8 bytes × MT/s) — DDR4-2666 ≈ 21.3 GB/s per channel;\n"
             "DDR5-5600/6000 ≈ 44.8/48.0 GB/s per channel. Not measured bandwidth. The engine is NUMA-pinned to the GPU's\n"
             "socket, so that socket's ≈128 GB/s is the feed rate behind the expert streaming in the Part 2 article.",
             fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.11, 1, 0.90))
    fig.savefig(os.path.join(OUT, "ram-bandwidth.png"))
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    chart_decode_vs_depth()
    chart_expert_cache_ab()
    chart_context_ceiling()
    chart_prefill_vs_depth()
    chart_ram_bandwidth()
    print("wrote:", ", ".join(sorted(os.listdir(OUT))))
