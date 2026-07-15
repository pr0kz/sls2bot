import json
from datetime import datetime, timezone
from typing import Any

from sts2_agent.application.action_pipeline import ActionPipeline
from sts2_agent.planning.decision_engine import Engine
from sts2_agent.planning.deck_strategy import assess_deck, deck_fingerprint
from sts2_agent.application.state_handlers import StateHandlers
from sts2_agent.learning.strategy_learning import LearningEngine
from sts2_agent.learning.evidence_store import EvidenceSkillStore, RegressionHarness
from sts2_agent.infrastructure.memory_store import RetrievalMemory
from sts2_agent.domain.models import AgentResult, GameState
from sts2_agent.domain.decision_validator import RuleEngine
from sts2_agent.domain.state_helpers import map_signature, visible_menu_options
from sts2_agent.domain.state_transaction import state_signature


class Agent:
    def __init__(self, client, llm, memory: RetrievalMemory, skills, harness, session, audit, strategy_path):
        self.client, self.llm = client, llm
        self.memory, self.skills, self.harness = memory, skills, harness
        self.session, self.audit = session, audit
        self.engine, self.rules = Engine(llm), RuleEngine()
        self.learning = LearningEngine(strategy_path)
        self.evidence_skills = EvidenceSkillStore(skills.root)
        self.regressions = RegressionHarness(harness.root)
        self.pipeline = ActionPipeline(client, self.rules, self.execute, audit, self.regressions)
        self.handlers = StateHandlers(self)
        self.state_signature = state_signature

    def snapshot(self) -> dict[str, GameState]:
        return {"state": self.client.state()}

    def review_if_needed(self, state: GameState):
        if state.get("state_type") != "game_over":
            return None
        recent = self.memory.store.recent(12)
        review = self.llm.review(state, recent)
        outcome = self.learning.evaluate_outcome(state, {"action": "game_over"}, review)
        lessons = self.learning.extract_lessons(recent, outcome)
        summary = {"ended_at": datetime.now(timezone.utc).isoformat(), "last_state": state, "recent_memory": recent, "review": review}
        self.memory.store.add("review", "Run ended; archived review summary", summary, long_term=True)
        updated = self.learning.update_strategy({"review": review}, lessons, {"state_type": state.get("state_type")})
        skill_path = self.skills.upsert(f"slay2-review-{summary['ended_at'][:19].replace(':', '-')}", "Post-run lessons extracted from the latest run.", json.dumps(updated, ensure_ascii=False, indent=2))
        try:
            dismiss_result = self.client.menu("main_menu")
        except Exception as error:
            dismiss_result = {"status": "error", "error": str(error)}
        self.session.data.update({"phase": "play", "last_run_id": summary["ended_at"], "research_done": True, "awaiting_new_run": True})
        self.session.save()
        self.audit.write("run_review", {"summary": summary, "skill_path": str(skill_path), "dismiss_result": dismiss_result})
        return {"review": review, "skill_path": str(skill_path), "next_run": dismiss_result}

    def _fallback_menu_option(self, state: GameState) -> str:
        options = visible_menu_options(state)
        preferred = {"main": ["singleplayer"], "singleplayer": ["standard", "back"], "mode_select": ["standard", "back"], "game_mode": ["standard", "back"], "character_select": ["IRONCLAD", "Ironclad", "SILENT", "Silent", "confirm", "embark"]}
        lowered = {option.lower(): option for option in options}
        for candidate in preferred.get(state.get("menu_screen", ""), []):
            if candidate.lower() in lowered:
                return lowered[candidate.lower()]
        return options[0] if options else "singleplayer"

    def _combat_fallback(self, state: GameState):
        player = state.get("player", {})
        energy = player.get("energy", 0)
        hand = player.get("hand", [])
        hp, max_hp = player.get("hp", 1), player.get("max_hp", 1)
        potions = player.get("potions", []) if isinstance(player.get("potions"), list) else []
        if isinstance(hp, int) and isinstance(max_hp, int) and max_hp and hp / max_hp <= 0.3:
            for slot, potion in enumerate(potions):
                if not isinstance(potion, dict) or potion.get("empty") or potion.get("can_use") is False:
                    continue
                text = f"{potion.get('name', '')} {potion.get('description', '')}".lower()
                if any(term in text for term in ("heal", "block", "治疗", "生命", "格挡")):
                    return "use_potion", {"slot": potion.get("slot", slot)}, "Emergency potion use at critical health"
        playable = [card for card in hand if card.get("can_play") and (card.get("cost") == "X" or isinstance(card.get("cost"), int) and card["cost"] <= energy)]
        if not playable:
            return "end_turn", {}, "LLM unavailable; no affordable playable cards"
        card = min(playable, key=lambda item: (0 if item.get("type") == "Attack" else 1, item.get("cost", 99) if isinstance(item.get("cost"), int) else 0))
        args = {"card_index": card.get("index", 0)}
        if card.get("target_type") == "AnyEnemy":
            enemies = [enemy for enemy in state.get("battle", {}).get("enemies", []) if enemy.get("entity_id") and enemy.get("hp", 1) > 0]
            if enemies:
                args["target"] = min(enemies, key=lambda enemy: enemy.get("hp", 10**9))["entity_id"]
        return "play_card", args, "LLM unavailable; deterministic safe combat fallback"

    def _resolve_combat_step(self, state: GameState, step: dict[str, Any]):
        action = step.get("action")
        if action == "end_turn":
            return action, {}, False
        if action == "use_potion":
            args = {"slot": step.get("slot")}
            if step.get("target"):
                args["target"] = step["target"]
            return action, args, True
        if action != "play_card":
            raise ValueError(f"unsupported combat plan action: {action}")
        hand = state.get("player", {}).get("hand", [])
        matches = [card for card in hand if card.get("id") == step.get("card_id")]
        occurrence = step.get("occurrence", 0)
        if not isinstance(occurrence, int) or occurrence < 0 or occurrence >= len(matches):
            raise ValueError(f"card reference not found: {step.get('card_id')}[{occurrence}]")
        card = matches[occurrence]
        if not card.get("can_play"):
            raise ValueError(f"card is not playable: {step.get('card_id')}")
        args = {"card_index": card.get("index")}
        if card.get("target_type") == "AnyEnemy":
            alive = [enemy for enemy in state.get("battle", {}).get("enemies", []) if enemy.get("entity_id") and enemy.get("hp", 1) > 0]
            target = step.get("target")
            if not any(enemy.get("entity_id") == target for enemy in alive):
                target = min(alive, key=lambda enemy: enemy.get("hp", 10**9)).get("entity_id") if alive else None
            if not target:
                raise ValueError("targeted card has no alive target")
            args["target"] = target
        description = str(card.get("description", "")).lower()
        dynamic = step.get("card_id") not in {"STRIKE_IRONCLAD", "DEFEND_IRONCLAD"} and (not description or any(term in description for term in ("draw", "energy", "random", "cost", "add", "create", "choose", "discard", "exhaust", "x")))
        return action, args, bool(step.get("replan_after")) or dynamic

    def execute(self, action: str, args: dict[str, Any]):
        no_args = {"end_turn", "advance_dialogue", "skip_card_reward", "proceed", "confirm_selection", "cancel_selection", "confirm_bundle_selection", "cancel_bundle_selection", "combat_confirm_selection"}
        aliases = {"relic_skip": "skip_relic_selection"}
        if action == "menu_select":
            return self.client.menu(args["option"], args.get("seed"))
        supported = {"play_card", "use_potion", "discard_potion", "choose_map_node", "choose_event_option", "choose_rest_option", "shop_purchase", "claim_reward", "select_card_reward", "select_relic", "select_card", "select_bundle", "combat_select_card", "claim_treasure_relic"} | no_args | set(aliases)
        if action not in supported:
            raise ValueError(f"unsupported action: {action}")
        api_action = aliases.get(action, action)
        return self.client.action(api_action) if action in no_args or action in aliases else self.client.action(api_action, **args)

    def apply_decision(self, state: GameState, stage: str, action: str, args: dict[str, Any], rationale: str, queued_actions=None) -> AgentResult:
        transaction = self.pipeline.run(state, stage, action, args, rationale)
        if isinstance(transaction, dict):
            return transaction
        action, args, result = transaction
        if stage == "route" and action == "choose_map_node" and isinstance(result, dict) and result.get("status") == "ok":
            self.session.data["pending_map_signature"] = map_signature(state)
        results = [{"action": action, "args": args, "result": result}]
        for queued in list(queued_actions or []):
            if stage != "combat" or not isinstance(result, dict) or result.get("status") != "ok":
                break
            next_state = self.client.state()
            battle = next_state.get("battle", {})
            if battle.get("is_play_phase") is not True or battle.get("turn") != "player":
                break
            try:
                next_action, next_args, replan = self._resolve_combat_step(next_state, queued)
                queued_result = self.pipeline.run(next_state, stage, next_action, next_args, str(queued.get("rationale", "queued combat action")))
                if isinstance(queued_result, dict):
                    results.append({"action": next_action, "result": {"status": "skipped", "error": queued_result.get("error")}})
                    break
                next_action, next_args, result = queued_result
                results.append({"action": next_action, "args": next_args, "result": result})
                if replan:
                    break
            except Exception as error:
                results.append({"action": queued.get("action"), "result": {"status": "skipped", "error": str(error)}})
                break
        self.session.data["turn"] = int(self.session.data.get("turn", 0)) + 1
        self.session.save()
        out: AgentResult = {"phase": "play", "stage": stage, "state_type": state.get("state_type"), "decision": {"action": action, **args}, "rationale": rationale, "result": result, "batch_results": results}
        self.memory.store.add("decision", f"{stage}:{action}", out, long_term=False)
        self.audit.write("action_executed", out)
        return out

    def _plan(self, state: GameState) -> AgentResult:
        try:
            stage, action, args, rationale = self.engine.decide(state, self.session.data.get("deck_strategy"))
            self.audit.write("llm_metrics", {"stage": stage, **self.llm.last_metrics})
        except Exception as error:
            self.audit.write("llm_error", {"error": str(error), "state_type": state.get("state_type")})
            stage = self.engine.stage_for(state)
            if state.get("state_type") == "menu":
                action, args, rationale = "menu_select", {"option": self._fallback_menu_option(state)}, "Fallback due to LLM error"
            elif stage == "combat":
                action, args, rationale = self._combat_fallback(state)
            else:
                return {"phase": "retry", "stage": stage, "state_type": state.get("state_type"), "error": str(error)}
        if state.get("state_type") == "menu" and state.get("menu_screen") == "main" and self.session.data.get("awaiting_new_run"):
            action, args, rationale = "menu_select", {"option": "singleplayer"}, "Start the next autonomous run"
        if state.get("state_type") == "menu" and state.get("menu_screen") == "character_select":
            visible = visible_menu_options(state)
            if "confirm" in visible or "embark" in visible:
                action, args, rationale = "menu_select", {"option": "confirm" if "confirm" in visible else "embark"}, "Confirm embark"
        queued = args.pop("_queued_actions", []) if isinstance(args, dict) else []
        if stage == "combat" and action and (args.get("card_id") or action in {"use_potion", "end_turn"}):
            try:
                action, args, replan = self._resolve_combat_step(state, {"action": action, **args})
                if replan:
                    queued = []
            except ValueError as error:
                self.audit.write("combat_plan_invalid", {"error": str(error), "action": action, "args": args})
                action, args, rationale, queued = *self._combat_fallback(state), []
        return self.apply_decision(state, stage, action, args, rationale, queued)

    def run_once(self) -> AgentResult:
        state: GameState = self.snapshot()["state"]
        fingerprint = deck_fingerprint(state)
        if fingerprint and fingerprint != self.session.data.get("deck_fingerprint"):
            strategy = assess_deck(state)
            self.session.data.update({"deck_fingerprint": fingerprint, "deck_strategy": strategy})
            self.session.save()
            self.audit.write("deck_strategy_updated", {"fingerprint": fingerprint, "strategy": strategy})
        self.memory.add_observation({"state": state, "ts": datetime.now(timezone.utc).isoformat()})
        self.audit.write("state_snapshot", {"state": state})
        state_type = state.get("state_type")
        session_changed = False
        if state_type != "map" and self.session.data.pop("pending_map_signature", None) is not None:
            session_changed = True
        if state_type != "card_select" and self.session.data.pop("pending_card_select", None) is not None:
            session_changed = True
        if session_changed:
            self.session.save()
        handler = {"game_over": self.handlers.game_over, "menu": self.handlers.menu, "map": self.handlers.map, "event": self.handlers.event, "rest_site": self.handlers.rest, "rewards": self.handlers.reward, "card_select": self.handlers.card_select, "bundle_select": self.handlers.bundle_select, "hand_select": self.handlers.hand_select}.get(state_type)
        if handler:
            handled = handler(state)
            if handled is not None:
                return handled
        if self.engine.stage_for(state) == "combat":
            handled = self.handlers.combat(state)
            if handled is not None:
                return handled
        return self._plan(state)

