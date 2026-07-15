from pathlib import Path
from sts2_agent.application.autoplay_agent import Agent


class Store:
    def __init__(self): self.rows = []
    def add(self, *args, **kwargs): self.rows.append((args, kwargs))
    def recent(self, n): return []


class Memory:
    def __init__(self): self.store = Store()
    def add_observation(self, value): pass
    def query(self, state, k): return []


class Session:
    def __init__(self, **data): self.data = {"phase": "play", "research_done": True, "turn": 0, **data}; self.saves = 0
    def save(self): self.saves += 1


class Audit:
    def __init__(self): self.events = []
    def write(self, event, payload): self.events.append((event, payload))


class Skills:
    root = Path(".test-skills")
    def upsert(self, *args): return Path("skill")


class Harness:
    root = Path(".test-harness")


class LLM:
    model = "test"
    last_metrics = {}
    def decide(self, *args): raise RuntimeError("offline")


class Client:
    def __init__(self, states, fail=False): self.states = list(states); self.actions = []; self.fail = fail
    def state(self): return self.states.pop(0) if len(self.states) > 1 else self.states[0]
    def action(self, action, **args):
        self.actions.append((action, args))
        if self.fail: raise RuntimeError("transport failed")
        return {"status": "ok"}
    def menu(self, option, seed=None):
        self.actions.append(("menu_select", {"option": option}))
        if self.fail: raise RuntimeError("transport failed")
        return {"status": "ok"}


def make_agent(client, session=None):
    return Agent(client, LLM(), Memory(), Skills(), Harness(), session or Session(), Audit(), Path(".test-strategy.json"))


def combat_state(hand=None):
    return {"state_type": "monster", "player": {"energy": 1, "hand": hand or [{"index": 0, "id": "STRIKE_IRONCLAD", "type": "Attack", "cost": 1, "can_play": True, "target_type": "AnyEnemy"}]}, "battle": {"turn": "player", "is_play_phase": True, "enemies": [{"entity_id": "e1", "hp": 8}]}}


def test_llm_failure_uses_validated_combat_fallback():
    state = combat_state()
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["decision"] == {"action": "play_card", "card_index": 0, "target": "e1"}
    assert client.actions == [("play_card", {"card_index": 0, "target": "e1"})]


def test_stale_state_is_captured_and_not_executed():
    before = combat_state()
    after = combat_state([])
    after["player"]["hand"] = []
    agent = make_agent(Client([before, after]))
    result = agent.run_once()
    assert result["phase"] == "retry"
    assert "state changed" in result["error"]
    assert agent.client.actions == []
    assert any(event == "action_failed" for event, _ in agent.audit.events)


def test_pending_map_prevents_duplicate_action():
    state = {"state_type": "map", "map": {"current_position": {"x": 1}, "next_options": [{"index": 4}]}}
    agent = make_agent(Client([state]), Session())
    first = agent.run_once()
    second = agent.run_once()
    assert first["phase"] == "play"
    assert second["phase"] == "wait"
    assert agent.client.actions == [("choose_map_node", {"index": 4})]


def test_queued_actions_stop_after_dynamic_card():
    state = combat_state([{"index": 0, "id": "DRAW", "type": "Skill", "cost": 1, "description": "Draw 1", "can_play": True, "target_type": "None"}])
    agent = make_agent(Client([state, state]))
    agent.engine.decide = lambda *_: ("combat", "play_card", {"card_id": "DRAW", "occurrence": 0, "_queued_actions": [{"action": "end_turn"}]}, "draw")
    result = agent.run_once()
    assert len(result["batch_results"]) == 1


def test_transport_error_returns_retry_and_captures_failure():
    state = {"state_type": "menu", "menu_screen": "main", "options": ["singleplayer"]}
    agent = make_agent(Client([state, state], fail=True))
    result = agent.run_once()
    assert result["phase"] == "retry"
    assert "transport failed" in result["error"]


