from typing import Any, Dict, Tuple

from sts2_agent.domain.action_contracts import CONTRACTS, DecisionError, stage_for


class RuleEngine:
    """Normalizes model output and enforces the state-aware action contract."""

    ACTION_ALIASES = {
        "choose_option": "choose_event_option", "select_option": "choose_event_option",
        "take_reward": "claim_reward", "select_reward": "claim_reward", "choose_reward": "claim_reward",
        "choose_item": "claim_reward", "select_item": "claim_reward", "take": "claim_reward",
        "take_card": "claim_reward", "take_potion": "claim_reward", "choose_potion": "claim_reward",
        "display_menu": "menu_select", "show_menu": "menu_select", "display_characters": "menu_select",
    }

    PARAM_ALIASES = {
        "play_card": [("index", "card_index")], "choose_map_node": [("node_index", "index")],
        "choose_event_option": [("option_index", "index")], "choose_rest_option": [("option_index", "index")],
        "shop_purchase": [("item_index", "index")], "claim_reward": [("reward_index", "index"), ("item_index", "index"), ("card_index", "index"), ("potion_index", "index"), ("choice", "index")],
        "select_relic": [("relic_index", "index")], "select_card": [("card_index", "index")],
        "select_bundle": [("bundle_index", "index")], "combat_select_card": [("index", "card_index"), ("card", "card_index")],
        "claim_treasure_relic": [("relic_index", "index")],
        "use_potion": [("potion_slot", "slot"), ("index", "slot")],
        "discard_potion": [("potion_slot", "slot"), ("index", "slot")],
    }
    NO_ARGS = {name for name, contract in CONTRACTS.items() if contract.required is None}

    def normalize_args(self, action: str, args: Any) -> Dict[str, Any]:
        if args is None:
            normalized: Dict[str, Any] = {}
        elif isinstance(args, dict):
            normalized = dict(args)
        else:
            normalized = {"value": args}
        if action == "menu_select" and "option" not in normalized and isinstance(normalized.get("value"), str):
            normalized["option"] = normalized.pop("value")
        for source, target in self.PARAM_ALIASES.get(action, []):
            if target not in normalized and source in normalized:
                normalized[target] = normalized.pop(source)
        if action in self.NO_ARGS:
            return {}
        return normalized

    def validate(self, stage: str, state: Dict[str, Any], action: str, args: Dict[str, Any]) -> None:
        contract = CONTRACTS.get(action)
        if contract is None:
            raise DecisionError(f"unsupported action: {action!r}")
        current_stage = stage or stage_for(state)
        if current_stage not in contract.stages:
            allowed = ", ".join(sorted(contract.stages))
            raise DecisionError(f"{action} is invalid during {current_stage}; allowed stages: {allowed}")
        if contract.required:
            key, expected = contract.required
            value = args.get(key)
            if not isinstance(value, expected) or (expected is int and isinstance(value, bool)):
                raise DecisionError(f"{action} requires {key} ({expected.__name__})")
        if contract.validator:
            contract.validator(state, args)

    def normalize_decision(self, state: Dict[str, Any], action: Any, args: Any) -> Tuple[str, Dict[str, Any]]:
        normalized_action = str(action or "").strip()
        normalized_action = self.ACTION_ALIASES.get(normalized_action, normalized_action)
        normalized_args = self.normalize_args(normalized_action, args)
        self.validate(stage_for(state), state, normalized_action, normalized_args)
        return normalized_action, normalized_args

