"""Run with python -m unittest test_voice_bank after installation. No GPU required."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from voice_bank import Library, Voice, tempo


class VoiceTests(unittest.TestCase):
    def test_streaming_speed_and_pitch(self):
        tone = np.sin(2 * np.pi * 440 * np.arange(48000) / 24000).astype("float32")
        for speed in (0.7, 0.95, 1, 1.1, 1.5):
            incoming = iter(np.array_split(tone, 4))
            chunks = tempo(incoming, speed)
            first = next(chunks)
            self.assertGreater(incoming.__length_hint__(), 0)
            result = np.concatenate([first, *chunks])
            self.assertAlmostEqual(len(result) / 24000, 2 / speed, delta=0.05)
            peak = np.abs(np.fft.rfft(result)).argmax() * 24000 / len(result)
            self.assertAlmostEqual(peak, 440, delta=2)

    def test_presets_survive_original_removal(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            src = root / "sample.wav"
            sf.write(src, np.zeros(48000), 24000)
            (root / "voice.example.json").write_text(
                json.dumps({"wav": "", "transcript": "example"})
            )
            (root / "voice.json").write_text(
                json.dumps({"wav": "sample.wav", "transcript": "test"})
            )
            bank = Library(root, root)
            self.assertEqual(bank.current.speed, 1)
            for title, rate in [("慢", 0.85), ("快", 1.25)]:
                bank.save(title, Voice(str(src), "test", rate))
            src.unlink()
            restored = Library(root, root)
            self.assertEqual(restored.current.speed, 1.25)
            self.assertEqual(restored.profiles["慢"].speed, 0.85)
            restored.current.validate(root, root)
            with self.assertRaises(ValueError):
                restored.save("無效", Voice(restored.current.wav, "", 1))
            self.assertEqual(Library(root, root).name, "快")
