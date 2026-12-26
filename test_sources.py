import os
import queue
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf

import bridge
from emotion import Control
from sources import SOURCES, Routes, prompt, source_of
from voice_bank import Library, Voice


class SourceTests(unittest.TestCase):
    def test_names(self):
        for name, prefix in SOURCES.items():
            self.assertEqual(source_of(prefix + "-20260101235959-01.txt"), name)
            text = prompt(name, "example-inbox")
            self.assertIn(prefix + "-YYYYMMDDHHmmss-01.txt", text)
            self.assertIn("example-inbox", text)
        for bad in (
            "note.txt",
            "codex-1.txt",
            "claude-20260101235959-01.txt.bak",
            "other-20260101235959-01.txt",
        ):
            self.assertIsNone(source_of(bad))
        self.assertEqual(source_of("mochi-123-01.txt"), "Muse")

    def test_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sf.write(root / "ref.wav", np.zeros(48000), 24000)
            bank = Library(root, root)
            for n, speed in [("first", 1.2), ("second", 0.95), ("default", 1.0)]:
                bank.save(n, Voice("ref.wav", "", speed))
            Routes(root).save({"Codex": "first", "Claude Code": "second"}, bank)
            routes = Routes(root)
            inbox = root / "inbox"
            inbox.mkdir()
            requests = queue.Queue(maxsize=32)
            t = time.time() - 30
            bad = inbox / "codex-20260101125959-01.txt"
            bad.write_bytes(bytes([255]))
            os.utime(bad, (t - 5, t - 5))
            for i, prefix in enumerate(["mochi", "codex", "claude"]):
                f = inbox / (prefix + "-20260101130000-01.txt")
                f.write_text("[開心:70]早安！", encoding="utf8")
                os.utime(f, (t + i, t + i))
            with (
                patch.multiple(
                    bridge,
                    inbox=inbox,
                    library=bank,
                    routes=routes,
                    active=bank.current,
                    ready=True,
                    control=Control(),
                    jobs=requests,
                    logfile=root / "bridge.log",
                    events=queue.Queue(),
                ),
                patch.object(bridge.time, "sleep", side_effect=[None, StopIteration()]),
            ):
                with self.assertRaises(StopIteration):
                    bridge.watch()
                bridge.queue_preview("晚安。", bank.current)
            self.assertEqual(
                [(job[-1], job[3].speed, job[4].level) for job in requests.queue],
                [
                    ("Muse", 1.0, 70),
                    ("Codex", 1.2, 70),
                    ("Claude Code", 0.95, 70),
                    ("試聽", 1.0, 65),
                ],
            )
            self.assertEqual(list(inbox.iterdir()), [bad])
            self.assertEqual(bank.name, "default")
