import pytest

from sts2_agent.planning.decision_engine import Engine
from sts2_agent.domain.state_transaction import assert_fresh, state_signature


def state():
    return {"state_type": "monster", "player": {"hand": [{"id": "STRIKE", "name": "Strike"}]}, "battle": {"enemies": []}}


def test_engine_does_not_inject_memory_or_local_knowledge():
    context = Engine(llm=None).context(state(), {"archetypes": ["strength"]})
    assert "strategy_knowledge" not in context
    assert "memory" not in context
    assert "last_memory" not in context
    assert context["deck_strategy"] == {"archetypes": ["strength"]}


def test_state_signature_ignores_volatile_metadata():
    before = {"state_type": "map", "timestamp": "one", "map": {"next_options": [{"index": 0}]}}
    after = {"state_type": "map", "timestamp": "two", "map": {"next_options": [{"index": 0}]}}
    assert state_signature(before) == state_signature(after)
    assert_fresh(before, after)


def test_state_transaction_rejects_changed_decision_inputs():
    before = {"state_type": "map", "map": {"next_options": [{"index": 0}]}}
    after = {"state_type": "map", "map": {"next_options": [{"index": 1}]}}
    with pytest.raises(ValueError, match="state changed"):
        assert_fresh(before, after)
