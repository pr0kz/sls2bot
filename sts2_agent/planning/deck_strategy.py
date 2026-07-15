"""Deterministic deck fingerprinting and compact strategic assessment."""
import hashlib
import json
from collections import Counter
from typing import Any, Mapping


SYNERGIES = {
    "vulnerable": ("易伤", "vulnerable", "战栗", "欺凌", "暴虐", "支配"),
    "self_harm": ("失去生命", "自伤", "lose hp", "血墙", "突破", "怨恨", "撕裂"),
    "strength": ("力量", "strength", "燃烧", "恶魔形态", "支配", "烙印"),
    "exhaust": ("消耗", "exhaust", "契约终末", "灰烬打击", "深渊怒吼"),
    "block": ("格挡", "block", "镀层", "plating", "石甲"),
    "strike": ("打击", "strike", "地狱召唤"),
}


def deck_cards(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    player = state.get("player", {}) if isinstance(state.get("player"), Mapping) else {}
    for key in ("deck", "master_deck", "cards"):
        cards = player.get(key)
        if isinstance(cards, list):
            return [dict(card) for card in cards if isinstance(card, Mapping)]
    run = state.get("run", {}) if isinstance(state.get("run"), Mapping) else {}
    cards = run.get("deck")
    return [dict(card) for card in cards if isinstance(card, Mapping)] if isinstance(cards, list) else []


def deck_fingerprint(state: Mapping[str, Any]) -> str | None:
    cards = deck_cards(state)
    if not cards:
        return None
    normalized = sorted((str(card.get("id") or card.get("name") or ""), bool(card.get("is_upgraded") or card.get("upgraded"))) for card in cards)
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=False).encode("utf-8")).hexdigest()


def assess_deck(state: Mapping[str, Any]) -> dict[str, Any] | None:
    cards = deck_cards(state)
    if not cards:
        return None
    types = Counter(str(card.get("type") or "unknown").lower() for card in cards)
    names = [str(card.get("name") or card.get("id") or "") for card in cards]
    corpus = " ".join(f"{card.get('name', '')} {card.get('id', '')} {card.get('description', '')}" for card in cards).lower()
    synergy_scores = {name: sum(corpus.count(term.lower()) for term in terms) for name, terms in SYNERGIES.items()}
    active = [name for name, score in sorted(synergy_scores.items(), key=lambda item: item[1], reverse=True) if score > 0][:3]
    attacks, skills = types.get("attack", 0), types.get("skill", 0)
    weaknesses = []
    if attacks < 4: weaknesses.append("insufficient_damage")
    if skills < 4: weaknesses.append("insufficient_defense_or_utility")
    if len(cards) > 25: weaknesses.append("low_draw_consistency")
    priorities = []
    if "insufficient_damage" in weaknesses: priorities.append("take efficient damage")
    if "insufficient_defense_or_utility" in weaknesses: priorities.append("take block or utility")
    priorities.extend(f"support {theme}" for theme in active[:2])
    priorities.append("skip cards that do not improve consistency or active synergies")
    return {"size": len(cards), "type_counts": dict(types), "core_cards": names[:20], "archetypes": active or ["good_stuff"], "synergy_scores": synergy_scores, "weaknesses": weaknesses, "card_reward_priorities": priorities}
