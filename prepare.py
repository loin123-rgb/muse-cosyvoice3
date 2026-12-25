"""Prepare the inference-only config from a pinned upstream model snapshot."""
from pathlib import Path

REVISION = "29e01c4e8d000f4bcd70751be16fa94bf3d85a18"
FILES = [
    "CosyVoice-BlankEN/*", "campplus.onnx", "speech_tokenizer_v3.onnx",
    "flow.pt", "hift.pt", "llm.pt", "cosyvoice3.yaml", "config.json",
    "configuration.json"
]


def inference_config(source):
    # Omit the training dataset and GAN discriminator, which import extra packages.
    return (source[:source.index("mel_spec_transform1:")]
            + source[source.index("get_tokenizer:"):source.index("tokenize:")]
            + source[source.index("feat_extractor:"):source.index("compute_fbank:")])


if __name__ == "__main__":
    from huggingface_hub import snapshot_download
    root = Path(__file__).resolve().parent
    target = root / "engine" / "model"
    snapshot_download("FunAudioLLM/Fun-CosyVoice3-0.5B-2512", revision=REVISION,
                      local_dir=target, allow_patterns=FILES, max_workers=3)
    cfg = target / "cosyvoice3.yaml"
    source = cfg.read_text(encoding="utf8")
    if "mel_spec_transform1:" in source:
        (target / "cosyvoice3.original.yaml").write_text(source, encoding="utf8")
        cfg.write_text(inference_config(source), encoding="utf8")
    for name in ("voices", "inbox"):
        (root / name).mkdir(exist_ok=True)
