import argparse
import time

from sts2_agent.application.autoplay_agent import Agent
from sts2_agent.infrastructure.game_api import AuditLog, HarnessStore, SessionState, SkillStore, STS2Client
from sts2_agent.infrastructure.llm_client import LLMClient
from sts2_agent.infrastructure.memory_store import DATA_DIR, LONG_MEMORY_FILE, SHORT_MEMORY_FILE, STRATEGY_FILE, RetrievalMemory


def main() -> None:
    parser = argparse.ArgumentParser(description="STS2 autonomous play agent")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=float, default=1.5)
    parser.add_argument("--iterations", type=int, default=1)
    args = parser.parse_args()

    client = STS2Client()
    agent = Agent(
        client,
        LLMClient(),
        RetrievalMemory(SHORT_MEMORY_FILE, LONG_MEMORY_FILE),
        SkillStore(DATA_DIR / "skills"),
        HarnessStore(DATA_DIR / "harnesses"),
        SessionState(DATA_DIR / "session.json"),
        AuditLog(DATA_DIR / "audit.jsonl"),
        STRATEGY_FILE,
    )
    print(f"Base URL: {client.base_url}")
    print(f"LLM enabled: {agent.llm.enabled}")

    iterations = args.iterations if not args.loop else 10**9
    for index in range(iterations):
        try:
            print(agent.run_once(), flush=True)
        except KeyboardInterrupt:
            break
        except Exception as error:
            print({"phase": "loop_error", "error": str(error)}, flush=True)
        if args.loop and index + 1 < iterations:
            time.sleep(max(0.1, args.interval))


if __name__ == "__main__":
    main()
