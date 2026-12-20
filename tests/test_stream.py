"""CPU-only integration and regression tests using a deterministic fake decoder."""

import http.client
import io
import json
import unittest
import wave
from contextlib import closing

import numpy as np

from softvoice_stream.benchmark import endpoint, measure, plan, timings
from softvoice_stream.buffer import Gate, pcm, quiet_prefix
from softvoice_stream.http_api import choose, validate, wav
from softvoice_stream.worker import Worker


class Fake:
    mode = "simulated"

    def __init__(self):
        self.count = 0

    def render(self, line, lang, send):
        self.count += 1
        a = np.r_[np.zeros(2700), np.sin(np.arange(3060) * 0.07) * 0.15].astype("f4")
        send(a[:1920])
        send(a[1920:])
        if line == "error":
            raise RuntimeError("incomplete")
        return [(0.03, 1920), (0.06, 3840)]

    def close(self):
        pass


class Alarm:
    def __init__(self, duration, fn):
        self.fn = fn
        self.cancelled = False

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


class Cases(unittest.TestCase):
    def test_suffix_preserves_breath_pause_and_tail(self):
        for ms in (0, 1, 78, 128, 238, 501, 960, 1600):
            for stable in (True, False):
                x = np.r_[
                    np.zeros(ms * 24),
                    np.ones(120) * 0.0006,
                    np.zeros(720),
                    np.ones(9400) * 0.07,
                    np.zeros(5200),
                    np.ones(7200) * 0.19,
                ].astype("f4")
                parts = []
                g = Gate(parts.append, stable)
                for i in range(0, len(x), 1920):
                    g.push(x[i : i + 1920], i / 120000)
                g.flush()
                self.assertLessEqual(g.skip, ms * 24)
                self.assertTrue(np.array_equal(np.concatenate(parts), x[g.skip :]))

    def test_timer_race(self):
        for when in ("early", "deadline", "abort", "flush"):
            y = np.r_[np.zeros(3400), np.ones(10040) * 0.1].astype("f4")
            sent = []
            g = Gate(sent.append, timer=Alarm)
            g.push(y[:1920], 0.07)
            g.push(y[1920:5760], 0.16)
            a = g.pending
            self.assertIsNotNone(a)
            if when == "abort":
                g.abort()
                a.fn()
                self.assertFalse(sent)
                continue
            if when == "deadline":
                a.fn()
            if when != "flush":
                g.push(y[5760:], 0.217)
            g.flush()
            a.fn()
            self.assertTrue(
                np.array_equal(
                    np.concatenate(sent),
                    y[g.skip : 5760 if when == "flush" else len(y)],
                )
            )

    def test_cache_exact_key_and_failed_generation(self):
        with Worker(Fake()) as w:
            for lang, hit in (("ja", False), ("ja", True), ("zh", False)):
                self.assertEqual(w.synth("test", lang, lambda x: None)["hit"], hit)
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    w.synth("error", "en", lambda x: None)
            self.assertEqual(w.voice.count, 4)
        self.assertEqual(w.cache.status()["bytes"], 0)

    def test_offline(self):
        self.assertEqual(quiet_prefix(np.r_[np.zeros(400), 0.01]), 208)
        self.assertEqual(quiet_prefix(np.zeros(960)), 0)
        with wave.open(io.BytesIO(wav(pcm(np.ones(10) * 0.125).tobytes()))) as f:
            self.assertEqual(
                (f.getnframes(), f.getframerate(), f.getnchannels(), f.getsampwidth()),
                (10, 24000, 1, 2),
            )

    def test_simulated_gap(self):
        r = timings(
            [[20.0, 2400], [127.0, 2400]], np.r_[np.zeros(480), np.ones(4320) * 328]
        )
        self.assertEqual(
            [r[k] for k in ("first", "lead", "onset", "gap", "smooth")],
            [20.0, 20.0, 40.0, 7.0, 47.0],
        )

    def test_plan_is_balanced(self):
        calls = list(plan([("k", "en", "OK")], True, False))
        self.assertEqual(
            [a[4] for a in calls], ["baseline", "fast", "fast", "baseline"]
        )

    def test_input(self):
        for text in ("", "!", "x" * 61, "a\0b", None):
            with self.assertRaises(ValueError):
                validate(text)
        self.assertEqual(
            [choose(x, "auto") for x in ("Hello", "今天", "ねえ")], ["en", "zh", "ja"]
        )
        self.assertEqual(choose("東京", "ja"), "ja")

    def test_http(self):
        with Worker(Fake()) as w, endpoint(w, True) as pair:
            self.assertFalse(measure(pair, "ja", "試験")["hit"])
            self.assertTrue(measure(pair, "ja", "試験")["hit"])
            for body, headers, expected in [
                ({"input": "Test"}, {"Origin": "https://example.invalid"}, 403),
                ({"input": "Test"}, {"Host": "example.invalid"}, 403),
                ({"input": "Test", "stream": True, "response_format": "wav"}, {}, 400),
                ({"input": "Test", "language": "bad"}, {}, 400),
                ({"input": "Test"}, {}, 200),
            ]:
                with closing(
                    http.client.HTTPConnection("127.0.0.1", pair[0], timeout=3)
                ) as c:
                    c.request(
                        "POST",
                        "/v1/audio/speech",
                        json.dumps(body),
                        {"Content-Type": "application/json", **headers},
                    )
                    rsp = c.getresponse()
                    self.assertEqual(rsp.status, expected)
                    if expected == 200:
                        self.assertEqual(rsp.read()[:4], b"RIFF")

    def test_health(self):
        with Worker(Fake()) as w, endpoint(w, True) as pair:
            with closing(
                http.client.HTTPConnection("127.0.0.1", pair[0], timeout=3)
            ) as c:
                c.request("GET", "/health")
                self.assertEqual(
                    json.loads(c.getresponse().read())["mode"], "simulated"
                )
