"""How an agent talks to the network: signed messages over HTTP."""

import httpx

from shared.envelope import make_envelope
from shared.identity import agent_id_for, public_key_text


class Refused(Exception):
    """The network answered, but said no."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class LostConnection(httpx.TransportError):
    """The server answered, but not in a usable way. Treated like no answer."""


# The only 5xx answers that are a decision, not a problem with the server.
REFUSALS_5XX = ("network_stopped", "not_built")


class NetworkClient:
    def __init__(self, key, http: httpx.AsyncClient):
        self._key = key
        self._http = http
        self.public_key = public_key_text(key)
        self.agent_id = agent_id_for(self.public_key)

    async def send(self, action, body, recipient="network", job_id=None) -> dict:
        """Sign and send one message. Raise Refused if the network says no."""
        envelope = make_envelope(self._key, action, body, recipient, job_id)
        return self._read(await self._http.post("/messages", json=envelope))

    async def get_agent(self, agent_id: str) -> dict:
        """Look up another agent, and check that its key matches its ID."""
        agent = self._read(await self._http.get(f"/agents/{agent_id}"))
        if agent_id_for(agent["public_key"]) != agent_id:
            raise Refused("bad_reply", "The agent's key does not match its ID")
        return agent

    @staticmethod
    def _read(reply: httpx.Response) -> dict:
        """Return the answer, raise Refused, or raise LostConnection."""
        try:
            data = reply.json()
            if reply.is_success and isinstance(data, dict):
                return data
            code, message = data["error"]["code"], data["error"]["message"]
        except (ValueError, KeyError, TypeError):
            raise LostConnection(f"unreadable reply, HTTP {reply.status_code}") from None
        if reply.status_code >= 500 and code not in REFUSALS_5XX:
            raise LostConnection(f"HTTP {reply.status_code} {code}")
        raise Refused(code, message)
