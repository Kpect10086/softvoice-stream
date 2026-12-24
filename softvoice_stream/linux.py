"""Source-built x86-64 Linux runtime. Use the devices in the pinned ggml build."""

import atexit
import ctypes as C
import json
import os
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".linux"


def _receipt(root):
    receipt = json.loads((root / "build.json").read_text(encoding="utf-8"))
    if receipt.get("backend") not in ("CPU", "Vulkan"):
        raise ValueError("Expected a local Linux CPU or Vulkan build")
    return receipt


def verify_library(root, verify):
    library = root / "libqwen.so"
    verify(library, _receipt(root)["sha256"])
    return str(library)


def _vulkan_devices(dll):
    # Physical Vulkan indices can differ from ggml's filtered device indices.
    # Ask the same registry qt_init uses for GGML_BACKEND, before loading weights.
    dll.ggml_backend_dev_count.argtypes = []
    dll.ggml_backend_dev_count.restype = C.c_size_t
    dll.ggml_backend_dev_get.argtypes = [C.c_size_t]
    dll.ggml_backend_dev_get.restype = C.c_void_p
    for fn in (dll.ggml_backend_dev_name, dll.ggml_backend_dev_description):
        fn.argtypes = [C.c_void_p]
        fn.restype = C.c_char_p

    items = []
    for i in range(dll.ggml_backend_dev_count()):
        dev = dll.ggml_backend_dev_get(i)
        key = dll.ggml_backend_dev_name(dev).decode("ascii")
        if key.startswith("Vulkan") and key[6:].isdigit():
            name = dll.ggml_backend_dev_description(dev).decode(errors="replace")
            items.append(dict(index=int(key[6:]), name=name, kind="Vulkan"))
    return items


def devices():
    if platform.machine() != "x86_64":
        raise RuntimeError("Run native x86-64 Python on Linux")
    if _receipt(ROOT)["backend"] == "CPU":
        return [dict(index=0, name="CPU", kind="CPU")]

    from coopanion_soft_voice import integrity_cache

    dll = C.CDLL(verify_library(ROOT, integrity_cache.verify))
    # Run after Worker.close(), while the Vulkan loader is still available.
    dll.softvoice_vk_shutdown.argtypes = []
    dll.softvoice_vk_shutdown.restype = None
    atexit.register(dll.softvoice_vk_shutdown)
    return [*_vulkan_devices(dll), dict(index=-1, name="CPU", kind="CPU")]


def configure(cfg, device):
    index = device["index"]
    if device["kind"] == "CPU" and type(index) is int and index in (-1, 0):
        backend = "CPU"
    elif device["kind"] == "Vulkan" and type(index) is int and index >= 0:
        backend = f"Vulkan{index}"
    else:
        raise ValueError("Expected a Linux CPU or Vulkan device")
    os.environ.update(
        GGML_BACKEND=backend,
        QWEN_CPU_THREADS="4",
        QWEN_TTS_KV_CONTEXT=str(cfg["kvContext"]),
        QWEN_TTS_COMPACT_GRAPHS="1",
        QWEN_TTS_STREAM_TEXT_EMBEDDING="1",
    )
    if cfg.get("adaptiveKv"):
        os.environ["QWEN_TTS_ADAPTIVE_KV"] = "1"
    else:
        os.environ.pop("QWEN_TTS_ADAPTIVE_KV", None)
