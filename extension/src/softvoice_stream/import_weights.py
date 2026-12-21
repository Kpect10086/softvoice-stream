"""Rebuild only the exact upstream Q8 files for one isolated import."""
import hashlib
import json
import shutil
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from coopanion_soft_voice import native_engine, reference_cache, voice_pack
from .runtime import checked_files, check_ram

BASE = "https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/resolve/b7ee2e8c7459c3bea99da23e3d178125a7d1713c/"
# Output spans are exclusive at the right. An integer source offset means
# identical tensor data in the installed 0.5.8 file. Other spans are remote.
FILES = {
    "model": ("qwen-talker-0.6b-base-Q8_0.gguf", 992615488, [
        (0, 5954368, None),
        (5954368, 29976640, None),
        (29976640, 992615488, 5949312),
    ]),
    "codec": ("qwen-tokenizer-12hz-Q8_0.gguf", 291150624, [
        (0, 29760, None),
        (29760, 167746080, 20352),
        (167746080, 224041760, None),
        (224041760, 257596192, 167736672),
        (257596192, 291150624, None),
    ]),
}


class ImportFailure(ValueError):
    pass


def copy_exact(src, dst, size):
    while size:
        data = src.read(min(1024 * 1024, size))
        if not data:
            raise ImportFailure("模型数据不完整")
        dst.write(data)
        size -= len(data)


def fetch(url, start, stop, total, dst):
    req = urllib.request.Request(url, headers={
        "Range": f"bytes={start}-{stop-1}", "Accept-Encoding": "identity",
    })
    with urllib.request.urlopen(req, timeout=45) as response:
        if (urlsplit(response.url).scheme != "https" or response.status != 206 or
                response.headers.get("Content-Range") != f"bytes {start}-{stop-1}/{total}"):
            raise ImportFailure("模型源未返回指定片段，请检查网络或代理")
        copy_exact(response, dst, stop - start)


def rebuild(work, cfg, transfer=fetch):
    cfg = dict(cfg)
    cfg.pop("speechOnly")
    cfg["dllDirectories"] = [str(Path(cfg["dll"]).parent)]
    for key, (name, size, spans) in FILES.items():
        path = work / name
        with path.open("xb") as dst, open(cfg[key], "rb") as src:
            for begin, end, offset in spans:
                if dst.tell() != begin:
                    raise ImportFailure("文件片段错位")
                if offset is None:
                    transfer(BASE + name, begin, end, size, dst)
                else:
                    src.seek(offset)
                    copy_exact(src, dst, end - begin)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != native_engine.MODEL_HASHES[key]:
                raise ImportFailure("完整模型 SHA-256 校验失败")
        cfg[key] = str(path)
    (work / "native-runtime.json").write_text(json.dumps(cfg), encoding="utf8")
    return cfg


def extract(directory, device, manifest, audio, transfer=fetch):
    if shutil.disk_usage(directory).free < 1600 * 1024**2:
        raise ImportFailure("临时目录所在磁盘至少需 1.6 GiB 可用空间")
    check_ram(4)
    cfg, _ = checked_files()
    with tempfile.TemporaryDirectory(dir=directory, prefix="sv-import-") as tmp:
        work = Path(tmp)
        (work / "voice.json").write_text(json.dumps(manifest), encoding="utf8")
        (work / "reference.wav").write_bytes(audio)
        voice_pack.load(work)
        rebuild(work, cfg, transfer)
        engine = native_engine.NativeEngine(work, voice_pack=work, device_name=device["name"],
                                            use_reference_cache=False)
        try:
            v = engine.voice
            return reference_cache.validate(dict(
                embedding=list(v.ref_spk_emb[:v.ref_spk_dim]),
                codes=list(v.ref_codes[:16*v.ref_T]), frames=v.ref_T))
        finally:
            engine.close()

