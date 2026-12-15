#!/usr/bin/env python3
"""bench128k.py - the 128K-context bench behind BENCH.md's Dec 15, 2026 run.

Runs against a live Strata server (default 127.0.0.1:8080 - set HOST/PORT
below to your server). Methodology mirrors the Dec 12 depth tests in
BENCH.md: temp 0, streamed chat completions, usage fields for token counts,
decode = completion_tokens / (total - TTFT). Builds one conversation in two
stages to ~127.5K tokens total context, then runs 5 follow-ups of 256
max_tokens at depth. It also parses the engine and serve logs (paths below;
adjust to your install, or leave them unset if the files do not exist) for
per-generation prefill/decode rates, KV-streaming hit rates and OVERFLOW
flags, and writes the raw results as JSON. Load only - it changes no server
configuration. Published version is lightly sanitized relative to the run
version (loopback default host, results written to the current directory);
the measurement logic is unchanged."""
import http.client, json, sys, time, statistics, re

HOST = "127.0.0.1"; PORT = 8080
ENGINE_LOG = "/root/strata-test/logs/engine-tuned.log"
SERVE_LOG = "/root/qwen4/strata-server.log"
OUT = "results-128k.json"
MODEL = "qwen4-35b-a3b-custom-production-q4-k-m"
TARGET_CTX = 127500

PARAS = [
 "The city water department published its annual report on Tuesday, noting that reservoir levels across the northern district had recovered to eighty percent of capacity after two wet winters. Engineers credited a series of small upgrades to the treatment plants, including new sediment filters and a revised schedule for flushing the oldest mains in the downtown grid. The report also flagged three neighborhoods where pipe corrosion remains above the target threshold, and it proposed a five year replacement program funded partly by state grants and partly by a modest rise in the service charge that households pay each quarter.",
 "Freight rail operators in the region have begun testing longer trains on the coastal route, hoping to cut the number of daily movements while keeping the same total tonnage. The trial, which runs through the end of the season, uses distributed power units in the middle of each consist so that braking forces stay within the limits set for the older bridges. Local councils along the line have asked for noise measurements at three level crossings, and the operator has agreed to publish the readings each month until the trial ends and a decision is made about making the change permanent.",
 "A cooperative of small farms in the valley has pooled its money to buy a shared grain dryer, ending years of dependence on a commercial facility forty miles away. The machine, installed in a converted barn near the river road, can handle the harvest of all fourteen member farms if the work is staggered across six weeks. The cooperative's treasurer said the loan will be repaid from a per bushel fee, and that the group has already set aside a maintenance fund so that a breakdown in the middle of harvest does not leave members worse off than before.",
 "The university library announced that its reading rooms will stay open around the clock during the examination period, a change students had requested for several years. To staff the longer hours, the library is hiring twenty part time assistants and moving some of its group study rooms to a booking system that releases unused reservations after fifteen minutes. The announcement also confirmed that the special collections reading room will keep its normal hours, since the oldest manuscripts cannot be left under unsupervised lighting for long stretches at a time.",
 "Coastal engineers have finished the first stage of the harbor wall repairs, two weeks ahead of the schedule drawn up after the winter storms. The work involved replacing forty one concrete sections and driving new steel piles behind the oldest part of the wall, where surveys had found voids in the fill. Ferry services, which were moved to the eastern pier during the repairs, will return to their usual berths next week, and the harbor master expects the second stage, covering the southern arm, to begin after the summer season ends.",
 "The regional orchestra will perform three open air concerts in the park this summer, its first such series since the pavilion was rebuilt. The program mixes standard repertoire with two new commissions from local composers, and the final concert will end with a fireworks display if the weather permits. Ticket prices are being held at last year's level, with free entry for children under twelve, because the council's arts grant covers the difference. Rehearsals move to the pavilion next month so the players can adjust to the outdoor acoustics.",
 "Meteorologists say the slow moving weather system over the plains is likely to bring steady rain rather than the severe storms that were feared earlier in the week. Rainfall totals of one to two inches are expected across the basin, which farmers generally welcome at this stage of the growing season, though low lying fields near the creek may see standing water for a day or two. The weather service has kept a flood watch in place for the smaller tributaries and will update its forecast again early tomorrow morning.",
 "A new workshop on the edge of town is teaching traditional boat building to teenagers, using a half finished skiff as the class project. The instructors, both retired shipwrights, say the point is less the finished boat than the habits the work teaches: measuring twice, keeping tools sharp, and planning a job before touching the wood. The program is free for participants, funded by a maritime heritage charity, and the first group of students will launch their boat at the harbor festival in September if the varnish cures in time.",
]

