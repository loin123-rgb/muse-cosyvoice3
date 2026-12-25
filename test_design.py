"""Offline tests for the optional designer. No GPU or Qwen installation needed."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

import design
from voice_bank import Library, Voice


class DesignTests(unittest.TestCase):
    def test_blind_pair(self):
        item = design.PRESETS["微笑日常"][:4]
        self.assertEqual(design.variants(*item, False), [item])
        pair = design.variants(*item, True)
        self.assertIn(item, pair)
        self.assertEqual(len(set(pair)), 2)
        self.assertEqual(pair[0][:2], pair[1][:2])
        self.assertNotEqual(design.describe(*pair[0]), design.describe(*pair[1]))

    def test_shift_and_save_same_take(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw0.wav"
            sf.write(
                raw, 0.5 * np.sin(2 * np.pi * 440 * np.arange(72000) / 24000), 24000
            )
            original = raw.read_bytes()
            self.assertEqual(design.tuned(raw, 0).read_bytes(), original)
            for steps in (-4, 2, 4):
                wav = design.tuned(raw, steps)
                audio, rate = sf.read(wav)
                peak = np.abs(np.fft.rfft(audio)).argmax() * rate / len(audio)
                self.assertAlmostEqual(len(audio) / rate, 3, delta=0.05)
                self.assertAlmostEqual(peak, 440 * 2 ** (steps / 12), delta=3)
            self.assertEqual(raw.read_bytes(), original)
            (root / "voice.example.json").write_text('{"wav":"","transcript":"demo"}')
            bank = Library(root, root)
            bank.save("範例", Voice(str(wav), design.SAMPLE))
            saved = Library(root, root).current
            self.assertEqual(saved.transcript, design.SAMPLE)
            self.assertEqual(saved.source(root, root).read_bytes(), wav.read_bytes())
