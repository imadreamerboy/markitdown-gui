"""Standalone worker inside the optional Apple silicon environment."""
import hashlib
import json
from pathlib import Path
import sys

REVISION = "b0962ae8a2958cd3a77047935711409c9c8ebddd"
WEIGHT_SHA256 = "26ec996ed1a8790482751d935280d6c5e9cb19644032558a9abd213059d2e62f"


def download(weights):
    from huggingface_hub import snapshot_download
    from huggingface_hub.utils import tqdm

    class DownloadProgress(tqdm):
        """Report bytes written by Hub's aggregate bar, even without a TTY."""

        def __init__(self, *args, **kwargs):
            self.aggregate = kwargs.get("name") == "huggingface_hub.snapshot_download"
            super().__init__(*args, **{**kwargs, "disable": False, "mininterval": 0.5})

        def display(self, *args, **kwargs):
            if self.aggregate and self.n:
                print(f"MARKITDOWN_BYTES {int(self.n)}", flush=True)

    snapshot_download(
        "ibm-granite/granite-docling-v2-500m-mlx", revision=REVISION,
        local_dir=weights, token=False, tqdm_class=DownloadProgress,
        allow_patterns=["*.json", "*.jinja", "model.safetensors", "README.md", "LICENSE*"],
        ignore_patterns=["mtp/*"],
    )
    with (weights / "model.safetensors").open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHT_SHA256:
            raise RuntimeError("Granite weights did not match the published checksum.")


def recognise(weights, images):
    import mlx.core as mx
    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from docling_core.transforms.deserializer.doclang import DocLangDocDeserializer

    model, processor = load(str(weights), trust_remote_code=False)
    prompt = apply_chat_template(processor, model.config, "<doclang>", num_images=1)
    results = []
    for path in images:
        # MLX-VLM routes dense pages using the same vision features as generation.
        # A separate predict_fine_route call would encode each image twice.
        result = generate(
            model, processor, prompt, image=[path], fine_route="auto",
            temperature=0.0, max_tokens=8192,
        )
        if result.generation_tokens >= 8192:
            raise RuntimeError("Docling hit the page limit. Split the page and try again.")
        document = DocLangDocDeserializer().deserialize_str(result.text)
        results.append(document.export_to_markdown().strip())
        print("MARKITDOWN_PAGE", flush=True)
        mx.clear_cache()
    return results


if __name__ == "__main__":
    weights = Path(sys.argv[1])
    if sys.argv[2] == "--download":
        download(weights)
    else:
        pages = recognise(weights, sys.argv[3:])
        Path(sys.argv[2]).write_text(json.dumps(pages), encoding="utf-8")
