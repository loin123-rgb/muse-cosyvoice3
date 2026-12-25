"""Render matched, replayable A/B takes on the same queue as chat."""

import json
import queue
import random
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from index_link import COSY, INDEX, validate
from voice_bank import Voice, atomic_write


class Options:
    def __init__(self, base):
        self.path = base / "engines.local.json"
        self.root = base / "index-runtime"
        self.current = COSY
        if self.path.exists():
            data = json.loads(self.path.read_text("utf-8-sig"))
            self.root = Path(data["root"])
            if data.get("current") == INDEX:
                self.current = INDEX

    def set(self, name, root=None):
        root = root or self.root
        if name == INDEX:
            validate(root)
        atomic_write(self.path, json.dumps(dict(current=name, root=str(root))).encode())
        self.current, self.root = name, root


def compare(folder, profile, text, render, measure):
    import numpy as np
    import soundfile as sf

    order = [COSY, INDEX]
    random.SystemRandom().shuffle(order)
    result = []
    for i, name in enumerate(order):
        t = time.perf_counter()
        chunks = []
        for part in render(text, profile, name):
            if not chunks:
                first = time.perf_counter() - t
            chunks.append(part)
        elapsed = time.perf_counter() - t
        if not chunks:
            raise ValueError("引擎沒有輸出聲音")
        data = np.concatenate(chunks)
        if not np.isfinite(data).all() or np.max(abs(data)) < 1e-5:
            raise ValueError("引擎輸出無效")
        path = folder / f"{i}.wav"
        # Match speech RMS, with headroom for peaks, only for listening tests.
        voiced = data[abs(data) > np.max(abs(data)) * 0.02]
        gain = min(0.95 / np.max(abs(data)), 0.12 / np.sqrt(np.mean(voiced**2)))
        sf.write(path, data * gain, 24000)
        result.append((name, path, first, elapsed, len(data) / 24000, measure(name)))
    return result


