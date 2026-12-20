"""Fixed public prompts and a real loopback HTTP client. No playback or external API."""

import contextlib
import http.client
import json
import random
import threading
import time
from collections import Counter
from time import perf_counter as now

import numpy as np

from .buffer import SR, pcm
from .http_api import Local
from .worker import Worker


class Audit:
    """Keep just the current raw float stream. Compare PCM after the timed request."""

    def __init__(self, worker):
        self.worker = worker
        self.mode = worker.mode
        self.stable = worker.stable
        self.cache = worker.cache

    def synth(self, *args, **kwargs):
        self.source = []
        self.meta = None
        self.meta = self.worker.synth(*args, **kwargs, audit=self.source.append)
        return self.meta


@contextlib.contextmanager
def endpoint(worker, cache):
    audit = Audit(worker)
    with Local(audit, cache=cache) as server:
        thread = threading.Thread(
            target=server.serve_forever, args=(0.05,), daemon=True
        )
        thread.start()
        try:
            yield server.server_port, audit
        finally:
            server.shutdown()
            thread.join()


def timings(chunks, a):
    """Arrivals in milliseconds, sizes in whole samples. Ideal playback begins at chunk 1."""
    voiced = np.flatnonzero(np.abs(a.astype(np.int32)) > 327)
    if not len(voiced) or not chunks:
        raise ValueError("Silent result")
    first = chunks[0][0]
    start = first
    n = 0
    for t, length in chunks:
        start = max(start, t - 1000 * n / SR)
        n += length
    if n != len(a):
        raise ValueError("Odd byte or missing samples")
    lead = float(voiced[0] * 1000 / SR)
    return dict(
        first=first,
        lead=lead,
        onset=first + lead,
        gap=start - first,
        audio=1000 * n / SR,
        smooth=start + lead,
    )


def measure(pair, lang, line):
    port, observer = pair
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=70)
    body = json.dumps(
        dict(input=line, language=lang, stream=True, response_format="pcm")
    ).encode()
    data = bytearray()
    arrivals = []
    prev = 0
    with contextlib.closing(conn):
        start = now()
        conn.request(
            "POST", "/v1/audio/speech", body, {"Content-Type": "application/json"}
        )
        response = conn.getresponse()
        if (
            response.status != 200
            or response.getheader("X-TTS-Stream") != "pcm_s16le"
            or response.getheader("X-TTS-Sample-Rate") != str(SR)
            or response.getheader("X-TTS-Channels") != "1"
        ):
            raise RuntimeError(f"Bad response ({response.status})")
        while True:
            payload = response.read1(65536)
            ts = (now() - start) * 1000
            if not payload:
                break
            data.extend(payload)
            n = len(data) // 2
            if n > prev:
                arrivals.append([ts, n - prev])
            prev = n
        elapsed = (now() - start) * 1000
    y = np.frombuffer(data, dtype="<i2")
    row = timings(arrivals, y)
    meta = observer.meta
    if not meta["hit"]:
        src = np.concatenate(observer.source)
        cut = meta["skip"]
        if meta["removed_peak"] > 0.0005 or not np.array_equal(pcm(src[cut:]), y):
            raise AssertionError("PCM integrity check failed")
        row["trim"] = cut * 1000 / SR
    row.update(total=elapsed, hit=meta["hit"], schedule=meta["schedule"])
    row = {k: round(v, 5) if isinstance(v, float) else v for k, v in row.items()}
    row["arrivals"] = [[round(t, 5), n] for t, n in arrivals]
    return row


def plan(items, compare, repeat):
    shuffled = list(items)
    random.Random(21).shuffle(shuffled)
    if compare:
        for run in range(2):
            for i, (key, lang, text) in enumerate(shuffled):
                order = ["baseline", "fast"]
                if (i + run) % 2:
                    order.reverse()
                for mode in order:
                    yield run, key, lang, text, mode, False
    else:
        for key, lang, text in shuffled:
            yield 0, key, lang, text, "one", False
            if repeat:
                yield 0, key, lang, text, "one", True


def benchmark(w, root, device, args, load, warm):
    suite = json.loads((root / "examples" / "prompts.json").read_text(encoding="utf8"))
    items = [
        (f"{lang}-{i + 1:02d}", lang, s)
        for lang, lines in suite.items()
        for i, s in enumerate(lines)
    ]
    compare = args.compare
    repeat = not compare and not args.no_cache
    calls = list(plan(items, compare, repeat))
    result = dict(
        protocol="http-loopback-v1",
        load_ms=round(load * 1000, 3),
        warm_ms=round(warm * 1000, 3),
        compare=compare,
        stable=w.stable,
        rows=[],
    )
    out = root / "output" / f"bench-{time.time_ns()}.json"
    out.parent.mkdir(exist_ok=True)
    with contextlib.ExitStack() as stack:
        servers = {
            "fast" if compare else "one": stack.enter_context(endpoint(w, repeat))
        }
        if compare:
            from .runtime import NativeVoice

            ref = stack.enter_context(Worker(NativeVoice(device, baseline=True)))
            ref.voice.warm()
            servers["baseline"] = stack.enter_context(endpoint(ref, False))
        for pair in servers.values():
            measure(pair, "zh", "现在可以开始了。")
        for run, key, lang, text, mode, expect_hit in calls:
            pair = servers[mode]
            entry = dict(run=run, id=key, mode=pair[1].mode, expected_cache=expect_hit)
            try:
                row = measure(pair, lang, text)
                if row["hit"] != expect_hit:
                    raise AssertionError("Unexpected cache state")
                entry.update(row)
            except (
                OSError,
                http.client.HTTPException,
                ValueError,
                RuntimeError,
            ) as exc:
                entry["error"] = type(exc).__name__
            result["rows"].append(entry)
            if len(result["rows"]) % 12 == 0:
                print(f"{len(result['rows'])}/{len(calls)}", flush=True)
            time.sleep(0.075)
    out.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(out)
    for key in Counter((r["mode"], r["expected_cache"]) for r in result["rows"]):
        records = [r for r in result["rows"] if (r["mode"], r["expected_cache"]) == key]
        valid = [r for r in records if "error" not in r]
        print(key[0], "重复" if key[1] else "新合成", f"{len(valid)}/{len(records)}")
        if valid:
            print(
                "预计起音 P50 / P95 (ms)",
                np.percentile([r["onset"] for r in valid], [50, 95]).round(2),
                "模拟欠载",
                sum(r["gap"] > 0.001 for r in valid),
            )
    if any("error" in r for r in result["rows"]):
        raise RuntimeError("Incomplete benchmark. See result file.")
