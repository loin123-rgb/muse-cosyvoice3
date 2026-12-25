import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path


@dataclass(frozen=True)
class Voice:
    wav: str
    transcript: str
    speed: float = 1.0

    def source(self, base, engine):
        return (
            base / self.wav if self.wav else engine / "asset/zero_shot_prompt.wav"
        ).resolve()

    def validate(self, base, engine):
        import soundfile as sf

        ref = self.source(base, engine)
        if not self.transcript.strip() or len(self.transcript) > 500:
            raise ValueError("請輸入 1 到 500 字的參考錄音逐字稿。")
        if not 0.7 <= self.speed <= 1.5:
            raise ValueError("語速須介於 0.70 與 1.50 倍。")
        if not ref.is_file():
            raise ValueError("找不到參考音檔，請重新選取。")
        info = sf.info(str(ref))
        if (
            info.format not in ("WAV", "WAVEX")
            or not 1 <= info.duration <= 30
            or info.samplerate < 16000
            or info.channels > 2
        ):
            raise ValueError("請選 1–30 秒、16 kHz 以上的單聲道或雙聲道 WAV。")
        return info


class Library:
    def __init__(self, base, engine):
        self.base, self.engine = base, engine
        self.path = base / "voice.json"
        self.default = Voice(
            **json.loads((base / "voice.example.json").read_text("utf-8-sig"))
        )
        self.profiles = {"官方範例": self.default}
        self.name = "官方範例"
        self.warning = ""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text("utf-8-sig"))
                active = data.get("active", "我的音色")
                profiles = {k: Voice(**v) for k, v in data.get("profiles", {}).items()}
                profiles[active] = Voice(
                    data["wav"], data["transcript"], data.get("speed", 1.0)
                )
                self.profiles.update(profiles)
                self.name = active
                self.current.validate(base, engine)
            except Exception as e:
                self.name = "官方範例"
                self.profiles["官方範例"] = self.default
                self.warning = f"無法載入原設定，已回到範例。{e}"

    @property
    def current(self):
        return self.profiles[self.name]

    def save(self, name, voice):
        name = name.strip()
        if not 1 <= len(name) <= 36:
            raise ValueError("音色名稱請輸入 1 至 36 字。")
        if name == "官方範例" and voice != self.default:
            raise ValueError("請為自訂音色取一個新名稱。")
        voice.validate(self.base, self.engine)
        if voice.wav:
            src = voice.source(self.base, self.engine)
            if src.stat().st_size > 64 * 1024**2:
                raise ValueError("請選 64 MB 以下的 WAV。")
            data = src.read_bytes()
            folder = self.base / "voices"
            folder.mkdir(exist_ok=True)
            dest = folder / (hashlib.sha256(data).hexdigest() + ".wav")
            if not dest.exists():
                atomic_write(dest, data)
            voice = Voice(
                dest.relative_to(self.base).as_posix(), voice.transcript, voice.speed
            )
        profiles = {**self.profiles, name: voice}
        config = dict(
            **asdict(voice),
            active=name,
            profiles={k: asdict(v) for k, v in profiles.items()},
        )
        atomic_write(
            self.path, json.dumps(config, ensure_ascii=False, indent=2).encode("utf8")
        )
        self.profiles = profiles
        self.name = name
        return voice


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix="voice.", suffix=".tmp", delete=False
    ) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def tempo(chunks, speed):
    """One continuous FFmpeg filter per sentence, including the final buffered samples."""
    if speed == 1:
        yield from chunks
        return
    import av
    import numpy as np

    graph = av.filter.Graph()
    source = graph.add_abuffer(
        sample_rate=24000, format="flt", layout="mono", time_base=Fraction(1, 24000)
    )
    adjust = graph.add("atempo", str(speed))
    fmt = graph.add("aformat", "sample_fmts=flt:channel_layouts=mono")
    sink = graph.add("abuffersink")
    source.link_to(adjust)
    adjust.link_to(fmt)
    fmt.link_to(sink)
    graph.configure()

    def drain():
        while True:
            try:
                yield sink.pull().to_ndarray().flatten()
            except (av.error.BlockingIOError, av.error.EOFError):
                return

    pts = 0
    for a in chunks:
        for i in range(0, len(a), 2400):
            f = av.AudioFrame.from_ndarray(
                np.ascontiguousarray(a[i : i + 2400].reshape(1, -1), dtype=np.float32),
                format="flt",
                layout="mono",
            )
            f.sample_rate = 24000
            f.time_base = Fraction(1, 24000)
            f.pts = pts
            pts += f.samples
            source.push(f)
            yield from drain()
    source.push(None)
    yield from drain()
