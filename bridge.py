"""Muse file inbox -> CosyVoice 3 -> Windows default audio. No network listener."""

import os, sys, time, re, threading, queue, logging, ctypes, datetime, stat
from pathlib import Path
import tkinter as tk
from tkinter import ttk
import json
from types import SimpleNamespace

base = Path(__file__).resolve().parent
engine = Path(os.getenv("COSYVOICE_ROOT", base / "engine")).resolve()
inbox = base / "inbox"
inbox.mkdir(exist_ok=True)
v = SimpleNamespace()


def load_profile():
    config = base / "voice.json"
    if not config.exists():
        config = base / "voice.example.json"
    settings = json.loads(config.read_text("utf-8-sig"))
    voice = settings["wav"]
    ref = base / voice if voice else engine / "asset/zero_shot_prompt.wav"
    script = settings["transcript"].strip()
    if not script or not ref.is_file():
        raise ValueError("請檢查參考錄音和逐字稿")
    import soundfile as sf

    info = sf.info(str(ref))
    if not 1 <= info.duration <= 30 or info.samplerate < 16000:
        raise ValueError("參考錄音須為 1 至 30 秒，取樣率至少 16 kHz")
    return ref, script


def init():
    sys.path[:0] = [str(engine), str(engine / "third_party/Matcha-TTS")]
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from opencc import OpenCC
    from cosyvoice.cli.cosyvoice import AutoModel

    if not torch.cuda.is_available():
        raise RuntimeError("請檢查 NVIDIA 驅動與 CUDA 版 PyTorch")
    v.cc = OpenCC("t2s")
    v.model = AutoModel(model_dir=str(engine / "model"), fp16=True)
    if v.model.sample_rate != 24000:
        raise RuntimeError("請使用指定的 24 kHz CosyVoice 3 模型")


logfile = base / "bridge-status.log"
if sys.stderr is None:
    sys.stdout = sys.stderr = open(os.devnull, "w")
logging.disable(logging.CRITICAL)
events = queue.Queue()
jobs = queue.Queue(maxsize=32)
pcm = queue.Queue(maxsize=50)
epoch = 0
paused = False
ready = False


def note(kind, detail=""):
    events.put((kind, detail))
    with open(logfile, "a", encoding="utf8") as f:
        print(
            datetime.datetime.now().isoformat(timespec="milliseconds"),
            kind,
            detail,
            file=f,
        )


def watch():
    seen = {}
    while True:
        if not ready or paused:
            time.sleep(0.2)
            continue
        try:
            for p in sorted(inbox.glob("mochi-*.txt")):
                if paused:
                    break
                if not re.fullmatch(r"mochi-[0-9_-]{3,48}\.txt", p.name):
                    continue
                st = p.lstat()
                if (
                    not stat.S_ISREG(st.st_mode)
                    or st.st_nlink != 1
                    or st.st_file_attributes & 1024
                    or not 0 < st.st_size <= 4096
                ):
                    continue
                sig = (st.st_size, st.st_mtime_ns)
                if seen.get(p) != sig:
                    seen[p] = sig
                    continue
                age = time.time() - st.st_mtime
                if age < 0.2 or age > 180 or jobs.full():
                    continue
                text = p.read_bytes().decode("utf-8-sig").strip()
                if (
                    not text
                    or len(text) > 600
                    or p.stat().st_mtime_ns != st.st_mtime_ns
                ):
                    continue
                # Only consume the dedicated, newly received speech files.
                if paused:
                    continue
                p.unlink()
                seen.pop(p, None)
                if paused:
                    continue
                for line in re.findall(r".{1,110}(?:[。！？!?；]|$)|.{1,110}", text):
                    if re.search(r"[\u3400-\u9fffA-Za-z0-9]", line):
                        jobs.put((epoch, line, time.perf_counter()))
                        note("接收", f"{len(line)} 字")
        except (OSError, UnicodeError):
            pass
        time.sleep(0.12)


def audio():
    import sounddevice as sd

    stream = None
    while True:
        try:
            try:
                item = pcm.get(timeout=0.08)
            except queue.Empty:
                if stream and (current != epoch or time.monotonic() - last > 0.6):
                    stream.abort() if current != epoch else stream.stop()
                    stream.close()
                    stream = None
                    note("播放結束")
                continue
            key, arr, first, t0 = item
            if key != epoch:
                continue
            if stream and current != key:
                stream.abort()
                stream.close()
                stream = None
            if not stream:
                stream = sd.OutputStream(
                    channels=1, samplerate=24000, dtype="float32", latency="low"
                )
                stream.start()
                current = key
            for i in range(0, len(arr), 960):
                if key != epoch:
                    break
                stream.write(arr[i : i + 960])
                if first and not i:
                    note("首段已送音效裝置", f"{time.perf_counter() - t0:.2f} 秒")
            last = time.monotonic()
        except Exception as e:
            if stream:
                try:
                    stream.close()
                except Exception:
                    pass
            stream = None
            note("音訊錯誤", type(e).__name__)


