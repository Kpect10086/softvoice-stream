"""Build the pinned speech-only runtime for native arm64 Python on macOS."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
INSTALL = HERE.parent / ".macos"
LIGHT = "74dc93ab7fb614b719f9da5ed2d2beec61fbc2f0"
QWEN = "51512f129a7419567f4b8abfb06801451789b8f1"
GGML = "2eddaf94a8cdbbf1c30017d28313cd661a9da543"
ARCHIVE_SHA256 = "1fdc5b3d57c4ddf0cfffcd57b02baf4b54cbd9a02f525bf971758f23f40ce4d8"
PATCHES = (
    "2026-10-12-native/qwentts-experiment.patch",
    "2026-10-12-native/qwentts-kv-context.patch",
    "2026-10-14-compact-native/qwentts-compact-graphs.patch",
    "2026-10-14-text-rows/qwentts-text-rows.patch",
    "2026-10-15-vram/qwentts-progressive-kv.patch",
)
FILES = ("portable-manifest.json", "voice-features.json",
         "models/model-speech-only-Q8.gguf", "models/codec-speech-only-Q8.gguf")


def digest(src):
    with src.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def extract(archive, dest):
    if digest(archive) != ARCHIVE_SHA256:
        raise ValueError("Expected the unmodified QingHe v0.5.8 Windows release ZIP")
    with zipfile.ZipFile(archive) as z:
        for name in FILES:
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(name) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out)


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)


def checkout(dest, repo, revision):
    run("git", "init", "-q", dest)
    run("git", "fetch", "--depth=1", "--no-tags", f"https://github.com/{repo}.git",
        revision, cwd=dest)
    run("git", "checkout", "-q", "--detach", revision, cwd=dest)
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=dest).decode().strip() != revision:
        raise RuntimeError(f"Revision mismatch for {repo}")


def build(tmp, out, jobs):
    light, src, obj = tmp / "light", tmp / "qwen", tmp / "build"
    checkout(light, "scarlet20252025-cloud/coopanion-soft-voice", LIGHT)
    checkout(src, "ServeurpersoCom/qwentts.cpp", QWEN)
    checkout(src / "ggml", "ggml-org/ggml", GGML)
    for patch in PATCHES:
        run("git", "apply", light / "evidence" / patch, cwd=src)
    run("git", "apply", HERE / "patches/qwentts.patch", cwd=src)
    run("git", "apply", HERE / "patches/ggml.patch", cwd=src / "ggml")
    run("cmake", "-S", src, "-B", obj, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        "-DGGML_METAL=ON", "-DGGML_METAL_EMBED_LIBRARY=ON", "-DGGML_CUDA=OFF",
        "-DGGML_VULKAN=OFF", "-DGGML_OPENMP=OFF", "-DGGML_BLAS=OFF",
        "-DGGML_NATIVE=ON", "-DQWEN_SHARED=ON", "-DBUILD_SHARED_LIBS=OFF")
    run("cmake", "--build", obj, "--target", "qwen", "-j", str(jobs))
    shutil.copytree(light / "src/coopanion_soft_voice", out / "coopanion_soft_voice")
    library = out / "libqwen.dylib"
    shutil.copy2(obj / library.name, library)
    audio = out / "audio.dylib"
    run("clang", "-std=c11", "-O2", "-Wall", "-Wextra", "-dynamiclib", HERE / "audio.c",
        "-install_name", "@rpath/audio.dylib",
        "-framework", "AudioToolbox", "-framework", "CoreAudio", "-o", audio)
    receipt = {"sha256": digest(library), "audio": digest(audio),
               "light": LIGHT, "qwen": QWEN, "ggml": GGML}
    (out / "build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path, help="existing official v0.5.8 ZIP")
    ap.add_argument("-j", type=int, default=4, help="parallel build jobs")
    args = ap.parse_args()
    if sys.platform != "darwin" or platform.machine() != "arm64" or sys.version_info < (3, 11):
        ap.error("Use native arm64 Python 3.11 or newer on macOS")
    if not 1 <= args.j <= 32:
        ap.error("Expected 1 to 32 build jobs")
    if os.path.lexists(INSTALL):
        ap.error(f"Move the existing {INSTALL} aside before rebuilding")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=HERE.parent, prefix=".runtime-macos-") as temp:
        tmp = Path(temp)
        out = tmp / "runtime"
        extract(args.archive, out)
        build(tmp, out, args.j)
        out.rename(INSTALL)
    print("Built the Metal runtime. Next: ./macos/run.sh --devices")


if __name__ == "__main__":
    main()
