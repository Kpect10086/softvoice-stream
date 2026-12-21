"""One serialized GPU worker. Cache only fully successful results."""

import threading

import numpy as np
from coopanion_soft_voice.pcm_cache import PCMCache

from .buffer import Gate, quiet_prefix


class Worker:
    def __init__(self, voice, stable=False):
        self.voice = voice
        self.mode = voice.mode
        self.stable = stable
        self.lock = threading.Lock()
        self.cache = PCMCache(maximum=8 * 1024**2)
        self.recent = 0.0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self.lock:
            self.cache.clear()
            if self.voice is not None:
                self.voice.close()
                self.voice = None

    def synth(self, line, lang, send, *, cache=True, audit=None):
        """Send read-only 24 kHz mono float32 frames. The receiver must not block for playback."""
        if (
            not isinstance(line, str)
            or not 1 <= len(line.strip()) <= 60
            or "\0" in line
            or lang not in ("zh", "en", "ja")
        ):
            raise ValueError("Expected 1-60 characters and zh/en/ja")
        line = line.strip()
        with self.lock:
            if self.voice is None:
                raise RuntimeError("Worker closed")
            # Voice, options, device and model never change during the worker's lifetime.
            key = (lang, line)
            hit = self.cache.get(key) if cache else None
            if hit is not None:
                for part in hit:
                    send(part)
                return dict(
                    hit=True, trace=[], skip=None, removed_peak=None, schedule="cache"
                )
            raw = []
            gate = Gate(send, self.stable, self.recent, threading.Timer)
            peak = 0.0

            def receive(x):
                nonlocal peak
                peak = max(peak, float(np.max(np.abs(x))))
                if audit is not None:
                    audit(x)
                if cache:
                    raw.append(x)
                gate.push(x)

            try:
                trace = self.voice.render(line, lang, receive)
                if peak <= 0.002:
                    raise RuntimeError("Silent output")
                gate.flush()
            finally:
                gate.abort()
            if len(trace) > 2:
                self.recent = min(
                    0.215, max(0.90 * self.recent, trace[2][0] - trace[1][0])
                )
            if cache:
                y = np.concatenate(raw)
                self.cache.put(key, [y[quiet_prefix(y) :].copy()])
            return dict(
                hit=False,
                trace=trace,
                skip=gate.skip,
                removed_peak=gate.max_peak_removed,
                schedule=gate.schedule,
            )
