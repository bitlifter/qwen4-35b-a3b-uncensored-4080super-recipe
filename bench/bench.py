#!/usr/bin/env python3
"""bench.py — reproduce (or refute) the published tok/s numbers.

Stdlib only. Talks to the server's OpenAI-compatible endpoint with
streaming enabled, and times with wall-clock on the client:

  - TTFT: time from request send to the first streamed content chunk.
  - Decode tok/s: (server-reported completion tokens - 1) / (last chunk
    time - first chunk time). Token counts come from the server's own
    `usage` block (requested via stream_options.include_usage), never
    from a client-side tokenizer.

Workload shape matches BENCH.md: a long system prefix (built by repeating
a seed paragraph to roughly --prefix-tokens), then N follow-up turns on
the same conversation, temperature 0. With --streams 2 it runs two
conversations concurrently and reports per-stream and aggregate decode.

Examples:
  python3 bench.py                                  # solo, ~9K prefix
  python3 bench.py --prefix-tokens 15000 --turns 8  # live-bench shape
  python3 bench.py --streams 2                      # two-stream aggregate
  python3 bench.py --base-url http://HOST:8080/v1 --api-key-env STRATA_API_KEY
"""
import argparse, json, os, sys, threading, time, urllib.request, urllib.error

SEED = (
    "You are a careful operations assistant for a small team. You keep "
    "answers concrete, you cite measured numbers when you have them, and "
    "you say plainly when you do not know something. The notes that follow "
    "describe a fictional deployment in exhaustive, deliberately repetitive "
    "detail so this prompt has a realistic working-set size. "
)

def build_prefix(target_tokens):
    # ~4 chars/token is close enough for sizing a prefix; the server reports
    # the true prompt_tokens in usage, and we print it.
    reps = max(1, int(target_tokens * 4 / len(SEED)))
    return SEED * reps

def stream_turn(base, key, model, messages, max_tokens):
    body = {
        "model": model or "default",
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {key}"} if key else {})})
    t0 = time.perf_counter()
    first = None
    last = None
    usage = None
    chunks = 0
    with urllib.request.urlopen(req, timeout=3600) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                obj = json.loads(payload)
            except json.JSONDecodeError:
                continue
            if obj.get("usage"):
                usage = obj["usage"]
            choices = obj.get("choices") or []
            if choices and (choices[0].get("delta") or {}).get("content"):
                now = time.perf_counter()
                if first is None:
                    first = now
                last = now
                chunks += 1
    if usage is None or first is None:
        raise RuntimeError("no usage block or no content chunks — cannot score this turn")
    comp = usage["completion_tokens"]
    decode = (comp - 1) / max(last - first, 1e-9)
    return {"ttft": first - t0, "decode_tps": decode,
            "completion_tokens": comp, "prompt_tokens": usage.get("prompt_tokens")}

def run_conversation(idx, args, prefix, results):
    messages = [{"role": "system", "content": prefix},
                {"role": "user", "content": "Give me a one-line status summary."}]
    rows = []
    # Turn 0 is the cold-prefix turn: reported separately, not averaged.
    r = stream_turn(args.base_url, args.key, args.model, messages, args.gen_tokens)
    rows.append(("cold", r))
    messages.append({"role": "assistant", "content": "(summary given)"})
    for i in range(args.turns):
        messages.append({"role": "user",
                         "content": f"Follow-up {i+1}: explain checkpoint {i+1} of the plan in a short paragraph."})
        r = stream_turn(args.base_url, args.key, args.model, messages, args.gen_tokens)
        rows.append((f"turn{i+1}", r))
        messages.append({"role": "assistant", "content": "(explanation given)"})
    results[idx] = rows

def main():
    ap = argparse.ArgumentParser(description="Strata/Qwen4 bench client (see BENCH.md)")
    ap.add_argument("--base-url", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--api-key", default=None,
                    help="Bearer key if your server enforces one (Strata by default does not)")
    ap.add_argument("--api-key-env", default=None, help="read the key from this env var instead")
    ap.add_argument("--model", default=None)
    ap.add_argument("--prefix-tokens", type=int, default=9000)
    ap.add_argument("--turns", type=int, default=8, help="measured follow-up turns after the cold turn")
    ap.add_argument("--gen-tokens", type=int, default=192)
    ap.add_argument("--streams", type=int, default=1, choices=[1, 2])
    args = ap.parse_args()
    args.key = args.api_key or (os.environ.get(args.api_key_env) if args.api_key_env else None)

    prefix = build_prefix(args.prefix_tokens)
    results = {}
    threads = [threading.Thread(target=run_conversation, args=(i, args, prefix, results))
               for i in range(args.streams)]
    wall0 = time.perf_counter()
    for t in threads: t.start()
    for t in threads: t.join()
    wall = time.perf_counter() - wall0

    for idx in sorted(results):
        rows = results[idx]
        cold = rows[0][1]
        meas = [r for _, r in rows[1:]]
        mean_dec = sum(r["decode_tps"] for r in meas) / len(meas)
        mean_ttft = sum(r["ttft"] for r in meas) / len(meas)
        print(f"stream {idx}: cold turn prompt_tokens={cold['prompt_tokens']} ttft={cold['ttft']:.2f}s")
        print(f"stream {idx}: follow-ups n={len(meas)} decode mean={mean_dec:.1f} tok/s "
              f"(min {min(r['decode_tps'] for r in meas):.1f}, max {max(r['decode_tps'] for r in meas):.1f}), "
              f"TTFT mean={mean_ttft:.3f}s")
    if args.streams == 2 and len(results) == 2:
        total_tokens = sum(r["completion_tokens"] for rows in results.values() for _, r in rows[1:])
        print(f"two-stream aggregate (follow-up tokens / wall): {total_tokens / wall:.1f} tok/s over {wall:.1f}s")
    return 0

if __name__ == "__main__":
    sys.exit(main())
