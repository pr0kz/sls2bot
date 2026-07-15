from typing import Any, Dict, List


class ShopPlanner:
    def _compact_items(self, items):
        compact = []
        for item in (items or [])[:8]:
            if isinstance(item, dict):
                compact.append({k: item.get(k) for k in ["index", "name", "category", "cost", "can_afford"] if k in item})
            else:
                compact.append(item)
        return compact

    def context(self, state: Dict[str, Any], memory: List[Dict[str, Any]]) -> Dict[str, Any]:
        player = state.get("player", {}) if isinstance(state.get("player"), dict) else {}
        needs = state.get("player", {}).get("needs", []) if isinstance(state.get("player"), dict) else []
        return {
            "stage": "shop",
            "gold": player.get("gold"),
            "items": self._compact_items(state.get("shop", {}).get("items", []) or []),
            "needs": needs[:5] if isinstance(needs, list) else needs,
        }

