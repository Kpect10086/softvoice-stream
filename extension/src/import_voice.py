"""Offline profile builder for the pinned portable Python runtime."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from softvoice_stream.profiles import default_directory, prepare
from softvoice_stream.runtime import devices, select_device


def main():
    parser = argparse.ArgumentParser(description="Prepare one local SoftVoice profile.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--text", default="")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--device", default=0, type=int)
    parser.add_argument("--download", action="store_true",
                        help="Allow downloading verified Q8 encoder ranges for an uncached input.")
    args = parser.parse_args()
    profile = prepare(args.input, args.text, select_device(devices(), args.device),
                      args.directory or default_directory(), args.download)
    print(profile["path"])


if __name__ == "__main__":
    main()
