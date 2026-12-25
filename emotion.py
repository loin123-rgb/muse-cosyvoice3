"""Local Traditional Chinese speech patterns and fixed engine controls."""

import json
import re
from dataclasses import dataclass

from voice_bank import atomic_write

AUTO = "自動"
PLAIN = "自然"
# IndexTTS order: happy, angry, sad, afraid, disgusted, melancholic, surprised, calm.
STYLES = {
    "開心": (0.68, 0, 0, 0, 0, 0, 0.1, 0),
    "驚喜": (0.26, 0, 0, 0, 0, 0, 0.52, 0),
    "溫柔": (0.1, 0, 0, 0, 0, 0, 0, 0.64),
    "撒嬌": (0.45, 0, 0, 0, 0, 0, 0.09, 0.22),
    "害羞": (0.19, 0, 0, 0.09, 0, 0.08, 0, 0.36),
    "委屈": (0, 0, 0.32, 0, 0, 0.39, 0, 0.06),
    "難過": (0, 0, 0.61, 0, 0, 0.16, 0, 0),
    "生氣": (0, 0.65, 0, 0, 0.1, 0, 0, 0),
    "耳語": (0, 0, 0, 0, 0, 0.08, 0, 0.7),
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
TAG = re.compile(r"^\s*(?:\[([^\]]{1,24})\]|【([^】]{1,24})】)\s*")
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
        strength = None
        while m := TAG.match(text):
            value, _, number = (m[1] or m[2]).replace("：", ":").partition(":")
            value = value.strip()
            number = number.strip().rstrip("%％").strip()
            if value not in MODES:
                break
            tag = value
            strength = (
                min(100, max(0, int(number)))
                if re.fullmatch(r"[+-]?\d{1,6}", number)
                else None
            )
            text = text[m.end() :].strip()
        mood = self.mode
        if mood == AUTO:
            mood = tag or AUTO
        if mood == AUTO:
            mood = next((name for name, pat in RULES if re.search(pat, text)), PLAIN)
        level = self.level
        if self.mode == AUTO and level and strength is not None:
            level = strength
        return text, Tone(mood, level) if level and mood != PLAIN else Tone()


@dataclass(frozen=True)
class Tone:
    name: str = PLAIN
    level: int = 0

    def vector(self):
        if self.name != PLAIN:
            return [round(v * self.level / 100, 4) for v in STYLES[self.name]]


def sentences(text, control):
    for part in re.findall(r"[^。！？!?；\r\n]+[。！？!?；]*", text):
        clean, tone = control.resolve(part)
        for i in range(0, len(clean), 110):
            line = clean[i : i + 110].strip()
            if re.search(r"[\u3400-\u9fffA-Za-z0-9]", line):
                yield line, tone


def muse_prompt(inbox):
    return f"""只在這個副聊天室使用本機語音。請依對話上下文和你的角色，為每一句回覆選擇語氣和 0–100 的整數強度。每句分開判斷，不要每次用相同強度。
只使用已連線電腦的檔案工具，在 {inbox} 每句建立一個 UTF-8 純文字檔，命名 mochi-YYYYMMDDHHmmss-01.txt，使用實際時間，後續依序 -02、-03，不覆蓋舊檔。想好一句就寫一句。
檔案內容格式為 [語氣:強度]台詞。可用 {"、".join(MODES[1:])}。平常可用 [自然:0]，輕微情緒 20–40，一般 41–70，強烈 71–100。例如 [溫柔:40]不用急，我在這裡陪你。每檔只放一句自己的口語台詞，不放我的訊息、私人資訊、程式碼或網址。
聊天室只顯示相同台詞，不顯示標記、路徑或檔名。不使用內建語音或語音附件。若無法寫入請告訴我，不執行其他程式或修改權限。"""
