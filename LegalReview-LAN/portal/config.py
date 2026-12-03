import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(os.environ.get("LEGAL_REVIEW_CONFIG", ROOT / "config.local.json"))


def load_config():
    if not CONFIG_PATH.exists():
        raise RuntimeError("Run SETUP_WINDOWS.cmd first to choose your folder and office password.")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    for key in ("storage_dir", "password_hash", "secret_key"):
        if not config.get(key):
            raise ValueError(f"Setup is incomplete: {key} is missing.")
    config.setdefault("port", 8765)
    config.setdefault("model", "qwen3.5:4b")
    config.setdefault("ocr_language", "eng")
    config.setdefault("context_tokens", 16384)
    config.setdefault("request_timeout", 3600)
    config.setdefault("stream_idle_timeout", 600)
    config.setdefault("inference_max_seconds", 7200)
    config.setdefault("review_mode", "reasoned")
    if config["model"] not in ("qwen3.5:4b", "qwen3.5:2b", "qwen3.5:9b", "qwen3:4b", "qwen3:4b-instruct-2507-q4_K_M"):
        raise ValueError("Use a supported local Qwen model; cloud model tags are disabled.")
    # The endpoint is intentionally fixed to a separate local-only Ollama instance.
    config["ollama_url"] = "http://127.0.0.1:11435"
    config["storage_dir"] = str(Path(config["storage_dir"]).expanduser().resolve())
    config["tessdata_dir"] = str(ROOT / "vendor" / "tessdata")
    return config
