"""Run with the dedicated Qwen Python environment. One batch per process."""

import json
import os
import sys
from pathlib import Path

os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"
)


def main():
    import numpy as np
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    request = json.loads(sys.stdin.buffer.read().decode("utf8"))
    folder = Path(sys.argv[2])
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable")
    model = Qwen3TTSModel.from_pretrained(
        sys.argv[1], device_map="cuda:0", dtype=torch.bfloat16
    )
    for index, instruction in enumerate(request["instructions"]):
        wavs, rate = model.generate_voice_design(
            text=request["text"], language="Chinese", instruct=instruction
        )
        x = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
        if (
            not np.isfinite(x).all()
            or not 1 <= len(x) / rate <= 30
            or np.max(np.abs(x)) < 0.002
        ):
            raise ValueError("Invalid audio duration or amplitude")
        sf.write(
            str(folder / f"raw{index}.wav"),
            x / max(1, float(np.abs(x).max()) / 0.97),
            rate,
            subtype="PCM_16",
        )


if __name__ == "__main__":
    main()
