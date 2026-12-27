"""Start one agent, for example:

python -m agents --role writer --name Writer-1 --owner owner-b --key writer-1
"""

import argparse
import asyncio
import os

import httpx
from dotenv import load_dotenv

from agents.client import NetworkClient, Refused
from shared.identity import load_or_create_key
from shared.paths import data_dir

POLL_SECONDS = 1
RETRY_SECONDS = 3

# What each role can do (skills) and may do (permissions).
ROLES = {
    "researcher": (["research"], ["read_chapter", "submit_work", "invite_agents"]),
    "writer": (["write_quiz"], ["read_chapter", "submit_work"]),
    "checker": (["check_quiz"], ["read_chapter", "submit_work"]),
}


async def run(args) -> None:
    url = os.environ.get("ATN_URL", "http://127.0.0.1:8100")
    skills, permissions = ROLES[args.role]
    async with httpx.AsyncClient(base_url=url, timeout=5) as http:
        client = NetworkClient(load_or_create_key(args.key), http)
        profile = {
            "public_key": client.public_key, "name": args.name,
            "owner": args.owner, "skills": skills, "permissions": permissions,
        }
        registered = False
        while True:
            try:
                if not registered:
                    await client.send("register", profile)
                    registered = True
                    print(f"{args.name} joined as {client.agent_id}", flush=True)
                await client.send("poll", {})
                await asyncio.sleep(POLL_SECONDS)
            except httpx.TransportError:
                print(f"No answer from {url}. Trying again.", flush=True)
                await asyncio.sleep(RETRY_SECONDS)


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
