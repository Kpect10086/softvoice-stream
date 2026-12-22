"""Packaging regressions. No GPU, signing identity or network required."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from softvoice_stream import runtime

HERE = Path(__file__).resolve().parents[1] / "macos/preview"
spec = importlib.util.spec_from_file_location("preview_package", HERE / "package.py")
package = importlib.util.module_from_spec(spec)
with patch.object(sys, "path", sys.path.copy()):
    spec.loader.exec_module(package)


class TestPreview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_checksum_policy_preserves_verification_without_writing(self):
        cfg = {"model": "m", "codec": "c", "speechOnly": {
            "hashes": {"model": "one", "codec": "two"},
            "referenceSha256": "ref", "featuresSha256": "features"}}
        (self.root / "portable-manifest.json").write_text(json.dumps({"runtime": cfg}))
        with (patch.object(runtime, "IS_MAC", True), patch.object(runtime, "ROOT", self.root),
              patch.object(runtime, "apple", create=True), patch.object(runtime.config, "reference"),
              patch.object(runtime.reference_cache, "read", return_value=(None, None, 55)),
              patch.object(runtime.integrity_cache, "verify") as verify):
            runtime.checked_files(cache_checksums=False)
            verify.assert_any_call(self.root / "m", "one", None)
            verify.assert_any_call(self.root / "c", "two", None)
            verify.reset_mock()
            runtime.checked_files()
            cache = Path(runtime.__file__).resolve().parents[1] / ".cache/checksums"
            verify.assert_any_call(self.root / "m", "one", cache)

    def test_refuse_modified_source_zip(self):
        archive = self.root / "wrong.zip"
        archive.write_bytes(b"wrong")
        with patch.object(package.platform, "system", return_value="Darwin"), \
             patch.object(package.platform, "machine", return_value="arm64"):
            with self.assertRaisesRegex(ValueError, "original"):
                package.package(archive, self.root / "out")
        self.assertFalse((self.root / "out").exists())

    def test_never_replace_existing_output(self):
        with patch.object(package.platform, "system", return_value="Darwin"), \
             patch.object(package.platform, "machine", return_value="arm64"), \
             patch.object(package.build, "digest", return_value=package.build.ARCHIVE_SHA256):
            with self.assertRaises(FileExistsError):
                package.package(self.root / "fixture", self.root)

    def test_no_user_files_in_runtime(self):
        fake = self.root / "runtime"
        fake.mkdir()
        private = fake / "user-recording.wav"
        private.write_bytes(b"do not export")
        (fake / "models").mkdir()
        (fake / "models/other.gguf").write_bytes(b"not expected")
        for name in (*package.build.FILES, "build.json", "audio.dylib", "libqwen.dylib"):
            src = fake / name
            src.parent.mkdir(parents=True, exist_ok=True)
            src.write_bytes(b"public")
        archive = self.root / "sample.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "licenses/models-APACHE-2.0.txt",
                         "licenses/ggml-MIT.txt", "licenses/qwentts-MIT.txt", "user.wav"):
                z.writestr(name, name)
        out = self.root / "out"
        with patch.object(package, "RUNTIME", fake):
            dep = fake / package.LIGHT
            (dep / "assets/phrase-cache").mkdir(parents=True)
            (dep / "licenses").mkdir()
            for label in package.MODULES:
                (dep / (label + ".py")).touch()
            (dep / "assets" / package.VOICE).touch()
            (dep / "model-manifest.json").touch()
            package.resources(out, archive)
        self.assertEqual([p.name for p in out.rglob("*.wav")], [package.VOICE])
        self.assertEqual(sorted(p.name for p in out.rglob("*.gguf")),
                         ["codec-speech-only-Q8.gguf", "model-speech-only-Q8.gguf"])
        self.assertFalse((out / ".macos" / package.LIGHT / "assets/phrase-cache").exists())

    def test_reject_symlink_before_sealing(self):
        source = self.root / "Sources"
        source.mkdir()
        (source / "unrelated").symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "link"):
            package.seal(self.root)
        self.assertFalse((self.root / "一键编译.command").exists())

    def test_manifest_changes_with_inputs(self):
        source = self.root / "Sources"
        source.mkdir()
        sample = source / "移动 路径.txt"
        sample.write_text("first")
        command = package.seal(self.root)
        index = self.root / "SHA256SUMS"
        previous = package.build.digest(index)
        self.assertIn(previous, command.read_text())
        sample.write_text("second")
        package.seal(self.root)
        self.assertNotEqual(previous, package.build.digest(index))
        self.assertIn(package.build.digest(index), command.read_text())
        self.assertNotIn(previous, command.read_text())

    def test_cpu_mode_is_explicit(self):
        from softvoice_stream import apple
        import os
        with patch.dict(os.environ, {}):
            apple.configure({"kvContext": 256}, {"kind": "CPU", "index": 0})
            self.assertEqual(os.environ["GGML_BACKEND"], "CPU")
            with self.assertRaises(ValueError):
                apple.configure({"kvContext": 256}, {"kind": "unknown", "index": 0})
            apple.configure({"kvContext": 256}, {"kind": "Metal", "index": 0})
            self.assertEqual(os.environ["GGML_BACKEND"], "MTL0")

    def test_guest_build_only_runs_apple_tools(self):
        script = (HERE / 'build.command.in').read_text()
        self.assertNotIn('tools/bin', script)
        self.assertNotIn('./python/bin/python3.12', script)
        self.assertIn('/usr/bin/make ', script)
        self.assertIn('codesign --verify --deep --strict', script)

    def test_build_plan_relocates_clang_inputs(self):
        src, out = self.root / "inputs with spaces", self.root / "build"
        sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk")
        entry = dict(output=str(out / "a.o"),
                     command=f'/usr/bin/clang -isysroot {sdk} -I"{out}" -c "{src}/a.c" -o a.o')
        name, rule = package.compile_rule(entry, src, out, sdk)
        self.assertEqual(name, "a.o")
        self.assertIn("qwen/a.c", rule)
        self.assertIn("-Igenerated", rule)
        self.assertIn("$(SDKROOT)", rule)
        self.assertNotIn(str(self.root), rule)
        with self.assertRaises(ValueError):
            package.compile_rule(dict(entry, command="/tmp/compiler input.c"), src, out, sdk)
        with self.assertRaises(ValueError):
            package.compile_rule(dict(entry, output=str(out / "../escape.o")), src, out, sdk)
