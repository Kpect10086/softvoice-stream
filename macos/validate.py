"""Compare two Metal paths on public prompts with caches disabled and no audio output.

Run with the same native arm64 Python used by run.sh. Separate child processes
keep peak memory to one context and avoid sharing Metal pipeline caches in ggml.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def milestone(trace, frames):
    count = 0
    for elapsed, size in trace:
        count += size
        if count >= frames * 1920:
            return round(elapsed * 1000, 3)
    return None


def child(fast, reverse, count, output):
    sys.path[:0] = [str(ROOT), str(ROOT / ".macos")]
    from softvoice_stream.app import quiet_native_logs
    from softvoice_stream.benchmark import endpoint, measure
    from softvoice_stream.buffer import pcm
    from softvoice_stream.runtime import NativeVoice, devices, select_device
    from softvoice_stream.worker import Worker

    prompts = json.loads((ROOT / "examples/prompts.json").read_text(encoding="utf-8"))
    items = [(lang, i, text) for i in range(max(map(len, prompts.values())))
             for lang, lines in prompts.items() for text in lines[i:i+1]][:count]
    if reverse:
        items.reverse()
    quiet_native_logs()
    os.environ["SOFTVOICE_METAL_FAST"] = str(fast)
    with Worker(NativeVoice(select_device(devices(), 0)), stable=True) as w:
        w.voice.warm()
        with endpoint(w, False) as pair, output.open("x", encoding="utf-8") as f:
            measure(pair, "zh", "现在可以开始了。")
            for lang, i, text in items:
                row = measure(pair, lang, text)
                if row["hit"]:
                    raise RuntimeError("Unexpected cached response")
                # measure() already verifies the complete transmitted suffix.
                raw = pcm(np.concatenate(pair[1].source))
                trace = pair[1].meta["trace"]
                record = dict(key=f"{lang}-{i+1}", fast=fast, reverse=reverse,
                              pcm=hashlib.sha256(raw).hexdigest(),
                              ms7=milestone(trace, 7), ms15=milestone(trace, 15),
                              onset=row["onset"], total=row["total"], gap=row["gap"])
                print(json.dumps(record), file=f, flush=True)
    print(f"Metal fast={fast}, reverse={reverse}: {len(items)} requests", flush=True)


def summary(files):
    seen = {}
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            key = (r["key"], r["reverse"])
            if r["fast"] in seen.setdefault(key, {}):
                raise ValueError("Duplicate measurement")
            seen[key][r["fast"]] = r
    if not seen or not all(set(pair) == {0, 1} for pair in seen.values()):
        raise ValueError("Incomplete pairs")
    mismatches = sum(p[0]["pcm"] != p[1]["pcm"] for p in seen.values())
    print(f"{len(seen)} pairs, {mismatches} mismatched raw PCM16 digests")
    for fast in (0, 1):
        gaps = sum(p[fast]["gap"] > 0.001 for p in seen.values())
        print(f"fast={fast} simulated gaps: {gaps}")
        for metric in ("ms7", "ms15", "onset", "total"):
            data = [p[fast][metric] for p in seen.values()
                    if all(r[metric] is not None for r in p.values())]
            if data:
                p50, p95 = np.percentile(data, [50, 95])
                print(f"  {metric} n={len(data)} p50={p50:.2f} p95={p95:.2f} ms")
    if mismatches:
        raise SystemExit("Investigate PCM changes before enabling the experimental path")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--count", type=int, default=36, help="number of public prompts per batch")
    ap.add_argument("--child", nargs=3, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if sys.platform != "darwin" or not 1 <= args.count <= 36:
        ap.error("Run on macOS with 1 to 36 prompts")
    if args.child:
        mode, reverse, dest = args.child
        child(int(mode), bool(int(reverse)), args.count, Path(dest))
        return
    folder = ROOT / "output" / f"metal-{time.time_ns()}"
    folder.mkdir(parents=True)
    print(folder, flush=True)
    files = []
    for i, mode in enumerate((0, 1, 1, 0)):
        dest = folder / f"{i}.jsonl"
        subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()),
                        "--count", str(args.count), "--child", str(mode),
                        str(i // 2), str(dest)], check=True)
        files.append(dest)
    summary(files)


if __name__ == "__main__":
    main()
