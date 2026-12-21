"""Profile and file handling tests. No network access or GPU required."""
import io
import sys
import tempfile
import wave
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from softvoice_stream import profiles as p
from coopanion_soft_voice import voice_pack


class ProfileTest(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.wav = self.home / "参考.wav"
        with wave.open(str(self.wav), "wb") as f:
            f.setparams((1,2,24000,0,'NONE','not compressed'))
            f.writeframes(b"\x00\x01" * (24000 * 4))
        self.pack = self.home / "voice.zip"
        voice_pack.create(self.wav, self.pack, "example", "test", "早上好。")
        self.cache = self.home / "cache"

    def prepare(self, path, text="", allow=False):
        return p.prepare(str(path), text, {}, self.cache, allow)

    def test_opt_in_and_reuse(self):
        with patch.object(p, "extract", return_value=([0.0]*1024, [123]*800, 50)) as run:
            with self.assertRaises(p.ImportFailure):
                self.prepare(self.wav, "早上好。")
            run.assert_not_called()
            a = self.prepare(self.wav, "早上好。", True)
            self.assertEqual(a["key"], self.prepare(self.pack)["key"])
            self.assertEqual(a["key"], self.prepare(a["path"])["key"])
            with self.assertRaises(p.ImportFailure):
                self.prepare(self.wav, "文字变了。")
            run.assert_called_once()
            a["path"].write_bytes(a["path"].read_bytes().replace(b"123", b"124", 1))
            with self.assertRaises(p.ImportFailure):
                self.prepare(a["path"])

    def test_invalid_source(self):
        with patch.object(p, "extract") as run:
            for file in ["", "https://example.invalid/voice.zip", "x.wav", r"\\server\voice\one.wav"]:
                with self.assertRaises(p.ImportFailure):
                    self.prepare(file, "试音", True)
            with self.assertRaises(p.ImportFailure):
                self.prepare(self.wav, "", True)
            self.wav.write_bytes(b"bad")
            with self.assertRaises(Exception):
                self.prepare(self.wav, "test", True)
            run.assert_not_called()


if __name__ == "__main__":
    main()