def test_map_entry_creates_whole_route_plan_once():
    state = {"state_type": "map", "player": {"hp": 20, "max_hp": 80, "gold": 160}, "map": {"current_position": {"x": 0}, "next_options": [{"index": 1, "type": "elite"}, {"index": 2, "type": "rest"}], "nodes": [{"index": 1, "type": "elite"}, {"index": 2, "type": "rest"}, {"index": 3, "type": "shop"}]}}
    agent = make_agent(Client([state, state]))
    agent.engine.decide = lambda *_: ("route", "choose_map_node", {"index": 2}, "follow safe route")
    result = agent.run_once()
    assert result["phase"] == "play"
    assert agent.session.data["route_plan"]["risk_budget"] == "low"
    assert agent.session.data["route_plan"]["path"][0] == 2
    assert sum(event == "route_plan_created" for event, _ in agent.audit.events) == 1


def test_low_health_fallback_uses_healing_potion():
    state = combat_state()
    state["player"].update({"hp": 10, "max_hp": 80, "potions": [{"slot": 0, "id": "HEAL", "name": "治疗药水", "description": "恢复生命", "can_use": True}]})
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["decision"] == {"action": "use_potion", "slot": 0}
    assert client.actions == [("use_potion", {"slot": 0})]


def test_hand_select_uses_combat_endpoint_action():
    state = {"state_type": "hand_select", "hand_select": {"cards": [{"index": 0, "name": "感染"}], "selected_count": 0, "min_select": 1}}
    client = Client([state, state])
    agent = make_agent(client)
    agent.engine.decide = lambda *_: ("hand_select", "combat_select_card", {"card_index": 0}, "exhaust status")
    result = agent.run_once()
    assert result["phase"] == "play"
    assert client.actions == [("combat_select_card", {"card_index": 0})]


def test_hand_select_confirms_when_minimum_is_selected():
    state = {"state_type": "hand_select", "hand_select": {"cards": [{"index": 0}], "selected_count": 1, "min_select": 1, "can_confirm": True}}
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["decision"] == {"action": "combat_confirm_selection"}
    assert client.actions == [("combat_confirm_selection", {})]


def test_card_select_does_not_toggle_same_card_while_preview_is_pending():
    state = {"state_type": "card_select", "card_select": {"screen_type": "upgrade", "cards": [{"index": 0, "name": "愤怒", "is_upgraded": False}], "preview_showing": False, "can_confirm": False}}
    client = Client([state, state])
    agent = make_agent(client)
    first = agent.run_once()
    second = agent.run_once()
    assert first["decision"] == {"action": "select_card", "index": 0}
    assert second["phase"] == "wait"
    assert client.actions == [("select_card", {"index": 0})]


def test_card_select_confirms_when_preview_becomes_available():
    selecting = {"state_type": "card_select", "card_select": {"cards": [{"index": 0, "name": "愤怒"}], "can_confirm": False}}
    confirming = {"state_type": "card_select", "card_select": {"cards": [{"index": 0, "name": "愤怒"}], "preview_showing": True, "can_confirm": True}}
    client = Client([selecting, selecting, confirming, confirming])
    agent = make_agent(client)
    agent.run_once()
    result = agent.run_once()
    assert result["decision"] == {"action": "confirm_selection"}
    assert client.actions[-1] == ("confirm_selection", {})


def test_deck_strategy_updates_only_when_deck_changes():
    state = combat_state()
    state["player"]["deck"] = [{"id": "BASH", "name": "痛击", "type": "Attack", "description": "施加易伤"}]
    client = Client([state, state, state, state])
    agent = make_agent(client)
    agent.run_once()
    first_fingerprint = agent.session.data["deck_fingerprint"]
    agent.run_once()
    assert agent.session.data["deck_fingerprint"] == first_fingerprint
    assert sum(event == "deck_strategy_updated" for event, _ in agent.audit.events) == 1


def test_menu_chooses_only_an_advertised_option_without_llm():
    state = {"state_type": "menu", "menu_screen": "singleplayer", "options": ["standard", "back"]}
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["decision"] == {"action": "menu_select", "option": "standard"}
    assert client.actions == [("menu_select", {"option": "standard"})]


def test_character_menu_selects_visible_ironclad_before_confirm():
    state = {"state_type": "menu", "menu_screen": "character_select", "options": ["IRONCLAD", "SILENT", "back"]}
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["decision"] == {"action": "menu_select", "option": "IRONCLAD"}


