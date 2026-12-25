"""Muse file inbox -> CosyVoice 3 -> Windows default audio. No network listener."""

import ctypes
import datetime
import hashlib
import logging
import os
import queue
import re
import stat
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from types import SimpleNamespace

from emotion import Control, Tone, MODES, PLAIN, sentences
from engine_panel import Options, Panel, compare
from index_link import COSY, INDEX, Index
from voice_bank import Library, Voice, tempo

base = Path(__file__).resolve().parent
engine = Path(
    os.getenv(
        "COSYVOICE_ROOT",
        (base if (base / "cosyvoice/cli").is_dir() else base / "engine"),
    )
).resolve()
inbox = base / "inbox"
inbox.mkdir(exist_ok=True)
v = SimpleNamespace()


emotion_path = base / "emotion.local.json"
control = Control.load(emotion_path)
options = Options(base)
index = Index()
library = Library(base, engine)
active = library.current


def init():
    sys.path[:0] = [str(engine), str(engine / "third_party/Matcha-TTS")]
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from cosyvoice.cli.cosyvoice import AutoModel
    from opencc import OpenCC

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
pcm = queue.Queue(maxsize=320)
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
                for line, tone in sentences(text, control):
                    jobs.put(
                        (
                            epoch,
                            line,
                            time.perf_counter(),
                            active,
                            options.current,
                            tone,
                        )
                    )
                    note("接收", f"{len(line)} 字")
        except (OSError, UnicodeError):
            pass
        time.sleep(0.12)


def audio():
    import sounddevice as sd

    stream = None
    current = None
    last = 0.0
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


def render(text, profile, name, tone=Tone()):
    if name == INDEX:
        yield from tempo(
            index.chunks(
                options.root,
                profile.source(base, engine),
                v.cc.convert(text),
                tone.vector(),
            ),
            profile.speed,
        )
        return
    speaker = profile.source(base, engine)
    prompt = "You are a helpful assistant.<|endofprompt|>" + v.cc.convert(
        profile.transcript
    )
    cache_key = (speaker, speaker.stat().st_mtime_ns, prompt)
    expressive = tone.name != PLAIN
    if not expressive and getattr(v, "cached", None) != cache_key:
        profile.validate(base, engine)
        v.model.add_zero_shot_spk(prompt, str(speaker), "voice")
        v.cached = cache_key
    v.model.model.token_hop_len = 25

    def chunks():
        infer = (
            v.model.inference_instruct2 if expressive else v.model.inference_zero_shot
        )
        for packet in infer(
            v.cc.convert(text),
            tone.instruction() if expressive else prompt,
            str(speaker),
            zero_shot_spk_id="" if expressive else "voice",
            stream=True,
            text_frontend=False,
        ):
            a = packet["tts_speech"].flatten().cpu().float().contiguous().numpy()
            if len(a):
                yield a

    yield from tempo(chunks(), profile.speed)


def synth(text, key, profile, warm=False, name=COSY, tone=Tone()):
    t0 = time.perf_counter()
    length = 0
    for a in render(text, profile, name, tone):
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
    global ready
    try:
        note("正在載入模型")
        init()
        note("正在暖機")
        synth("早安，今天想先做什麼呢？", 0, active, True)
        ready = True
        note("已就緒", "等待 Muse 新台詞")
    except Exception as e:
        note("啟動失敗", type(e).__name__)
        events.put(("error", str(e)))
        return
    while True:
        try:
            job = jobs.get(timeout=2)
        except queue.Empty:
            if index.process and options.current != INDEX:
                index.close()
            continue
        if job[0] == "compare":
            _, profile, text, reply, folder, tone = job
            try:
                import torch

                index.ensure(options.root)
                # Prime both engines before measuring, with the same speaker.
                for name in [COSY, INDEX]:
                    for _ in render("早安，今天過得怎麼樣？", profile, name):
                        pass
                torch.cuda.reset_peak_memory_stats()
                reply.put(
                    compare(
                        folder,
                        profile,
                        text,
                        lambda t, p, n: render(t, p, n, tone),
                        lambda name: (
                            index.peak
                            if name == INDEX
                            else torch.cuda.max_memory_allocated()
                        ),
                    )
                )
            except Exception as exc:
                reply.put(RuntimeError(str(exc)))
            finally:
                if options.current != INDEX:
                    index.close()
            continue
        key, line, arrived, profile, name, tone = job
        if key != epoch:
            continue
        try:
            if line is None:
                import soundfile as sf

                data, sr = sf.read(str(profile.source(base, engine)), dtype="float32")
                if data.ndim > 1:
                    data = data.mean(axis=1)
                if sr != 24000:
                    import soxr

                    data = soxr.resample(data, sr, 24000)
                pcm.put((key, data, True, time.perf_counter()))
                continue
            note("開始合成", f"已排隊 {time.perf_counter() - arrived:.2f} 秒")
            events.put(("語氣", tone.name))
            synth(line, key, profile, name=name, tone=tone)
        except Exception as e:
            note("合成失敗", type(e).__name__)
            events.put(("error", str(e)))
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
        if k == "error":
            messagebox.showerror("語音服務", t[:450])
            continue
        if k == "語氣":
            last_tone.set("本句  " + t)
            continue
        status.set(k + "   " + t)
        if k == "接收":
            count.set(count.get() + 1)
    preview_btn.config(state="normal" if ready else "disabled")
    summary.set(
        ("暫停中" if paused else "接收中" if ready else "準備中")
        + f"   ·   {count.get()} 句"
    )
    app.after(130, pump)


