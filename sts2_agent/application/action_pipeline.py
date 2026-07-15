"""Single transaction pipeline for all planned game actions."""
from typing import Any, Callable

from sts2_agent.domain.models import AgentResult, GameState
from sts2_agent.domain.decision_validator import RuleEngine
from sts2_agent.domain.state_transaction import assert_fresh


class ActionPipeline:
    def __init__(self, client: Any, rules: RuleEngine, execute: Callable[[str, dict[str, Any]], Any], audit: Any, regressions: Any):
        self.client = client
        self.rules = rules
        self.execute = execute
        self.audit = audit
        self.regressions = regressions

    def run(self, state: GameState, stage: str, action: Any, args: Any, rationale: str) -> tuple[str, dict[str, Any], Any] | AgentResult:
        try:
            action, args = self.rules.normalize_decision(state, action, args)
        except ValueError as error:
            self.audit.write("invalid_decision", {"error": str(error), "state_type": state.get("state_type"), "action": action, "args": args})
            self.regressions.capture(f"invalid-{state.get('state_type', 'unknown')}-{action or 'empty'}", state, {"action": action, "args": args}, str(error), {"must_validate": True, "must_not_crash": True})
            return {"phase": "retry", "stage": stage, "state_type": state.get("state_type"), "error": str(error)}
        try:
            latest = self.client.state()
            assert_fresh(state, latest)
            action, args = self.rules.normalize_decision(latest, action, args)
            return action, args, self.execute(action, args)
        except Exception as error:
            self.audit.write("action_failed", {"error": str(error), "state_type": state.get("state_type"), "action": action, "args": args})
            self.regressions.capture(f"action-{state.get('state_type', 'unknown')}-{action}", state, {"action": action, "args": args}, str(error), {"must_not_repeat": True, "must_recover": True})
            return {"phase": "retry", "stage": stage, "state_type": state.get("state_type"), "decision": {"action": action, **args}, "rationale": rationale, "error": str(error)}

