"""A single resident, fixed-voice worker. JSON on stdio, no network listener."""
import base64
import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from softvoice_stream.runtime import NativeVoice, SYNTHESIS_SEED, devices, select_device
from softvoice_stream.worker import Worker
from softvoice_stream.http_api import choose, validate, wav
from softvoice_stream.buffer import pcm, SR
from softvoice_stream.profiles import ImportFailure, apply_profile, default_directory, prepare

def phrases(text):
    if not isinstance(text, str) or "\0" in text or not 1 <= len(text.strip()) <= 300:
        raise ValueError("input")
    text.encode("utf8")
    text = text.strip()
    result = []
    while len(text) > 60:
        cut = None
        # Prefer a sentence ending, then a clause or a space between words.
        for pattern in (r'[。！？!?；;\n]|[.](?=\s)', r'[，、,:：…]', r'\s'):
            stops = [m.end() for m in re.finditer(pattern, text[:60]) if m.end() >= 10]
            if stops:
                cut = stops[-1]
                break
        if cut is None:
            cut = 60
            while cut > 0 and text[cut - 1].isascii() and text[cut - 1].isalnum() and text[cut].isascii() and text[cut].isalnum():
                cut -= 1
            if not cut:
                raise ValueError("overlong word")
        part, text = text[:cut].strip(), text[cut:].lstrip()
        if any(c.isalnum() for c in part):
            result.append(validate(part))
    if any(c.isalnum() for c in text):
        result.append(validate(text))
    if not result:
        raise ValueError("no speech")
    return result


def report(**result):
    print(json.dumps(result, ensure_ascii=True, separators=(",", ":")), flush=True)


def play(blocks, errors):
    try:
        import sounddevice as sd
        with sd.RawOutputStream(samplerate=SR, channels=1, dtype="int16", latency="low") as stream:
            while True:
                block = blocks.get()
                if block is None:
                    break
                stream.write(block)
    except Exception as error:
        errors.append(error)


def request(worker, data):
    lines = phrases(data["text"])
    language = data.get("language", "auto")
    playback = data["mode"] == "play"
    volume = max(0, min(100, int(data["volume"]))) / 100
    cache = data["cache"] is True
    if not cache:
        worker.cache.clear()
    started = time.perf_counter()
    first = None
    samples = 0
    payload = bytearray()
    blocks = queue.Queue()
    errors = []
    if playback:
        thread = threading.Thread(target=play, args=(blocks, errors), daemon=True)
        thread.start()

    def send(x):
        nonlocal first, samples
        if errors:
            raise errors[0]
        if first is None:
            first = (time.perf_counter() - started) * 1000
        samples += len(x)
        if samples > SR * 150:
            raise ValueError("duration")
        if playback:
            blocks.put(pcm(x * volume).tobytes())
        else:
            payload.extend(pcm(x).tobytes())

    hits = 0
    try:
        for line in lines:
            meta = worker.synth(line, choose(line, language), send, cache=cache)
            hits += int(meta["hit"])
    finally:
        if playback:
            blocks.put(None)
            thread.join()
    if errors:
        raise errors[0]
    if not samples:
        raise RuntimeError("silent")
    result = dict(ok=True, rate=SR, firstChunkMs=round(first, 1), samples=samples,
                  hits=hits, parts=len(lines))
    if not playback:
        result["audio"] = base64.b64encode(wav(bytes(payload))).decode("ascii")
    return result


def main():
    with open(os.devnull, "w") as null:
        os.dup2(null.fileno(), sys.stderr.fileno())
    gpu = select_device(devices(), int(sys.argv[1]))
    profile = None
    if sys.argv[2:] == ["--voice"]:
        try:
            data = json.loads(sys.stdin.readline(16384))
            profile = prepare(data["voiceFile"], data["referenceText"], gpu,
                              default_directory(), data["download"])
        except ImportFailure as exc:
            return report(ready=False, reason=str(exc))
        except FileNotFoundError:
            return report(ready=False, reason="未找到音色文件，请核对本机路径。")
        except Exception as exc:
            return report(ready=False, reason="音色导入失败（" + type(exc).__name__ +
                          "）。请检查录音格式、可用内存和模型下载网络。不会回退到其他音色。")
    with Worker(NativeVoice(gpu)) as worker:
        apply_profile(worker.voice, profile)
        worker.voice.warm()
        report(ready=True, gpu=gpu["name"], mode=worker.mode, rate=SR, seed=SYNTHESIS_SEED,
               voice="custom" if profile else "builtin")
        for raw in sys.stdin:
            try:
                data = json.loads(raw)
                report(**request(worker, data))
            except Exception as error:
                report(ok=False, error=type(error).__name__)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        report(ready=False, error=type(error).__name__)
        sys.exit(1)

