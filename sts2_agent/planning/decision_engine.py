from typing import Any, Dict, Tuple

from sts2_agent.planning.combat import CombatPlanner
from sts2_agent.planning.event import EventPlanner
from sts2_agent.planning.route import RoutePlanner
from sts2_agent.planning.shop import ShopPlanner


class Engine:
    def __init__(self, llm):
        self.llm = llm
        self.combat = CombatPlanner()
        self.route = RoutePlanner()
        self.event = EventPlanner()
        self.shop = ShopPlanner()

    def stage_for(self, state: Dict[str, Any]) -> str:
        from sts2_agent.domain.action_contracts import stage_for
        return stage_for(state)

    def _compact(self, data: Any, limit: int = 4) -> Any:
        if isinstance(data, list):
            compacted = []
            for item in data[:limit]:
                if isinstance(item, dict):
                    compacted.append({k: item.get(k) for k in list(item.keys())[:6]})
                else:
                    compacted.append(item)
            return compacted
        if isinstance(data, dict):
            return {k: data.get(k) for k in list(data.keys())[:limit]}
        return data

    def context(self, state: Dict[str, Any], deck_strategy: Dict[str, Any] | None = None) -> Dict[str, Any]:
        stage = self.stage_for(state)
        planner = {"combat": self.combat, "route": self.route, "event": self.event, "shop": self.shop}.get(stage)
        ctx = planner.context(state, []) if planner else {"stage": stage, "state_type": state.get("state_type")}
        if stage in {"card_reward", "card_select", "bundle_select", "hand_select", "reward", "rest", "relic", "treasure"}:
            section = state.get(state.get("state_type"), {})
            if isinstance(section, dict):
                ctx.update(self._compact(section, 8))
        ctx.pop("memory", None)
        if "hand" in ctx: ctx["hand"] = self._compact(ctx["hand"], 10)
        if "enemies" in ctx: ctx["enemies"] = self._compact(ctx["enemies"], 4)
        if "options" in ctx: ctx["options"] = self._compact(ctx["options"], 6)
        if deck_strategy and stage in {"combat", "card_reward"}:
            ctx["deck_strategy"] = deck_strategy
        return ctx

    def decide(self, state: Dict[str, Any], deck_strategy: Dict[str, Any] | None = None) -> Tuple[str, Dict[str, Any], str, str]:
        stage = self.stage_for(state)
        ctx = self.context(state, deck_strategy)
        from sts2_agent.domain.action_contracts import actions_for_stage
        decision = self.llm.decide(stage, ctx, actions_for_stage(stage))
        actions = decision.get("actions") if stage == "combat" else None
        if isinstance(actions, list) and actions:
            first = actions[0] if isinstance(actions[0], dict) else {}
            action = first.get("action")
            args = {k: first.get(k) for k in ["card_id", "occurrence", "slot", "target", "replan_after"] if k in first}
            rationale = first.get("rationale", "")
            queued = [item for item in actions[1:10] if isinstance(item, dict)]
        else:
            action = decision.get("action")
            args = decision.get("args", {})
            rationale = decision.get("rationale", "")
            queued = []
        if queued and isinstance(args, dict):
            args = dict(args)
            args["_queued_actions"] = queued
        return stage, action, args, rationale