def synth(text, key, warm=False):
    t0 = time.perf_counter()
    v.model.model.token_hop_len = 25
    length = 0
    for packet in v.model.inference_zero_shot(
        v.cc.convert(text),
        prompt,
        str(speaker),
        zero_shot_spk_id="voice",
        stream=True,
        text_frontend=False,
    ):
        a = packet["tts_speech"].flatten().cpu().float().contiguous().numpy()
        if not len(a):
            continue
        if key == epoch and not warm:
            pcm.put((key, a, length == 0, t0))
        length += len(a)
    if not length:
        raise ValueError("No audio")
    if not warm and key == epoch:
        note(
            "合成完成",
            f"{length / 24000:.2f} 秒音訊，耗時 {time.perf_counter() - t0:.2f} 秒",
        )


def worker():
    global prompt, ready, speaker
    try:
        note("正在載入模型")
        speaker, transcript = load_profile()
        init()
        prompt = "You are a helpful assistant.<|endofprompt|>" + v.cc.convert(
            transcript
        )
        v.model.add_zero_shot_spk(prompt, str(speaker), "voice")
        note("本機音色暖機中")
        synth("早安，今天想先做什麼呢？", 0, True)
        ready = True
        note("已就緒", "等待 Muse 新台詞")
    except Exception as e:
        note("啟動失敗", type(e).__name__)
        if sys.stderr:
            print(str(e), file=sys.stderr)
        return
    while True:
        key, line, arrived = jobs.get()
        if key != epoch:
            continue
        try:
            note("開始合成", f"已排隊 {time.perf_counter() - arrived:.2f} 秒")
            synth(line, key)
        except Exception as e:
            note("合成失敗", type(e).__name__)
        finally:
            line = ""


def skip():
    global epoch
    epoch += 1
    note("已停止", "略過目前語音及待播句子")


def toggle():
    global paused
    paused = not paused
    if paused:
        skip()
    pause.config(text="恢復接收" if paused else "暫停接收")
    note("已暫停" if paused else "已恢復")


def pump():
    while not events.empty():
        k, t = events.get()
        status.set(k + "   " + t)
        if k == "接收":
            count.set(count.get() + 1)
    summary.set(
        ("暫停中" if paused else ("接收中" if ready else "準備中"))
        + f"    /    已收 {count.get()} 句"
    )
    app.after(140, pump)


if __name__ == "__main__":
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, "Local\\MuseLocalVoicePublicV1")
    if ctypes.get_last_error() == 183:
        sys.exit("語音服務已啟動")
    app = tk.Tk()
    app.title("本機  ·  Muse 語音")
    app.geometry("480x255")
    app.configure(bg="#f4f6fc")
    app.resizable(False, False)
    status = tk.StringVar()
    count = tk.IntVar()
    summary = tk.StringVar()

    def label(**kw):
        tk.Label(app, bg="#f4f6fc", fg="#153158", **kw).pack(
            anchor="w", padx=22, pady=5
        )

    label(
        text="本機    /    Muse × CosyVoice 3",
        font=("Microsoft JhengHei UI", 16, "bold"),
    )
    label(textvariable=summary, font=("Microsoft JhengHei UI", 11))
    label(textvariable=status, font=("Microsoft JhengHei UI", 10))
    bar = tk.Frame(app, bg="#f4f6fc")
    bar.pack(pady=14)

    def button(title, fn):
        b = ttk.Button(bar, text=title, command=fn, width=15)
        b.pack(side="left", padx=4)
        return b

    button(
        "試聽音色",
        lambda: (
            jobs.put_nowait((epoch, "早安，今天想先做什麼呢？", time.perf_counter()))
            if ready and not paused and not jobs.full()
            else None
        ),
    )
    button("停止播放", skip)
    pause = button("暫停接收", toggle)
    label(
        text="請保持此視窗開啟。關閉後即停止接收與播放。",
        font=("Microsoft JhengHei UI", 10),
    )
    for fn in (watch, audio, worker):
        threading.Thread(target=fn, daemon=True).start()
    pump()
    app.mainloop()
