"""Route only recognized speech requests in the dedicated inbox."""

import json
import re
import tkinter as tk
from tkinter import ttk

from emotion import muse_prompt
from voice_bank import atomic_write

SOURCES = {"Muse": "mochi", "Codex": "codex", "Claude Code": "claude"}


def source_of(filename):
    for source, prefix in SOURCES.items():
        suffix = r"[0-9_-]{3,48}" if source == "Muse" else r"[0-9]{14}-[0-9]{2}"
        if re.fullmatch(prefix + "-" + suffix + r"\.txt", filename):
            return source
    return None


def prompt(source, inbox):
    if source == "Muse":
        return muse_prompt(inbox)
    prefix = SOURCES[source]
    return f"""在這個 {source} 對話使用我的本機語音工作室。請只朗讀你自己的簡短最終回覆，長文先摘要。畫面仍正常顯示完整回覆。不要朗讀程式碼、工具輸出、路徑、網址、私人資料、密碼或他人的訊息。
使用本機檔案工具，在 {inbox} 建立 UTF-8 純文字檔，每句一檔，檔名 {prefix}-YYYYMMDDHHmmss-01.txt，換成實際年月日時分秒，同輪依序 -02、-03，不覆蓋舊檔。每句不超過 110 字。
依上下文在檔案句首加 [語氣:強度]，例如 [開心:60]很高興又見到你。可用自然、開心、驚喜、溫柔、撒嬌、害羞、委屈、難過、生氣、耳語，強度為 0 到 100 的整數。畫面不顯示標記。若無寫入權限，請告知我，不要變更權限或改用其他資料夾。我說停止朗讀時就停止寫入。"""


class Routes:
    def __init__(self, base):
        self.path = base / "sources.local.json"
        self.names = {}
        try:
            data = json.loads(self.path.read_text("utf-8-sig"))
            if isinstance(data, dict):
                self.names = {
                    s: data[s]
                    for s in SOURCES
                    if isinstance(data.get(s), str) and data[s]
                }
        except (OSError, ValueError):
            pass

    def save(self, names, library):
        for source, name in names.items():
            if source not in SOURCES or name not in library.profiles:
                raise ValueError("請重新選擇已儲存的音色。")
            library.profiles[name].validate(library.base, library.engine)
        atomic_write(self.path, json.dumps(names, ensure_ascii=False).encode())
        self.names = dict(names)

    def voice(self, source, library):
        name = self.names.get(source)
        return library.profiles.get(name) if name else library.current


def show_sources(app, routes, library, inbox):
    w = tk.Toplevel(app)
    w.title("AI 語音來源")
    w.transient(app)
    w.resizable(False, False)
    body = ttk.Frame(w, padding=18)
    body.pack()
    ttk.Label(
        body,
        text="各自選音色，共用 IndexTTS-2.5",
        font=("Microsoft JhengHei UI", 14, "bold"),
    ).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(body, text="先在主視窗儲存音色，再到這裡指定。聊天語氣與強度共用。").grid(
        row=1, column=0, columnspan=3, pady=(5, 12), sticky="w"
    )
    status = tk.StringVar(value="複製指令後，貼到對應的本機 AI 對話。")

    def copy(source):
        app.clipboard_clear()
        app.clipboard_append(prompt(source, inbox))
        status.set(f"已複製 {source} 指令，包含本機收件匣路徑。")

    choices = {}
    names = list(library.profiles)
    for i, source in enumerate(SOURCES, 2):
        ttk.Label(body, text=source).grid(row=i, column=0, sticky="w")
        box = ttk.Combobox(
            body, state="readonly", width=22, values=["跟隨主視窗", *names]
        )
        name = routes.names.get(source)
        box.current(names.index(name) + 1 if name in names else 0)
        box.grid(row=i, column=1, padx=14, pady=5)
        choices[source] = box
        ttk.Button(body, text="複製指令", command=lambda s=source: copy(s)).grid(
            row=i, column=2
        )

    def save():
        try:
            routes.save(
                {
                    s: names[b.current() - 1]
                    for s, b in choices.items()
                    if b.current() > 0
                },
                library,
            )
            status.set("已儲存。新台詞將使用指定音色。")
        except Exception as exc:
            status.set(str(exc)[:70])

    ttk.Label(body, textvariable=status, wraplength=320).grid(
        row=5, column=0, columnspan=2, sticky="w", pady=(14, 0)
    )
    ttk.Button(body, text="儲存設定", style="Primary.TButton", command=save).grid(
        row=5, column=2, pady=(14, 0)
    )
    w.grab_set()
    return w
