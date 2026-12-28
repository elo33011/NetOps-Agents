"""Who the agents are, read from agents.yml."""
from pathlib import Path

import yaml

from step6_identity import identity

ROOT = Path(__file__).resolve().parent.parent
CONFIG = yaml.safe_load(Path(__file__).with_name("agents.yml").read_text())
AGENTS = {name: {**spec, "devices": identity.REGISTER[name]["devices"]}
          for name, spec in CONFIG.items() if isinstance(spec, dict)}
LOG = ROOT / "runs" / "a2a.jsonl"


def url(name: str) -> str:
    return f"http://127.0.0.1:{AGENTS[name]['port']}"