def draft():
    return Voice(filevar.get(), script.get("1.0", "end").strip(), round(speed.get(), 2))


def show_source():
    profile = draft()
    src = profile.source(base, engine)
    try:
        import soundfile as sf

        info = sf.info(str(src))
        filename.set(
            f"{src.name[:28] if len(src.name) <= 28 else src.name[:14] + '…' + src.name[-10:]}   ·   {info.duration:.1f} 秒   ·   {info.samplerate / 1000:g} kHz"
        )
    except Exception:
        filename.set("無法讀取，請重新選擇 WAV")


def load(name):
    profile = library.profiles[name]
    selected.set(name)
    title.set(name)
    filevar.set(profile.wav)
    script.delete("1.0", "end")
    script.insert("1.0", profile.transcript)
    speed.set(profile.speed)
    rate.set(f"{profile.speed:.2f}×")
    show_source()
    hint.set("試聽只使用目前設定。儲存後會套用到新收到的台詞。")


def choose():
    f = filedialog.askopenfilename(
        title="選擇有使用權的參考錄音", filetypes=[("WAV 音訊", "*.wav")]
    )
    if not f:
        return
    try:
        Voice(f, "音檔檢查").validate(base, engine)
    except Exception as e:
        messagebox.showerror("無法匯入", str(e))
        return
    filevar.set(f)
    title.set(Path(f).stem[:36])
    selected.set("")
    script.delete("1.0", "end")
    script.focus_set()
    show_source()
    hint.set("請填入錄音實際說的內容，再試聽或儲存。")


preview_folder = tempfile.TemporaryDirectory(prefix="muse-preview-")


def preview():
    try:
        profile = draft()
        profile.validate(base, engine)
        text = sample.get().strip()
        if not 1 <= len(text) <= 110:
            raise ValueError("試聽文字限 1 到 110 字。")
        if not ready or jobs.full():
            raise ValueError("請稍候，模型或佇列尚未就緒。")
        if profile.wav:
            src = profile.source(base, engine)
            if src.stat().st_size > 64 * 1024**2:
                raise ValueError("請選 64 MB 以下的 WAV。")
            data = src.read_bytes()
            tmp = Path(preview_folder.name) / (
                hashlib.sha256(data).hexdigest() + ".wav"
            )
            if not tmp.exists():
                tmp.write_bytes(data)
            profile = Voice(str(tmp), profile.transcript, profile.speed)
        queue_preview(text, profile)
        hint.set(f"試聽已排入佇列   ·   {profile.speed:.2f}×   ·   聊天設定未變更")
    except Exception as e:
        messagebox.showerror("無法試聽", str(e))


def save():
    return apply_voice(title.get().strip(), draft())


def apply_voice(name, profile):
    global active
    try:
        profile.validate(base, engine)
        if (
            name in library.profiles
            and profile != library.profiles[name]
            and name != "官方範例"
        ):
            if not messagebox.askyesno(
                "更新音色", f"要更新「{name}」嗎？想保留舊版可先換個名稱。"
            ):
                return
        active = library.save(name, profile)
        dropdown.config(values=list(library.profiles))
        load(name)
        using.set(f"使用中    {name}    ·    {active.speed:.2f}×")
        hint.set("已儲存並套用。重新開啟時會沿用這組音色。")
        return True
    except Exception as e:
        messagebox.showerror("無法儲存", str(e))


editor = None


def queue_preview(text, profile):
    tone = Tone()
    if text is not None:
        text, tone = control.resolve(text)
        if not text:
            raise ValueError("請在情緒標記後輸入台詞。")
    jobs.put_nowait((epoch, text, time.perf_counter(), profile, options.current, tone))


def listen_design(text, profile):
    if not ready or jobs.full():
        raise ValueError("請等語音工作室暖機完成或清空佇列。")
    # Generated playback clips can be shorter than a valid speaker prompt.
    if text is not None:
        profile.validate(base, engine)
    queue_preview(text, profile)


panel = None


