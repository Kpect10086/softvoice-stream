"""Run with the 0.5.8 runtime Python. Verify the actual ABI parameters without loading a GPU."""
import ctypes as C
import sys
from pathlib import Path
from unittest import TestCase, main

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from softvoice_stream.http_api import choose
from softvoice_stream.runtime import NativeVoice, Params


class CaptureLibrary:
    def __init__(self):
        self.calls = []

    def qt_tts_default_params(self, params):
        C.cast(params, C.POINTER(Params)).contents.seed = 44

    def qt_synthesize(self, ctx, params, out):
        p = C.cast(params, C.POINTER(Params)).contents
        self.calls.append((p.lang, p.seed))
        return 0 if p.on_chunk((C.c_float * 1)(0.1), 1, None) else 1

    def qt_audio_free(self, out):
        pass


class VoiceTest(TestCase):
    def test_seed_used_by_warmup_auto_and_explicit_language(self):
        voice = NativeVoice.__new__(NativeVoice)
        voice.ctx = 1
        voice.dll = CaptureLibrary()
        voice.codes = np.zeros((16, 63), dtype=np.int32)
        voice.embedding = (C.c_float * 1)(0.0)
        voice.warm()
        self.assertEqual(voice.dll.calls[-1], (b"Chinese", 56))
        for lang, text, expected in [
            ("zh", "你好。", b"Chinese"),
            ("en", "Hello!", b"English"),
            ("ja", "こんにちは。", b"Japanese"),
        ]:
            for selection in (lang, "auto"):
                voice.render(text, choose(text, selection), lambda samples: None)
                self.assertEqual(voice.dll.calls[-1], (expected, 56))
        self.assertEqual(len(voice.dll.calls), 7)


if __name__ == "__main__":
    main()
