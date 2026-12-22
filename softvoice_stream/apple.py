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
    if device["kind"] != "Metal" or device["index"] != 0:
        raise ValueError("Expected the default Metal device")
    os.environ.update(
        GGML_BACKEND="MTL0",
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