def test_unknown_menu_with_no_safe_choice_waits_without_llm():
    state = {"state_type": "menu", "menu_screen": "popup", "options": ["help", "timeline"]}
    agent = make_agent(Client([state]))
    result = agent.run_once()
    assert result["phase"] == "wait"
    assert "No deterministic safe menu choice" in result["rationale"]
    assert agent.client.actions == []


def test_empty_menu_waits_for_state_population():
    state = {"state_type": "menu", "menu_screen": "loading", "options": []}
    result = make_agent(Client([state])).run_once()
    assert result["phase"] == "wait"


def test_route_matches_full_map_coordinates_to_ephemeral_option_index():
    state = {"state_type": "map", "player": {"hp": 70, "max_hp": 80}, "map": {"next_options": [{"index": 0, "col": 1, "row": 1, "type": "Monster"}, {"index": 1, "col": 2, "row": 1, "type": "Event"}], "nodes": [{"col": 1, "row": 1, "type": "Monster", "children": [[1, 2]]}, {"col": 2, "row": 1, "type": "Event", "children": [[2, 2]]}, {"col": 1, "row": 2, "type": "Monster", "children": []}, {"col": 2, "row": 2, "type": "Rest", "children": []}]}}
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["phase"] == "play"
    assert result["decision"]["index"] == 1


def test_stale_route_plan_is_recovered_from_current_visible_coordinates():
    state = {"state_type": "map", "player": {"hp": 60, "max_hp": 80}, "map": {"next_options": [{"index": 0, "col": 3, "row": 4, "type": "Event"}, {"index": 1, "col": 4, "row": 4, "type": "Monster"}], "nodes": [{"col": 3, "row": 4, "type": "Event", "children": []}, {"col": 4, "row": 4, "type": "Monster", "children": []}]}}
    session = Session(route_plan={"path": [[99, 99]], "cursor": 0}, route_plan_signature="stale")
    client = Client([state, state])
    agent = make_agent(client, session)
    result = agent.run_once()
    assert result["phase"] == "play"
    assert any(event in {"route_plan_created", "route_plan_recovered"} for event, _ in agent.audit.events)


def test_multi_card_transform_selects_distinct_cards_then_confirms():
    first = {"state_type": "card_select", "card_select": {"screen_type": "transform", "cards": [{"index": 0, "id": "A"}, {"index": 1, "id": "B"}], "selected_cards": [], "can_confirm": False}}
    second = {"state_type": "card_select", "card_select": {"screen_type": "transform", "cards": [{"index": 1, "id": "B"}], "selected_cards": [{"id": "A"}], "selected_count": 1, "can_confirm": False}}
    final = {"state_type": "card_select", "card_select": {"screen_type": "transform", "cards": [], "selected_cards": [{"id": "A"}, {"id": "B"}], "selected_count": 2, "can_confirm": True}}
    client = Client([first, first, second, second, final, final])
    agent = make_agent(client)
    assert agent.run_once()["decision"]["index"] == 0
    assert agent.run_once()["decision"]["index"] == 1
    assert agent.run_once()["decision"]["action"] == "confirm_selection"
    assert client.actions == [("select_card", {"index": 0}), ("select_card", {"index": 1}), ("confirm_selection", {})]


def test_single_event_proceed_option_is_chosen_without_llm():
    state = {"state_type": "event", "event": {"options": [{"index": 2, "title": "继续", "is_proceed": True, "is_locked": False}]}}
    client = Client([state, state])
    result = make_agent(client).run_once()
    assert result["decision"] == {"action": "choose_event_option", "index": 2}


def test_only_reward_is_claimed_and_empty_rewards_proceed_without_llm():
    reward = {"state_type": "rewards", "rewards": {"items": [{"index": 0, "type": "gold"}], "can_proceed": False}}
    done = {"state_type": "rewards", "rewards": {"items": [], "can_proceed": True}}
    client = Client([reward, reward, done, done])
    agent = make_agent(client)
    assert agent.run_once()["decision"]["action"] == "claim_reward"
    assert agent.run_once()["decision"]["action"] == "proceed"

