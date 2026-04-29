import json
from pathlib import Path
from typing import List

BASE_DIR = Path(__file__).resolve().parents[1]
CONFIG_DIR = BASE_DIR / "config"
MODELS_FILE = CONFIG_DIR / "models.json"


def load_models() -> List[str]:
    if not MODELS_FILE.exists():
        return []
    payload = json.loads(MODELS_FILE.read_text(encoding="utf-8"))
    models = payload.get("models", [])
    return [m.strip() for m in models if isinstance(m, str) and m.strip()]
