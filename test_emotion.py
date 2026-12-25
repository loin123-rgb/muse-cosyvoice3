import tempfile
import unittest
from pathlib import Path

from emotion import Control, STYLES, sentences


class TestEmotion(unittest.TestCase):
    def test_auto(self):
        cues = list(
            sentences("太好了！晚安。今天天氣如何？我不開心。別生氣。", Control())
        )
        self.assertEqual(
            [t.name for _, t in cues], ["開心", "耳語", "自然", "難過", "溫柔"]
        )

    def test_tag(self):
        for mood in STYLES:
            line, tone = Control().resolve(f"[{mood}] 真的嗎？")
            self.assertEqual(line, "真的嗎？")
            self.assertEqual(tone.name, mood)
            self.assertEqual(len(tone.vector()), 8)
            self.assertTrue(0 < sum(tone.vector()) <= 0.8)
        self.assertEqual(Control().resolve("[筆記]這是標題")[0], "[筆記]這是標題")
        self.assertEqual(list(sentences("[開心]", Control())), [])

    def test_overrides(self):
        for control, mood in [
            (Control("自動", 0), "自然"),
            (Control("溫柔", 35), "溫柔"),
            (Control("自然"), "自然"),
        ]:
            line, tone = control.resolve("【開心】晚安。")
            self.assertEqual((line, tone.name), ("晚安。", mood))
            if mood == "自然":
                self.assertIsNone(tone.vector())

    def test_settings(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "emotion.local.json"
            control = Control("開心", 30)
            control.save(path)
            self.assertEqual(Control.load(path), control)
            path.write_text("bad")
            self.assertEqual(Control.load(path), Control())

    def test_long(self):
        result = list(sentences("[開心]" + "早" * 200, Control()))
        self.assertEqual(
            [(len(line), t.name) for line, t in result], [(110, "開心"), (90, "開心")]
        )

    def test_sentence_levels(self):
        cues = list(
            sentences(
                "[溫柔:40]我在這裡。【開心：８５％】沒問題！[委屈:0]你來了。晚安。",
                Control(),
            )
        )
        self.assertEqual(
            [(line, t.name, t.level) for line, t in cues],
            [
                ("我在這裡。", "溫柔", 40),
                ("沒問題！", "開心", 85),
                ("你來了。", "自然", 0),
                ("晚安。", "耳語", 65),
            ],
        )

    def test_level_policy(self):
        self.assertEqual(Control("生氣", 33).resolve("[開心:90]嗨")[1].level, 33)
        self.assertIsNone(Control("自動", 0).resolve("[開心:90]嗨")[1].vector())
        self.assertEqual(Control().resolve("[開心:105]嗨")[1].level, 100)
        self.assertEqual(Control().resolve("[開心:abc]嗨")[0], "嗨")
        self.assertEqual(Control().resolve("[開心:abc]嗨")[1].level, 65)
        self.assertEqual(Control().resolve("[開心:50]嗨")[1].vector()[0], 0.34)
