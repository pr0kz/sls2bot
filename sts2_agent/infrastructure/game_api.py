import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import requests


BASE_URL = os.environ.get("STS2_BASE_URL", "http://localhost:15526")
TIMEOUT = float(os.environ.get("STS2_TIMEOUT", "12"))


class AuditLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: str, payload: Dict[str, Any]):
        row = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, "payload": payload}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


class SkillStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def upsert(self, slug: str, description: str, instructions: str):
        d = self.root / slug
        d.mkdir(parents=True, exist_ok=True)
        p = d / "SKILL.md"
        p.write_text(f"---\nname: {slug}\ndescription: {description}\ndisable-model-invocation: true\n---\n\n# {slug}\n\n## Instructions\n{instructions}\n", encoding="utf-8")
        return p


class HarnessStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, name: str, payload: Dict[str, Any]):
        p = self.root / f"{name}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return p


class SessionState:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data = self.load()

    def load(self):
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {"phase": "research", "turn": 0, "research_done": False, "last_run_id": None}

    def save(self):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")


class STS2Client:
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.s = requests.Session()

    def _req(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None, params: Optional[Dict[str, Any]] = None):
        r = self.s.request(method, f"{self.base_url}{path}", json=payload, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json() if r.content else None

    def state(self):
        try:
            return self._req("GET", "/api/v1/singleplayer", params={"format": "json"})
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code >= 500:
                return {"state_type": "unknown", "error": f"server_error:{e.response.status_code}", "raw": e.response.text}
            raise

    def menu(self, option: str, seed: Optional[str] = None):
        body = {"action": "menu_select", "option": option}
        if seed is not None:
            body["seed"] = seed
        return self._req("POST", "/api/v1/singleplayer", payload=body)

    def action(self, action: str, **kwargs):
        return self._req("POST", "/api/v1/singleplayer", payload={"action": action, **kwargs})

    def profile(self): return self._req("GET", "/api/v1/profile")
    def wiki(self, query, item_type="all", limit=10): return self._req("GET", "/api/v1/wiki", params={"query": query, "item_type": item_type, "limit": limit})

