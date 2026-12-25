"""Local Traditional Chinese speech patterns and fixed engine controls."""

import json
import re
from dataclasses import dataclass

from voice_bank import atomic_write

AUTO = "自動"
PLAIN = "自然"
# IndexTTS order: happy, angry, sad, afraid, disgusted, melancholic, surprised, calm.
STYLES = {
    "開心": ("开心地笑着", (0.68, 0, 0, 0, 0, 0, 0.1, 0)),
    "驚喜": ("惊喜又兴奋地", (0.26, 0, 0, 0, 0, 0, 0.52, 0)),
    "溫柔": ("用温柔安慰的语气", (0.1, 0, 0, 0, 0, 0, 0, 0.64)),
    "撒嬌": ("用俏皮撒娇的语气", (0.45, 0, 0, 0, 0, 0, 0.09, 0.22)),
    "害羞": ("害羞又不好意思地", (0.19, 0, 0, 0.09, 0, 0.08, 0, 0.36)),
    "委屈": ("用委屈低落的语气", (0, 0, 0.32, 0, 0, 0.39, 0, 0.06)),
    "難過": ("用悲伤低沉的语气", (0, 0, 0.61, 0, 0, 0.16, 0, 0)),
    "生氣": ("用生气严肃的语气", (0, 0.65, 0, 0, 0.1, 0, 0, 0)),
    "耳語": ("用轻柔的耳语", (0, 0, 0, 0, 0, 0.08, 0, 0.7)),
}
RULES = [
    ("耳語", r"晚安|小聲|悄悄|睡個好覺|噓"),
    (
        "溫柔",
        r"別難過|別生氣|別怕|別擔心|不要難過|沒關係|辛苦了|我陪你|抱抱你|慢慢來|放心",
    ),
    ("委屈", r"委屈|不理我|忘記我|忘了我|丟下我|🥺"),
    ("難過", r"不開心|高興不起來|難過|傷心|好想哭|好失望|😢|😭"),
    ("生氣", r"氣死|太過分|好氣|火大|😡|(?<!不)生氣"),
    ("害羞", r"害羞|臉紅|不好意思啦|別誇|🙈"),
    ("撒嬌", r"人家|好不好嘛|陪陪我|抱抱嘛|想你了|撒嬌|才回來嘛"),
    ("驚喜", r"真的嗎|居然|沒想到|哇[！!嗚]|驚喜|😲"),
    ("開心", r"太好了|太棒|好耶|恭喜|哈哈|好開心|真開心|成功了|好高興|🥳|😄|🎉"),
]
TAG = re.compile(r"^\s*(?:\[([^\]]{1,4})\]|【([^】]{1,4})】)\s*")
MODES = (AUTO, PLAIN, *STYLES)


@dataclass(frozen=True)
class Control:
    mode: str = AUTO
    level: int = 65

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(path.read_text("utf-8-sig"))
            if data["mode"] in MODES and 0 <= int(data["level"]) <= 100:
                return cls(data["mode"], int(data["level"]))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return cls()

    def save(self, path):
        atomic_write(path, json.dumps(vars(self)).encode())

    def resolve(self, text):
        text = text.strip()
        tag = None
        while m := TAG.match(text):
            value = m[1] or m[2]
            if value not in MODES:
                break
            tag = value
            text = text[m.end() :].strip()
        mood = self.mode
        if mood == AUTO:
            mood = tag or AUTO
        if mood == AUTO:
            mood = next((name for name, pat in RULES if re.search(pat, text)), PLAIN)
        return text, Tone(mood if self.level else PLAIN, self.level)


@dataclass(frozen=True)
class Tone:
    name: str = PLAIN
    level: int = 0

    def vector(self):
        if self.name != PLAIN:
            return [round(v * self.level / 100, 4) for v in STYLES[self.name][1]]

    def instruction(self):
        degree = (
            "稍微" if self.level < 35 else "自然地" if self.level < 75 else "非常明显地"
        )
        return f"You are a helpful assistant. 请{degree}{STYLES[self.name][0]}说这句话。<|endofprompt|>"


def sentences(text, control):
    for part in re.findall(r"[^。！？!?；\r\n]+[。！？!?；]*", text):
        clean, tone = control.resolve(part)
        for i in range(0, len(clean), 110):
            line = clean[i : i + 110].strip()
            if re.search(r"[\u3400-\u9fffA-Za-z0-9]", line):
                yield line, tone
