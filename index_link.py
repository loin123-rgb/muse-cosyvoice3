"""IndexTTS subprocess is started only on demand and never opens a network port."""

import atexit
import base64
import json
import queue
import subprocess
import threading
from pathlib import Path

COSY = "CosyVoice 3"
INDEX = "IndexTTS-2.5"


def validate(root):
    for name in (
        ".venv/Scripts/python.exe",
        "indextts/infer_v2_5.py",
        "checkpoints/config.yaml",
        "checkpoints/gpt.pth",
    ):
        if not (root / name).is_file():
            raise ValueError(
                "請指定含 .venv、indextts 和 checkpoints 的 IndexTTS-2.5 根目錄。"
            )
    return root / ".venv/Scripts/python.exe"


class Index:
    def __init__(self):
        self.process = None
        self.peak = 0
        atexit.register(self.close)

    def close(self):
        p, self.process = self.process, None
        if p is not None:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=10)
            p.stdin.close()

    def read(self):
        try:
            line = self.lines.get(timeout=180)
        except queue.Empty:
            self.close()
            raise TimeoutError("IndexTTS 載入或合成逾時")
        if not line:
            raise RuntimeError("IndexTTS 已中斷，請檢查顯存和模型環境。")
        item = json.loads(line)
        if "error" in item:
            raise RuntimeError(item["error"])
        return item

    def ensure(self, root):
        if self.process and self.process.poll() is None and self.root == root:
            return False
        self.close()
        self.root = root
        self.lines = queue.Queue()
        self.process = subprocess.Popen(
            [
                str(validate(root)),
                "-I",
                "-X",
                "utf8",
                "-u",
                str(Path(__file__).with_name("index_worker.py")),
            ],
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

        def pump(pipe, lines):
            try:
                for line in pipe:
                    lines.put(line)
            finally:
                lines.put(None)
                pipe.close()

        threading.Thread(
            target=pump, args=(self.process.stdout, self.lines), daemon=True
        ).start()
        try:
            self.read()
        except Exception:
            self.close()
            raise
        return True

    def chunks(self, root, wav, text, vector=None):
        import numpy as np
        import soxr

        self.ensure(root)
        try:
            self.process.stdin.write(
                json.dumps(dict(wav=str(wav), text=text, emotion=vector)).encode()
                + b"\n"
            )
            self.process.stdin.flush()
            got = False
            while True:
                msg = self.read()
                if "peak" in msg:
                    self.peak = msg["peak"]
                    if not got:
                        raise ValueError("IndexTTS 沒有產生音訊")
                    return
                data = np.frombuffer(base64.b64decode(msg["pcm"]), dtype="<f4")
                if np.any(data):
                    if got:
                        yield np.zeros(2880, dtype=np.float32)
                    yield soxr.resample(data, 22050, 24000)
                    got = True
        except BaseException:
            self.close()
            raise
