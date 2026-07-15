from typing import Any, Dict, List


class CombatPlanner:
    def _compact_hand(self, hand):
        compact = []
        for card in (hand or [])[:10]:
            if isinstance(card, dict):
                compact.append({k: card.get(k) for k in ["index", "id", "name", "type", "cost", "description", "target_type", "can_play", "unplayable_reason"] if k in card})
            else:
                compact.append(card)
        return compact

    def _compact_potions(self, potions):
        compact = []
        for slot, potion in enumerate((potions or [])[:6]):
            if isinstance(potion, dict):
                compact.append({k: potion.get(k) for k in ["slot", "id", "name", "description", "target_type", "requires_target", "can_use"] if k in potion} | {"slot": potion.get("slot", slot)})
        return compact

    def _compact_enemies(self, enemies):
        compact = []
        for enemy in (enemies or [])[:4]:
            if isinstance(enemy, dict):
                compact.append({k: enemy.get(k) for k in ["entity_id", "name", "hp", "block", "intents", "status"] if k in enemy})
            else:
                compact.append(enemy)
        return compact

    def _compact_memory(self, memory):
        compact = []
        for item in (memory or [])[:3]:
            if isinstance(item, dict):
                payload = item.get("payload", {}) if isinstance(item.get("payload", {}), dict) else {}
                compact.append({
                    "kind": item.get("kind"),
                    "summary": item.get("summary"),
                    "state_type": payload.get("features", {}).get("state_type"),
                    "floor": payload.get("features", {}).get("floor"),
                })
            else:
                compact.append(item)
        return compact

    def context(self, state: Dict[str, Any], memory: List[Dict[str, Any]]) -> Dict[str, Any]:
        player = state.get("player", {}) if isinstance(state.get("player"), dict) else {}
        battle = state.get("battle", {}) if isinstance(state.get("battle"), dict) else {}
        return {
            "stage": "combat",
            "turn": battle.get("turn"),
            "is_play_phase": battle.get("is_play_phase"),
            "hp": player.get("hp"),
            "energy": player.get("energy"),
            "hand": self._compact_hand(player.get("hand", []) or []),
            "potions": self._compact_potions(player.get("potions", []) or []),
            "enemies": self._compact_enemies(battle.get("enemies", []) or []),
        }

