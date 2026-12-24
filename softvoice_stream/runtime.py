"""Use only the stock, fixed-reference v0.5.8 ABI. Never patch a desktop installation.
Based in part on Asryto's native loader, MIT (see LICENSES).
"""

import ctypes as C
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from coopanion_soft_voice import config, integrity_cache, native_engine, reference_cache
from coopanion_soft_voice.memory_policy import loading_requirement
from coopanion_soft_voice.native_abi import Audio, Cancel, Chunk, Init, Params
from coopanion_soft_voice.native_capabilities import (
    require_adaptive_kv,
    require_text_stream,
)
from coopanion_soft_voice.speech_text import complete_native_piece

IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform == "linux"
if IS_MAC:
    from . import apple

    ROOT = apple.ROOT
elif IS_LINUX:
    from . import linux

    ROOT = linux.ROOT
else:
    ROOT = Path(sys.executable).resolve().parents[1]
MANIFEST = "2a9de73f82aac5447bd191b5d585cf37e98eec3d4226243df0cfebdadf38dbfb"
AUXILIARY = {
    "libc++.dll": "81fb50f0866840d7e5a1d35d48cf31adc02f623a61d8b77daf62881e1e59401b",
    "libunwind.dll": "b0636a4281610124704adb2be2edf5642e830d86c68b7f27dbc9c8154705a780",
}
LANGUAGES = {"zh": "Chinese", "en": "English", "ja": "Japanese"}
HOP = 1920
MAX_FRAMES = 360


def checked_files(*, cache_checksums=True):
    manifest = ROOT / "portable-manifest.json"
    integrity_cache.verify(manifest, MANIFEST)
    cfg = json.loads(manifest.read_text(encoding="utf-8"))["runtime"]
    fixed = cfg["speechOnly"]
    receipts = Path(__file__).resolve().parents[1] / ".cache" / "checksums"
    if not cache_checksums:
        receipts = None
    keys = ("model", "codec") if IS_MAC or IS_LINUX else ("model", "codec", "dll")
    for key in keys:
        path = (ROOT / cfg[key]).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Unexpected portable file location")
        expected = cfg["dllSha256"] if key == "dll" else fixed["hashes"][key]
        integrity_cache.verify(path, expected, None if key == "dll" else receipts)
        cfg[key] = str(path)
    if IS_MAC:
        cfg["dll"] = apple.verify_library(ROOT, integrity_cache.verify)
    elif IS_LINUX:
        cfg["dll"] = linux.verify_library(ROOT, integrity_cache.verify)
    else:
        for name, digest in AUXILIARY.items():
            integrity_cache.verify(ROOT / "native" / name, digest)
    integrity_cache.verify(config.reference(), fixed["referenceSha256"])
    feature_path = ROOT / "voice-features.json"
    integrity_cache.verify(feature_path, fixed["featuresSha256"])
    features = reference_cache.read(feature_path)
    if features is None or features[2] != 55:
        raise ValueError("Unexpected fixed voice features for v0.5.8")
    return cfg, features


def devices():
    if IS_MAC:
        return apple.devices()
    if IS_LINUX:
        return linux.devices()
    return native_engine.vulkan_devices()


def select_device(items, requested):
    if not items:
        raise RuntimeError("没有找到可用的 GPU，请检查运行环境。")
    if requested is None and len(items) == 1:
        return items[0]
    for dev in items:
        if str(dev["index"]) == str(requested):
            return dev
    launcher = "Run.cmd"
    if IS_MAC:
        launcher = "./macos/run.sh"
    elif IS_LINUX:
        launcher = "./linux/run.sh"
    raise ValueError(f"请先运行 {launcher} --devices，再用 --device 编号明确选择一个设备。")


def check_ram(minimum):
    class Status(C.Structure):
        _fields_ = [("size", C.c_uint32), ("load", C.c_uint32)] + [
            (k, C.c_uint64)
            for k in (
                "total",
                "available",
                "page",
                "free_page",
                "virt",
                "free_virt",
                "ext",
            )
        ]

    status = Status()
    status.size = C.sizeof(status)
    if (
        not C.windll.kernel32.GlobalMemoryStatusEx(C.byref(status))
        or status.available < minimum * 1024**3
    ):
        raise RuntimeError(f"加载模型需要至少 {minimum:g} GiB 可用系统内存。")


def configure(cfg, device):
    if IS_MAC:
        return apple.configure(cfg, device)
    if IS_LINUX:
        return linux.configure(cfg, device)
    check_ram(loading_requirement(cfg))
    cfg.update(deviceType=device["kind"], vendorId=device.get("vendorId"))
    native_engine.configure_vulkan(cfg)
    os.environ.update(
        GGML_BACKEND="Vulkan0",
        GGML_VK_VISIBLE_DEVICES=str(device["index"]),
        QWEN_CPU_THREADS="4",
        QWEN_TTS_KV_CONTEXT=str(cfg["kvContext"]),
        QWEN_TTS_COMPACT_GRAPHS="1",
        QWEN_TTS_STREAM_TEXT_EMBEDDING="1",
    )
    if device["vendorId"] == 0x10DE:
        os.environ.setdefault("GGML_VK_MAX_NODES_PER_SUBMIT", "36")
    kernel = C.windll.kernel32
    kernel.GetCurrentProcess.restype = C.c_void_p
    kernel.SetPriorityClass.argtypes = [C.c_void_p, C.c_ulong]
    if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
        raise OSError("Cannot set the worker to below-normal priority")