class Panel:
    def __init__(self, app, options, cache, enqueue, play, select, store, stop):
        self.options = options
        self.cache = cache
        self.enqueue, self.play, self.select, self.store = enqueue, play, select, store
        self.q = queue.Queue()
        self.busy = False
        self.result = []
        self.w = w = tk.Toplevel(app)
        w.title("引擎盲聽   ·   Muse")
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        w.transient(app)
        w.configure(bg="#f2f5f8")
        self.msg = tk.StringVar()
        self.ref = tk.StringVar()
        self.line = tk.StringVar()
        self.title = tk.StringVar()
        self.score = tk.StringVar()
        self.pick = tk.IntVar(value=0)

        def row():
            r = tk.Frame(w, bg="#f2f5f8")
            r.pack(fill="x", padx=20, pady=7)
            return r

        def label(r, text="", value=None, size=10):
            tk.Label(
                r,
                text=text,
                textvariable=value,
                bg="#f2f5f8",
                fg="#183451",
                justify="left",
                font=("Microsoft JhengHei UI", size),
                wraplength=610,
            ).pack(side="left", padx=(0, 8))

        def button(r, text, fn, main=False):
            b = ttk.Button(
                r, text=text, command=fn, style="Primary.TButton" if main else "TButton"
            )
            b.pack(side="right", padx=(5, 0))
            return b

        r = row()
        label(r, "引擎盲聽", size=16)
        button(r, "選擇 IndexTTS 資料夾", self.locate)
        label(row(), value=self.ref)
        r = row()
        label(r, "共用台詞")
        ttk.Entry(r, textvariable=self.line, width=52).pack(
            side="left", expand=True, fill="x"
        )
        r = row()
        self.go = button(r, "生成 A / B", self.start, True)
        button(r, "使用原稿", lambda: self.line.set(self.profile.transcript))
        button(r, "參考原音", lambda: self.listen(-1))
        button(r, "停止播放", stop)
        r = row()
        self.buttons = []
        for i in (0, 1):
            ttk.Radiobutton(
                r, text="偏好 " + "AB"[i], variable=self.pick, value=i
            ).pack(side="left", padx=(0, 8))
        for i in (1, 0):
            self.buttons.append(
                button(r, "播放 " + "AB"[i], lambda i=i: self.listen(i))
            )
        self.buttons.append(button(r, "揭曉引擎", self.reveal))
        label(row(), value=self.score)
        r = row()
        label(r, "音色名稱")
        ttk.Entry(r, textvariable=self.title, width=22).pack(side="left")
        self.buttons.append(button(r, "套用偏好的引擎與音色", self.apply, True))
        label(row(), value=self.msg)
        w.minsize(650, 430)
        w.after(150, self.poll)

    def locate(self):
        if self.busy:
            return
        name = filedialog.askdirectory(
            parent=self.w, title="選擇可信任的 IndexTTS-2.5 目錄"
        )
        if not name:
            return
        try:
            validate(Path(name))
            if messagebox.askyesno(
                "IndexTTS",
                f"確認信任並使用這個目錄下的 Python？\n{name}",
                parent=self.w,
            ):
                self.options.set(self.options.current, Path(name))
                self.msg.set("IndexTTS 已設定。")
        except Exception as exc:
            self.msg.set(str(exc))

    def show(self, profile, title, text):
        if not self.busy:
            self.profile = profile
            self.title.set(title)
            self.line.set(text)
            self.ref.set(
                f"參考音色   {title}   ·   {profile.speed:.2f}×    |    同一段音檔、同一句台詞，隨機排序"
            )
            self.score.set("使用原稿可直接比對音色，新台詞可測試聊天表現。")
            self.msg.set("生成期間聊天會排隊。已生成的 A、B 可以反覆播放。")
            self.result = []
            self.sync()
        self.w.deiconify()
        self.w.lift()

    def sync(self):
        self.go.config(state="disabled" if self.busy else "normal")
        for b in self.buttons:
            b.config(state="normal" if self.result and not self.busy else "disabled")

    def start(self):
        try:
            validate(self.options.root)
            text = self.line.get().strip()
            if not 1 <= len(text) <= 110:
                raise ValueError("請輸入 1 至 110 字的共用台詞。")
            folder = Path(tempfile.mkdtemp(dir=self.cache))
            self.enqueue(self.profile, text, self.q, folder)
            if Path(self.profile.wav).is_absolute():
                self.profile = Voice(
                    str(folder / "reference.wav"),
                    self.profile.transcript,
                    self.profile.speed,
                )
            self.busy = True
            self.tested = text
            self.result = []
            self.score.set("正在準備兩個引擎。首次載入可能需要幾分鐘。")
            self.msg.set("請稍候，生成完成後可切換原音、A 和 B。")
            self.sync()
        except Exception as exc:
            self.msg.set(str(exc))

    def poll(self):
        if self.busy and not self.q.empty():
            res = self.q.get()
            self.busy = False
            if isinstance(res, Exception):
                self.msg.set(str(res)[:220])
                self.score.set("比較未完成，原有聊天設定不變。")
            else:
                self.result = res
                self.pick.set(0)
                self.score.set("已生成   ·   " + self.tested)
                self.msg.set("先聽兩版，再選偏好。按揭曉可查看引擎和實測數據。")
            self.sync()
        self.w.after(150, self.poll)

    def listen(self, i):
        try:
            self.play(
                None,
                self.profile if i < 0 else Voice(str(self.result[i][1]), self.tested),
            )
            self.msg.set("排入播放   ·   " + ("參考原音" if i < 0 else "AB"[i]))
        except Exception as exc:
            self.msg.set(str(exc))

    def reveal(self):
        self.score.set(
            "\n".join(
                f"{'AB'[i]}   {n}    首段 {f:.2f}s    合成 {t:.2f}s    音長 {length:.2f}s    GPU {peak / 2**30:.2f} GiB"
                for i, (n, _, f, t, length, peak) in enumerate(self.result)
            )
        )
        self.msg.set("GPU 為各程序的 PyTorch 配置峰值。首次模型載入另計。")

    def apply(self):
        name = self.result[self.pick.get()][0]
        self.reveal()
        try:
            if name == INDEX:
                validate(self.options.root)
            if self.store(self.title.get().strip(), self.profile):
                self.select(name)
                self.msg.set("新聊天台詞已切換為 " + name)
        except Exception as exc:
            self.msg.set(str(exc))
