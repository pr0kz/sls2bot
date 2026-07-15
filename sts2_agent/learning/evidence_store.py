import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


TOPICS = {
    "combat": "Combat sequencing, targeting, resource use, and replanning lessons.",
    "route": "Map routing, risk, rest, elite, and shop lessons.",
    "reward": "Reward selection, card skipping, and deck-quality lessons.",
    "event": "Event option outcomes and context-dependent choices.",
    "shop": "Purchase, removal, and gold preservation lessons.",
    "boss": "Boss-specific preparation and combat lessons.",
    "failures": "Operational failures, invalid actions, and recovery lessons.",
}


class EvidenceSkillStore:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def record(self, topic: str, lesson: Dict[str, Any]) -> Path:
        topic = topic if topic in TOPICS else "failures"
        directory = self.root / topic
        directory.mkdir(parents=True, exist_ok=True)
        evidence_path = directory / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8")) if evidence_path.exists() else {"lessons": {}}
        key = str(lesson.get("title") or lesson.get("key") or "untitled").strip().lower()
        entry = evidence["lessons"].setdefault(key, {"title": lesson.get("title", key), "successes": 0, "failures": 0, "status": "candidate", "detail": lesson.get("detail", ""), "conditions": lesson.get("conditions", {})})
        succeeded = bool(lesson.get("succeeded"))
        entry["successes" if succeeded else "failures"] += 1
        total = entry["successes"] + entry["failures"]
        entry["confidence"] = round(entry["successes"] / total, 3)
        entry["status"] = "validated" if total >= 3 and entry["confidence"] >= 0.67 else "retired" if total >= 3 and entry["confidence"] <= 0.33 else "candidate"
        entry["updated_at"] = datetime.now(timezone.utc).isoformat()
        evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        policies = [item for item in evidence["lessons"].values() if item["status"] in {"validated", "candidate"}]
        lines = ["---", f"name: sts2-{topic}", f"description: {TOPICS[topic]}", "disable-model-invocation: true", "---", "", f"# STS2 {topic.title()} Strategy", "", "## Evidence-driven policies"]
        for item in sorted(policies, key=lambda value: (value["status"] != "validated", -value["confidence"])):
            lines.extend(["", f"### {item['title']}", f"- Status: {item['status']}", f"- Confidence: {item['confidence']} ({item['successes']} success / {item['failures']} failure)", f"- Conditions: `{json.dumps(item.get('conditions', {}), ensure_ascii=False)}`", f"- Policy: {item.get('detail', '')}"])
        skill_path = directory / "SKILL.md"
        skill_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return skill_path


class RegressionHarness:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def capture(self, name: str, state: Dict[str, Any], decision: Dict[str, Any], error: str, expectation: Dict[str, Any]) -> Path:
        path = self.root / f"{name}.json"
        payload = {"name": name, "captured_at": datetime.now(timezone.utc).isoformat(), "state": state, "decision": decision, "error": error, "expectation": expectation}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

