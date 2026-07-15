import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


@dataclass
class Lesson:
    title: str
    status: str
    detail: str


class LearningEngine:
    def __init__(self, strategy_path: Path):
        self.strategy_path = strategy_path

    def evaluate_outcome(self, state: Dict[str, Any], action: Dict[str, Any], result: Any) -> Dict[str, Any]:
        return {
            "state_type": state.get("state_type"),
            "floor": state.get("floor"),
            "action": action,
            "result": result,
            "hp_after": state.get("player", {}).get("hp"),
        }

    def extract_lessons(self, recent_memory: List[Dict[str, Any]], outcome: Dict[str, Any]) -> List[Lesson]:
        lessons = []
        if outcome.get("state_type") == "monster" and outcome.get("hp_after", 0) <= 0:
            lessons.append(Lesson("combat was too greedy", "validated", "Combat line should prioritize survival earlier when hp is low."))
        if outcome.get("state_type") == "route" and outcome.get("floor") is not None:
            lessons.append(Lesson("route choice matters", "candidate", "Paths should be compared by risk/reward rather than defaulting to the first node."))
        return lessons

    def update_strategy(self, strategy: Dict[str, Any], lessons: List[Lesson], metadata: Dict[str, Any]) -> Dict[str, Any]:
        updated = dict(strategy)
        updated["updated_at"] = datetime.now(timezone.utc).isoformat()
        updated.setdefault("lessons", [])
        updated["lessons"].extend([asdict(x) for x in lessons])
        updated["metadata"] = metadata
        self.strategy_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
        return updated

