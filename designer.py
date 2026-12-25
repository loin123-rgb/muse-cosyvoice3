"""VoiceDesign editor. No changes to the active chat until Save."""

import json
import queue
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import design as ds
from voice_bank import Voice, atomic_write


class Editor:
    def __init__(self, app, base, cache, listen, save, stop, compare):
        self.listen, self.commit = listen, save
        self.settings = base / "design.local.json"
        self.cache = Path(cache)
        self.root = base / "qwen-runtime"
        if self.settings.exists():
            try:
                self.root = Path(
                    json.loads(self.settings.read_text("utf-8-sig"))["root"]
                )
            except (ValueError, KeyError, TypeError):
                pass
        self.results = queue.Queue()
        self.busy = False
        self.files = []
        self.idx = 0
        self.blind = False
        self.w = w = tk.Toplevel(app)
        w.title("聲音設計室   ·   Qwen3-TTS")
        w.transient(app)
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        ink = "#20344c"
        bg = "#f2f5f8"
        accent = "#11675e"
        face = "Microsoft JhengHei UI"
        w.configure(bg=bg)

        def block(color):
            f = tk.Frame(w, bg=color, padx=16, pady=9)
            f.pack(fill="x", padx=16, pady=4)
            return f

        def row(parent, top=5):
            f = tk.Frame(parent, bg=parent["bg"])
            f.pack(fill="x", pady=(top, 0))
            return f

        def label(p, text="", color=ink, size=10, bold=False, **kw):
            a = tk.Label(
                p,
                bg=p["bg"],
                text=text,
                fg=color,
                font=(face, size, "bold" if bold else "normal"),
                **kw,
            )
            a.pack(side="left", padx=(0, 7))
            return a

        def button(p, text, fn, primary=False):
            b = ttk.Button(
                p,
                text=text,
                command=fn,
                style="Primary.TButton" if primary else "TButton",
            )
            b.pack(side="right", padx=(5, 0))
            return b

        def combo(p, options, var):
            c = ttk.Combobox(
                p, values=list(options), state="readonly", textvariable=var, width=11
            )
            c.pack(side="left", padx=(0, 14))
            return c

        def entry(p, var):
            ttk.Entry(p, textvariable=var).pack(side="left", expand=True, fill="x")

        def var(x=""):
            return tk.StringVar(w, value=x)

        self.preset = var("微笑日常")
        self.emotion = var()
        self.style = var()
        self.script = var(ds.SAMPLE)
        self.name = var()
        self.test = var("早安，今天想先做什麼呢？")
        self.msg = var()
        self.info = var()
        self.engine = var()
        self.tag = var()
        f = block(bg)
        r = row(f)
        label(r, "聲音設計室", ink, 16, True)
        button(r, "選擇 Qwen 資料夾", self.locate)
        label(r, textvariable=self.engine, color=accent, size=9)
        self.check_engine()
        f = block("white")
        r = row(f)
        label(r, "風格起點", bold=True)
        combo(r, ds.PRESETS, self.preset).bind(
            "<<ComboboxSelected>>", lambda e: self.set_preset()
        )
        label(r, "情緒", bold=True)
        combo(r, ds.EMOTIONS, self.emotion)
        button(r, "重設風格", self.set_preset)
        r = row(f, 9)
        label(r, "聲線描述", bold=True)
        entry(r, self.style)
        self.sliders = []
        for name, lo, hi in [("甜美度", 0, 4), ("氣音", 0, 4), ("音高", -4, 4)]:
            r = row(f, 7)
            label(r, name, bold=True, width=7, anchor="w")
            num = tk.IntVar(w)
            self.sliders.append(num)
            val = var()

            def update(*args, n=num, v=val, kind=name):
                i = n.get()
                v.set(
                    f"{i:+d} 半音"
                    if kind == "音高"
                    else (ds.SWEET if kind == "甜美度" else ds.AIR)[i]
                )

            num.trace_add("write", update)
            tk.Scale(
                r,
                variable=num,
                from_=lo,
                to=hi,
                orient="horizontal",
                resolution=1,
                showvalue=False,
                bg="white",
                troughcolor="#d4e9e5",
                activebackground=accent,
                highlightthickness=0,
                bd=0,
                length=245,
                width=15,
            ).pack(side="left", fill="x", expand=True)
            label(r, textvariable=val, color=accent, width=28, anchor="e", size=9)
        r = row(f, 10)
        label(r, "設計台詞", bold=True)
        entry(r, self.script)
        r = row(f, 9)
        self.go = button(r, "生成一版", lambda: self.start(False), True)
        self.ab = button(r, "雙音色盲聽", lambda: self.start(True))
        label(r, "改風格需重新生成。音高可直接微調。", size=9)
        f = block("white")
        r = row(f)
        label(r, "試聽區", bold=True)
        self.a = button(r, "選 A", lambda: self.pick(0))
        self.b = button(r, "選 B", lambda: self.pick(1))
        self.reveal = button(r, "揭曉設定", self.unmask)
        label(r, textvariable=self.tag, color=accent, bold=True)
        label(row(f), textvariable=self.info, size=9)
        r = row(f, 7)
        label(r, "聊天台詞", bold=True)
        entry(r, self.test)
        r = row(f, 8)
        self.chat = button(r, "聽 Muse 效果", lambda: self.play(True), True)
        self.raw = button(r, "聽設計原音", lambda: self.play(False))
        button(r, "停止播放", stop)
        self.compare = button(
            r,
            "引擎盲聽 A/B",
            lambda: compare(self.profile(), self.name.get(), self.test.get()),
        )
        r = row(f, 11)
        label(r, "音色名稱", bold=True)
        self.save = button(r, "存入音色庫並套用", self.store, True)
        entry(r, self.name)
        label(
            row(block(bg), 0),
            textvariable=self.msg,
            color=accent,
            size=10,
            wraplength=620,
            justify="left",
        )
        self.set_preset()
        self.msg.set("從一個風格開始，生成後先試聽，再存入音色庫。")
        self.refresh()
        w.update_idletasks()
        w.minsize(max(660, w.winfo_reqwidth()), w.winfo_reqheight() + 18)
        w.after(150, self.poll)

    def set_preset(self):
        desc, emo, s, a, p = ds.PRESETS[self.preset.get()]
        self.style.set(desc)
        self.emotion.set(emo)
        for v, i in zip(self.sliders, (s, a, p)):
            v.set(i)
        if not self.files:
            self.name.set(self.preset.get())

    def check_engine(self):
        try:
            ds.paths(self.root)
        except ValueError:
            self.engine.set("尚未設定模型")
        else:
            self.engine.set("VoiceDesign 1.7B  ·  本機")

    def locate(self):
        f = filedialog.askdirectory(
            parent=self.w, title="選擇內含 .venv 及 models 的可信任 QwenTTS 根目錄"
        )
        if f:
            try:
                ds.paths(f)
                if not messagebox.askyesno(
                    "確認執行環境",
                    f"生成時會執行這個資料夾的 Python，請確認來源可信。\n{f}",
                    parent=self.w,
                ):
                    return
                atomic_write(self.settings, json.dumps({"root": f}).encode())
                self.root = Path(f)
                self.check_engine()
            except Exception as exc:
                self.error(exc)

    def error(self, exc):
        messagebox.showerror("聲音設計室", str(exc), parent=self.w)

    def start(self, blind):
        if self.busy:
            return
        try:
            ds.paths(self.root)
            text = self.script.get().strip()
            if not 12 <= len(text) <= 55:
                raise ValueError("設計台詞請填 12 到 55 個字。")
            if not 1 <= len(self.style.get().strip()) <= 180:
                raise ValueError("聲線描述請填 1 到 180 個字。")
            items = ds.variants(
                self.style.get(),
                self.emotion.get(),
                self.sliders[0].get(),
                self.sliders[1].get(),
                blind,
            )
            folder = Path(tempfile.mkdtemp(dir=self.cache))
            root = self.root
            name = self.preset.get()
            self.busy = True
            self.started = time.monotonic()
            self.refresh()

            def worker():
                try:
                    self.results.put(
                        (ds.generate(root, folder, text, items), items, text, name)
                    )
                except Exception as exc:
                    self.results.put(exc)

            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            self.error(exc)

    def poll(self):
        if self.busy:
            self.msg.set(
                f"Qwen 正在本機生成，已用 {int(time.monotonic() - self.started)} 秒。聊天可以繼續。"
            )
            try:
                result = self.results.get_nowait()
            except queue.Empty:
                pass
            else:
                self.busy = False
                if isinstance(result, Exception):
                    self.msg.set("生成失敗，原有音色未變更。")
                    self.refresh()
                    self.error(result)
                else:
                    self.files, self.items, self.text, name = result
                    self.blind = len(self.files) == 2
                    self.name.set(name)
                    self.pick(0)
                    self.msg.set(
                        "請分別選 A、B 再按試聽，選定後可揭曉設定。"
                        if self.blind
                        else "已生成。請聽設計原音，再比較 Muse 效果。"
                    )
        self.w.after(180, self.poll)

    def refresh(self):
        for b in [self.go, self.ab]:
            b.config(state="disabled" if self.busy else "normal")
        for b in [
            self.raw,
            self.compare,
            self.chat,
            self.save,
            self.a,
            self.b,
            self.reveal,
        ]:
            available = self.files and not self.busy
            if b in [self.b, self.a]:
                available = available and len(self.files) == 2
            if b == self.reveal:
                available = available and self.blind
            b.config(state="normal" if available else "disabled")
        if not self.files:
            self.tag.set("尚未生成")
            self.info.set("A/B 會打亂兩個甜美度及氣音組合，使用相同的設計台詞。")
            return
        self.tag.set("已選 " + "AB"[self.idx] if len(self.files) == 2 else "單一版本")
        _, emo, s, a = self.items[self.idx]
        self.info.set(
            "設定已隱藏，先聽聲音再選擇。"
            if self.blind
            else f"這版的設定   ·   {emo}   /   甜美度 {s}   /   氣音 {a}   ·   {self.text[:18]}…"
        )

    def pick(self, i):
        self.idx = i
        self.refresh()

    def unmask(self):
        self.blind = False
        self.refresh()
        self.msg.set("已揭曉。切換 A、B 可查看各自的生成設定。")

    def profile(self):
        path = ds.tuned(self.files[self.idx], self.sliders[2].get())
        return Voice(str(path), self.text, 1.0)

    def play(self, chat):
        try:
            text = self.test.get().strip() if chat else None
            if chat and not 1 <= len(text) <= 110:
                raise ValueError("聊天台詞請輸入 1 到 110 字。")
            self.listen(text, self.profile())
            self.msg.set(
                "已排入試聽   ·   "
                + self.tag.get()
                + ("   ·   目前引擎聊天效果" if chat else "   ·   Qwen 設計原音")
            )
        except Exception as exc:
            self.error(exc)

    def store(self):
        try:
            if self.commit(self.name.get().strip(), self.profile()):
                self.msg.set("已儲存選定版本，主視窗可繼續調整語速。")
        except Exception as exc:
            self.error(exc)
