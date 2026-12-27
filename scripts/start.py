"""Start the network and its agents, and approve the first trusted ones.

Use scripts\\start.ps1, which also installs what is needed. Ctrl+C stops all.
"""

import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from shared.identity import agent_id_for, load_or_create_key, public_key_text
from shared.paths import data_dir

REPO = Path(__file__).resolve().parent.parent
WAIT_SECONDS = 20

# (role, name, owner, key file, skill the operator approves at the start)
AGENTS = [
    ("researcher", "Researcher-1", "owner-a", "researcher-1", "research"),
    ("writer", "Writer-1", "owner-b", "writer-1", None),
    ("writer", "Writer-2", "owner-c", "writer-2", None),
    ("checker", "Checker-1", "owner-d", "checker-1", "check_quiz"),
]


def create_env_file(folder: Path) -> bool:
    """Create <folder>/.env with a random operator key, unless it exists."""
    text = (REPO / ".env.example").read_text("utf-8")
    text = text.replace(
        "ATN_OPERATOR_KEY=", f"ATN_OPERATOR_KEY={secrets.token_urlsafe(32)}", 1
    )
    folder.mkdir(parents=True, exist_ok=True)
    try:
        # "x" fails if the file exists, so real settings are never replaced.
        with open(folder / ".env", "x", encoding="utf-8") as file:
            file.write(text)
    except FileExistsError:
        return False
    return True


def is_running(http: httpx.Client) -> bool:
    try:
        return http.get("/status").status_code == 200
    except httpx.TransportError:
        return False


def start(*arguments: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-m", *arguments], cwd=REPO)


def wait_until(ready, processes: list, what: str) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while not ready():
        if any(process.poll() is not None for process in processes):
            raise SystemExit(f"A process ended while waiting for {what}. See above.")
        if time.monotonic() > deadline:
            raise SystemExit(f"Waited {WAIT_SECONDS} seconds for {what}. Giving up.")
        time.sleep(0.3)


def approve_first_agents(http: httpx.Client, processes: list) -> None:
    """Approve by ID, not by name, because anyone may register any name."""
    headers = {"X-Operator-Key": os.environ["ATN_OPERATOR_KEY"]}
    for _, name, _, key_file, skill in AGENTS:
        agent_id = agent_id_for(public_key_text(load_or_create_key(key_file)))
        page = f"/agents/{agent_id}"
        wait_until(lambda: http.get(page).status_code == 200, processes, name)
        if skill:
            reply = http.post(f"{page}/approve", headers=headers, json={
                "skill": skill, "reason": "First trusted agent, set up by the operator",
            })
            if reply.status_code != 200:
                raise SystemExit(f"Could not approve {name}: {reply.text}")
            print(f"Approved {name} ({agent_id}) for {skill}")


def main() -> None:
    folder = data_dir()
    if create_env_file(folder):
        print(f"Created {folder / '.env'} with a new operator key")
    load_dotenv(folder / ".env")
    if not os.environ.get("ATN_OPERATOR_KEY", "").strip():
        raise SystemExit(f"Set ATN_OPERATOR_KEY in {folder / '.env'} first.")

    url = f"http://127.0.0.1:{os.environ.get('ATN_PORT', '8100')}"
    os.environ["ATN_URL"] = url  # The agents inherit this.
    processes = []
    with httpx.Client(base_url=url, timeout=5, trust_env=False) as http:
        if is_running(http):
            raise SystemExit(f"The network is already running at {url}.")
        try:
            processes.append(start("network"))
            wait_until(lambda: is_running(http), processes, "the network")
            for role, name, owner, key_file, _ in AGENTS:
                processes.append(start(
                    "agents", "--role", role, "--name", name,
                    "--owner", owner, "--key", key_file,
                ))
            approve_first_agents(http, processes)
            print(f"\nReady at {url}. Press Ctrl+C to stop everything.\n", flush=True)
            while all(process.poll() is None for process in processes):
                time.sleep(1)
            raise SystemExit("A process ended, so everything is being stopped.")
        except KeyboardInterrupt:
            print("Stopping everything.")
        finally:
            for process in reversed(processes):
                process.terminate()
            for process in processes:
                process.wait(timeout=10)


if __name__ == "__main__":
    main()
