"""Optimistic state transaction guard for game actions."""
import hashlib
import json
from typing import Any, Dict


def state_signature(state: Dict[str, Any]) -> str:
    """Fingerprint decision-relevant state while excluding volatile transport metadata."""
    excluded = {"timestamp", "ts", "raw", "error", "last_updated"}

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: clean(item) for key, item in sorted(value.items()) if key not in excluded}
        if isinstance(value, list):
            return [clean(item) for item in value]
        return value

    encoded = json.dumps(clean(state), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def assert_fresh(planned_state: Dict[str, Any], current_state: Dict[str, Any]) -> None:
    if state_signature(planned_state) != state_signature(current_state):
        raise ValueError("state changed after planning; action transaction aborted")

