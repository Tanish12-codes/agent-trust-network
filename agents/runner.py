"""One agent's main loop: ask for tasks, do them, drop the ones taken away."""

import asyncio

import httpx

from agents.client import NetworkClient, Refused
from agents.mock import find_facts
from shared.envelope import read_message, signature_ok
from shared.ranking import explain, rank

POLL_SECONDS = 1
RETRY_SECONDS = 3


class AgentRunner:
    def __init__(self, client: NetworkClient, profile: dict):
        self._client = client
        self._profile = profile
        self._running: dict[str, asyncio.Task] = {}  # Work in progress, by task ID.
        self._seen: set[str] = set()  # Offers already answered.

    async def run(self) -> None:
        registered = False
        while True:
            try:
                if not registered:
                    await self._client.send("register", self._profile)
                    registered = True
                    self._say(f"joined as {self._client.agent_id}")
                reply = await self._client.send("poll", {})
                self._cancel_missing(reply["tasks"])
                for task in reply["tasks"]:
                    await self._handle(task)
                await asyncio.sleep(POLL_SECONDS)
            except httpx.TransportError:
                self._say("no answer from the network, trying again")
                self._cancel_missing([])
                await asyncio.sleep(RETRY_SECONDS)

    async def _handle(self, task: dict) -> None:
        if task["state"] == "offered" and task["task_id"] not in self._seen:
            await self._answer_offer(task)
            self._seen.add(task["task_id"])  # Only after the answer got through.
        elif task["state"] == "accepted" and task["task_id"] not in self._running:
            # A separate asyncio task, so polling goes on and can cancel it.
            self._running[task["task_id"]] = asyncio.create_task(self._work(task))

    async def _answer_offer(self, task: dict) -> None:
        body = {"task_id": task["task_id"]}
        try:
            if task["kind"] == "write" and not await self._invitation_ok(task):
                body["reason"] = "The invitation's signature could not be confirmed"
                await self._client.send("decline", body, job_id=task["job_id"])
                self._say("declined an invitation it could not confirm")
                return
            await self._client.send("accept", body, job_id=task["job_id"])
            self._say(f"accepted a {task['kind']} task")
        except Refused as refusal:
            self._say(f"was refused: {refusal}")

    async def _invitation_ok(self, task: dict) -> bool:
        """Check the Researcher's signature here, without trusting the server."""
        envelope = task["input"]["invitation"]
        try:
            message = read_message(envelope)
        except (ValueError, KeyError, TypeError):
            return False
        sender = await self._client.get_agent(message["sender"])
        return (
            signature_ok(envelope, sender["public_key"])
            and message["action"] == "invite"
            and message["recipient"] == self._client.agent_id
            and message["job_id"] == task["job_id"]
        )

    async def _work(self, task: dict) -> None:
        try:
            if task["kind"] == "research":
                await self._research(task)
            elif task["kind"] == "invite":
                await self._invite(task)
            # Writing and checking arrive in build step 3.
        except Refused as refusal:
            self._say(f"was refused: {refusal}")
            if task["kind"] == "invite":
                # The Writer may have just gone offline. Choose again next time.
                self._running.pop(task["task_id"], None)
        except httpx.TransportError:
            self._say("lost the network and dropped its work")

    async def _research(self, task: dict) -> None:
        facts = find_facts(task["input"]["chapter"])
        reply = await self._client.send("submit", {
            "task_id": task["task_id"], "result": {"facts": facts}, "mode": "mock",
            "why": f"Took {len(facts)} facts from the chapter, each with its sentence",
        }, job_id=task["job_id"])
        self._say(f"sent {len(facts)} facts: {reply['outcome']}")

    async def _invite(self, task: dict) -> None:
        """Choose a Writer with the ranking rule, then sign an invitation."""
        job_id = task["job_id"]
        ranked = rank(task["input"]["candidates"], "write_quiz", job_id)
        if not ranked:
            raise Refused("agent_not_eligible", "No Writer is online right now")
        reason = explain(ranked, "write_quiz", job_id)
        await self._client.send(
            "invite", {"task_id": task["task_id"], "reason": reason},
            recipient=ranked[0]["agent_id"], job_id=job_id,
        )
        self._say(f"invited {ranked[0]['name']}. {reason}")

    def _cancel_missing(self, tasks: list[dict]) -> None:
        """Stop work on any task the network no longer lists."""
        listed = {task["task_id"] for task in tasks}
        for task_id in list(self._running):
            if task_id not in listed:
                work = self._running.pop(task_id)
                if not work.done():
                    work.cancel()
                    self._say(f"cancelled {task_id}")

    def _say(self, text: str) -> None:
        print(f"{self._profile['name']} {text}", flush=True)
