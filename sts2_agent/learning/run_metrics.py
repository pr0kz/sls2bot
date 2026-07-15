"""Versioned metrics for deterministic seed runs and recorded decision replay."""
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List


@dataclass
class RunMetrics:
    strategy_version: str
    seed: str
    outcome: str
    floor: int | None
    invalid_actions: int
    recoveries: int
    decisions: int
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    recorded_at: str

    @property
    def invalid_action_rate(self) -> float:
        return self.invalid_actions / self.decisions if self.decisions else 0.0


class MetricsStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, metric: RunMetrics) -> None:
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({**asdict(metric), "invalid_action_rate": metric.invalid_action_rate}, ensure_ascii=False) + "\n")

    def summarize(self) -> Dict[str, Any]:
        rows: List[Dict[str, Any]] = []
        if self.path.exists():
            rows = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not rows:
            return {"runs": 0}
        return {
            "runs": len(rows),
            "wins": sum(row.get("outcome") == "win" for row in rows),
            "win_rate": round(sum(row.get("outcome") == "win" for row in rows) / len(rows), 3),
            "average_floor": round(sum(row.get("floor") or 0 for row in rows) / len(rows), 2),
            "invalid_action_rate": round(sum(row.get("invalid_action_rate", 0) for row in rows) / len(rows), 4),
            "average_latency_ms": round(sum(row.get("latency_ms", 0) for row in rows) / len(rows), 1),
        }


def metric_from_events(strategy_version: str, seed: str, events: Iterable[Dict[str, Any]], final_state: Dict[str, Any]) -> RunMetrics:
    events = list(events)
    decisions = [event for event in events if event.get("event") == "action_executed"]
    failures = [event for event in events if event.get("event") in {"invalid_decision", "action_failed", "combat_plan_invalid"}]
    recoveries = [event for event in events if event.get("event") in {"menu_fallback_failed", "llm_error"}]
    llm = [event.get("payload", {}) for event in events if event.get("event") == "llm_metrics"]
    usage = [item.get("usage", {}) for item in llm if isinstance(item, dict)]
    return RunMetrics(strategy_version, seed, "win" if final_state.get("state_type") == "victory" else "loss", final_state.get("floor"), len(failures), len(recoveries), len(decisions), sum(item.get("latency_ms", 0) for item in llm), sum(item.get("prompt_tokens", 0) for item in usage), sum(item.get("completion_tokens", 0) for item in usage), datetime.now(timezone.utc).isoformat())

