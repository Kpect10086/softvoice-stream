"""Build a local ad-hoc Apple Silicon preview from a clean macOS source build."""
import argparse
from importlib import metadata
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import setup as build

RUNTIME = ROOT / ".macos"
LIGHT = "coopanion_soft_voice"
MODULES = (
    "__init__", "config", "integrity_cache", "memory_policy", "native_abi",
    "native_capabilities", "native_engine", "pcm_cache", "reference_cache", "speech_text",
)
STREAM = ("__init__", "app", "apple", "buffer", "http_api", "runtime", "worker")
VOICE = "soft-child-design-2.wav"
EXCLUDE = ("__pycache__", "*.pyc", ".DS_Store", "._*", "tests", "test", "site-packages",
           "tkinter", "_tkinter*", "idlelib", "ensurepip", "config-3.12*", "venv", "turtledemo")


def copy(src, dest):
    if src.is_symlink() or not src.is_file():
        raise ValueError(f"Expected a regular file: {src}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def tree(src, dest):
    shutil.copytree(src, dest, symlinks=True, copy_function=shutil.copyfile,
                    ignore=shutil.ignore_patterns(*EXCLUDE))


def python_runtime(res):
    base = Path(sys.base_prefix)
    if (sys.version_info[:3] != (3, 12, 13) or
            (base / "BUILD").read_text().strip() != "20260602"):
        raise ValueError("Use python-build-standalone 3.12.13+20260602 (arm64)")
    dist = metadata.distribution("numpy")
    if dist.version != "2.5.5":
        raise ValueError("Expected NumPy 2.5.5")
    py = res / "python/bin/python3.12"
    copy(base / "bin/python3.12", py)
    py.chmod(0o755)
    lib = Path("lib/python3.12")
    tree(base / lib, res / "python" / lib)
    config = res / "python" / lib / "_sysconfigdata__darwin_darwin.py"
    if config.is_symlink():
        raise ValueError("Unexpected sysconfig symlink")
    config.write_text(config.read_text().replace(str(base), "/opt/softvoice-python"))
    tree(dist.locate_file("numpy"), res / "vendor/numpy")
    tree(dist.locate_file(f"numpy-{dist.version}.dist-info/licenses"), res / "Licenses/NumPy")
    copy(base / lib / "LICENSE.txt", res / "Licenses/Python.txt")


def resources(res, archive):
    # Copy only the speech stack, not the checkout, caches or user-created voices.
    copy(HERE / "listen.py", res / "listen.py")
    for name in STREAM:
        rel = Path("softvoice_stream") / (name + ".py")
        copy(ROOT / rel, res / rel)
    runtime = res / ".macos"
    for name in (*build.FILES, "build.json", "audio.dylib", "libqwen.dylib"):
        copy(RUNTIME / name, runtime / name)
    for name in MODULES:
        copy(RUNTIME / LIGHT / (name + ".py"), runtime / LIGHT / (name + ".py"))
    for name in ("model-manifest.json", "assets/" + VOICE):
        copy(RUNTIME / LIGHT / name, runtime / LIGHT / name)
    licenses = res / "Licenses"
    copy(HERE / "NOTICES.md", licenses / "README.md")
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        copy(ROOT / name, licenses / name)
    for name in ("coopanion-soft-voice", "ggml", "qwentts.cpp"):
        rel = name + "-MIT.txt"
        copy(ROOT / "LICENSES" / rel, licenses / "native" / rel)
    tree(RUNTIME / LIGHT / "licenses", licenses / "QingHe/notices")
    with zipfile.ZipFile(archive) as z:
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "licenses/models-APACHE-2.0.txt",
                     "licenses/ggml-MIT.txt", "licenses/qwentts-MIT.txt"):
            dest = licenses / "QingHe" / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(z.read(name))


def verify(app):
    res = app / "Contents/Resources"
    libs = []
    for f in app.rglob("*"):
        if f.is_symlink():
            raise ValueError(f"Unexpected symlink: {f}")
        if not f.is_file():
            continue
        if f.suffix in (".so", ".dylib") or f.name in ("SoftVoice", "python3.12"):
            libs.append(f)
        if f.suffix != ".gguf" and str(Path.home()).encode() + b"/" in f.read_bytes():
            raise ValueError(f"Builder path in {f.relative_to(app)}")
    links = subprocess.check_output(["otool", "-L", *libs], text=True)
    for line in links.splitlines():
        if line.startswith("\t") and not line.strip().startswith(
                ("/usr/lib/", "/System/Library/", "@rpath/audio.dylib ", "@rpath/libqwen.dylib ")):
            raise ValueError(f"Unexpected native dependency: {line}")
    # Recheck the fixed model, features, bundled libraries and ABI before signing.
    subprocess.run([res / "python/bin/python3.12", "-IBS", "-c", """
from pathlib import Path
import ctypes,sys
sys.path[:0]=[str(Path.cwd()/s) for s in ('.','.macos','vendor')]
from softvoice_stream import runtime,apple
cfg,ref=runtime.checked_files(cache_checksums=False)
runtime.bind(ctypes.CDLL(cfg['dll']))
apple.Playback(silent=True)
"""], check=True, cwd=res, env={"PATH": "/nonexistent", "LANG": "en_US.UTF-8"})


def package(archive, out):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("Requires Apple Silicon macOS")
    if build.digest(archive) != build.ARCHIVE_SHA256:
        raise ValueError("Expected the original QingHe v0.5.8 ZIP")
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        app = Path(tmp) / "SoftVoice.app"
        contents = app / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        res = contents / "Resources"
        python_runtime(res)
        resources(res, archive)
        info = dict(CFBundleName="SoftVoice", CFBundleDisplayName="SoftVoice",
                    CFBundleIdentifier="local.softvoice.listen.preview",
                    CFBundleExecutable="SoftVoice", CFBundlePackageType="APPL",
                    CFBundleShortVersionString="0.2", CFBundleVersion="2",
                    NSPrincipalClass="NSApplication", NSHighResolutionCapable=True,
                    LSMinimumSystemVersion="26.2", CFBundleDevelopmentRegion="zh_CN")
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        build.run("clang", "-fobjc-arc", "-Os", "-Werror", "-Wno-deprecated-declarations",
                  "-mmacosx-version-min=26.2", "-framework", "Cocoa",
                  f"-ffile-prefix-map={ROOT}=/src", "-o", contents / "MacOS/SoftVoice",
                  HERE / "Listen.m")
        verify(app)
        build.run("codesign", "--force", "-s", "-", "--timestamp=none", app)
        build.run("codesign", "--verify", "--deep", "--strict", app)
        bundled = Path(tmp) / "SoftVoice-Mac-arm64-preview.zip"
        build.run("ditto", "-c", "-k", "--norsrc", "--noextattr", "--keepParent", app, bundled)
        digest = build.digest(bundled)
        out.mkdir()
        bundled.rename(out / bundled.name)
        (out / (bundled.name + ".sha256")).write_text(f"{digest}  {bundled.name}\n")
        print(digest, out / bundled.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "dist/preview")
    args = parser.parse_args()
    package(args.archive.resolve(strict=True), args.out.absolute())
