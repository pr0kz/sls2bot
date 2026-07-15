import json
from typing import Any, Mapping


def mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def list_of_mappings(value: Any) -> list[dict[str, Any]]:
    return [dict(item) for item in value if isinstance(item, Mapping)] if isinstance(value, list) else []


def map_signature(state: Mapping[str, Any]) -> str:
    map_state = mapping(state.get("map"))
    return json.dumps(
        {"current": map_state.get("current_position"), "options": map_state.get("next_options", [])},
        ensure_ascii=False,
        sort_keys=True,
    )


def visible_menu_options(state: Mapping[str, Any]) -> list[str]:
    visible = []
    for item in state.get("options", []) if isinstance(state.get("options"), list) else []:
        if isinstance(item, str):
            visible.append(item)
        elif isinstance(item, Mapping) and item.get("enabled", True):
            name = item.get("name") or item.get("id") or item.get("option")
            if isinstance(name, str):
                visible.append(name)
    return visible

