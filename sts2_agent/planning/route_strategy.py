"""Create one deterministic route plan per map and follow it without LLM calls."""
from typing import Any, Mapping


ROOM = {"elite": "elite", "monster": "monster", "enemy": "monster", "rest": "rest", "shop": "shop", "treasure": "treasure", "event": "event", "unknown": "event"}
COST = {"rest": -2.0, "shop": -1.0, "treasure": -1.2, "event": 0.0, "elite": 2.5, "monster": 1.5}


def room_type(node: Mapping[str, Any]) -> str:
    raw = str(node.get("type") or node.get("room_type") or node.get("symbol") or node.get("name") or "event").lower()
    return next((kind for token, kind in ROOM.items() if token in raw), "event")


def _coordinate(value: Any) -> tuple[int, int] | None:
    if isinstance(value, Mapping) and isinstance(value.get("col"), int) and isinstance(value.get("row"), int):
        return value["col"], value["row"]
    if isinstance(value, (list, tuple)) and len(value) >= 2 and isinstance(value[0], int) and isinstance(value[1], int):
        return value[0], value[1]
    return None


def node_id(node: Mapping[str, Any]) -> Any:
    # Full-map nodes have coordinates but no index. next_options have both an
    # ephemeral UI index and stable coordinates; route identity must use coordinates.
    coordinate = _coordinate(node)
    return coordinate if coordinate is not None else node.get("id", node.get("node_id", node.get("index")))


def _edges(node: Mapping[str, Any]) -> list[Any]:
    for key in ("children", "leads_to", "next", "connections", "next_nodes"):
        value = node.get(key)
        if isinstance(value, list):
            return [node_id(item) if isinstance(item, Mapping) else (_coordinate(item) or item) for item in value]
    return []


def _path_cost(path: list[Mapping[str, Any]], hp_ratio: float, gold: int) -> float:
    kinds = [room_type(node) for node in path]
    cost = sum(COST[kind] for kind in kinds)
    if hp_ratio < 0.4:
        cost += 4 * kinds.count("elite") + 1.5 * kinds.count("monster") - 3 * kinds.count("rest")
    if gold >= 150:
        cost -= 2 * kinds.count("shop")
    # Explicit preference: one elite is better than two normal combats.
    if kinds.count("elite") == 1 and kinds.count("monster") == 0:
        cost -= 1.0
    if kinds.count("monster") >= 2:
        cost += 1.5 * (kinds.count("monster") - 1)
    return round(cost, 3)


def _enumerate_paths(nodes: list[dict[str, Any]], starts: list[Any]) -> list[list[dict[str, Any]]]:
    by_id = {node_id(node): node for node in nodes}
    paths = []
    def visit(current: Any, path: list[dict[str, Any]], seen: set[Any]) -> None:
        node = by_id.get(current)
        if node is None or current in seen:
            if path: paths.append(path)
            return
        outgoing = [target for target in _edges(node) if target in by_id]
        extended = [*path, node]
        if not outgoing:
            paths.append(extended)
            return
        for target in outgoing:
            visit(target, extended, {*seen, current})
    for start in starts:
        visit(start, [], set())
    return paths


def plan_route(state: Mapping[str, Any]) -> dict[str, Any]:
    player = state.get("player", {}) if isinstance(state.get("player"), Mapping) else {}
    hp, max_hp = player.get("hp", 1), player.get("max_hp", 1)
    hp_ratio = hp / max_hp if isinstance(hp, (int, float)) and isinstance(max_hp, (int, float)) and max_hp else 1.0
    gold = player.get("gold", 0) if isinstance(player.get("gold"), int) else 0
    map_state = state.get("map", {}) if isinstance(state.get("map"), Mapping) else {}
    immediate = [dict(node) for node in map_state.get("next_options", []) if isinstance(node, Mapping)] if isinstance(map_state.get("next_options"), list) else []
    nodes = next(([dict(node) for node in map_state.get(key, []) if isinstance(node, Mapping)] for key in ("nodes", "all_nodes", "map_nodes") if isinstance(map_state.get(key), list)), [])
    starts = [node_id(node) for node in immediate]
    paths = _enumerate_paths(nodes, starts) if nodes else [[node] for node in immediate]
    ranked = sorted(({"cost": _path_cost(path, hp_ratio, gold), "node_ids": [node_id(node) for node in path], "room_types": [room_type(node) for node in path]} for path in paths if path), key=lambda item: item["cost"])
    chosen = ranked[0] if ranked else {"cost": 0.0, "node_ids": starts[:1], "room_types": [room_type(immediate[0])] if immediate else []}
    return {"hp_ratio": round(hp_ratio, 3), "risk_budget": "low" if hp_ratio < 0.4 else "medium", "path": chosen["node_ids"], "room_types": chosen["room_types"], "cost": chosen["cost"], "cursor": 0, "alternatives": ranked[:5]}


def next_planned_index(plan: Mapping[str, Any], state: Mapping[str, Any]) -> int | None:
    options = [node for node in state.get("map", {}).get("next_options", []) if isinstance(node, Mapping)] if isinstance(state.get("map"), Mapping) else []
    path = plan.get("path", []) if isinstance(plan.get("path"), list) else []
    cursor = plan.get("cursor", 0) if isinstance(plan.get("cursor"), int) else 0
    remaining = path[cursor:]
    for planned in remaining:
        planned_id = tuple(planned) if isinstance(planned, list) else planned
        for option in options:
            if node_id(option) == planned_id:
                return option.get("index")
    return options[0].get("index") if len(options) == 1 else None


def recover_route(state: Mapping[str, Any]) -> dict[str, Any]:
    """Re-anchor planning from the currently travelable nodes after desync."""
    return plan_route(state)
