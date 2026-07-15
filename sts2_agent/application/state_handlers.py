"""State-specific handlers. Return None to continue through the planning pipeline."""
from typing import Any

from sts2_agent.domain.models import AgentResult, GameState
from sts2_agent.domain.state_helpers import map_signature, mapping, visible_menu_options
from sts2_agent.planning.route_strategy import next_planned_index, plan_route, recover_route


class StateHandlers:
    def __init__(self, agent: Any):
        self.agent = agent

    def game_over(self, state: GameState) -> AgentResult:
        review = self.agent.review_if_needed(state)
        return {"phase": "review", **review} if review else {"phase": "wait", "stage": "review", "state_type": state.get("state_type")}

    def menu(self, state: GameState) -> AgentResult:
        options = visible_menu_options(state)
        if not options:
            return {"phase": "wait", "stage": "menu", "state_type": "menu", "rationale": "Menu is loading or blocked and has no enabled options"}
        screen = str(state.get("menu_screen") or "").lower()
        priorities = {
            "main": ["continue", "singleplayer"],
            "singleplayer": ["standard", "back"],
            "mode_select": ["standard", "back"],
            "game_mode": ["standard", "back"],
            "singleplayer_mode": ["standard", "back"],
            "character_select": ["confirm", "embark", "ironclad", "IRONCLAD"],
            "confirm": ["confirm", "embark"],
            "embark": ["confirm", "embark"],
        }
        lowered = {option.lower(): option for option in options}
        selected = next((lowered[candidate.lower()] for candidate in priorities.get(screen, []) if candidate.lower() in lowered), None)
        if selected is None:
            safe = [option for option in options if option.lower() not in {"help", "timeline", "multiplayer", "daily", "custom", "quit", "exit"}]
            if len(safe) == 1:
                selected = safe[0]
            elif "back" in lowered:
                selected = lowered["back"]
        if selected is None:
            return {"phase": "wait", "stage": "menu", "state_type": "menu", "rationale": f"No deterministic safe menu choice among visible options: {options}"}
        return self.agent.apply_decision(state, self.agent.engine.stage_for(state), "menu_select", {"option": selected}, f"Choose visible menu option {selected!r} deterministically")

    def event(self, state: GameState) -> AgentResult | None:
        event = mapping(state.get("event"))
        if event.get("in_dialogue") is True:
            return self.agent.apply_decision(state, "event", "advance_dialogue", {}, "Advance the only active event dialogue")
        options = [option for option in event.get("options", []) if isinstance(option, dict) and not option.get("is_locked")]
        actionable = [option for option in options if not option.get("was_chosen")]
        if len(actionable) == 1:
            option = actionable[0]
            return self.agent.apply_decision(state, "event", "choose_event_option", {"index": option.get("index", 0)}, "Choose the only enabled event option without an LLM call")
        return None

    def rest(self, state: GameState) -> AgentResult | None:
        rest = mapping(state.get("rest_site"))
        options = [option for option in rest.get("options", []) if isinstance(option, dict) and option.get("is_enabled", True)]
        if len(options) == 1:
            return self.agent.apply_decision(state, "rest", "choose_rest_option", {"index": options[0].get("index", 0)}, "Choose the only enabled rest option without an LLM call")
        if not options and rest.get("can_proceed") is True:
            return self.agent.apply_decision(state, "rest", "proceed", {}, "Leave the resolved rest site without an LLM call")
        return None

    def reward(self, state: GameState) -> AgentResult | None:
        rewards = mapping(state.get("rewards"))
        items = [item for item in rewards.get("items", []) if isinstance(item, dict)]
        if len(items) == 1:
            return self.agent.apply_decision(state, "reward", "claim_reward", {"index": items[0].get("index", 0)}, "Claim the only available reward without an LLM call")
        if not items and rewards.get("can_proceed") is True:
            return self.agent.apply_decision(state, "reward", "proceed", {}, "Leave the completed rewards screen without an LLM call")
        return None

    def map(self, state: GameState) -> AgentResult | None:
        signature = map_signature(state)
        if self.agent.session.data.get("route_plan_signature") != signature:
            route_plan = plan_route(state)
            self.agent.session.data.update({"route_plan": route_plan, "route_plan_signature": signature})
            self.agent.session.save()
            self.agent.audit.write("route_plan_created", {"signature": signature, "plan": route_plan})
        if self.agent.session.data.get("pending_map_signature") == signature:
            return {"phase": "wait", "stage": "route", "state_type": "map", "rationale": "Map travel is already pending; waiting for room transition"}
        index = next_planned_index(self.agent.session.data.get("route_plan", {}), state)
        if index is None:
            recovered = recover_route(state)
            index = next_planned_index(recovered, state)
            self.agent.session.data["route_plan"] = recovered
            self.agent.session.save()
            self.agent.audit.write("route_plan_recovered", {"signature": signature, "plan": recovered})
        if index is None:
            return {"phase": "wait", "stage": "route", "state_type": "map", "rationale": "Map has multiple visible nodes but no recoverable route identity"}
        result = self.agent.apply_decision(state, "route", "choose_map_node", {"index": index}, "Follow the fixed route, recovering deterministically if map coordinates changed")
        if result.get("phase") == "play":
            self.agent.session.data["route_plan"]["cursor"] = int(self.agent.session.data["route_plan"].get("cursor", 0)) + 1
            self.agent.session.save()
        return result

    def card_select(self, state: GameState) -> AgentResult:
        overlay = mapping(state.get("card_select"))
        if overlay.get("can_confirm"):
            self.agent.session.data.pop("pending_card_select", None)
            return self.agent.apply_decision(state, "card_select", "confirm_selection", {}, "Required card selections are complete; confirm them")
        signature = self.agent.state_signature(state)
        pending = self.agent.session.data.get("pending_card_select")
        if isinstance(pending, dict) and pending.get("signature") == signature:
            waits = int(pending.get("waits", 0)) + 1
            if waits < 3:
                pending["waits"] = waits
                self.agent.session.save()
                return {"phase": "wait", "stage": "card_select", "state_type": "card_select", "rationale": "Card selection is pending; waiting for the multi-select state to refresh"}
            self.agent.session.data.pop("pending_card_select", None)
            self.agent.session.save()
        selected_cards = overlay.get("selected_cards", []) if isinstance(overlay.get("selected_cards"), list) else []
        selected_keys = {(card.get("id") or card.get("name"), card.get("is_upgraded")) for card in selected_cards if isinstance(card, dict)}
        previously_selected = set(pending.get("selected_keys", [])) if isinstance(pending, dict) else set()
        cards = overlay.get("cards", [])
        if isinstance(cards, list) and cards:
            eligible = [card for card in cards if isinstance(card, dict) and (card.get("id") or card.get("name"), card.get("is_upgraded")) not in selected_keys and str(card.get("index")) not in previously_selected]
            if not eligible:
                eligible = [card for card in cards if isinstance(card, dict) and str(card.get("index")) not in previously_selected]
            if not eligible:
                return {"phase": "wait", "stage": "card_select", "state_type": "card_select", "rationale": "All visible cards have been selected; waiting for confirm to enable"}
            preferred = next((card for card in eligible if not card.get("is_upgraded")), eligible[0])
            result = self.agent.apply_decision(state, "card_select", "select_card", {"index": preferred.get("index", 0)}, "Select the next distinct eligible card for this multi-card operation")
            if result.get("phase") == "play" and isinstance(result.get("result"), dict) and result["result"].get("status") == "ok":
                history = previously_selected | {str(preferred.get("index", 0))}
                self.agent.session.data["pending_card_select"] = {"signature": signature, "index": preferred.get("index", 0), "selected_keys": sorted(history), "waits": 0}
                self.agent.session.save()
            return result
        if overlay.get("can_cancel"):
            return self.agent.apply_decision(state, "card_select", "cancel_selection", {}, "No selectable cards; close overlay")
        return {"phase": "wait", "stage": "card_select", "state_type": "card_select", "rationale": "Waiting for card selection overlay"}

    def bundle_select(self, state: GameState) -> AgentResult | None:
        overlay = mapping(state.get("bundle_select"))
        if overlay.get("preview_showing") and overlay.get("can_confirm"):
            return self.agent.apply_decision(state, "bundle_select", "confirm_bundle_selection", {}, "Confirm selected bundle preview")
        return None

    def hand_select(self, state: GameState) -> AgentResult | None:
        overlay = mapping(state.get("hand_select"))
        selected = overlay.get("selected_count", state.get("selected_count", 0))
        minimum = overlay.get("min_select", overlay.get("min", state.get("min_select", 1)))
        can_confirm = overlay.get("can_confirm", state.get("can_confirm"))
        if can_confirm is True or isinstance(selected, int) and isinstance(minimum, int) and selected >= minimum:
            return self.agent.apply_decision(state, "hand_select", "combat_confirm_selection", {}, "Confirm the in-combat hand selection")
        return None

    def combat(self, state: GameState) -> AgentResult | None:
        battle = mapping(state.get("battle"))
        player = mapping(state.get("player"))
        if battle.get("is_play_phase") is not True or battle.get("turn") != "player":
            return {"phase": "wait", "stage": "combat", "state_type": state.get("state_type"), "rationale": "Waiting for a confirmed player play phase"}
        if not player.get("hand"):
            return {"phase": "wait", "stage": "combat", "state_type": state.get("state_type"), "rationale": "Player phase is transitioning; waiting for hand to populate"}
        return None

