"""Exercise a trusted preview ZIP on macOS. Applies restrictions only to test children."""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

PROFILE = r"""
(version 1)
(allow default)
(deny network*)
(deny file-read* file-write*
    (subpath "/Users") (subpath "/Volumes") (subpath "/Applications")
    (subpath "/opt") (subpath "/usr/local") (subpath "/Library/Developer")
    (subpath "/Library/Frameworks") (subpath "/usr/bin"))
(deny file-write* (subpath (param "APP")))
"""

CONTROL = """
import errno, socket, sys
from pathlib import Path
for f in sys.argv[1:]:
    try:
        open(f,'rb').close()
    except PermissionError:
        continue
    raise RuntimeError('host path readable')
with socket.socket() as s:
    result=s.connect_ex(('127.0.0.1', 9))
    if result not in (errno.EPERM, errno.EACCES):
        raise RuntimeError(('network restriction not confirmed',result))
print('DENIED network, host files and developer tool')
"""

# Only the stop test instruments the callback. Normal runs invoke listen.py directly.
STOP = """
import runpy,sys
from pathlib import Path
base=Path.cwd()
sys.path[:0]=[str(base),str(base/'.macos'),str(base/'vendor')]
from softvoice_stream.apple import Playback
send=Playback.send
def interrupt(self,x):
    send(self,x)
    if self.total >= 12000:
        import os,signal
        os.kill(os.getpid(), signal.SIGTERM)
Playback.send=interrupt
runpy.run_path('listen.py',run_name='__main__')
"""


def require(test, msg):
    if not test:
        raise RuntimeError(msg)


def verify(archive, *, cpu=False):
    with tempfile.TemporaryDirectory(prefix="Voice Test 试听 ", dir="/private/tmp") as root:
        work = Path(root)
        subprocess.run(["ditto", "-x", "-k", archive, work], check=True)
        app = work / "SoftVoice.app"
        res = app / "Contents/Resources"
        python = res / "python/bin/python3.12"
        check = ["codesign", "--verify", "--deep", "--strict", app]
        subprocess.run(check, check=True)
        home = work / "home"
        home.mkdir()
        cmd = ["/usr/bin/sandbox-exec", "-D", f"APP={app}", "-p", PROFILE,
               python, "-I", "-B", "-S"]
        env = dict(PATH="/nonexistent", HOME=str(home), TMPDIR=root+"/", LANG="en_US.UTF-8")

        def run(args, line="", lang="auto", expected=0, profile=PROFILE):
            child = cmd.copy()
            child[child.index(PROFILE)] = profile
            proc = subprocess.run(child + args, env=env, cwd=res, capture_output=True,
                                  input=json.dumps([line, lang]).encode()+b"\n", timeout=120)
            if proc.returncode != expected:
                print(proc.stderr.decode(errors="replace")[-1300:], file=sys.stderr)
                raise RuntimeError(f"child status {proc.returncode}, expected {expected}")
            return (proc.stdout+proc.stderr).decode(errors="replace")

        marker = Path(__file__).resolve()
        require(marker.is_relative_to("/Users") and Path("/usr/bin/clang").exists(),
                "Run from a checkout under /Users on the developer Mac")
        print(run(["-c", CONTROL, marker, "/usr/bin/clang"]).strip(), flush=True)
        mode = ["--cpu"] if cpu else []
        listen = ["listen.py", "--silent", *mode]
        tests = [("zh", "风吹过竹林，远处传来清脆的钟声。"),
                 ("en", "A green boat crossed the river just before sunrise."),
                 ("ja", "明日の朝は、駅の前で会いましょう。")]
        for lang, line in tests:
            output = run(listen, line)
            expected_order = ("SV:synth", "SV:output") if cpu else ("SV:output", "SV:synth")
            first, second = expected_order
            require(0 <= output.find(first) < output.find(second) < output.find("SV:drain"),
                    "Unexpected synthesis and playback order")
            require(re.search(r"· [1-9][0-9]* 帧 · 欠载 0 次", output), output[-500:])
            print(lang, output.strip(), flush=True)
        run(["-c", STOP, "--silent", *mode], "让我们从第一站开始，一起看看接下来会遇到哪些有趣的风景。",
            expected=-signal.SIGTERM)
        output = run(listen, "现在重新开始播放。")
        require("欠载 0 次" in output, "replay failed")
        print("SIGTERM and replay", output.strip(), flush=True)
        subprocess.run(check, check=True)
        for path, reason in ((".macos/models/codec-speech-only-Q8.gguf", "codec-speech-only"),
                             ("vendor/numpy", "numpy")):
            file = res / path
            saved = work / file.name
            file.rename(saved)
            try:
                msg = run(listen, "缺少组件时不得回退。", expected=1)
                require(reason in msg and "Core Audio ·" not in msg, msg[-400:])
                print("Expected failure without", path, flush=True)
            finally:
                saved.rename(file)
        subprocess.run(check, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cpu", action="store_true", help="Verify full-phrase CPU playback")
    args = parser.parse_args()
    verify(args.archive.resolve(strict=True), cpu=args.cpu)
