from typing import Any, Dict, List


class EventPlanner:
    def _compact_options(self, options):
        compact = []
        for opt in (options or [])[:6]:
            if isinstance(opt, dict):
                compact.append({k: opt.get(k) for k in ["index", "name", "text", "cost", "reward", "risk"] if k in opt})
            else:
                compact.append(opt)
        return compact

    def context(self, state: Dict[str, Any], memory: List[Dict[str, Any]]) -> Dict[str, Any]:
        player = state.get("player", {}) if isinstance(state.get("player"), dict) else {}
        return {
            "stage": "event",
            "event_text": state.get("event", {}).get("text") or state.get("event", {}).get("description"),
            "hp": player.get("hp"),
            "gold": player.get("gold"),
            "options": self._compact_options(state.get("event", {}).get("options", []) or []),
        }