def filler(target_tokens, offset=0):
    words_target = int(target_tokens / 0.72)
    out, i, wc = [], offset, 0
    while wc < words_target:
        p = PARAS[i % len(PARAS)]
        out.append(p); wc += len(p.split()); i += 1
    return "\n\n".join(out)

def chat_stream(messages, max_tokens):
    body = {"model": MODEL, "messages": messages, "temperature": 0,
            "max_tokens": max_tokens, "stream": True,
            "stream_options": {"include_usage": True}}
    conn = http.client.HTTPConnection(HOST, PORT, timeout=1800)
    t0 = time.time()
    conn.request("POST", "/v1/chat/completions", json.dumps(body),
                 {"Content-Type": "application/json"})
    resp = conn.getresponse()
    if resp.status != 200:
        raw = resp.read().decode("utf-8", "replace")
        conn.close()
        raise RuntimeError(f"HTTP {resp.status}: {raw[:400]}")
    ttft = None; text = []; usage = None; finish = None
    while True:
        line = resp.readline()
        if not line:
            break
        line = line.strip()
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            break
        try:
            obj = json.loads(data)
        except Exception:
            continue
        if obj.get("usage"):
            usage = obj["usage"]
        for ch in obj.get("choices") or []:
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
            piece = (ch.get("delta") or {}).get("content") or ""
            if piece:
                if ttft is None:
                    ttft = time.time() - t0
                text.append(piece)
    t1 = time.time()
    conn.close()
    ct = (usage or {}).get("completion_tokens") or 0
    pt = (usage or {}).get("prompt_tokens")
    dec = ct / (t1 - t0 - (ttft or 0)) if ttft and t1 - t0 - ttft > 0 else 0.0
    return {"ttft_s": ttft, "total_s": t1 - t0, "completion_tokens": ct,
            "prompt_tokens": pt, "decode_tok_s": dec, "finish_reason": finish,
            "text": "".join(text)}

def log_mark(path):
    try:
        with open(path, "rb") as f:
            return len(f.read())
    except OSError:
        return 0

GEN_RE = re.compile(r"prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\), drafts accepted (\d+) of (\d+)")
KV_RE = re.compile(r"KV streaming: ([\d.]+)% of (\d+) block reads hit VRAM, ([\d.]+) MiB read from RAM( - OVERFLOW.*)?")
ERR_RE = re.compile(r"error|out of memory|oom|abort|panic|non-finite|\bnan\b", re.I)

def log_stats(path, since):
    gens, kvs, errs = [], [], []
    try:
        with open(path, "r", errors="replace") as f:
            f.seek(since)
            for ln in f:
                m = GEN_RE.search(ln)
                if m:
                    gens.append({"prompt_tokens": int(m.group(1)), "reused": int(m.group(2)),
                                 "read": int(m.group(3)), "prefill_ms": int(m.group(4)),
                                 "prefill_tok_s": float(m.group(5)), "generated": int(m.group(6)),
                                 "gen_ms": int(m.group(7)), "engine_decode_tok_s": float(m.group(8)),
                                 "drafts_accepted": int(m.group(9)), "drafts_of": int(m.group(10))})
                k = KV_RE.search(ln)
                if k:
                    kvs.append({"vram_hit_pct": float(k.group(1)), "block_reads": int(k.group(2)),
                                "mib_from_ram": float(k.group(3)), "overflow": bool(k.group(4))})
                elif "OVERFLOW" in ln:
                    kvs.append({"overflow_line": ln.strip()[:300]})
                if ERR_RE.search(ln) and "answering" not in ln:
                    errs.append(ln.strip()[:300])
    except OSError as e:
        errs.append(f"log read failed: {e}")
    return {"generations": gens, "kv_streaming": kvs, "error_lines": errs[:20]}

