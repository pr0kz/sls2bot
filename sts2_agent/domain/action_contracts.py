"""State-aware action contracts used before every request to the game API."""
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Set, Tuple


class DecisionError(ValueError):
    """Raised when a proposed action cannot be safely executed in this state."""


@dataclass(frozen=True)
class ActionContract:
    stages: Set[str]
    required: Tuple[str, type] | None = None
    validator: Optional[Callable[[Mapping[str, Any], Dict[str, Any]], None]] = None


def stage_for(state: Mapping[str, Any]) -> str:
    state_type = state.get("state_type")
    if state_type == "menu":
        screen = state.get("menu_screen")
        if screen == "main":
            return "menu_main"
        if screen in {"mode_select", "game_mode", "singleplayer_mode"}:
            return "menu_mode"
        if screen in {"character_select", "character", "select_character"}:
            return "menu_character"
        if screen in {"confirm", "embark", "start_confirm"}:
            return "menu_confirm"
        return "menu"
    return {
        "monster": "combat", "elite": "combat", "boss": "combat", "map": "route",
        "event": "event", "shop": "shop", "rewards": "reward", "card_reward": "card_reward",
        "card_select": "card_select", "bundle_select": "bundle_select", "hand_select": "hand_select",
        "rest_site": "rest", "relic_select": "relic", "treasure": "treasure",
    }.get(state_type, "default")


def _section(state: Mapping[str, Any], *names: str) -> Mapping[str, Any]:
    for name in names:
        value = state.get(name)
        if isinstance(value, Mapping):
            return value
    return {}


def _items(state: Mapping[str, Any], *names: str) -> list:
    section = _section(state, *names)
    for key in ("options", "cards", "rewards", "items", "relics", "bundles", "next_options"):
        value = section.get(key)
        if isinstance(value, list):
            return value
    return []


def _validate_index(items: Iterable[Any], index: Any, label: str) -> None:
    if not isinstance(index, int) or isinstance(index, bool):
        raise DecisionError(f"{label} must be an integer")
    choices = list(items)
    indexed = [item.get("index") for item in choices if isinstance(item, Mapping) and "index" in item]
    if indexed:
        if index not in indexed:
            raise DecisionError(f"{label} {index} is not visible")
    elif index < 0 or index >= len(choices):
        raise DecisionError(f"{label} {index} is not visible")


def _validate_menu(state: Mapping[str, Any], args: Dict[str, Any]) -> None:
    option = args.get("option")
    if not isinstance(option, str) or not option.strip():
        raise DecisionError("menu_select requires a non-empty option")
    visible = {}
    for item in state.get("options", []) if isinstance(state.get("options"), list) else []:
        if isinstance(item, str):
            visible[item.lower()] = item
        elif isinstance(item, Mapping) and item.get("enabled", True):
            name = item.get("name") or item.get("id") or item.get("option")
            if isinstance(name, str):
                visible[name.lower()] = name
    if visible:
        selected = visible.get(option.lower())
        if selected is None:
            raise DecisionError(f"menu option {option!r} is not visible or enabled")
        args["option"] = selected


def _validate_play_card(state: Mapping[str, Any], args: Dict[str, Any]) -> None:
    battle = _section(state, "battle")
    player = _section(state, "player")
    if battle.get("turn") != "player" or battle.get("is_play_phase") is not True:
        raise DecisionError("cannot play a card outside the player play phase")
    hand = player.get("hand", []) if isinstance(player.get("hand"), list) else []
    _validate_index(hand, args.get("card_index"), "card_index")
    card = next((item for item in hand if isinstance(item, Mapping) and item.get("index") == args["card_index"]), hand[args["card_index"]])
    if not isinstance(card, Mapping) or card.get("can_play") is not True:
        raise DecisionError("selected card is not playable")
    cost, energy = card.get("cost"), player.get("energy", 0)
    if isinstance(cost, int) and isinstance(energy, int) and cost > energy:
        raise DecisionError("selected card is not affordable")
    if card.get("target_type") == "AnyEnemy":
        target = args.get("target")
        enemies = battle.get("enemies", []) if isinstance(battle.get("enemies"), list) else []
        if not isinstance(target, str) or not any(isinstance(enemy, Mapping) and enemy.get("entity_id") == target and enemy.get("hp", 1) > 0 for enemy in enemies):
            raise DecisionError("target must reference a living visible enemy")


