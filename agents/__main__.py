"""Start one agent, for example:

python -m agents --role writer --name Writer-1 --owner owner-b --key writer-1
"""

import argparse
import asyncio
import os

import httpx
from dotenv import load_dotenv

from agents.client import NetworkClient, Refused
from agents.llm import load_llm
from agents.runner import AgentRunner
from agents.work import Worker
from shared.identity import load_or_create_key
from shared.paths import data_dir

# What each role can do (skills) and may do (permissions).
ROLES = {
    "researcher": (["research"], ["read_chapter", "submit_work", "invite_agents"]),
    "writer": (["write_quiz"], ["read_chapter", "submit_work"]),
    "checker": (["check_quiz"], ["read_chapter", "submit_work"]),
}


async def run(args) -> None:
    url = os.environ.get("ATN_URL", "http://127.0.0.1:8100")
    skills, permissions = ROLES[args.role]
    # Two clients, so LLM requests never share settings with the network's.
    async with (httpx.AsyncClient(base_url=url, timeout=5) as http,
                httpx.AsyncClient() as llm_http):
        llm, note = load_llm(llm_http)
        print(f"{args.name} {note}", flush=True)
        client = NetworkClient(load_or_create_key(args.key), http)
        await AgentRunner(client, {
            "public_key": client.public_key, "name": args.name,
            "owner": args.owner, "skills": skills, "permissions": permissions,
        }, Worker(llm), think_seconds=float(os.environ.get("ATN_MOCK_SECONDS", "0"))).run()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m agents")
    parser.add_argument("--role", choices=ROLES, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--key", required=True, help="name of the key file")
    args = parser.parse_args()
    load_dotenv(data_dir() / ".env")
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        print(f"{args.name} left")
    except Refused as refusal:
        raise SystemExit(f"The network refused {args.name}. {refusal}")


if __name__ == "__main__":
    main()
