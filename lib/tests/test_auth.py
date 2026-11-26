"""Authentication flow against a fake portal."""

from __future__ import annotations

import aiohttp
import pytest
from aiohttp import web

from tronity_driver import (
    TronityApiError,
    TronityAuth,
    TronityAuthError,
    TronityConnectionError,
    TronityLoginFlowError,
    TronityMfaRequiredError,
    derive_api_url,
    normalize_portal_url,
)


def test_urls():
    assert derive_api_url("https://lim.tronity.io") == "https://api-lim.tronity.io"
    assert derive_api_url("lim.tronity.io/dashboard") == "https://api-lim.tronity.io"
    assert derive_api_url("https://api-lim.tronity.io") == "https://api-lim.tronity.io"
    assert normalize_portal_url("lim.tronity.io/x") == "https://lim.tronity.io"
    with pytest.raises(ValueError, match="invalid portal URL"):
        derive_api_url("https://")


def _auth(session: aiohttp.ClientSession, portal, **kwargs) -> TronityAuth:
    return TronityAuth(session, "a@b.c", kwargs.pop("password", "pw"), api_url=portal.url, **kwargs)


async def test_login_success(portal, load_text):
    portal.mock_login(load_text("idp_login.html"))
    changes: list[str | None] = []
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, on_sid_change=changes.append)
        await auth.login()
    assert auth.sid == "SID1"
    assert changes == ["SID1"]
    form = portal.calls("POST", "/idp/login")[0].form
    assert form == {"csrf": "CSRF_TOKEN", "cognitoAsfData": "", "username": "a@b.c", "password": "pw"}
    finalize = portal.calls("POST", "/auth/finalize")[0]
    assert finalize.json() == {"code": "CODE", "state": "STATE"}
    assert finalize.query == {"lang": "de"}


async def test_login_wrong_password(portal, load_text):
    error_page = load_text("idp_login_error.html")
    portal.mock_login(
        load_text("idp_login.html"),
        post=lambda r: web.Response(status=400, text=error_page, content_type="text/html"),
    )
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, password="bad")
        with pytest.raises(TronityAuthError, match="falsches Passwort"):
            await auth.login()
    assert auth.sid is None


async def test_login_mfa(portal, load_text):
    mfa = load_text("idp_mfa.html")
    portal.mock_login(
        load_text("idp_login.html"),
        post=lambda r: web.Response(text=mfa, content_type="text/html"),
    )
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityMfaRequiredError):
            await _auth(session, portal).login()


async def test_login_mfa_after_redirect(portal, load_text):
    mfa = load_text("idp_mfa.html")
    portal.mock_login(
        load_text("idp_login.html"),
        post=lambda r: web.Response(status=302, headers={"Location": "/idp/mfa?state=STATE"}),
    )
    portal.add("GET", "/idp/mfa", lambda r: web.Response(text=mfa, content_type="text/html"))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityMfaRequiredError):
            await _auth(session, portal).login()


async def test_login_error_redirect(portal, load_text):
    portal.mock_login(
        load_text("idp_login.html"),
        post=lambda r: web.Response(
            status=302,
            headers={"Location": "https://lim.tronity.io/auth/callback?error=access_denied"},
        ),
    )
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityAuthError, match="access_denied"):
            await _auth(session, portal).login()


async def test_login_flow_changed(portal):
    portal.mock_login("<html><body>maintenance</body></html>")
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityLoginFlowError):
            await _auth(session, portal).login()


async def test_login_without_url(portal):
    portal.add("POST", "/auth/login", lambda r: web.json_response({"nope": 1}, status=201))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityLoginFlowError):
            await _auth(session, portal).login()


async def test_login_server_error(portal):
    portal.add("POST", "/auth/login", lambda r: web.Response(status=503))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityConnectionError):
            await _auth(session, portal).login()


async def test_finalize_without_cookie(portal, load_text):
    portal.mock_login(load_text("idp_login.html"))
    portal.routes[("POST", "/auth/finalize")] = [lambda r: web.json_response({}, status=201)]
    async with aiohttp.ClientSession() as session:
        with pytest.raises(TronityLoginFlowError):
            await _auth(session, portal).login()