def _validate_end_turn(state: Mapping[str, Any], _: Dict[str, Any]) -> None:
    battle = _section(state, "battle")
    if battle.get("turn") != "player" or battle.get("is_play_phase") is not True:
        raise DecisionError("cannot end turn outside the player play phase")


def _validate_potion(state: Mapping[str, Any], args: Dict[str, Any]) -> None:
    player = _section(state, "player")
    potions = player.get("potions", []) if isinstance(player.get("potions"), list) else []
    _validate_index(potions, args.get("slot"), "slot")
    potion = next((item for item in potions if isinstance(item, Mapping) and item.get("slot") == args["slot"]), None)
    if potion is None and 0 <= args["slot"] < len(potions):
        potion = potions[args["slot"]]
    if not isinstance(potion, Mapping) or potion.get("empty") is True or potion.get("id") in {None, "", "EMPTY"}:
        raise DecisionError("selected potion slot is empty")
    if potion.get("requires_target") or potion.get("target_type") in {"AnyEnemy", "Enemy"}:
        enemies = _section(state, "battle").get("enemies", [])
        target = args.get("target")
        if not isinstance(target, str) or not any(isinstance(enemy, Mapping) and enemy.get("entity_id") == target and enemy.get("hp", 1) > 0 for enemy in enemies if isinstance(enemies, list)):
            raise DecisionError("target must reference a living visible enemy")


def _validate_hand_card(state: Mapping[str, Any], args: Dict[str, Any]) -> None:
    overlay = _section(state, "hand_select")
    cards = overlay.get("cards") if isinstance(overlay.get("cards"), list) else state.get("cards")
    if not isinstance(cards, list):
        cards = _section(state, "player").get("hand", [])
    _validate_index(cards, args.get("card_index"), "card_index")


def _index_validator(*section_names: str) -> Callable[[Mapping[str, Any], Dict[str, Any]], None]:
    def validate(state: Mapping[str, Any], args: Dict[str, Any]) -> None:
        _validate_index(_items(state, *section_names), args.get("index"), "index")
    return validate


def actions_for_stage(stage: str) -> Dict[str, Dict[str, str]]:
    actions = {}
    for name, contract in CONTRACTS.items():
        if stage not in contract.stages:
            continue
        actions[name] = ({contract.required[0]: contract.required[1].__name__} if contract.required else {})
    return actions


CONTRACTS = {
    "menu_select": ActionContract({"menu_main", "menu_mode", "menu_character", "menu_confirm", "menu"}, ("option", str), _validate_menu),
    "play_card": ActionContract({"combat"}, ("card_index", int), _validate_play_card),
    "use_potion": ActionContract({"combat", "route", "event", "shop", "rest", "reward", "treasure"}, ("slot", int), _validate_potion),
    "discard_potion": ActionContract({"combat", "route", "event", "shop", "rest", "reward", "treasure"}, ("slot", int), _validate_potion),
    "end_turn": ActionContract({"combat"}, validator=_validate_end_turn),
    "choose_map_node": ActionContract({"route"}, ("index", int), _index_validator("map")),
    "choose_event_option": ActionContract({"event"}, ("index", int), _index_validator("event")),
    "advance_dialogue": ActionContract({"event"}),
    "choose_rest_option": ActionContract({"rest"}, ("index", int), _index_validator("rest_site")),
    "shop_purchase": ActionContract({"shop"}, ("index", int), _index_validator("shop")),
    "claim_reward": ActionContract({"reward"}, ("index", int), _index_validator("rewards")),
    "select_card_reward": ActionContract({"card_reward"}, ("card_index", int)),
    "skip_card_reward": ActionContract({"card_reward"}),
    "select_relic": ActionContract({"relic"}, ("index", int), _index_validator("relic_select")),
    "relic_skip": ActionContract({"relic"}), "proceed": ActionContract({"default", "reward", "rest", "shop", "treasure"}),
    "select_card": ActionContract({"card_select"}, ("index", int), _index_validator("card_select")),
    "confirm_selection": ActionContract({"card_select"}), "cancel_selection": ActionContract({"card_select"}),
    "select_bundle": ActionContract({"bundle_select"}, ("index", int), _index_validator("bundle_select")),
    "confirm_bundle_selection": ActionContract({"bundle_select"}), "cancel_bundle_selection": ActionContract({"bundle_select"}),
    "combat_select_card": ActionContract({"hand_select"}, ("card_index", int), _validate_hand_card), "combat_confirm_selection": ActionContract({"hand_select"}),
    "claim_treasure_relic": ActionContract({"treasure"}, ("index", int), _index_validator("treasure")),
}

