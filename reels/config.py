import datetime as dt
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
STATE_FILE = ROOT / "state" / "history.json"
ASSETS = ROOT / "assets"


def load_yaml(name: str):
    with open(CONFIG / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_all():
    return load_yaml("brand.yml"), load_yaml("templates.yml"), load_yaml("settings.yml")


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"templates": [], "runs": []}


def save_state(state):
    state["runs"] = state["runs"][-200:]
    state["templates"] = state["templates"][-50:]
    state["textos"] = state.get("textos", [])[-150:]
    state["imagenes"] = state.get("imagenes", [])[-200:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def now_tucuman():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