def mean_sd(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"mean": None, "sd": None, "n": 0}
    return {"mean": statistics.mean(xs), "sd": statistics.pstdev(xs) if len(xs) > 1 else 0.0, "n": len(xs)}

results = {"started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "target_context_tokens": TARGET_CTX}
emark = log_mark(ENGINE_LOG); smark = log_mark(SERVE_LOG)
stages = []
hist = [{"role": "system", "content": "You are a helpful assistant. A long reference document follows.\n\n" + filler(75000, offset=0)}]
hist.append({"role": "user", "content": "Using the document as background, write about 190 words on how harbours are maintained and inspected. Write prose only."})
try:
    r = chat_stream(hist, 192)
    hist.append({"role": "assistant", "content": r["text"]})
    ctx = (r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0)
    stages.append({"stage": "build_stage1", **{k: r[k] for k in ("ttft_s","total_s","completion_tokens","prompt_tokens","decode_tok_s","finish_reason")}, "context_after": ctx})
    print(f"build_stage1: prompt={r['prompt_tokens']} gen={r['completion_tokens']} ttft={r['ttft_s']:.2f}s ctx_after={ctx}", flush=True)
    deficit = TARGET_CTX - ctx
    if deficit > 3000:
        # top-up: filler() target_tokens param is in 'words*0.72' units; tokens/word measured stage1
        words_stage1 = None
        tok_per_word = (r["prompt_tokens"] or 1) / (75000/0.72)
        topup_words = deficit / tok_per_word
        topup_param = int(topup_words * 0.72)
        hist.append({"role": "user", "content": "Additional reference material follows.\n\n" + filler(topup_param, offset=4) + "\n\nNow write about 190 words on the history of railway signalling. Write prose only."})
        r = chat_stream(hist, 192)
        hist.append({"role": "assistant", "content": r["text"]})
        ctx = (r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0)
        stages.append({"stage": "build_topup", **{k: r[k] for k in ("ttft_s","total_s","completion_tokens","prompt_tokens","decode_tok_s","finish_reason")}, "context_after": ctx, "tok_per_word_est": tok_per_word})
        print(f"build_topup: prompt={r['prompt_tokens']} gen={r['completion_tokens']} ttft={r['ttft_s']:.2f}s ctx_after={ctx}", flush=True)
    topics = [
        "the history of the lighthouse service on rocky coasts",
        "how grain dryers work on small farms",
        "the economics of small fishing fleets",
        "why desert plants open their pores at night",
        "how cartographers mapped coastlines before satellites",
    ]
    for i, t in enumerate(topics, 1):
        hist.append({"role": "user", "content": f"Write about 250 words on {t}. Write prose only."})
        r = chat_stream(hist, 256)
        hist.append({"role": "assistant", "content": r["text"]})
        ctx = (r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0)
        stages.append({"stage": f"fu{i}", **{k: r[k] for k in ("ttft_s","total_s","completion_tokens","prompt_tokens","decode_tok_s","finish_reason")}, "context_after": ctx})
        print(f"fu{i}: prompt={r['prompt_tokens']} gen={r['completion_tokens']} ttft={r['ttft_s']:.2f}s dec={r['decode_tok_s']:.1f} ctx_after={ctx}", flush=True)
except Exception as e:
    stages.append({"stage": "fatal", "error": str(e)})
    print(f"FATAL: {e}", flush=True)

results["stages"] = stages
fus = [s for s in stages if s["stage"].startswith("fu") and "decode_tok_s" in s]
results["followup_decode"] = mean_sd([s["decode_tok_s"] for s in fus])
results["engine_log"] = log_stats(ENGINE_LOG, emark)
results["serve_log_errors"] = log_stats(SERVE_LOG, smark)["error_lines"]
results["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
with open(OUT, "w") as f:
    json.dump(results, f, indent=2)
print("WROTE", OUT, flush=True)
