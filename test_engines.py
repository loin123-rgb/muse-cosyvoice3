import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from engine_panel import Options, compare
from index_link import COSY, INDEX
from voice_bank import Voice


class EngineTests(unittest.TestCase):
    def test_optional_runtime(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            options = Options(folder)
            self.assertEqual(options.current, COSY)
            with self.assertRaises(ValueError):
                options.set(INDEX)
            self.assertEqual(Options(folder).current, COSY)
            for f in (
                ".venv/Scripts/python.exe",
                "indextts/infer_v2_5.py",
                "checkpoints/config.yaml",
                "checkpoints/gpt.pth",
            ):
                path = folder / f
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
            options.set(INDEX, folder)
            self.assertEqual(Options(folder).current, INDEX)

    def test_same_input(self):
        profile = Voice("test.wav", "原稿", 1.2)
        calls = []

        def render(text, voice, name):
            calls.append((text, voice, name))
            yield np.ones(2400, dtype=np.float32) * 0.2
            yield np.zeros(2400, dtype=np.float32)

        with tempfile.TemporaryDirectory() as root:
            takes = compare(Path(root), profile, "早安", render, lambda name: 42)
            self.assertCountEqual(calls, [("早安", profile, n) for n in (COSY, INDEX)])
            for name, path, first, total, duration, peak in takes:
                self.assertLessEqual(first, total)
                self.assertEqual(duration, 0.2)
                self.assertEqual(peak, 42)
                self.assertEqual(sf.info(path).frames, 4800)
