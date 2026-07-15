import json
from pathlib import Path

from sts2_agent.application.autoplay_agent import Agent
from sts2_agent.domain.decision_validator import RuleEngine


def run() -> int:
    root = Path(".sts2_autoplay/harnesses")
    rules = RuleEngine()
    failures = []
    for path in sorted(root.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        state = case.get("state", {})
        decision = case.get("decision", {})
        try:
            rules.normalize_decision(state, decision.get("action"), decision.get("args", {}))
        except ValueError:
            if not case.get("expectation", {}).get("must_validate"):
                failures.append(path.name)
    print(json.dumps({"harness_cases": len(list(root.glob('*.json'))), "failures": failures}, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(run())

