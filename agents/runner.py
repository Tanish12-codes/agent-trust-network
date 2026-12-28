"""One agent's main loop: ask for tasks, do them, drop the ones taken away."""

import asyncio

import httpx

from agents.client import NetworkClient, Refused
from agents.work import Worker
from shared.envelope import read_message, signature_ok
from shared.ranking import explain, rank

RETRY_SECONDS = 3


class AgentRunner:
    def __init__(
        self, client: NetworkClient, profile: dict, worker: Worker | None = None,
        poll_seconds=1, think_seconds=0,
    ):
        self._client = client
        self._profile = profile
        self._worker = worker or Worker()  # Without an LLM, it uses mock mode.
        self._poll_seconds = poll_seconds
        self._think_seconds = think_seconds  # Makes work slow enough to stop.
        self._halted: list[str] = []  # Cancelled work the network is not told of yet.
        self._running: dict[str, asyncio.Task] = {}  # Work in progress, by task ID.
        self._seen: set[str] = set()  # Offers already answered.

    async def run(self) -> None:
        registered = False
        while True:
            try:
                if not registered:
                    registered = await self._register()
                    if not registered:
                        await asyncio.sleep(RETRY_SECONDS)
                        continue
                halted = self._halted[:]
                reply = await self._client.send("poll", {"halted": halted})
                self._halted = self._halted[len(halted):]
                if await self._cancel_missing(reply["tasks"]):
                    continue  # Tell the network at once.
                for task in reply["tasks"]:
                    await self._handle(task)
                await asyncio.sleep(self._poll_seconds)
            except httpx.TransportError as problem:
                self._say_lost(problem)
                await self._cancel_missing([])
                await asyncio.sleep(RETRY_SECONDS)

    async def _register(self) -> bool:
        """Join the network. False means it is stopped, so try again later."""
        try:
            await self._client.send("register", self._profile)
        except Refused as refusal:
            if refusal.code == "network_stopped":
                self._say("is waiting, because the network is stopped")
                return False
            if refusal.code != "agent_paused":  # A paused agent is already known.
                raise
        self._say(f"joined as {self._client.agent_id}")
        return True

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
        try:
            message = await self._read_signed(task, "invitation")
        except Refused:
            return False
        return (message["action"] == "invite"
                and message["recipient"] == self._client.agent_id)

    async def _read_signed(self, task: dict, name: str) -> dict:
        """Read another agent's message from the task, and prove who signed it."""
        envelope = task["input"][name]
        try:
            message = read_message(envelope)
        except (ValueError, KeyError, TypeError):
            raise Refused("bad_message", f"The {name} is not readable") from None
        sender = await self._client.get_agent(message["sender"])
        if (not signature_ok(envelope, sender["public_key"])
                or message["job_id"] != task["job_id"]):
            raise Refused("bad_message", f"The {name} was not signed for this job")
        return message

    async def _work(self, task: dict) -> None:
        steps = {"research": self._research, "invite": self._invite,
                 "write": self._write, "check": self._check}
        try:
            await asyncio.sleep(self._think_seconds)
            await steps[task["kind"]](task)
        except Refused as refusal:
            self._say(f"was refused: {refusal}")
            if task["kind"] == "invite":
                # The Writer may have just gone offline. Choose again next time.
                self._running.pop(task["task_id"], None)
        except httpx.TransportError as problem:
            self._say_lost(problem)
            # If the task is still open, the next poll starts it again.
            self._running.pop(task["task_id"], None)
        except Exception as error:  # Say so, instead of failing in silence.
            self._say(f"could not finish: {type(error).__name__}: {error}")

    async def _research(self, task: dict) -> None:
        await self._submit(task, *await self._worker.find_facts(
            task["input"]["chapter"], task["input"]["question_count"]))

    async def _write(self, task: dict) -> None:
        message = await self._read_signed(task, "facts_message")
        await self._submit(task, *await self._worker.write_quiz(
            task["input"]["chapter"], message["body"]["result"]["facts"],
            task["input"]["question_count"]))

    async def _check(self, task: dict) -> None:
        message = await self._read_signed(task, "quiz_message")
        await self._submit(task, *await self._worker.check_quiz(
            task["input"]["chapter"], message["body"]["result"]))

    async def _submit(self, task: dict, result: dict, mode: str, why: str) -> None:
        """Hand in finished work. If the reply is lost, send the same work again:
        the network accepts a repeat, and polling cancels this if the task ends."""
        body = {"task_id": task["task_id"], "result": result, "mode": mode, "why": why}
        while True:
            try:
                reply = await self._client.send("submit", body, job_id=task["job_id"])
                break
            except httpx.TransportError as problem:
                self._say_lost(problem)
                await asyncio.sleep(RETRY_SECONDS)
        self._say(f"finished a {task['kind']} task in {mode} mode:"
                  f" {reply['outcome']}. {why}")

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

    async def _cancel_missing(self, tasks: list[dict]) -> bool:
        """Stop work on any task the network no longer lists. True if any was."""
        listed = {task["task_id"] for task in tasks}
        stopped = False
        for task_id in [one for one in self._running if one not in listed]:
            work = self._running.pop(task_id)
            if work.done():
                continue
            work.cancel()
            await asyncio.wait([work])  # Only report work that has really ended.
            self._halted.append(task_id)
            self._say(f"stopped working on {task_id}")
            stopped = True
        return stopped

    def _say_lost(self, problem: Exception) -> None:
        self._say("lost the network, trying again:"
                  f" {str(problem) or type(problem).__name__}")

    def _say(self, text: str) -> None:
        print(f"{self._profile['name']} {text}", flush=True)
