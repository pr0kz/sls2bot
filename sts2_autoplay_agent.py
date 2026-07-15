import argparse
import time

from sts2_agent.application.autoplay_agent import Agent
from sts2_agent.infrastructure.llm_client import LLMClient
from sts2_agent.infrastructure.memory_store import RetrievalMemory, DATA_DIR, STRATEGY_FILE, SHORT_MEMORY_FILE, LONG_MEMORY_FILE
from sts2_agent.infrastructure.game_api import AuditLog, SessionState, SkillStore, HarnessStore, STS2Client, Tavily


def main():
    parser = argparse.ArgumentParser(description="STS2 autonomous play agent")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=float, default=1.5)
    parser.add_argument("--iterations", type=int, default=1)
    args = parser.parse_args()

    client = STS2Client()
    memory = RetrievalMemory(SHORT_MEMORY_FILE, LONG_MEMORY_FILE)
    agent = Agent(client, Tavily(), LLMClient(), memory, SkillStore(DATA_DIR / "skills"), HarnessStore(DATA_DIR / "harnesses"), SessionState(DATA_DIR / "session.json"), AuditLog(DATA_DIR / "audit.jsonl"), STRATEGY_FILE)

    print(f"Base URL: {client.base_url}")
    print(f"Tavily enabled: {agent.tavily.enabled}")
    print(f"LLM enabled: {agent.llm.enabled}")

    n = args.iterations if not args.loop else 10**9
    for i in range(n):
        try:
            result = agent.run_once()
            print(result, flush=True)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print({"phase": "loop_error", "error": str(e)}, flush=True)
        if args.loop and i + 1 < n:
            time.sleep(max(0.1, args.interval))


if __name__ == "__main__":
    main()

