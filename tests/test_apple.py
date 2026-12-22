"""Tests which do not need a Metal device or download weights."""

import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

from softvoice_stream import apple

SETUP = Path(__file__).resolve().parents[1] / "macos/setup.py"
spec = importlib.util.spec_from_file_location("mac_setup", SETUP)
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class AppleRuntime(unittest.TestCase):
    def test_reject_modified_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "wrong.zip"
            archive.write_bytes(b"not the release")
            with self.assertRaises(ValueError):
                setup.extract(archive, root / "assets")
            self.assertFalse((root / "assets").exists())

    def test_only_copy_expected_portable_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "public.zip"
            with zipfile.ZipFile(archive, "w") as z:
                for name in (*setup.FILES, "native/engine.dll", "../escaped"):
                    z.writestr(name, name.encode())
            expected = hashlib.sha256(archive.read_bytes()).hexdigest()
            with patch.object(setup, "ARCHIVE_SHA256", expected):
                setup.extract(archive, root / "assets")
            self.assertFalse((root / "escaped").exists())
            self.assertFalse((root / "assets/native").exists())
            for name in setup.FILES:
                self.assertEqual((root / "assets" / name).read_bytes(), name.encode())

    def test_fixed_library_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "build.json").write_text(
                json.dumps({"sha256": "expected", "path": "../other"}), encoding="utf-8"
            )
            items = []
            dll = apple.verify_library(root, lambda path, digest: items.append((path, digest)))
            self.assertEqual(items, [(root / "libqwen.dylib", "expected")])
            self.assertEqual(dll, str(root / "libqwen.dylib"))

    @patch.dict(os.environ, {"SOFTVOICE_METAL_FAST": "0"})
    def test_metal_settings(self):
        device = {"kind": "Metal", "index": 0}
        with self.assertRaises(ValueError):
            apple.configure({}, {"kind": "CPU", "index": 1})
        apple.configure({"kvContext": 256, "adaptiveKv": True}, device)
        self.assertEqual(os.environ["GGML_BACKEND"], "MTL0")
        self.assertEqual(os.environ["QWEN_TTS_ADAPTIVE_KV"], "1")
        self.assertNotIn("SOFTVOICE_METAL_FAST", os.environ)
        os.environ["SOFTVOICE_METAL_FAST"] = "1"
        apple.configure({"kvContext": 128}, device)
        self.assertEqual(os.environ["QWEN_TTS_KV_CONTEXT"], "128")
        self.assertNotIn("QWEN_TTS_ADAPTIVE_KV", os.environ)
        self.assertEqual(os.environ["SOFTVOICE_METAL_FAST"], "1")

    def test_device_selection_and_platform_hint(self):
        from softvoice_stream import runtime

        devices = [{"index": 0, "kind": "Metal"}]
        with patch.object(runtime, "IS_MAC", True):
            self.assertIs(runtime.select_device(devices, None), devices[0])
            with self.assertRaisesRegex(ValueError, "macos/run.sh --devices"):
                runtime.select_device(devices, 9)
        with patch.object(runtime, "IS_MAC", False), patch.object(runtime, "IS_LINUX", False):
            with self.assertRaisesRegex(ValueError, "Run.cmd --devices"):
                runtime.select_device(devices, 9)

    @patch.dict(os.environ, {})
    def test_vulkan_path_without_real_hardware(self):
        from softvoice_stream import runtime

        cfg = {"kvContext": 128}
        gpu = {"index": 2, "vendorId": 0x10DE, "kind": "discrete"}
        with (
            patch.object(runtime, "IS_MAC", False),
            patch.object(runtime, "IS_LINUX", False),
            patch.object(runtime, "loading_requirement", return_value=4),
            patch.object(runtime, "check_ram") as check,
            patch.object(runtime.C, "windll", create=True) as windows,
            patch.object(runtime.native_engine, "vulkan_devices", return_value=[gpu]),
            patch.object(runtime.native_engine, "configure_vulkan") as configure,
        ):
            runtime.configure(cfg, runtime.devices()[0])
            check.assert_called_once_with(4)
            configure.assert_called_once_with(cfg)
            windows.kernel32.SetPriorityClass.assert_called_once()
            self.assertEqual(os.environ["GGML_BACKEND"], "Vulkan0")
            self.assertEqual(os.environ["GGML_VK_VISIBLE_DEVICES"], "2")

    def test_reject_invalid_pcm_before_calling_core_audio(self):
        output = apple.Playback.__new__(apple.Playback)
        for samples in (np.zeros(12), np.zeros((4, 2), "<i2"), np.zeros(32, "<i2")[::2]):
            with self.assertRaises(ValueError):
                output.send(samples)


if __name__ == "__main__":
    unittest.main()
