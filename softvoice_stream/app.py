"""Command line preview, demo exporter, benchmark and explicitly requested loopback API."""

import argparse
from contextlib import nullcontext
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from .buffer import SR, pcm, quiet_prefix
from .http_api import Local, choose, validate, wav
from .worker import Worker

ROOT = Path(__file__).resolve().parents[1]


def quiet_native_logs():
    # Keep Python diagnostics, but hide the native loader's many per-frame logs by default.
    if sys.stderr is None or not hasattr(sys.stderr, "fileno"):
        return
    try:
        saved = os.dup(sys.stderr.fileno())
        with open(os.devnull, "w") as stream:
            os.dup2(stream.fileno(), sys.stderr.fileno())
        sys.stderr = os.fdopen(
            saved, "w", encoding="utf-8", errors="replace", buffering=1
        )
    except (OSError, ValueError):
        pass


def write_file(prefix, samples):
    folder = ROOT / "output"
    folder.mkdir(exist_ok=True)
    out = folder / f"{prefix}-{time.time_ns()}.wav"
    with out.open("xb") as f:
        f.write(wav(samples.tobytes()))
    print(f"已保存  {out}", flush=True)
    return out


def demo(w):
    """A fixed full-file export, independent of GPU scheduling and network jitter."""
    spec = json.loads(
        (ROOT / "examples" / "kitten.ja.json").read_text(encoding="utf-8")
    )
    parts = []
    for row in spec["lines"]:
        raw = []
        w.synth(
            row["text"], spec["language"], lambda _: None, cache=False, audit=raw.append
        )
        block = np.concatenate(raw)
        parts.extend(
            [
                pcm(block[min(quiet_prefix(block), row["max_quiet_trim_samples"]) :]),
                np.zeros(round(SR * row["post_ms"] / 1000), dtype="<i2"),
            ]
        )
    y = np.concatenate(parts)
    digest = hashlib.sha256(y.tobytes()).hexdigest()
    identical = digest == spec["reference_pcm_sha256"]
    print(f"日本語 · {len(y) / SR:.3f} s · {SR} Hz mono · PCM SHA-256 {digest}")
    print(
        "与参考 PCM 一致。"
        if identical
        else "与参考 PCM 有差异，硬件与驱动可能影响采样结果。请试听复核。"
    )
    write_file("kitten-ja", y)


def preview(w, line, language, cache, playback=None):
    line = validate(line)
    lang = choose(line, language)
    parts = []
    stamps = []

    def receive(x):
        stamps.append(time.perf_counter() - start)
        parts.append(pcm(x))
        if player:
            player.send(parts[-1])

    with playback or nullcontext() as player:
        start = time.perf_counter()
        meta = w.synth(line, lang, receive, cache=cache)
        elapsed = time.perf_counter() - start
    y = np.concatenate(parts)
    idx = np.flatnonzero(np.abs(y.astype("i4")) > 327)
    first = f"{1000 * (stamps[0] + idx[0] / SR):.1f} ms" if len(idx) else "低于阈值"
    print(
        f"{'缓存' if meta['hit'] else '新合成'} · 进程内预计起音 {first} · 音频 {len(y) / SR:.2f} s"
    )
    if sys.platform == "linux":
        phase = "缓存读取" if meta["hit"] else "本次生成"
        print(f"首块 {stamps[0] * 1000:.1f} ms · {phase} {elapsed * 1000:.1f} ms")
    write_file(lang, y)


def main():
    ap = argparse.ArgumentParser(
        description="SoftVoice Stream · local streaming adapter"
    )
    action = ap.add_mutually_exclusive_group()
    action.add_argument(
        "--demo", action="store_true", help="export the Japanese kitten story"
    )
    action.add_argument("--text", metavar="TEXT", help="write one WAV")
    action.add_argument("--serve", action="store_true", help="serve on 127.0.0.1 only")
    action.add_argument("--devices", action="store_true", help="list synthesis devices")
    action.add_argument(
        "--bench", action="store_true", help="run a local HTTP benchmark"
    )
    action.add_argument(
        "--compare",
        action="store_true",
        help="paired two-context experiment (extra VRAM)",
    )
    action.add_argument(
        "--test", action="store_true", help="run unit tests without the GPU"
    )
    ap.add_argument("--device", type=int, help="explicit device index")
    ap.add_argument("--port", type=int, default=18029)
    ap.add_argument("--lang", default="auto", choices=["auto", "zh", "en", "ja"])
    ap.add_argument("--stable", action="store_true", help="add a larger startup buffer")
    ap.add_argument(
        "--baseline",
        action="store_true",
        help="original reference length and attention, same adapter",
    )
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    if sys.platform == "darwin":
        audio = ap.add_mutually_exclusive_group()
        audio.add_argument("--play", action="store_true", help="stream to the default Core Audio output")
        audio.add_argument("--silent-play", action="store_true", help="run a muted Core Audio check")
    args = ap.parse_args()
    play = getattr(args, "play", False) or getattr(args, "silent_play", False)
    if play and (args.serve or args.test or args.demo or args.devices or args.bench or args.compare):
        ap.error("Playback is available with --text or interactive input only")

    def playback():
        if play:
            from .apple import Playback

            return Playback(silent=args.silent_play)
        return None

    if args.compare and (args.baseline or args.stable):
        ap.error("--compare uses fixed modes")
    if args.test:
        import unittest

        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        if (
            not suite.countTestCases()
            or not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
        ):
            raise SystemExit(1)
        return
    if not 0 <= args.port <= 65535:
        ap.error("Invalid port")
    from .runtime import NativeVoice, devices, select_device

    if args.text is not None:
        validate(args.text)
    if not args.verbose:
        quiet_native_logs()
    options = devices()
    for item in options:
        print(f"[{item['index']}] {item['name']}  ({item['kind']})")
    if args.devices:
        if not options:
            raise RuntimeError("没有找到可用的 GPU。")
        return
    if len(options) > 1 and args.device is None and sys.stdin.isatty():
        args.device = int(input("请选择设备编号 / device index > "))
    device = select_device(options, args.device)
    print(f"正在加载 {device['name']} …", flush=True)
    start = time.perf_counter()
    # A directly connected output consumes in real time. Keep the HTTP
    # client's and the benchmark's existing choice of buffering policy.
    with Worker(NativeVoice(device, baseline=args.baseline), stable=args.stable or play) as w:
        loaded = time.perf_counter()
        if args.text is None:
            w.voice.warm()
        ready = time.perf_counter()
        print(f"加载 {loaded - start:.2f} s · 预热 {ready - loaded:.2f} s", flush=True)
        if args.serve:
            with Local(w, args.port, args.lang, not args.no_cache) as http:
                print(
                    f"http://127.0.0.1:{http.server_port}/v1/audio/speech  · Ctrl+C 退出",
                    flush=True,
                )
                http.serve_forever(0.1)
        elif args.demo:
            demo(w)
        elif args.bench or args.compare:
            from .benchmark import benchmark

            benchmark(w, ROOT, device, args, loaded - start, ready - loaded)
        elif args.text is not None:
            preview(w, args.text, args.lang, not args.no_cache, playback())
        else:
            print("每次输入一句中、英或日文，最长 60 字符。回车保存 WAV，空行结束。")
            while True:
                line = input("> ").strip()
                if not line:
                    break
                try:
                    preview(w, line, args.lang, not args.no_cache, playback())
                except (RuntimeError, ValueError) as exc:
                    if getattr(args, "silent_play", False):
                        raise
                    print(exc, file=sys.stderr)
