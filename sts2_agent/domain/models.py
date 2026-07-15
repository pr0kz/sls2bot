"""Typed protocols for the agent's critical control path."""
from typing import Any, Literal, NotRequired, TypedDict


class CardState(TypedDict, total=False):
    index: int
    id: str
    name: str
    type: str
    cost: int | str
    description: str
    target_type: str
    can_play: bool
    is_upgraded: bool


class EnemyState(TypedDict, total=False):
    entity_id: str
    name: str
    hp: int
    block: int


class PlayerState(TypedDict, total=False):
    hp: int
    max_hp: int
    block: int
    energy: int
    hand: list[CardState]
    deck: list[CardState]
    relics: list[dict[str, Any]]
    potions: list[dict[str, Any]]
    gold: int


class BattleState(TypedDict, total=False):
    turn: str
    is_play_phase: bool
    enemies: list[EnemyState]


class MapState(TypedDict, total=False):
    current_position: dict[str, Any]
    next_options: list[dict[str, Any]]


class GameState(TypedDict, total=False):
    state_type: str
    menu_screen: str
    options: list[Any]
    player: PlayerState
    battle: BattleState
    map: MapState
    card_select: dict[str, Any]
    bundle_select: dict[str, Any]
    floor: int
    act: int


class Decision(TypedDict):
    action: str
    args: dict[str, Any]
    rationale: str
    stage: str
    queued_actions: NotRequired[list[dict[str, Any]]]


class AgentResult(TypedDict, total=False):
    phase: Literal["research", "review", "play", "wait", "retry"]
    stage: str
    state_type: str | None
    decision: dict[str, Any]
    rationale: str
    result: Any
    batch_results: list[dict[str, Any]]
    error: str

