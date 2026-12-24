"""Single-utterance helper. Launched with the bundled Python in isolated mode."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / sub) for sub in (".", ".macos", "vendor")]

from softvoice_stream.app import quiet_native_logs
from softvoice_stream.apple import Playback
from softvoice_stream.buffer import pcm
from softvoice_stream.http_api import choose, validate
from softvoice_stream.runtime import NativeVoice, devices, select_device
from softvoice_stream.worker import Worker


def main():
    text, language = json.loads(sys.stdin.buffer.readline(4096))
    text = validate(text)
    language = choose(text, language)
    quiet_native_logs()
    # App bundles can be read-only. Check the models without writing receipts.
    cpu = "--cpu" in sys.argv
    print("SV:device", flush=True)
    device = dict(index=0, kind="CPU") if cpu else select_device(devices(), 0)
    print("SV:model", flush=True)
    with Worker(NativeVoice(device, cache_checksums=False), stable=True) as worker:
        pending = []
        if cpu:
            # Keep slow machines from starving the output during an utterance.
            print("SV:synth", flush=True)
            worker.synth(text, language, lambda b: pending.append(pcm(b)), cache=False)
        print("SV:output", flush=True)
        with Playback(silent="--silent" in sys.argv) as output:
            if cpu:
                for block in pending:
                    output.send(block)
            else:
                print("SV:synth", flush=True)
                worker.synth(text, language, lambda block: output.send(pcm(block)), cache=False)
            print("SV:drain", flush=True)
            if not output.total:
                raise RuntimeError("No audio")


if __name__ == "__main__":
    main()
