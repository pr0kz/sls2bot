from typing import Any, Dict, List


class RoutePlanner:
    def _compact_nodes(self, options):
        compact = []
        for opt in (options or [])[:6]:
            if isinstance(opt, dict):
                compact.append({k: opt.get(k) for k in ["index", "type", "name", "hazard", "reward"] if k in opt})
            else:
                compact.append(opt)
        return compact

    def context(self, state: Dict[str, Any], memory: List[Dict[str, Any]]) -> Dict[str, Any]:
        player = state.get("player", {}) if isinstance(state.get("player"), dict) else {}
        return {
            "stage": "route",
            "floor": state.get("floor"),
            "hp": player.get("hp"),
            "node_types": self._compact_nodes(state.get("map", {}).get("next_options", []) or []),
            "whole_map": self._compact_nodes((state.get("map", {}).get("nodes") or state.get("map", {}).get("all_nodes") or [])[:24]),
        }

