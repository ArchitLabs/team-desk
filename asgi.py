"""Team Desk inside a bigger web app, under /team-desk.

    uv run uvicorn asgi:app

The app answers at http://127.0.0.1:8000/ and Team Desk
at http://127.0.0.1:8000/team-desk/mcp: the mount is the
prefix (the SDK has no mount_path option any more).
"""
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount, Route

from server import LOCAL, mcp


async def home(request) -> PlainTextResponse:
    """The bigger app's own page."""
    return PlainTextResponse(
        "The team's app. Team Desk is at /team-desk/mcp\n")


@asynccontextmanager
async def lifespan(app: Starlette):
    # A mounted app's own lifespan never runs, so the
    # app on top starts Team Desk's session manager
    async with mcp.session_manager.run():
        yield


app = Starlette(
    routes=[
        Route("/", home),   # before the mount
        Mount("/team-desk", app=mcp.streamable_http_app(
            transport_security=LOCAL)),
    ],
    lifespan=lifespan,
)
