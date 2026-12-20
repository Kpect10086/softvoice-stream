"""Optional trusted-loopback speech endpoint. No connection to a bot or external provider."""

import http.server
import io
import json
import re
import socket
import sys
import threading

from .buffer import SR, pcm

LANG = ("zh", "en", "ja")


def choose(text, lang):
    if lang and lang != "auto":
        if lang not in LANG:
            raise ValueError("lang must be zh, en, ja or auto")
        return lang
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\u3400-\u9fff]", text):
        return "zh"
    return "en" if re.search("[A-Za-z]", text) else "zh"


def validate(s):
    if not isinstance(s, str) or not 1 <= len(s.strip()) <= 60 or "\0" in s:
        raise ValueError("input must be a single phrase with 1-60 characters")
    if not any(x.isalnum() for x in s):
        raise ValueError("no spoken text")
    return s.strip()


def wav(b):
    import wave

    f = io.BytesIO()
    with wave.open(f, "wb") as w:
        w.setparams((1, 2, SR, 0, "NONE", "not compressed"))
        w.writeframes(b)
    return f.getvalue()


class Local(http.server.ThreadingHTTPServer):
    daemon_threads = False
    allow_reuse_address = False
    block_on_close = True

    def __init__(self, worker, port=0, lang="auto", cache=True):
        self.worker = worker
        self.lang = lang
        self.slot = threading.Lock()
        self.cache = cache
        super().__init__(("127.0.0.1", port), Speech)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        http.server.HTTPServer.server_bind(self)


class Speech(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 6
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def start_headers(self, status, spec):
        self.send_response(status)
        for k, v in spec.items():
            self.send_header(k, str(v))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def reply(self, status, data, mime="application/json", **headers):
        self.start_headers(
            status, {"Content-Length": len(data), "Content-Type": mime, **headers}
        )
        self.wfile.write(data)

    def allowed(self):
        return (
            self.headers.get("Host") == "127.0.0.1:" + str(self.server.server_port)
            and not any(
                k in self.headers
                for k in ["Origin", "Transfer-Encoding", "Sec-Fetch-Site"]
            )
            and self.client_address[0] == "127.0.0.1"
        )

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, b"{}")
        if self.path != "/health":
            return self.reply(404, b"{}")
        self.reply(
            200,
            json.dumps(
                dict(
                    ready=True,
                    rate=SR,
                    mode=self.server.worker.mode,
                    stable=self.server.worker.stable,
                    cache=self.server.worker.cache.status(),
                )
            ).encode(),
        )

    def do_POST(self):
        if not self.allowed():
            return self.reply(403, b"{}")
        if self.path != "/v1/audio/speech":
            return self.reply(404, b"{}")
        try:
            if len(self.headers.get_all("Content-Length", [])) != 1:
                raise ValueError("length")
            size = int(self.headers.get("Content-Length", "-1"))
            if (
                not 1 <= size <= 4096
                or self.headers.get_content_type() != "application/json"
            ):
                return self.reply(400, b"{}")
            req = json.loads(self.rfile.read(size).decode("utf8"))
            if not isinstance(req, dict):
                raise ValueError("expected a JSON object")
            text = validate(req.get("input"))
            text.encode("utf8")
            lang = choose(text, req.get("language", req.get("lang", self.server.lang)))
            stream = req.get("stream", False)
            if type(stream) is not bool or req.get(
                "response_format", "pcm" if stream else "wav"
            ) != ("pcm" if stream else "wav"):
                raise ValueError("for stream=true use pcm, otherwise wav")
        except (ValueError, TypeError, RecursionError):
            return self.reply(400, b'{"error":"check input, language and format"}')
        if not self.server.slot.acquire(False):
            return self.reply(429, b'{"error":"busy"}', **{"Retry-After": "1"})
        blocks = []
        begun = False

        def send(x):
            nonlocal begun
            b = pcm(x).tobytes()
            if not stream:
                blocks.append(b)
                return
            if not begun:
                begun = True
                self.start_headers(
                    200,
                    {
                        "Content-Type": "application/octet-stream",
                        "Transfer-Encoding": "chunked",
                        "X-TTS-Sample-Rate": SR,
                        "X-TTS-Channels": 1,
                        "X-TTS-Stream": "pcm_s16le",
                    },
                )
            for i in range(0, len(b), 30720):
                block = b[i : i + 30720]
                self.wfile.write(("%x\r\n" % len(block)).encode() + block + b"\r\n")

        try:
            self.server.worker.synth(text, lang, send, cache=self.server.cache)
            if stream:
                self.wfile.write(b"0\r\n\r\n")
            else:
                self.reply(200, wav(b"".join(blocks)), "audio/wav")
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("Synthesis error:", type(e).__name__, file=sys.stderr)
            if not begun:
                self.reply(500, b'{"error":"synthesis failed"}')
            self.close_connection = True
        finally:
            self.server.slot.release()