async def test_request_uses_cookie_and_refreshes(portal):
    def refreshed(r):
        response = web.json_response({"expiresAt": 2}, status=201)
        response.set_cookie("sid", "NEW")
        return response

    portal.add(
        "GET",
        "/v1/users/me",
        lambda r: web.Response(status=401),
        lambda r: web.json_response({"id": "u1"}),
    )
    portal.add("POST", "/auth/refresh", refreshed)
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, sid="OLD")
        assert await auth.request("GET", "/v1/users/me") == {"id": "u1"}
    calls = portal.calls("GET", "/v1/users/me")
    assert calls[0].headers["Cookie"] == "sid=OLD"
    assert calls[1].headers["Cookie"] == "sid=NEW"
    assert auth.sid == "NEW"


async def test_request_relogins_when_refresh_fails(portal, load_text):
    portal.add(
        "GET",
        "/v1/vehicles",
        lambda r: web.Response(status=401),
        lambda r: web.json_response({"data": []}),
    )
    portal.add("POST", "/auth/refresh", lambda r: web.Response(status=401))
    portal.mock_login(load_text("idp_login.html"), sid="FRESH")
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, sid="OLD")
        assert await auth.request("GET", "/v1/vehicles") == {"data": []}
    assert auth.sid == "FRESH"


async def test_request_logs_in_without_session(portal, load_text):
    portal.mock_login(load_text("idp_login.html"))
    portal.add("GET", "/v1/drivers", lambda r: web.json_response({"id": "d"}))
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal)
        assert await auth.request("GET", "/v1/drivers") == {"id": "d"}
        assert portal.calls("GET", "/v1/drivers")[0].headers["Cookie"] == "sid=SID1"


async def test_request_errors(portal):
    portal.add(
        "GET",
        "/v1/x",
        lambda r: web.Response(status=404, text="nope"),
        lambda r: web.Response(status=500),
        lambda r: web.Response(text="not json"),
        lambda r: web.Response(text=""),
        lambda r: web.Response(status=401),
    )
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, sid="S")
        with pytest.raises(TronityApiError) as err:
            await auth.request("GET", "/v1/x")
        assert err.value.status == 404
        with pytest.raises(TronityConnectionError):
            await auth.request("GET", "/v1/x")
        with pytest.raises(TronityApiError):
            await auth.request("GET", "/v1/x")
        assert await auth.request("GET", "/v1/x") is None
        with pytest.raises(TronityAuthError):
            await auth.request("GET", "/v1/x", relogin=False)
        with pytest.raises(TronityAuthError):
            await _auth(session, portal).request("GET", "/v1/x", relogin=False)


async def test_connection_error():
    async with aiohttp.ClientSession() as session:
        auth = TronityAuth(session, "a@b.c", "pw", api_url="http://127.0.0.1:9", sid="S")
        with pytest.raises(TronityConnectionError):
            await auth.request("GET", "/v1/x")


async def test_logout(portal):
    portal.add("POST", "/v1/users/logout", lambda r: web.json_response({"url": "x"}, status=201))
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, sid="S")
        await auth.logout()
        assert auth.sid is None
        await auth.logout()  # no-op without session
    assert portal.calls("POST", "/v1/users/logout")[0].json() == {"deviceId": "web"}


async def test_concurrent_requests_log_in_once(portal, load_text):
    import asyncio

    portal.mock_login(load_text("idp_login.html"))
    portal.add("GET", "/v1/drivers", lambda r: web.json_response({"id": "d"}))
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal)
        await asyncio.gather(*(auth.request("GET", "/v1/drivers") for _ in range(3)))
        await auth.close()
    assert len(portal.calls("POST", "/auth/finalize")) == 1


async def test_shared_session_never_stores_the_sid(portal):
    def refreshed(r):
        response = web.json_response({"expiresAt": 2}, status=201)
        response.set_cookie("sid", "NEW")
        return response

    portal.add("GET", "/v1/users/me", lambda r: web.Response(status=401), lambda r: web.json_response({}))
    portal.add("POST", "/auth/refresh", refreshed)
    async with aiohttp.ClientSession() as session:
        auth = _auth(session, portal, sid="OLD")
        await auth.request("GET", "/v1/users/me")
        assert len(session.cookie_jar) == 0
        await auth.close()
        await auth.close()  # idempotent
    assert portal.calls("GET", "/v1/users/me")[1].headers["Cookie"] == "sid=NEW"
