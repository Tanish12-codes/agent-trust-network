"""Pausing one agent, and stopping everything. See CONTRACT.md, section 9.

Both are stored in the database, so they survive a restart. Every stop and
pause has an ID, which is the number of its log event. A resume must name it,
so an old resume sent again cannot undo a newer stop.
"""

from network import jobs, registry
from network.config import Settings
from network.errors import ApiError
from network.events import add_event


def find_stop_id(db) -> int | None:
    """Return the ID of the current stop, or None if the network is running."""
    return db.execute("SELECT stop_id FROM network_state").fetchone()[0]


def require_running(db) -> None:
    if find_stop_id(db) is not None:
        raise ApiError("network_stopped", "The operator has stopped the network")


def stop_network(db, reason: str) -> dict:
    """End every active job for good. Stopping twice changes nothing."""
    stop_id = find_stop_id(db)
    stopped = 0
    if stop_id is None:
        stop_id = add_event(db, "network_stopped", "The operator stopped everything",
                            reason, actor="operator")
        db.execute("UPDATE network_state SET stop_id = ?", (stop_id,))
        stopped = jobs.stop_all(db)
    return {"network_status": "stopped", "stop_id": stop_id, "jobs_stopped": stopped}


def resume_network(db, stop_id: int, reason: str) -> dict:
    current = find_stop_id(db)
    if current is not None:
        if stop_id != current:
            raise ApiError("stale_resume", "This resume is for an older stop")
        db.execute("UPDATE network_state SET stop_id = NULL")
        add_event(db, "network_resumed", "The operator resumed the network", reason,
                  actor="operator", data={"stop_id": stop_id})
    return {"network_status": "running"}


def pause_agent(db, settings: Settings, agent_id: str, reason: str) -> dict:
    """Take an agent's tasks away and give it no more. Its trust stays the same."""
    agent = _find(db, agent_id)
    if agent["pause_id"] is None:
        pause_id = add_event(
            db, "agent_paused", f"The operator paused {agent['name']}", reason,
            actor="operator", subject=agent_id,
        )
        db.execute("UPDATE agents SET status = 'paused', pause_id = ? WHERE agent_id = ?",
                   (pause_id, agent_id))
        jobs.release_tasks_of(db, settings, agent_id)
    return _find(db, agent_id)


def resume_agent(db, agent_id: str, pause_id: int, reason: str) -> dict:
    agent = _find(db, agent_id)
    if agent["pause_id"] is not None:
        if pause_id != agent["pause_id"]:
            raise ApiError("stale_resume", "This resume is for an older pause")
        db.execute(
            "UPDATE agents SET status = 'active', pause_id = NULL WHERE agent_id = ?",
            (agent_id,),
        )
        add_event(db, "agent_resumed", f"The operator resumed {agent['name']}", reason,
                  actor="operator", subject=agent_id, data={"pause_id": pause_id})
    return _find(db, agent_id)


def _find(db, agent_id: str) -> dict:
    agent = registry.find_agent(db, agent_id)
    if agent is None:
        raise ApiError("not_found", "No agent has this ID")
    return agent
