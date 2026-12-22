"""Support for the optional source-built Apple Silicon runtime."""

import ctypes as C
import json
import os
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".macos"


def devices():
    if platform.machine() != "arm64":
        raise RuntimeError("Run native arm64 Python on Apple Silicon")
    metal = C.CDLL("/System/Library/Frameworks/Metal.framework/Metal")
    metal.MTLCreateSystemDefaultDevice.restype = C.c_void_p
    device = metal.MTLCreateSystemDefaultDevice()
    if not device:
        return []
    objc = C.CDLL("/usr/lib/libobjc.A.dylib")
    objc.objc_release.argtypes = [C.c_void_p]
    objc.objc_release.restype = None
    objc.objc_release(device)
    return [dict(index=0, name="MTL0", kind="Metal")]


def verify_library(root, verify):
    # Receipt for a local build, not an upstream signature.
    receipt = json.loads((root / "build.json").read_text(encoding="utf-8"))
    library = root / "libqwen.dylib"
    verify(library, receipt["sha256"])
    return str(library)


def configure(cfg, device):
    if device["kind"] not in ("CPU","Metal") or device["index"] != 0:
        raise ValueError("Unknown backend")
    os.environ.update(
        GGML_BACKEND="CPU" if device["kind"] == "CPU" else "MTL0",
        QWEN_CPU_THREADS="4",
        QWEN_TTS_KV_CONTEXT=str(cfg["kvContext"]),
        QWEN_TTS_COMPACT_GRAPHS="1",
        QWEN_TTS_STREAM_TEXT_EMBEDDING="1",
    )
    if cfg.get("adaptiveKv"):
        os.environ["QWEN_TTS_ADAPTIVE_KV"] = "1"
    else:
        os.environ.pop("QWEN_TTS_ADAPTIVE_KV", None)
    if os.getenv("SOFTVOICE_METAL_FAST") != "1":
        os.environ.pop("SOFTVOICE_METAL_FAST", None)


class Playback:
    """One bounded, single-utterance Core Audio output. WAV export stays at 24 kHz."""

    def __init__(self, *, silent):
        from coopanion_soft_voice import integrity_cache

        receipt = json.loads((ROOT / "build.json").read_text(encoding="utf-8"))
        library = ROOT / "audio.dylib"
        integrity_cache.verify(library, receipt["audio"])
        self.lib = C.CDLL(str(library))
        self.silent = silent
        self.total = 0
        handle = C.c_void_p
        counter = C.POINTER(C.c_uint)
        self.lib.sv_open.argtypes = [C.c_int]
        self.lib.sv_open.restype = handle
        self.lib.sv_write.argtypes = [handle, handle, C.c_uint]
        self.lib.sv_finish.argtypes = [handle, counter, counter]
        self.lib.sv_signal_ms.argtypes = [handle]
        self.lib.sv_signal_ms.restype = C.c_double
        self.lib.sv_close.argtypes = [handle]
        self.lib.sv_close.restype = None

    def __enter__(self):
        self.handle = self.lib.sv_open(self.silent)
        if not self.handle:
            raise RuntimeError("Cannot open the default Core Audio output")
        return self

    def send(self, samples):
        if samples.dtype.str != "<i2" or samples.ndim != 1 or not samples.flags.c_contiguous:
            raise ValueError("Expected contiguous mono PCM16")
        if self.lib.sv_write(self.handle, samples.ctypes.data, len(samples)):
            raise RuntimeError("Core Audio playback failed")
        self.total += len(samples)

    def __exit__(self, error, *_):
        try:
            if error is None:
                gaps, missing = C.c_uint(), C.c_uint()
                sent = self.lib.sv_finish(self.handle, C.byref(gaps), C.byref(missing))
                if sent != self.total or not sent:
                    raise RuntimeError("Core Audio playback interrupted")
                print(f"Core Audio · {sent} 帧 · 欠载 {gaps.value} 次 · {missing.value / 24:.1f} ms")
                signal = self.lib.sv_signal_ms(self.handle)
                if signal >= 0:
                    print(f"Core Audio · 首个信号的排定时间 {signal:.1f} ms")
                if self.silent and gaps.value:
                    raise RuntimeError("Playback underrun during device check")
        finally:
            self.lib.sv_close(self.handle)
