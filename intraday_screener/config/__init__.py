"""Settings loader. The token is read from .env and never printed."""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def load(path=None) -> dict:
    cfg = yaml.safe_load(Path(path or Path(__file__).with_name("settings.yaml")).read_text(encoding="utf-8"))
    for name, value in cfg["paths"].items():
        cfg["paths"][name] = ROOT / value
        cfg["paths"][name].mkdir(parents=True, exist_ok=True)
    return cfg


def token() -> str | None:
    load_dotenv(ROOT / ".env")
    return (os.getenv("UPSTOX_ANALYTICS_TOKEN") or "").strip() or None
