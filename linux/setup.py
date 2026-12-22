"""Build the pinned speech-only runtime for native x86-64 Linux (CPU or Vulkan)."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
# Share the exact archive verification, source pins and patch order with macOS.
from macos.setup import LIGHT, QWEN, GGML, PATCHES, checkout, digest, extract, run

INSTALL = HERE.parent / ".linux"


def build(tmp, out, jobs, backend):
    light, src, obj = tmp / "light", tmp / "qwen", tmp / "build"
    checkout(light, "scarlet20252025-cloud/coopanion-soft-voice", LIGHT)
    checkout(src, "ServeurpersoCom/qwentts.cpp", QWEN)
    checkout(src / "ggml", "ggml-org/ggml", GGML)
    for patch in PATCHES:
        run("git", "apply", light / "evidence" / patch, cwd=src)
    if backend == "vulkan":
        run("git", "apply", HERE / "patches/ggml-vulkan-shutdown.patch", cwd=src / "ggml")
    run("cmake", "-S", src, "-B", obj, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
        "-DGGML_METAL=OFF", "-DGGML_CUDA=OFF",
        "-DGGML_VULKAN=" + ("ON" if backend == "vulkan" else "OFF"),
        "-DGGML_OPENMP=OFF", "-DGGML_BLAS=OFF", "-DGGML_NATIVE=ON",
        "-DQWEN_SHARED=ON", "-DBUILD_SHARED_LIBS=OFF", "-DCMAKE_POSITION_INDEPENDENT_CODE=ON")
    run("cmake", "--build", obj, "--target", "qwen", "-j", str(jobs))
    shutil.copytree(light / "src/coopanion_soft_voice", out / "coopanion_soft_voice")
    library = out / "libqwen.so"
    shutil.copy2(obj / library.name, library)
    (out / "build.json").write_text(json.dumps({
        "sha256": digest(library), "light": LIGHT, "qwen": QWEN, "ggml": GGML,
        "backend": "Vulkan" if backend == "vulkan" else "CPU",
    }, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path, help="existing official v0.5.8 ZIP")
    ap.add_argument("--backend", choices=("cpu", "vulkan"), default="cpu",
                    help="CPU-only (default), or Vulkan with a CPU fallback")
    ap.add_argument("-j", type=int, default=4, help="parallel build jobs")
    args = ap.parse_args()
    if sys.platform != "linux" or platform.machine() != "x86_64" or sys.version_info < (3, 11):
        ap.error("Use native x86-64 Python 3.11 or newer on Linux")
    if not 1 <= args.j <= 32:
        ap.error("Expected 1 to 32 build jobs")
    if os.path.lexists(INSTALL):
        ap.error(f"Move the existing {INSTALL} aside before rebuilding")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=HERE.parent, prefix=".runtime-linux-") as temp:
        tmp = Path(temp)
        out = tmp / "runtime"
        extract(args.archive, out)
        build(tmp, out, args.j, args.backend)
        out.rename(INSTALL)
    print(f"Built the {args.backend} runtime. Next: ./linux/run.sh --devices")


if __name__ == "__main__":
    main()
