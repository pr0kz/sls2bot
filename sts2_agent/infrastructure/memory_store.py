import json
import math
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


VECTOR_DIM = 256
TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


def tokenize(text: str) -> List[str]:
    return TOKEN_RE.findall(text.lower())


def stable_hash(token: str) -> int:
    value = 2166136261
    for ch in token.encode("utf-8"):
        value ^= ch
        value = (value * 16777619) % (2**32)
    return value


def embed_text(text: str, dim: int = VECTOR_DIM) -> List[float]:
    vec = [0.0] * dim
    for tok in tokenize(text):
        vec[stable_hash(tok) % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def state_features(state: Dict[str, Any]) -> Dict[str, Any]:
    player = state.get("player", {}) if isinstance(state.get("player"), dict) else {}
    battle = state.get("battle", {}) if isinstance(state.get("battle"), dict) else {}
    map_state = state.get("map", {}) if isinstance(state.get("map"), dict) else {}
    return {
        "state_type": state.get("state_type"),
        "menu_screen": state.get("menu_screen"),
        "player_hp": player.get("hp"),
        "player_max_hp": player.get("max_hp"),
        "player_block": player.get("block"),
        "energy": player.get("energy"),
        "hand_size": len(player.get("hand", []) or []),
        "enemy_count": len(battle.get("enemies", []) or []),
        "node_count": len(map_state.get("next_options", []) or []),
        "act": state.get("act"),
        "floor": state.get("floor"),
    }


def memory_text(item: Dict[str, Any]) -> str:
    parts = [item.get("kind", ""), item.get("summary", "")]
    payload = item.get("payload", {})
    if isinstance(payload, dict):
        parts.append(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        feat = payload.get("features")
        if isinstance(feat, dict):
            parts.append(json.dumps(feat, ensure_ascii=False, sort_keys=True))
    return " ".join(str(p) for p in parts if p)


@dataclass
class MemoryItem:
    ts: str
    kind: str
    summary: str
    payload: Dict[str, Any]
    embedding: List[float]
    tags: Dict[str, Any]


class MemoryStore:
    def __init__(self, short_path: Path, long_path: Path):
        self.short_path = short_path
        self.long_path = long_path
        self.items: List[MemoryItem] = []
        self.short_path.parent.mkdir(parents=True, exist_ok=True)
        self.long_path.parent.mkdir(parents=True, exist_ok=True)
        self._load()

    def _load_file(self, path: Path):
        if not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            raw = json.loads(line)
            self.items.append(MemoryItem(raw["ts"], raw["kind"], raw["summary"], raw["payload"], raw.get("embedding", []), raw.get("tags", {})))

    def _load(self):
        self._load_file(self.short_path)
        self._load_file(self.long_path)

    def add(self, kind: str, summary: str, payload: Dict[str, Any], tags: Optional[Dict[str, Any]] = None, long_term: bool = False):
        tags = tags or {}
        payload = dict(payload)
        payload["features"] = state_features(payload.get("state", payload))
        item = MemoryItem(
            ts=datetime.now(timezone.utc).isoformat(),
            kind=kind,
            summary=summary,
            payload=payload,
            embedding=embed_text(f"{summary} {memory_text({'kind': kind, 'summary': summary, 'payload': payload})}"),
            tags=tags,
        )
        self.items.append(item)
        path = self.long_path if long_term else self.short_path
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(item), ensure_ascii=False) + "\n")

    def recent(self, n: int = 8) -> List[Dict[str, Any]]:
        return [asdict(x) for x in self.items[-n:]]

    def query(self, state: Dict[str, Any], k: int = 5, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        filters = filters or {}
        q_text = json.dumps(state_features(state), ensure_ascii=False, sort_keys=True)
        q_emb = embed_text(q_text)
        scored = []
        for item in self.items:
            if any(item.tags.get(key) != value for key, value in filters.items()):
                continue
            score = cosine(q_emb, item.embedding or embed_text(memory_text(asdict(item))))
            feat = item.payload.get("features", {}) if isinstance(item.payload, dict) else {}
            if feat.get("state_type") == state.get("state_type"):
                score += 0.15
            if feat.get("floor") == state.get("floor"):
                score += 0.05
            scored.append((score, asdict(item)))
        scored.sort(key=lambda x: x[0], reverse=True)
        picked = [x[1] for x in scored[:k] if x[0] > 0.05]
        return picked or [asdict(x) for x in self.items[-k:]]


class RetrievalMemory:
    def __init__(self, short_path: Path, long_path: Path):
        self.store = MemoryStore(short_path, long_path)

    def add_observation(self, obs: Dict[str, Any]):
        self.store.add("obs", "observed state", obs, long_term=False)

    def query(self, state: Dict[str, Any], k: int = 5, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        return self.store.query(state, k=k, filters=filters)


# Compatibility constants for old imports
BASE_DIR = Path(".sts2_autoplay")
DATA_DIR = BASE_DIR
SHORT_MEMORY_FILE = DATA_DIR / "memory" / "short.jsonl"
LONG_MEMORY_FILE = DATA_DIR / "memory" / "long.jsonl"
STRATEGY_FILE = DATA_DIR / "strategy.json"

