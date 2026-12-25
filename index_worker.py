"""Private stdio protocol for an already installed IndexTTS-2.5 environment."""

import base64
import json
import os
import sys


def main():
    out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    os.environ.update(
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"
    )
    sys.path.insert(0, os.getcwd())

    def send(**kw):
        out.write(json.dumps(kw).encode() + b"\n")

    try:
        import torch
        from indextts.infer_v2_5 import IndexTTS2

        model = IndexTTS2(
            cfg_path="checkpoints/config.yaml",
            model_dir="checkpoints",
            use_bf16=True,
            use_cuda_kernel=False,
            use_qwen_emo=False,
        )
        send(ready=True)
        for line in sys.stdin.buffer:
            req = json.loads(line)
            torch.cuda.reset_peak_memory_stats()
            for packet in model.infer(
                spk_audio_prompt=req["wav"],
                text=req["text"],
                emo_vector=req.get("emotion"),
                lang="zh",
                output_path=None,
                stream_return=True,
                interval_silence=120,
                max_text_tokens_per_segment=40,
                verbose=False,
            ):
                if packet is None:
                    continue
                data = packet.flatten().float().numpy()
                if len(data):
                    send(
                        pcm=base64.b64encode(
                            (data / 32768.0).astype("<f4").tobytes()
                        ).decode()
                    )
            send(peak=torch.cuda.max_memory_allocated())
    except Exception as exc:
        send(error=f"{type(exc).__name__}: {str(exc)[:260]}")
        raise


if __name__ == "__main__":
    main()
