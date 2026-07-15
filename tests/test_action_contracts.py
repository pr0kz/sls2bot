import pytest

from sts2_agent.domain.action_contracts import DecisionError
from sts2_agent.domain.decision_validator import RuleEngine


RULES = RuleEngine()


def combat_state():
    return {
        "state_type": "monster",
        "player": {"energy": 1, "hand": [
            {"index": 0, "id": "STRIKE", "cost": 1, "can_play": True, "target_type": "AnyEnemy"},
            {"index": 1, "id": "EXPENSIVE", "cost": 2, "can_play": True, "target_type": "None"},
        ]},
        "battle": {"turn": "player", "is_play_phase": True, "enemies": [{"entity_id": "jaw", "hp": 12}]},
    }


def test_play_card_requires_visible_playable_affordable_card_and_living_target():
    action, args = RULES.normalize_decision(combat_state(), "play_card", {"index": 0, "target": "jaw"})
    assert (action, args) == ("play_card", {"card_index": 0, "target": "jaw"})


@pytest.mark.parametrize("args", [
    {"card_index": 8, "target": "jaw"},
    {"card_index": 1},
    {"card_index": 0, "target": "missing"},
])
def test_play_card_rejects_invalid_state_bound_inputs(args):
    with pytest.raises(DecisionError):
        RULES.normalize_decision(combat_state(), "play_card", args)


def test_combat_actions_cannot_run_outside_player_phase():
    state = combat_state()
    state["battle"]["turn"] = "enemy"
    for action, args in [("play_card", {"card_index": 0, "target": "jaw"}), ("end_turn", {})]:
        with pytest.raises(DecisionError):
            RULES.normalize_decision(state, action, args)


def test_stage_contract_blocks_cross_stage_action():
    with pytest.raises(DecisionError, match="invalid during route"):
        RULES.normalize_decision({"state_type": "map", "map": {"next_options": [{"index": 0}]}}, "shop_purchase", {"index": 0})


def test_map_action_requires_visible_node():
    state = {"state_type": "map", "map": {"next_options": [{"index": 3}, {"index": 7}]}}
    assert RULES.normalize_decision(state, "choose_map_node", {"node_index": 7}) == ("choose_map_node", {"index": 7})
    with pytest.raises(DecisionError):
        RULES.normalize_decision(state, "choose_map_node", {"index": 2})


def test_menu_normalizes_case_but_rejects_hidden_option():
    state = {"state_type": "menu", "menu_screen": "main", "options": [{"name": "SinglePlayer", "enabled": True}, {"name": "debug", "enabled": False}]}
    assert RULES.normalize_decision(state, "menu_select", "singleplayer") == ("menu_select", {"option": "SinglePlayer"})
    with pytest.raises(DecisionError):
        RULES.normalize_decision(state, "menu_select", {"option": "debug"})


def test_unknown_action_is_never_forwarded():
    with pytest.raises(DecisionError, match="unsupported action"):
        RULES.normalize_decision({"state_type": "map"}, "invent_action", {})


def test_rest_site_can_proceed_after_an_option_resolves():
    assert RULES.normalize_decision({"state_type": "rest_site"}, "proceed", {}) == ("proceed", {})


def test_potion_requires_visible_nonempty_slot_and_valid_target():
    state = combat_state()
    state["player"]["potions"] = [{"slot": 0, "id": "FIRE", "requires_target": True}]
    assert RULES.normalize_decision(state, "use_potion", {"slot": 0, "target": "jaw"}) == ("use_potion", {"slot": 0, "target": "jaw"})
    with pytest.raises(DecisionError):
        RULES.normalize_decision(state, "use_potion", {"slot": 0, "target": "missing"})


def test_hand_selection_uses_combat_actions_only():
    state = {"state_type": "hand_select", "hand_select": {"cards": [{"index": 0}, {"index": 2}]}}
    assert RULES.normalize_decision(state, "combat_select_card", {"index": 2}) == ("combat_select_card", {"card_index": 2})
    assert RULES.normalize_decision(state, "combat_confirm_selection", {}) == ("combat_confirm_selection", {})
    with pytest.raises(DecisionError):
        RULES.normalize_decision(state, "select_card", {"index": 0})


def test_common_reward_aliases_normalize_to_claim_reward():
    state = {"state_type": "rewards", "rewards": {"rewards": [{"index": 3}]}}
    for alias in ("take_reward", "select_reward", "choose_reward", "choose_item", "take_potion"):
        assert RULES.normalize_decision(state, alias, {"item_index": 3}) == ("claim_reward", {"index": 3})


def test_event_alias_normalizes_to_protocol_action():
    state = {"state_type": "event", "event": {"options": [{"index": 1}]}}
    assert RULES.normalize_decision(state, "choose_option", {"option_index": 1}) == ("choose_event_option", {"index": 1})

