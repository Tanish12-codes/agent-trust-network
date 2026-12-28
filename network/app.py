"""The HTTP API. Each route is thin and hands over to another module."""

import asyncio
import hmac
import logging
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from network import control, jobs, registry, reviews, trust
from network.config import Settings
from network.database import create_tables, reading, transaction
from network.errors import ApiError
from network.events import list_events, verify_chain
from network.messages import handle_message

MAX_MESSAGE_BYTES = 64 * 1024
WEB_FOLDER = Path(__file__).resolve().parent.parent / "web"


Text = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


class NewJob(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: Text
    question_count: int = Field(ge=1, le=10)
    chapter: str | None = Field(default=None, max_length=20_000)


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: Text


class Approval(Reason):
    skill: str


class ResumeNetwork(Reason):
    stop_id: int


class ResumeAgent(Reason):
    pause_id: int


def create_app(settings: Settings) -> FastAPI:
    create_tables(settings.database)

    @asynccontextmanager
    async def lifespan(_):
        ticking = asyncio.create_task(_keep_ticking(settings))
        yield
        ticking.cancel()

    app = FastAPI(title="Agent Trust Network", lifespan=lifespan)
    _add_error_handlers(app)

    def operator_only(x_operator_key: Annotated[str, Header()] = ""):
        # compare_digest takes the same time wherever the first difference is.
        if not hmac.compare_digest(x_operator_key.encode(), settings.operator_key.encode()):
            raise ApiError("bad_operator_key", "The operator key is missing or wrong")

    @app.post("/messages")
    async def receive_message(request: Request):
        raw = await _read_limited(request)
        # Database work runs in a thread so it does not block other requests.
        return await run_in_threadpool(handle_message, settings, raw)

    @app.get("/status")
    def status():
        with reading(settings.database) as db:
            agents = db.execute("SELECT COUNT(*) FROM agents").fetchone()[0]
            stop_id = control.find_stop_id(db)
            active = [j for j in jobs.list_jobs(db) if j["state"] in jobs.ACTIVE_STATES]
        return {
            "network_status": "running" if stop_id is None else "stopped",
            "stop_id": stop_id,
            "time": int(time.time()),
            "agents": agents,
            "active_jobs": len(active),
        }

    @app.get("/agents")
    def agents(skill: str | None = None):
        with reading(settings.database) as db:
            found = registry.list_agents(db, skill)
        return {
            "agents": [registry.public_view(a, settings.online_seconds) for a in found]
        }

    @app.get("/agents/{agent_id}")
    def agent(agent_id: str):
        with reading(settings.database) as db:
            found = registry.find_agent(db, agent_id)
            changes = trust.history(db, agent_id)
            given = reviews.reviews_of(db, agent_id)
        if found is None:
            raise ApiError("not_found", "No agent has this ID")
        return {
            **registry.public_view(found, settings.online_seconds),
            "trust_history": changes,
            "reviews": given,
        }

    @app.post("/agents/{agent_id}/approve", dependencies=[Depends(operator_only)])
    def approve_agent(agent_id: str, approval: Approval):
        with transaction(settings.database) as db:
            found = trust.approve(db, agent_id, approval.skill, approval.reason)
        return registry.public_view(found, settings.online_seconds)

    @app.post("/agents/{agent_id}/pause", dependencies=[Depends(operator_only)])
    def pause_agent(agent_id: str, request: Reason):
        with transaction(settings.database) as db:
            found = control.pause_agent(db, settings, agent_id, request.reason)
        return registry.public_view(found, settings.online_seconds)

    @app.post("/agents/{agent_id}/resume", dependencies=[Depends(operator_only)])
    def resume_agent(agent_id: str, request: ResumeAgent):
        with transaction(settings.database) as db:
            found = control.resume_agent(db, agent_id, request.pause_id, request.reason)
        return registry.public_view(found, settings.online_seconds)

    @app.post("/control/stop", dependencies=[Depends(operator_only)])
    def stop(request: Reason):
        with transaction(settings.database) as db:
            return control.stop_network(db, request.reason)

    @app.post("/control/resume", dependencies=[Depends(operator_only)])
    def resume(request: ResumeNetwork):
        with transaction(settings.database) as db:
            return control.resume_network(db, request.stop_id, request.reason)

    @app.post("/jobs", status_code=201, dependencies=[Depends(operator_only)])
    def new_job(job: NewJob):
        with transaction(settings.database) as db:
            control.require_running(db)
            return jobs.public_view(jobs.create_job(
                db, settings, job.title, job.question_count, job.chapter))

    @app.get("/jobs")
    def all_jobs():
        with reading(settings.database) as db:
            return {"jobs": [jobs.public_view(job) for job in jobs.list_jobs(db)]}

    @app.get("/jobs/{job_id}")
    def one_job(job_id: str):
        with reading(settings.database) as db:
            return jobs.public_view(jobs.find_job(db, job_id))

    @app.get("/events")
    def events(
        after: Annotated[int, Query(ge=0, lt=2**63)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 200,
        job_id: str | None = None,
        agent_id: str | None = None,
    ):
        with reading(settings.database) as db:
            return {"events": list_events(db, after, limit, job_id, agent_id)}

    @app.get("/events/verify")
    def verify_events():
        with reading(settings.database) as db:
            return verify_chain(db)

    # Last, because a mount at "/" catches every path the routes above did not.
    if WEB_FOLDER.is_dir():
        app.mount("/", StaticFiles(directory=WEB_FOLDER, html=True))
    return app


async def _keep_ticking(settings: Settings) -> None:
    while True:
        try:
            await run_in_threadpool(jobs.tick, settings)
        except Exception:  # One bad moment must not stop every later tick.
            logging.exception("The job timer hit a problem and will try again")
        await asyncio.sleep(1)


async def _read_limited(request: Request) -> bytes:
    """Stop reading as soon as a message is too big, whatever its headers say."""
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_MESSAGE_BYTES:
            raise ApiError("too_large", "A message may be at most 64 KB")
    return raw


def _add_error_handlers(app: FastAPI) -> None:
    def reply(error: ApiError, status: int | None = None) -> JSONResponse:
        return JSONResponse(error.as_dict(), status_code=status or error.status)

    @app.exception_handler(ApiError)
    async def refused(_, error: ApiError):
        return reply(error)

    @app.exception_handler(RequestValidationError)
    async def bad_input(_, error: RequestValidationError):
        return reply(ApiError("malformed", "The request has missing or wrong values"))

    @app.exception_handler(sqlite3.OperationalError)
    async def database_problem(_, error: sqlite3.OperationalError):
        if "database is locked" in str(error):
            return reply(ApiError("server_busy", "The database is busy. Try again"))
        raise error  # Anything else is a real fault, so it stays a 500.

    @app.exception_handler(HTTPException)
    async def http_error(_, error: HTTPException):
        code = "not_found" if error.status_code == 404 else "malformed"
        return reply(ApiError(code, str(error.detail)), error.status_code)
