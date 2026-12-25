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
            self.assertTrue(tone.instruction().endswith("<|endofprompt|>"))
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
