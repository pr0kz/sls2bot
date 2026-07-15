from sts2_agent.learning.run_metrics import MetricsStore, metric_from_events


def test_metrics_are_computed_from_observable_events(tmp_path):
    metric = metric_from_events("v1", "42", [
        {"event": "action_executed"},
        {"event": "invalid_decision"},
        {"event": "llm_metrics", "payload": {"latency_ms": 20, "usage": {"prompt_tokens": 10, "completion_tokens": 4}}},
    ], {"state_type": "victory", "floor": 55})
    assert metric.outcome == "win"
    assert metric.invalid_action_rate == 1.0
    store = MetricsStore(tmp_path / "metrics.jsonl")
    store.append(metric)
    assert store.summarize() == {"runs": 1, "wins": 1, "win_rate": 1.0, "average_floor": 55.0, "invalid_action_rate": 1.0, "average_latency_ms": 20.0}

