import json
import os
import time
from typing import Any, Dict, List

import requests


LLM_API_KEY = os.environ.get("LLM_API_KEY", "") or os.environ.get("DEEPSEEK_API_KEY", "")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-v4-flash")
TIMEOUT = float(os.environ.get("STS2_TIMEOUT", "20"))
LLM_MAX_RETRIES = int(os.environ.get("STS2_LLM_MAX_RETRIES", "2"))


class LLMClient:
    ACTIONS = {"menu_select", "play_card", "use_potion", "discard_potion", "end_turn", "choose_map_node", "choose_event_option", "advance_dialogue", "choose_rest_option", "shop_purchase", "claim_reward", "select_card_reward", "skip_card_reward", "select_relic", "relic_skip", "proceed", "select_card", "confirm_selection", "cancel_selection", "select_bundle", "confirm_bundle_selection", "cancel_bundle_selection", "combat_select_card", "combat_confirm_selection", "claim_treasure_relic"}

    def __init__(self):
        self.key = LLM_API_KEY
        self.base_url = LLM_BASE_URL.rstrip("/")
        self.model = LLM_MODEL
        self.session = requests.Session()
        self.last_metrics: Dict[str, Any] = {}

    @property
    def enabled(self):
        return bool(self.key)

    def _post(self, system: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        last_exc = None
        body = {"model": self.model, "temperature": 0.0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]}
        for attempt in range(LLM_MAX_RETRIES + 1):
            try:
                started = time.perf_counter()
                r = self.session.post(f"{self.base_url}/chat/completions", headers={"Authorization": f"Bearer {self.key}"}, json=body, timeout=TIMEOUT)
                r.raise_for_status()
                response = r.json()
                content = response["choices"][0]["message"]["content"]
                self.last_metrics = {"latency_ms": round((time.perf_counter() - started) * 1000), "usage": response.get("usage", {}), "attempt": attempt + 1}
                try:
                    return json.loads(content)
                except Exception:
                    start = content.find("{")
                    end = content.rfind("}")
                    if start == -1 or end == -1 or end <= start:
                        raise ValueError(f"LLM did not return JSON: {content[:200]}")
                    return json.loads(content[start:end + 1])
            except Exception as e:
                last_exc = e
                if attempt >= LLM_MAX_RETRIES:
                    raise
        raise last_exc

    def decide(self, stage: str, state: Dict[str, Any], allowed_actions: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("LLM is required but not configured")
        if stage == "combat":
            system = "You are a STS2 combat planner. Output ONLY JSON as {\"actions\":[{\"action\":\"play_card|use_potion|end_turn\",\"card_id\":\"CARD_ID|null\",\"occurrence\":0,\"slot\":0,\"target\":\"ENTITY_ID|null\",\"replan_after\":false,\"rationale\":\"...\"}]}. Plan the full visible turn, up to 10 actions. Consider potions when they prevent lethal damage, enable lethal, or provide high-value elite/boss tempo; use slot for potions. Reference cards by stable card_id and occurrence, never hand index. Replan after draw, energy, random, cost, generated-card, selection, or potion actions. End turn only when appropriate. Never return an empty list."
        elif stage == "hand_select":
            system = "You are resolving an in-combat hand selection. Output ONLY JSON with action,args,rationale. Allowed actions are combat_select_card with args {card_index:int}, or combat_confirm_selection with args {} when enough cards are selected. Never use select_card or confirm_selection; those belong to deck overlays."
        else:
            system = f"You are a STS2 {stage} planner. Output ONLY JSON with keys action,args,rationale. Choose action EXACTLY from allowed_actions; never invent, translate, abbreviate, or paraphrase an action name. Copy required argument keys exactly. args must be an object; use {{}} for no arguments."
        return self._post(system, {"state": state, "stage": stage, "allowed_actions": allowed_actions})

    def review(self, state: Dict[str, Any], memory: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("LLM is required but not configured")
        system = "You are writing a post-run review for a STS2 autoplayer. Output ONLY JSON with schema: {\"summary\":\"...\", \"lessons\":[{\"title\":\"...\", \"status\":\"candidate|validated|situational|retired\", \"detail\":\"...\"}]}. Do not include extra keys."
        return self._post(system, {"state": state, "memory": memory, "stage": "review"})

