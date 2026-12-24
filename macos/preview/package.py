"""Build a local ad-hoc Apple Silicon preview from a clean macOS source build."""
import argparse
from importlib import metadata
from pathlib import Path
import platform
import json
import os
import shlex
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
    for name in build.FILES:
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


def export(repo, revision, dest, *paths):
    """Export only the pinned source files. Never ship .git or local changes."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tar = Path(tmp) / "source.tar"
        build.run("git", "-C", repo, "archive", "-o", tar, revision, "--", *paths)
        build.run("tar", "-xf", tar, "-C", dest)


def apply_patch(directory, patch):
    # Never read attributes from the outer repository when exporting under dist/.
    subprocess.run(["git", "apply", "--no-index", patch], cwd=directory, check=True,
                   env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(directory.parent)))


def native_sources(data, tmp):
    light, engine = tmp / "light", tmp / "engine"
    build.checkout(light, "scarlet20252025-cloud/coopanion-soft-voice", build.LIGHT)
    build.checkout(engine, "ServeurpersoCom/qwentts.cpp", build.QWEN)
    build.checkout(engine / "ggml", "ggml-org/ggml", build.GGML)
    qwen = data / "qwen"
    export(engine, build.QWEN, qwen, "CMakeLists.txt", "src", "tools", "vendor",
           "tests", "LICENSE", "examples")
    export(engine / "ggml", build.GGML, qwen / "ggml", "CMakeLists.txt", "src",
           "cmake", "include", "LICENSE", "ggml.pc.in", "AUTHORS")
    patches = ["evidence/" + name for name in build.PATCHES]
    export(light, build.LIGHT, data / "light", *patches)
    for name in patches:
        apply_patch(qwen, data / "light" / name)
    for name in ("qwentts", "ggml"):
        patch = HERE.parent / "patches" / (name + ".patch")
        copy(patch, data / "macos/patches" / patch.name)
        apply_patch(qwen if name == "qwentts" else qwen / "ggml", patch)
    apply_patch(qwen, HERE / "codec.patch")
    # The fixed checkout is exported without Git history.
    copy(HERE / "version.cmake", qwen / "tools/version.cmake")
    for name in ("macos/preview/Listen.m", "macos/audio.c", "macos/setup.py", "LICENSE"):
        copy(ROOT / name, data / name)
    versions = dict(light=build.LIGHT, ggml=build.GGML, qwen=build.QWEN,
                    adapter="e03a9270188329bd74932bc5b7adc747881a3f6d")  # 0.2 base
    (data / "versions.json").write_text(json.dumps(versions, indent=2) + "\n")


def compile_rule(entry, source, generated, sdk):
    """Convert a pinned CMake compile entry into a relocatable make rule."""
    args = shlex.split(entry["command"])
    if args[0] not in ("/usr/bin/clang", "/usr/bin/clang++"):
        raise ValueError("Unexpected compiler")
    out = Path(entry["output"]).relative_to(generated)
    if out.is_absolute() or ".." in out.parts or out.suffix != ".o":
        raise ValueError("Invalid object path")
    flags = shlex.join(args).replace(str(source), "qwen").replace(str(generated), "generated")
    flags = flags.replace(str(sdk), "$(SDKROOT)")
    if any(path in flags for path in ("/Users/", "/Volumes/", "/Applications/", "/Library/Developer/")):
        raise ValueError("Nonportable compiler flags")
    return str(out), f"{out}:\n\t@mkdir -p $(@D)\n\t{flags}\n"


def build_plan(data, tmp):
    # Resolve the pinned upstream source graph and shader includes here. The
    # downloaded kit needs only Apple's make, clang, ar and system utilities.
    for tool, version in (("cmake", "4.5.1"), ("ninja", "1.13.2")):
        if metadata.version(tool) != version:
            raise ValueError(f"Expected {tool} {version}")
    cmake = metadata.distribution("cmake").locate_file("cmake/data/bin/cmake")
    ninja = Path(sys.prefix) / "bin/ninja"
    source, generated = data / "qwen", tmp / "build"
    sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True).strip()
    env = dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin", CC="/usr/bin/clang", CXX="/usr/bin/clang++")
    subprocess.run([cmake, "-S", source, "-B", generated, "-G", "Ninja",
                    f"-DCMAKE_MAKE_PROGRAM={ninja}", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
                    f"-DCMAKE_OSX_SYSROOT={sdk}", "-DCMAKE_BUILD_TYPE=Release",
                    "-DCMAKE_OSX_DEPLOYMENT_TARGET=26.2", "-DGGML_METAL=ON",
                    "-DGGML_METAL_EMBED_LIBRARY=ON", "-DGGML_CUDA=OFF", "-DGGML_VULKAN=OFF",
                    "-DGGML_OPENMP=OFF", "-DGGML_BLAS=OFF", "-DGGML_NATIVE=OFF",
                    "-DQWEN_SHARED=ON", "-DBUILD_SHARED_LIBS=OFF"], check=True, env=env)
    groups = {name: [] for name in ("qwen", "ggml", "ggml-base", "ggml-cpu", "ggml-metal")}
    shaders, rules = [], []
    for entry in json.loads((generated / "compile_commands.json").read_text()):
        obj = Path(entry["output"]).relative_to(generated)
        target = obj.parts[obj.parts.index("CMakeFiles") + 1].removesuffix(".dir")
        if target not in groups:
            continue
        name, rule = compile_rule(entry, source, generated, sdk)
        groups[target].append(name)
        rules.append(rule)
        if entry["file"].endswith(".s"):
            shaders.append(Path(entry["file"]).relative_to(generated))
    if not shaders or not all(groups.values()):
        raise ValueError("Incomplete native build graph")
    subprocess.run([ninja, "-C", generated, "version.h", *shaders], check=True, env=env)
    for rel in (Path("version.h"), Path("ggml/src/ggml-version.h")):
        copy(generated / rel, data / "generated" / rel)
    for rel in shaders:
        metal = rel.with_suffix(".metal")
        copy(generated / metal, data / "generated" / metal)
        text = (generated / rel).read_text()
        (data / "generated" / rel).write_text(text.replace(str(generated / metal), f"generated/{metal}"))
    # Mirror the shared qwen target and the four static ggml libraries.
    deps = groups.pop("qwen")
    for target, objects in groups.items():
        lib = f"lib{target}.a"
        rules.append(f"{lib}: {' '.join(objects)}\n\t/usr/bin/ar rcs $@ $^\n")
        deps.append(lib)
    link = ("libqwen.dylib: " + " ".join(deps) + "\n"
            "\t/usr/bin/clang++ -O3 -mmacosx-version-min=26.2 -dynamiclib -o $@ "
            "-install_name @rpath/libqwen.dylib $^ -framework Accelerate -lm "
            "-framework Foundation -framework Metal -framework MetalKit\n")
    (data / "Makefile").write_text("\n".join([link, *rules]))


def seal(kit):
    rows = []
    for path in sorted((kit / "Sources").rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected link: {path}")
        if path.is_dir():
            continue
        name = str(path.relative_to(kit))
        if not path.is_file() or any(c in name for c in "\n\r\\"):
            raise ValueError(f"Invalid path: {name}")
        if path.suffix != ".gguf" and str(Path.home()).encode() + b"/" in path.read_bytes():
            raise ValueError(f"Local path in {name}")
        rows.append(f"{build.digest(path)}  {name}\n")
    index = kit / "SHA256SUMS"
    index.write_text("".join(rows))
    command = kit / "一键编译.command"
    template = (HERE / "build.command.in").read_text()
    command.write_text(template.replace("__INDEX__", build.digest(index)))
    command.chmod(0o755)
    copy(HERE / "先读我.txt", kit / "先读我.txt")
    return command


def package(archive, out):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("Requires Apple Silicon macOS")
    if build.digest(archive) != build.ARCHIVE_SHA256:
        raise ValueError("Expected the original QingHe v0.5.8 ZIP")
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp)
        kit = work / "SoftVoice Build"
        data = kit / "Sources"
        base = data / "base"
        copy(HERE / "Info.plist", base / "Info.plist")
        python_runtime(base / "Resources")
        resources(base / "Resources", archive)
        native_sources(data, work)
        build_plan(data, work)
        build.run(seal(kit), "--no-open")
        app, = work.glob("SoftVoice-本机版.*/SoftVoice.app")
        verify(app)
        build.run("codesign", "--verify", "--deep", "--strict", app)
        result = work / "artifacts"
        result.mkdir()
        sums = []
        for item, name in ((app, "SoftVoice-0.3-arm64.zip"), (kit, "SoftVoice-Build-0.3.1-arm64.zip")):
            dest = result / name
            build.run("ditto", "-c", "-k", "--norsrc", "--noextattr", "--keepParent", item, dest)
            sums.append(f"{build.digest(dest)}  {name}\n")
        (result / "SHA256SUMS").write_text("".join(sums))
        result.rename(out)
        print("".join(sums))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "dist/preview")
    args = parser.parse_args()
    package(args.archive.resolve(strict=True), args.out.absolute())