def bind(dll):
    require_adaptive_kv(dll)
    require_text_stream(dll)
    types = {
        "qt_version": ([], C.c_char_p),
        "qt_last_error": ([], C.c_char_p),
        "qt_init_default_params": ([C.POINTER(Init)], None),
        "qt_init": ([C.POINTER(Init)], C.c_void_p),
        "qt_free": ([C.c_void_p], None),
        "qt_tts_default_params": ([C.POINTER(Params)], None),
        "qt_synthesize": ([C.c_void_p, C.POINTER(Params), C.POINTER(Audio)], C.c_int),
        "qt_audio_free": ([C.POINTER(Audio)], None),
    }
    for name, (args, result) in types.items():
        fn = getattr(dll, name)
        fn.argtypes = args
        fn.restype = result
    if not dll.qt_version().decode().startswith("51512f1 "):
        raise RuntimeError("Unsupported qwentts.cpp build")
    init = Init()
    dll.qt_init_default_params(C.byref(init))
    if init.abi_version != 5:
        raise RuntimeError("Expected ABI 5")
    return init


class GenerationLimit(RuntimeError):
    """A capped output must not be reported as a complete utterance."""


class NativeVoice:
    """One context per process. Call render serially. All DLL callbacks are synchronous."""

    def __init__(self, device, *, baseline=False, cache_checksums=True):
        self.mode = "baseline" if baseline else "fast"
        self.ctx = None
        self.directory = None
        cfg, (embedding, flat, frames) = checked_files(cache_checksums=cache_checksums)
        self.embedding = (C.c_float * len(embedding))(*embedding)
        codes = np.array(flat, dtype=np.int32).reshape(16, frames)
        # Extend the quiet tail of this exact reference, never the output audio.
        self.codes = (
            codes.copy() if baseline else np.pad(codes, ((0, 0), (0, 8)), mode="edge")
        )
        configure(cfg, device)
        if not IS_MAC and not IS_LINUX:
            self.directory = os.add_dll_directory(str(ROOT / "native"))
        try:
            self.dll = C.CDLL(cfg["dll"])
            init = bind(self.dll)
            init.talker_path = cfg["model"].encode()
            init.codec_path = cfg["codec"].encode()
            init.max_batch = 1
            init.use_fa = not baseline
            self.ctx = self.dll.qt_init(C.byref(init))
            if not self.ctx:
                raise self._error()
        except BaseException:
            self.close()
            raise

    def _error(self):
        return RuntimeError(
            (self.dll.qt_last_error() or b"Native synthesis failed").decode(
                errors="replace"
            )
        )

    def close(self):
        if self.ctx:
            self.dll.qt_free(self.ctx)
            self.ctx = None
        if self.directory:
            self.directory.close()
            self.directory = None

    def warm(self):
        self.render("你好。", "zh", lambda _: None, warming=True)

    def render(self, line, lang, receive, *, warming=False):
        if not self.ctx:
            raise RuntimeError("Closed context")
        p = Params()
        self.dll.qt_tts_default_params(C.byref(p))
        p.text = complete_native_piece(line).encode()
        p.lang = LANGUAGES[lang].encode()
        p.ref_text = config.REFERENCE_TEXT.encode()
        p.ref_spk_emb = self.embedding
        p.ref_spk_dim = len(self.embedding)
        p.ref_codes = self.codes.ctypes.data_as(C.POINTER(C.c_int32))
        p.ref_T = self.codes.shape[1]
        p.seed = 21
        p.max_new_tokens = 9 if warming else MAX_FRAMES
        p.temperature = 0.81
        p.top_k = 50
        p.top_p = 1
        p.repetition_penalty = 1.05
        p.subtalker_temperature = 0.68
        p.subtalker_top_k = 50
        p.subtalker_top_p = 1
        trace = []
        errors = []
        start = time.perf_counter()

        @Cancel
        def cancel(_):
            return bool(errors) or time.perf_counter() - start > 65

        @Chunk
        def chunk(ptr, n, _):
            try:
                if not ptr or n <= 0:
                    raise RuntimeError("Invalid audio buffer")
                x = np.ctypeslib.as_array(ptr, shape=(n,)).copy()
                if not np.isfinite(x).all():
                    raise RuntimeError("Non-finite audio")
                trace.append((time.perf_counter() - start, n))
                receive(x)
                return True
            except BaseException as exc:
                errors.append(exc)
                return False

        p.cancel = cancel
        p.on_chunk = chunk
        out = Audio()
        try:
            status = self.dll.qt_synthesize(self.ctx, C.byref(p), C.byref(out))
        finally:
            self.dll.qt_audio_free(C.byref(out))
        if errors:
            raise errors[0]
        if status:
            raise self._error()
        if not trace:
            raise RuntimeError("Empty output")
        if not warming and sum(n for _, n in trace) >= MAX_FRAMES * HOP:
            raise GenerationLimit("生成达到 28.8 秒上限，请重写或缩短本句。")
        return trace
