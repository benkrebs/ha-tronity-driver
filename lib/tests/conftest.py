"""Shared fixtures for the library tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_json(name: str) -> Any:
    """Load a JSON fixture."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    """Load a text fixture."""
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def charges_payload() -> Any:
    """Paginated /v1/charges response."""
    return load_json("charges.json")


@pytest.fixture
def cards_payload() -> Any:
    """/v1/cards response."""
    return load_json("cards.json")


@pytest.fixture
def vehicles_payload() -> Any:
    """/v1/vehicles response."""
    return load_json("vehicles.json")


@pytest.fixture(name="load_json")
def load_json_fixture() -> Any:
    """Return the JSON fixture loader."""
    return load_json


@pytest.fixture(name="load_text")
def load_text_fixture() -> Any:
    """Return the text fixture loader."""
    return load_text


# --------------------------------------------------------------------------- fake portal

from collections.abc import AsyncIterator, Callable  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402


@dataclass
class Recorded:
    """A request the fake portal received."""

    method: str
    path: str
    query: dict[str, str]
    headers: dict[str, str]
    body: str
    form: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        """Decoded JSON body."""
        return json.loads(self.body) if self.body else None


Responder = Callable[[Recorded], web.StreamResponse]


class FakePortal:
    """Minimal stand-in for API + identity provider, served by a real aiohttp server."""

    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], list[Responder]] = {}
        self.requests: list[Recorded] = []
        self.url = ""

    def add(self, method: str, path: str, *responders: Responder) -> None:
        """Queue responders; the last one is repeated."""
        self.routes.setdefault((method, path), []).extend(responders)

    def calls(self, method: str, path: str) -> list[Recorded]:
        """Requests received for a route."""
        return [r for r in self.requests if r.method == method and r.path == path]

    async def handle(self, request: web.Request) -> web.StreamResponse:
        body = await request.text()
        recorded = Recorded(
            method=request.method,
            path=request.path,
            query=dict(request.query),
            headers=dict(request.headers),
            body=body,
        )
        if request.content_type == "application/x-www-form-urlencoded":
            recorded.form = {k: str(v) for k, v in (await request.post()).items()}
        self.requests.append(recorded)
        queue = self.routes.get((request.method, request.path))
        if not queue:
            return web.Response(status=404, text="no route")
        responder = queue.pop(0) if len(queue) > 1 else queue[0]
        return responder(recorded)

    def mock_login(
        self,
        login_page: str,
        *,
        sid: str = "SID1",
        post: Responder | None = None,
    ) -> None:
        """Register the complete happy-path login flow."""
        self.add(
            "POST",
            "/auth/login",
            lambda r: web.json_response(
                {"url": f"{self.url}/idp/login?state=STATE&client_id=CLIENT"}, status=201
            ),
        )
        page = login_page.replace('action="/login?', 'action="/idp/login?')
        self.add("GET", "/idp/login", lambda r: web.Response(text=page, content_type="text/html"))
        self.add(
            "POST",
            "/idp/login",
            post
            or (
                lambda r: web.Response(
                    status=302,
                    headers={"Location": "https://lim.tronity.io/auth/callback?code=CODE&state=STATE"},
                )
            ),
        )

        def finalize(r: Recorded) -> web.StreamResponse:
            response = web.json_response({"expiresAt": 1}, status=201)
            response.set_cookie("sid", sid, httponly=True)
            return response

        self.add("POST", "/auth/finalize", finalize)


@pytest.fixture
async def portal() -> AsyncIterator[FakePortal]:
    """Running fake portal."""
    fake = FakePortal()
    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", fake.handle)
    server = TestServer(app)
    await server.start_server()
    fake.url = str(server.make_url("")).rstrip("/")
    try:
        yield fake
    finally:
        await server.close()
