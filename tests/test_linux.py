"""Linux CLI cases. No host GPU, model, or installed Linux runtime needed."""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from softvoice_stream import linux, runtime


class LinuxRuntime(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.receipt("CPU")
        for context in (
            patch.object(linux.platform, "machine", return_value="x86_64"),
            patch.object(linux, "ROOT", self.root),
            patch.dict(os.environ, {}),
        ):
            context.start()
            self.addCleanup(context.stop)

    def receipt(self, backend):
        (self.root / "build.json").write_text(
            json.dumps({"sha256": "expected", "backend": backend, "path": "../elsewhere"}),
            encoding="utf-8",
        )

    def test_cpu_settings(self):
        with patch.object(linux.C, "CDLL", side_effect=AssertionError):
            (device,) = linux.devices()
        self.assertEqual(device, {"index": 0, "name": "CPU", "kind": "CPU"})
        linux.configure({"kvContext": 1024, "adaptiveKv": True}, device)
        self.assertEqual(os.environ["GGML_BACKEND"], "CPU")
        self.assertEqual(os.environ["QWEN_TTS_ADAPTIVE_KV"], "1")
        linux.configure({"kvContext": 128}, device)
        self.assertNotIn("QWEN_TTS_ADAPTIVE_KV", os.environ)
        with patch.object(linux.platform, "machine", return_value="aarch64"):
            with self.assertRaisesRegex(RuntimeError, "x86-64"):
                linux.devices()

    def test_library_receipt_uses_fixed_path(self):
        verify = Mock()
        library = self.root / "libqwen.so"
        self.assertEqual(linux.verify_library(self.root, verify), str(library))
        verify.assert_called_once_with(library, "expected")
        self.receipt("GPU")
        with self.assertRaises(ValueError):
            linux.verify_library(self.root, lambda *_: self.fail("Unexpected verification"))

    def test_reject_invalid_library_before_vulkan_enumeration(self):
        self.receipt("Vulkan")
        (self.root / "libqwen.so").write_bytes(b"changed")
        with patch.object(linux.C, "CDLL", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "libqwen"):
                linux.devices()

    def test_vulkan_uses_ggml_indices_and_offers_explicit_cpu(self):
        self.receipt("Vulkan")
        dll = Mock()
        dll.ggml_backend_dev_count.return_value = 3
        dll.ggml_backend_dev_get.side_effect = [101, 102, 103]
        dll.ggml_backend_dev_name.side_effect = [b"CPU", b"Vulkan0", b"Vulkan1"]
        dll.ggml_backend_dev_description.side_effect = [b"First", b"Second"]
        with (
            patch.object(runtime.integrity_cache, "verify") as verify,
            patch.object(linux.C, "CDLL", return_value=dll) as load,
            patch("atexit.register") as register,
        ):
            items = linux.devices()
        verify.assert_called_once_with(self.root / "libqwen.so", "expected")
        load.assert_called_once_with(str(self.root / "libqwen.so"))
        register.assert_called_once_with(dll.softvoice_vk_shutdown)
        self.assertEqual([(d["index"], d["name"]) for d in items],
                         [(0, "First"), (1, "Second"), (-1, "CPU")])
        with self.assertRaises(ValueError):
            runtime.select_device(items, None)
        for index, name in [(0, "Vulkan0"), (1, "Vulkan1"), (-1, "CPU")]:
            linux.configure({"kvContext": 256}, runtime.select_device(items, index))
            self.assertEqual(os.environ["GGML_BACKEND"], name)
        for kind, index in [("CPU", 1), ("Vulkan", -1), ("Vulkan", True), ("Metal", 0)]:
            with self.assertRaises(ValueError):
                linux.configure({}, {"kind": kind, "index": index})

    def test_vulkan_no_icd_keeps_cpu_but_rejects_gpu_request(self):
        self.receipt("Vulkan")
        dll = Mock()
        dll.ggml_backend_dev_count.return_value = 1
        dll.ggml_backend_dev_name.return_value = b"CPU"
        with (
            patch.object(runtime.integrity_cache, "verify"),
            patch.object(linux.C, "CDLL", return_value=dll),
            patch("atexit.register"),
        ):
            items = linux.devices()
        self.assertEqual(runtime.select_device(items, None)["kind"], "CPU")
        with self.assertRaises(ValueError):
            runtime.select_device(items, 0)

    def test_linux_dispatch_does_not_use_windows_loader(self):
        with (
            patch.object(runtime, "IS_MAC", False),
            patch.object(runtime, "IS_LINUX", True),
            patch.object(runtime, "linux", linux, create=True),
            patch.object(runtime.native_engine, "vulkan_devices", side_effect=AssertionError),
        ):
            devices = runtime.devices()
            self.assertIs(runtime.select_device(devices, None), devices[0])
            runtime.configure({"kvContext": 128}, devices[0])
            self.assertEqual(os.environ["GGML_BACKEND"], "CPU")
            with self.assertRaisesRegex(ValueError, "linux/run.sh --devices"):
                runtime.select_device(devices, 9)


class LinuxBuild(unittest.TestCase):
    def test_static_ggml_uses_pic_and_vulkan_is_opt_in(self):
        path = Path(__file__).resolve().parents[1] / "linux/setup.py"
        spec = importlib.util.spec_from_file_location("linux_setup", path)
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        for backend, switch in [("cpu", "OFF"), ("vulkan", "ON")]:
            with (
                self.subTest(backend=backend),
                tempfile.TemporaryDirectory() as folder,
                patch.object(setup, "checkout"),
                patch.object(setup, "run") as run,
                patch.object(setup.shutil, "copytree"),
                patch.object(setup.shutil, "copy2"),
                patch.object(setup, "digest", return_value="built"),
            ):
                root = Path(folder)
                setup.build(root, root, 2, backend)
                calls = [call.args for call in run.call_args_list]
                config = next(cmd for cmd in calls if cmd[:2] == ("cmake", "-S"))
                self.assertIn("-DCMAKE_POSITION_INDEPENDENT_CODE=ON", config)
                self.assertIn(f"-DGGML_VULKAN={switch}", config)
                applied = [cmd[2].name for cmd in calls if cmd[:2] == ("git", "apply")]
                expected = [Path(p).name for p in setup.PATCHES]
                if backend == "vulkan":
                    expected.append("ggml-vulkan-shutdown.patch")
                self.assertEqual(applied, expected)
                record = json.loads((root / "build.json").read_text(encoding="utf-8"))
                self.assertEqual(record["backend"].lower(), backend)


if __name__ == "__main__":
    unittest.main()
