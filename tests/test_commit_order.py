"""tests/test_commit_order.py — The database commit happens before the response is sent.

`get_session` commits after its `yield`. By default FastAPI (0.118 and newer) runs that
code after the response, so the browser's next request could miss a card or a setting
that was just saved. `Depends(get_session, scope="function")` commits first.
"""
import pytest
from fastapi.routing import APIRoute

from database.db import get_session
from main import app


def _session_dependencies(dependant):
    for dep in dependant.dependencies:
        if dep.call is get_session:
            yield dep
        yield from _session_dependencies(dep)


def test_every_route_ends_its_session_before_the_response():
    found = [(route.path, dep.scope)
             for route in app.routes if isinstance(route, APIRoute)
             for dep in _session_dependencies(route.dependant)]
    assert found, "no route uses get_session: has the dependency been renamed?"
    late = sorted({path for path, scope in found if scope != "function"})
    assert late == [], 'use Depends(get_session, scope="function") in these routes'


@pytest.mark.asyncio
async def test_session_ends_before_the_response_is_sent(session):
    """Calls the app directly: httpx's ASGITransport would hide the order."""
    events = []

    async def recorded_session():
        yield session
        events.append("session ended")

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        events.append(message["type"])

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
             "scheme": "http", "path": "/api/settings", "raw_path": b"/api/settings", "root_path": "",
             "query_string": b"", "headers": [], "client": ("test", 1), "server": ("test", 80)}

    app.dependency_overrides[get_session] = recorded_session
    try:
        await app(scope, receive, send)
    finally:
        app.dependency_overrides.pop(get_session)

    assert events[0] == "session ended", events
    assert "http.response.start" in events
