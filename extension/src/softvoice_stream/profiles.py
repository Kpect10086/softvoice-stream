"""Local voice selection. Only trusted configuration may supply paths."""
import ctypes as C
import hashlib
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from coopanion_soft_voice import reference_cache, voice_pack
from .import_weights import extract, ImportFailure

FORMAT = "softvoice-0.5.8-icl-v1"


def local_file(value):
    if not isinstance(value, str) or not re.match(r"^[a-zA-Z]:[\\/]", value) or ":" in value[2:]:
        raise ImportFailure("音色文件需要本机绝对路径")
    path = Path(value).resolve(strict=True)
    if not re.match(r"^[a-zA-Z]:[\\/]", str(path)) or not path.is_file():
        raise ImportFailure("未找到本机音色文件")
    return path


def validate_text(text):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 300 or "\0" in text:
        raise ImportFailure("请填写 1–300 字的参考音频逐字稿")
    text.encode("utf8")
    return text.strip()


def read_reference(path, text):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as arc:
            if any(m.compress_type not in (0, 8) for m in arc.infolist()):
                raise ImportFailure("请使用标准 ZIP 或 Deflate 压缩")
        manifest, data = voice_pack.read_zip(path)
        validate_text(manifest["referenceText"])
    elif path.suffix.lower() == ".wav":
        if path.stat().st_size > voice_pack.MAX_AUDIO:
            raise ImportFailure("请提供 3–15 秒的 24 kHz 单声道 PCM16 WAV")
        data = path.read_bytes()
        manifest = voice_pack.validate(dict(
            format="local-voice-pack", version=1, language="Chinese",
            id="local-voice", name="Local voice", referenceText=validate_text(text),
            sha256=hashlib.sha256(data).hexdigest()), data)
    else:
        raise ImportFailure("请选择 WAV、轻核音色包 ZIP 或 .svvoice 文件")
    return manifest, data


def key_for(digest, text):
    return hashlib.sha256((FORMAT + ":" + digest + ":" + text).encode()).hexdigest()


def read_profile(path, expected=None):
    if path.stat().st_size > 100000:
        raise ImportFailure("音色特征文件过大")
    doc = json.loads(path.read_text(encoding="utf8"))
    raw = doc["payload"]
    if hashlib.sha256(raw.encode()).hexdigest() != doc["sha256"]:
        raise ImportFailure("音色特征校验失败，请重新导入")
    obj = json.loads(raw)
    text = validate_text(obj["text"])
    key = key_for(obj["audioHash"], text)
    if obj["format"] != FORMAT or (expected and expected != key):
        raise ImportFailure("音色特征版本或参考音频不匹配")
    emb, codes, frames = reference_cache.validate(obj)
    if not re.fullmatch(r"[0-9a-f]{64}", obj["audioHash"]) or max(map(abs, emb)) > 100:
        raise ImportFailure("音色特征超出范围，请重新导入")
    return dict(key=key, text=text, embedding=emb, codes=codes, frames=frames, path=path)


def prepare(path, text, device, directory, download=False):
    path = local_file(path)
    if path.suffix.lower() == ".svvoice":
        return read_profile(path)
    if path.stat().st_size > voice_pack.MAX_ZIP:
        raise ImportFailure("请使用 2 MiB 以内的音色包或 3–15 秒参考 WAV")
    manifest, data = read_reference(path, text)
    text = manifest["referenceText"]
    key = key_for(manifest["sha256"], text)
    dest = Path(directory).resolve() / (key + ".svvoice")
    if dest.exists():
        return read_profile(dest, key)
    if download is not True:
        raise ImportFailure("新音色尚未提取，请允许首次下载编码器，或选择已提取的 .svvoice 文件")
    dest.parent.mkdir(parents=True, exist_ok=True)
    emb, codes, frames = extract(dest.parent, device, manifest, data)
    raw = json.dumps(dict(format=FORMAT, audioHash=manifest["sha256"], text=text,
                          embedding=emb, codes=codes, frames=frames),
                     ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    doc = json.dumps(dict(payload=raw, sha256=hashlib.sha256(raw.encode()).hexdigest()),
                     ensure_ascii=False)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as fp:
        temp = Path(fp.name)
    try:
        temp.write_text(doc, encoding="utf8")
        read_profile(temp, key)
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)
    return read_profile(dest, key)


def apply_profile(voice, profile):
    # Before first warmup only. A different speaker always gets a fresh context.
    if profile is None:
        return
    values = profile["embedding"]
    voice.embedding = (C.c_float * len(values))(*values)
    voice.codes = np.asarray(profile["codes"], dtype=np.int32).reshape(16, profile["frames"])
    voice.reference_text = profile["text"]


def default_directory():
    return Path(os.environ["LOCALAPPDATA"]) / "SoftVoice-Stream" / "voices"

