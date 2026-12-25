"""Local Qwen3 VoiceDesign + non-destructive tuning of the chosen take."""

import json
import random
import subprocess
from pathlib import Path

from voice_bank import atomic_write, tempo

SAMPLE = "嗨，你回來啦。今天過得怎麼樣？先坐下來休息一下，慢慢跟我說吧。"
EMOTIONS = ("自然", "開心", "溫柔", "害羞", "沉穩", "期待", "俏皮", "難過")
PRESETS = {
    "午後電台": ("成年女聲，台灣國語，溫暖、有磁性，節奏從容", "沉穩", 1, 1, -1),
    "微笑日常": ("成年女聲，台灣國語，清晰輕快，像朋友在聊天", "開心", 3, 1, 0),
    "晚安耳語": ("成年女聲，台灣國語，音量輕柔，咬字清楚，句尾收輕", "溫柔", 2, 3, 0),
    "週末旅伴": ("成年男聲，台灣國語，爽朗親切，說話有笑意", "期待", 1, 0, 0),
    "深夜書房": ("成年男聲，中低音域，溫潤厚實，語氣平靜", "沉穩", 0, 1, -1),
}
SWEET = (
    "清爽中性，不刻意甜美",
    "略帶笑意",
    "親切微甜",
    "甜美明亮，帶笑意",
    "非常甜美，活潑有感染力",
)
AIR = (
    "發聲紮實，無氣音",
    "少量氣音",
    "適量氣音",
    "輕柔氣音明顯",
    "豐富柔和的氣音，保持可懂度",
)


def describe(base, emotion, sweet, air):
    return f"{base.strip()}。情緒{emotion}。{SWEET[sweet]}。{AIR[air]}。口語自然，有輕重和停頓，不要播報腔。"


def variants(base, emotion, sweet, air, blind):
    items = [(base, emotion, sweet, air)]
    if blind:
        items.append(
            (base, emotion, sweet + 1 if sweet < 4 else 2, air + 1 if air < 4 else 2)
        )
        random.SystemRandom().shuffle(items)
    return items


def paths(root):
    root = Path(root)
    py = root / ".venv/Scripts/python.exe"
    model = root / "models/VoiceDesign-1.7B"
    if not py.is_file() or not (model / "config.json").is_file():
        raise ValueError(
            "請選擇包含 .venv 和 models/VoiceDesign-1.7B 的 QwenTTS 資料夾。"
        )
    return py, model


def generate(root, folder, text, items):
    py, model = paths(root)
    data = json.dumps(
        dict(text=text, instructions=[describe(*x) for x in items])
    ).encode()
    run = subprocess.run(
        [
            str(py),
            "-I",
            "-X",
            "utf8",
            str(Path(__file__).with_name("qwen_worker.py")),
            str(model),
            str(folder),
        ],
        input=data,
        capture_output=True,
        timeout=300,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if run.returncode:
        err = run.stderr.decode("utf8", "replace")
        if "out of memory" in err.lower():
            raise RuntimeError("顯示記憶體不足，請先關閉其他 GPU 工作再重試。")
        raise RuntimeError(
            "Qwen 生成失敗，請確認環境與模型。" + err.strip().split("\n")[-1][:210]
        )
    return [folder / f"raw{i}.wav" for i in range(len(items))]


def tuned(raw, steps):
    """Change pitch without regenerating speech. Always work from the original take."""
    import numpy as np
    import soundfile as sf
    import soxr

    if not -4 <= steps <= 4:
        raise ValueError("音高超出範圍")
    dest = raw.with_name(f"{raw.stem}_{steps:+d}.wav")
    if dest.is_file():
        return dest
    x, sr = sf.read(str(raw), dtype="float32")
    factor = 2 ** (steps / 12)
    if steps or sr != 24000:
        x = soxr.resample(x, sr, 24000 / factor)
        x = np.concatenate(list(tempo([x], 1 / factor)))
        x = x / max(1, float(np.abs(x).max()) / 0.98)
        sf.write(str(dest), x, 24000, subtype="PCM_16")
    else:
        atomic_write(dest, raw.read_bytes())
    return dest