def switch(name):
    try:
        options.set(name)
        engine_var.set(name)
        hint.set("新台詞使用 " + name + "。已排隊的語音沿用原引擎。")
    except Exception:
        engine_var.set(options.current)
        raise


def select_engine(event):
    try:
        switch(engine_var.get())
    except Exception as exc:
        messagebox.showerror("請在引擎盲聽設定模型", str(exc))


def enqueue_compare(profile, text, reply, folder):
    if not ready or jobs.full():
        raise ValueError("請等接收器就緒後再比較。")
    import shutil

    text, tone = control.resolve(text)
    if not text:
        raise ValueError("請輸入台詞。")
    frozen = folder / "reference.wav"
    shutil.copyfile(profile.source(base, engine), frozen)
    jobs.put_nowait(
        (
            "compare",
            Voice(str(frozen), profile.transcript, profile.speed),
            text,
            reply,
            folder,
            tone,
        )
    )


def open_compare(profile=None, name=None, text=None):
    global panel
    try:
        profile = profile or draft()
        profile.validate(base, engine)
        if panel is None:
            panel = Panel(
                app,
                options,
                preview_folder.name,
                enqueue_compare,
                listen_design,
                switch,
                apply_voice,
                skip,
            )
        panel.show(profile, name or title.get(), text or sample.get())
    except Exception as exc:
        messagebox.showerror("引擎盲聽", str(exc))


def open_design():
    global editor
    from designer import Editor

    if editor is None:
        editor = Editor(
            app,
            base,
            preview_folder.name,
            listen_design,
            apply_voice,
            skip,
            open_compare,
        )
    editor.w.deiconify()
    editor.w.lift()


