# STS2 Autonomous Agent

A state-safe, evidence-aware agent for Slay the Spire 2 through the local STS2 MCP API.

## Engineering guarantees

- **State–action contracts:** every action is checked against the current game stage, visible options, card availability, energy, and living targets before it is sent to the game API.
- **Optimistic transactions:** the agent refreshes and fingerprints state immediately before dispatch, aborting decisions made from stale state.
- **Compact curated knowledge:** actionable Ironclad mechanics are encoded as small tagged fact groups and retrieved only when current cards or mechanics match.
- **Auditable outcomes:** decisions, validation failures, recovery attempts, latency, and token usage are recorded as structured events.
- **Measurable strategy:** versioned run metrics track win rate, average floor, invalid-action rate, recovery count, latency, and token consumption.

## Install and verify

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

## Run

Set `LLM_API_KEY` (or `DEEPSEEK_API_KEY`) and start the STS2 MCP game service first. Then run one decision step or a loop:

```powershell
python -m scripts.run_agent --iterations 1
python -m scripts.run_agent --loop --interval 1.5
```

## Architecture

- `sts2_agent/application/`: autonomous run coordination, state dispatch, and the action transaction pipeline.
- `sts2_agent/domain/`: typed state models, legal action contracts, decision validation, and state freshness rules.
- `sts2_agent/planning/`: decision engine and stage-specific combat, route, event, and shop planners.
- `sts2_agent/infrastructure/`: game API, LLM client, persistence, and compact curated strategy knowledge.
- `sts2_agent/learning/`: outcome learning, evidence promotion, and versioned run metrics.
- `scripts/`: executable agent and regression harness entry points.
- `tests/`: control-flow, contract, retrieval, transaction, and evaluation regression tests.

## Definition of improvement

A strategy is not accepted because it produces persuasive rationale or more memory records. Compare it on the same fixed seed set and require improved or neutral win rate / average floor **without** degrading invalid-action rate, recovery rate, latency, or token cost.
