import json
from pathlib import Path

from sts2_agent.domain.decision_validator import RuleEngine


def run(root: Path = Path(".sts2_autoplay/harnesses")) -> int:
    rules = RuleEngine()
    paths = sorted(root.glob("*.json"))
    failures = []
    for path in paths:
        case = json.loads(path.read_text(encoding="utf-8"))
        try:
            rules.normalize_decision(case.get("state", {}), case.get("decision", {}).get("action"), case.get("decision", {}).get("args", {}))
        except ValueError:
            if not case.get("expectation", {}).get("must_validate"):
                failures.append(path.name)
    print(json.dumps({"harness_cases": len(paths), "failures": failures}, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(run())