def build():
    global \
        app, \
        status, \
        count, \
        summary, \
        preview_btn, \
        pause, \
        using, \
        selected, \
        title, \
        filevar, \
        script, \
        speed, \
        rate, \
        filename, \
        hint, \
        sample, \
        dropdown
    app = tk.Tk()
    app.title("Muse 語音工作室   ·   雙引擎語氣控制")
    bg = "#f2f5f8"
    ink = "#182944"
    muted = "#48627a"
    accent = "#11675e"
    app.configure(bg=bg)
    face = "Microsoft JhengHei UI"
    app.option_add("*Font", (face, 10))
    style = ttk.Style(app)
    style.theme_use("clam")
    style.configure("TEntry", padding=7, fieldbackground="white", bordercolor="#cad6df")
    style.configure("TCombobox", padding=6, fieldbackground="white")
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", "white")],
        foreground=[("readonly", ink)],
    )
    style.configure(
        "TButton",
        font=(face, 10, "bold"),
        padding=(11, 7),
        background="#e4edf2",
        foreground=ink,
        borderwidth=0,
    )
    style.map("TButton", background=[("active", "#d4e2eb")])
    style.configure("Primary.TButton", background=accent, foreground="white")
    style.map("Primary.TButton", background=[("active", "#09564e")])
    style.configure("TScale", background="white", troughcolor="#d5e6e6")

    def var(s=""):
        return tk.StringVar(value=s)

    status = var("準備啟動")
    count = tk.IntVar()
    summary = var("準備中")
    using = var(f"使用中    {library.name}    ·    {active.speed:.2f}×")
    selected = var()
    title = var()
    filevar = var()
    speed = tk.DoubleVar()
    rate = var()
    filename = var()
    hint = var()
    sample = var("早安，今天想先做什麼呢？")

    def row(parent, top=0):
        w = tk.Frame(parent, bg=parent["bg"])
        w.pack(fill="x", pady=(top, 0))
        return w

    def label(parent, text="", color=ink, size=10, bold=False, variable=None):
        w = tk.Label(
            parent,
            text=text,
            textvariable=variable,
            bg=parent["bg"],
            fg=color,
            font=(face, size, "bold" if bold else "normal"),
            anchor="w",
        )
        w.pack(side="left")
        return w

    def btn(parent, text, fn, primary=False):
        w = ttk.Button(
            parent,
            text=text,
            command=fn,
            style="Primary.TButton" if primary else "TButton",
        )
        w.pack(side="right", padx=(7, 0))
        return w

    outer = tk.Frame(app, bg=bg, padx=22, pady=16)
    outer.pack(fill="both", expand=True)
    head = row(outer)
    label(head, "Muse 語音工作室", ink, 17, True)
    btn(head, "停止播放", skip)
    pause = btn(head, "暫停接收", toggle)
    btn(head, "設計新音色", open_design, True)
    global engine_var
    engines = row(outer, 10)
    label(engines, "聊天引擎  ", bold=True)
    engine_var = var(options.current)
    box = ttk.Combobox(
        engines,
        textvariable=engine_var,
        values=[COSY, INDEX],
        state="readonly",
        width=16,
    )
    box.pack(side="left")
    box.bind("<<ComboboxSelected>>", select_engine)
    btn(engines, "引擎盲聽 A/B", open_compare, True)
    global last_tone
    last_tone = var("本句  —")
    r = row(outer, 7)
    label(r, "聊天語氣  ", bold=True)
    mode = var(control.mode)
    mood = ttk.Combobox(r, textvariable=mode, values=MODES, state="readonly", width=8)
    mood.pack(side="left")
    level = tk.DoubleVar(value=control.level)
    amount = var(f"  強度 {control.level}%")
    label(r, variable=amount)
    pending = None

    def persist():
        try:
            control.save(emotion_path)
        except OSError as exc:
            hint.set("語氣未能儲存 " + str(exc))

    def adjust_tone(*args):
        global control
        nonlocal pending
        control = Control(mode.get(), round(level.get()))
        amount.set(f"  強度 {control.level}%")
        if pending:
            app.after_cancel(pending)
        pending = app.after(220, persist)
        hint.set("自動會依每句台詞判斷。選自然或將強度設為 0 可關閉。")

    mood.bind("<<ComboboxSelected>>", adjust_tone)
    ttk.Scale(r, variable=level, from_=0, to=100, command=adjust_tone).pack(
        side="left", fill="x", expand=True, padx=10
    )
    label(r, variable=last_tone, color=accent)
    state = row(outer, 5)
    label(state, variable=summary, color=accent, bold=True)
    label(state, "     ")
    label(state, variable=using, color=muted)
    panel = tk.Frame(outer, bg="white", padx=18, pady=15)
    panel.pack(fill="x", pady=(12, 0))
    r = row(panel)
    label(r, "音色庫", bold=True)
    dropdown = ttk.Combobox(
        r,
        textvariable=selected,
        values=list(library.profiles),
        state="readonly",
        width=17,
    )
    dropdown.pack(side="left", padx=(10, 18))
    dropdown.bind("<<ComboboxSelected>>", lambda e: load(selected.get()))
    label(r, "儲存名稱", bold=True)
    ttk.Entry(r, textvariable=title, width=20).pack(
        side="left", fill="x", expand=True, padx=(10, 0)
    )
    r = row(panel, 12)
    label(r, "參考音檔", bold=True)
    btn(r, "選取 WAV", choose)
    label(r, "    ")
    label(r, variable=filename, color=muted)
    r = row(panel, 10)
    label(r, "錄音逐字稿", bold=True)
    label(r, "    請照錄音內容填寫，限本人或已授權的聲音", muted, 9)
    script = tk.Text(
        panel,
        height=3,
        width=50,
        wrap="word",
        relief="flat",
        bg="#f4f7fa",
        fg=ink,
        padx=9,
        pady=7,
        highlightthickness=1,
        highlightbackground="#d6e1e6",
    )
    script.pack(fill="x", pady=(6, 0))
    r = row(panel, 12)
    label(r, "語速", bold=True)
    label(r, "    0.70×", muted, 9)

    def adjust(value):
        n = round(float(value) * 20) / 20
        if title.get() == "官方範例" and n != 1:
            title.set("自訂語速")
        speed.set(n)
        rate.set(f"{n:.2f}×")

    btn(r, "原速", lambda: adjust(1))
    tk.Label(
        r, textvariable=rate, bg="white", fg=accent, font=(face, 12, "bold"), width=7
    ).pack(side="right")
    tk.Label(r, text="1.50×", bg="white", fg=muted, font=(face, 9)).pack(side="right")
    ttk.Scale(r, variable=speed, from_=0.7, to=1.5, command=adjust).pack(
        side="left", fill="x", expand=True, padx=10
    )
    r = row(panel, 13)
    label(r, "試聽台詞", bold=True)
    ttk.Entry(r, textvariable=sample).pack(
        side="left", fill="x", expand=True, padx=(10, 0)
    )
    r = row(panel, 13)
    btn(r, "儲存並套用", save, True)
    preview_btn = btn(r, "試聽音色", preview)
    label(r, "另存新音色時，請先修改名稱。", muted, 9)
    label(row(outer, 10), variable=hint, color=accent)
    label(row(outer, 4), variable=status, color=muted)
    load(library.name)
    app.update_idletasks()
    app.minsize(max(640, app.winfo_reqwidth()), app.winfo_reqheight())
    if library.warning:
        app.after(100, lambda: messagebox.showwarning("音色設定", library.warning))
    pump()
    return app


if __name__ == "__main__":
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel.CreateMutexW(None, False, "Local\\MuseLocalVoicePublicV1")
    if ctypes.get_last_error() == 183:
        messagebox.showinfo("Muse", "語音工作室已在執行中。")
        sys.exit()
    build()
    for fn in (watch, audio, worker):
        threading.Thread(target=fn, daemon=True).start()
    app.mainloop()
