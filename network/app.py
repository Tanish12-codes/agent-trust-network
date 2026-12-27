"""The HTTP API. Each route is thin and hands over to another module."""

import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from network import registry
from network.config import Settings
from network.database import create_tables, reading
from network.errors import ApiError
from network.messages import handle_message

MAX_MESSAGE_BYTES = 64 * 1024
WEB_FOLDER = Path(__file__).resolve().parent.parent / "web"


def create_app(settings: Settings) -> FastAPI:
    create_tables(settings.database)
    app = FastAPI(title="Agent Trust Network")
    _add_error_handlers(app)

    @app.post("/messages")
    async def receive_message(request: Request):
        raw = await _read_limited(request)
        # Database work runs in a thread so it does not block other requests.
        return await run_in_threadpool(handle_message, settings, raw)

    @app.get("/status")
    def status():
        with reading(settings.database) as db:
            agents = db.execute("SELECT COUNT(*) FROM agents").fetchone()[0]
        return {
            "network_status": "running",  # Stopping arrives in build step 5.
            "time": int(time.time()),
            "agents": agents,
            "active_jobs": 0,  # Jobs arrive in build step 3.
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
        if found is None:
            raise ApiError("not_found", "No agent has this ID")
        return {
            **registry.public_view(found, settings.online_seconds),
            "trust_history": [],  # Trust and reviews arrive in build step 4.
            "reviews": [],
        }

    # Last, because a mount at "/" catches every path the routes above did not.
    if WEB_FOLDER.is_dir():
        app.mount("/", StaticFiles(directory=WEB_FOLDER, html=True))
    return app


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

    @app.exception_handler(HTTPException)
    async def http_error(_, error: HTTPException):
        code = "not_found" if error.status_code == 404 else "malformed"
        return reply(ApiError(code, str(error.detail)), error.status_code)
