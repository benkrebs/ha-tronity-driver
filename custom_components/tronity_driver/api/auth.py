"""Authentication against the TRONITY Driver portal.

The portal uses AWS Cognito managed login with a server-side PKCE flow::

    POST {api}/auth/login                → {"url": <cognito login page>}
    GET  <cognito login page>            → HTML form (csrf)
    POST <form action>                   → 302 {portal}/auth/callback?code=…&state=…
    POST {api}/auth/finalize {code,state} → Set-Cookie: sid=… (valid ~3 days)

API requests send the ``sid`` cookie explicitly, so the caller's ``ClientSession`` (e.g. the shared
Home Assistant session) never stores it.
"""

from __future__ import annotations

import asyncio
import html
import json as jsonlib
import logging
import re
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

import aiohttp

from .const import DEFAULT_PORTAL_URL, USER_AGENT
from .exceptions import (
    TronityApiError,
    TronityAuthError,
    TronityConnectionError,
    TronityLoginFlowError,
    TronityMfaRequiredError,
)

_LOGGER = logging.getLogger(__name__)

_FORM_RE = re.compile(r"<form\b[^>]*\bid=\"primary-form\"[^>]*>(.*?)</form>", re.S | re.I)
_FORM_ACTION_RE = re.compile(r"<form\b[^>]*\baction=\"([^\"]+)\"[^>]*\bid=\"primary-form\"", re.I)
_FORM_ACTION_ALT_RE = re.compile(r"<form\b[^>]*\bid=\"primary-form\"[^>]*\baction=\"([^\"]+)\"", re.I)
_INPUT_RE = re.compile(r"<input\b[^>]*>", re.I)
_ATTR_RE = re.compile(r"([\w:-]+)=\"([^\"]*)\"")
_ERROR_RE = re.compile(r"id=\"form-error-[^\"]*\"[^>]*>([^<]+)<", re.I)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


def derive_api_url(portal_url: str) -> str:
    """Return the API base URL the portal SPA talks to (``lim.tronity.io`` → ``api-lim.tronity.io``)."""
    parsed = urlparse(portal_url if "://" in portal_url else f"https://{portal_url}")
    host = parsed.hostname or ""
    if not host:
        raise ValueError(f"invalid portal URL: {portal_url}")
    if host.startswith("api-"):
        return f"https://{host}"
    return f"https://api-{host}"


def normalize_portal_url(portal_url: str) -> str:
    """Return ``https://host`` for a portal URL given with or without scheme/path."""
    parsed = urlparse(portal_url if "://" in portal_url else f"https://{portal_url}")
    if not parsed.hostname:
        raise ValueError(f"invalid portal URL: {portal_url}")
    return f"https://{parsed.hostname}"


def _parse_form(page: str) -> tuple[str, dict[str, str], set[str]] | None:
    """Return (action, hidden fields, visible field names) of the Cognito login form."""
    form = _FORM_RE.search(page)
    action = _FORM_ACTION_RE.search(page) or _FORM_ACTION_ALT_RE.search(page)
    if not form or not action:
        return None
    hidden: dict[str, str] = {}
    visible: set[str] = set()
    for tag in _INPUT_RE.findall(form.group(1)):
        attrs = {k.lower(): html.unescape(v) for k, v in _ATTR_RE.findall(tag)}
        name = attrs.get("name")
        if not name:
            continue
        if attrs.get("type", "text").lower() == "hidden":
            hidden[name] = attrs.get("value", "")
        else:
            visible.add(name)
    return html.unescape(action.group(1)), hidden, visible


class TronityAuth:
    """Holds the portal session and performs authenticated requests."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        portal_url: str = DEFAULT_PORTAL_URL,
        api_url: str | None = None,
        *,
        sid: str | None = None,
        language: str = "de",
        on_sid_change: Callable[[str | None], None] | None = None,
    ) -> None:
        """Initialize. ``sid`` restores a previously stored session."""
        self._session = session
        self._api: aiohttp.ClientSession | None = None
        self._email = email
        self._password = password
        self.portal_url = normalize_portal_url(portal_url)
        self.api_url = (api_url or derive_api_url(self.portal_url)).rstrip("/")
        self._sid = sid
        self._language = language
        self._on_sid_change = on_sid_change
        self._lock = asyncio.Lock()

    @property
    def sid(self) -> str | None:
        """Current session cookie (persist it to avoid new logins)."""
        return self._sid

    def _set_sid(self, sid: str | None) -> None:
        if sid != self._sid:
            self._sid = sid
            if self._on_sid_change:
                self._on_sid_change(sid)

    def _headers(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Accept-Language": self._language,
            "User-Agent": USER_AGENT,
            "Origin": self.portal_url,
            "Referer": f"{self.portal_url}/",
        }
        if self._sid:
            headers["Cookie"] = f"sid={self._sid}"
        if extra:
            headers.update(extra)
        return headers

    # ------------------------------------------------------------------ login

    def _api_session(self) -> aiohttp.ClientSession:
        """Session for API calls: shares the caller's connector but never stores cookies.

        The caller's session may be shared (e.g. by Home Assistant); its cookie jar must neither keep
        our ``sid`` nor send a stale one alongside the explicit ``Cookie`` header.
        """
        if self._api is None or self._api.closed:
            self._api = aiohttp.ClientSession(
                connector=self._session.connector,
                connector_owner=False,
                cookie_jar=aiohttp.DummyCookieJar(),
            )
        return self._api

    async def close(self) -> None:
        """Release the internal API session (the shared connector stays open)."""
        if self._api is not None and not self._api.closed:
            await self._api.close()
        self._api = None

    async def login(self) -> None:
        """Run the complete login flow and store a new ``sid``."""
        async with self._lock:
            await self._login()

    async def _ensure_login(self) -> None:
        """Log in once, even if several requests start without a session."""
        async with self._lock:
            if self._sid is None:
                await self._login()

    async def _login(self) -> None:
        _LOGGER.debug("Logging in to %s", self.portal_url)
        jar = aiohttp.CookieJar()
        try:
            async with aiohttp.ClientSession(
                connector=self._session.connector,
                connector_owner=False,
                cookie_jar=jar,
                timeout=REQUEST_TIMEOUT,
                headers={"User-Agent": USER_AGENT, "Accept-Language": self._language},
            ) as idp:
                login_url = await self._start_login(idp)
                code, state = await self._submit_credentials(idp, login_url)
                sid = await self._finalize(idp, code, state)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise TronityConnectionError(f"login failed: {err}") from err
        self._set_sid(sid)

    async def _start_login(self, idp: aiohttp.ClientSession) -> str:
        async with idp.post(
            f"{self.api_url}/auth/login",
            json={"lang": self._language},
            headers={"Accept": "application/json", "Origin": self.portal_url},
        ) as resp:
            if resp.status >= 500:
                raise TronityConnectionError(f"/auth/login returned {resp.status}")
            if resp.status >= 400:
                raise TronityLoginFlowError(f"/auth/login returned {resp.status}")
            payload = await resp.json(content_type=None)
        url = payload.get("url") if isinstance(payload, Mapping) else None
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise TronityLoginFlowError("/auth/login did not return a login URL")
        return url

    async def _submit_credentials(self, idp: aiohttp.ClientSession, login_url: str) -> tuple[str, str]:
        async with idp.get(login_url) as resp:
            if resp.status >= 500:
                raise TronityConnectionError(f"login page returned {resp.status}")
            page = await resp.text()
            page_url = str(resp.url)
        form = _parse_form(page)
        if form is None:
            raise TronityLoginFlowError("login form not found")
        action, hidden, visible = form
        if "password" not in visible:
            raise TronityLoginFlowError("login form has no password field")
        data = {**hidden, "username": self._email, "password": self._password}
        data.setdefault("cognitoAsfData", "")
        origin = urlparse(page_url)
        async with idp.post(
            urljoin(page_url, action),
            data=data,
            allow_redirects=False,
            headers={"Origin": f"{origin.scheme}://{origin.netloc}", "Referer": page_url},
        ) as resp:
            location = resp.headers.get("Location", "")
            status = resp.status
            body = await resp.text() if status not in (301, 302, 303, 307) else ""
            response_url = str(resp.url)

        if status in (301, 302, 303, 307):
            target = urljoin(response_url, location)
            query = parse_qs(urlparse(target).query)
            if "code" in query and "state" in query:
                return query["code"][0], query["state"][0]
            if "error" in query:
                raise TronityAuthError(query.get("error_description", query["error"])[0])
            # Some other step (e.g. MFA) – inspect the page.
            async with idp.get(target) as follow:
                body = await follow.text()

        if status >= 500:
            raise TronityConnectionError(f"login returned {status}")
        error = _ERROR_RE.search(body)
        next_form = _parse_form(body)
        if next_form is not None and "password" not in next_form[2] and next_form[2]:
            raise TronityMfaRequiredError("the account requires a second factor")
        if error or (next_form is not None and "password" in next_form[2]):
            message = html.unescape(error.group(1)).strip() if error else "login rejected"
            raise TronityAuthError(message)
        raise TronityLoginFlowError(f"unexpected login response (status {status})")

    async def _finalize(self, idp: aiohttp.ClientSession, code: str, state: str) -> str:
        async with idp.post(
            f"{self.api_url}/auth/finalize",
            params={"lang": self._language},
            json={"code": code, "state": state},
            headers={"Accept": "application/json", "Origin": self.portal_url},
        ) as resp:
            if resp.status >= 500:
                raise TronityConnectionError(f"/auth/finalize returned {resp.status}")
            if resp.status >= 400:
                raise TronityLoginFlowError(f"/auth/finalize returned {resp.status}")
            morsel = resp.cookies.get("sid")
        if morsel is None or not morsel.value:
            raise TronityLoginFlowError("/auth/finalize did not set a session cookie")
        return morsel.value

    # ---------------------------------------------------------------- session

    async def refresh(self) -> bool:
        """Refresh the server-side token. Returns ``False`` if the session is gone."""
        if not self._sid:
            return False
        try:
            async with self._api_session().post(
                f"{self.api_url}/auth/refresh",
                headers=self._headers(),
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                if resp.status in (401, 403):
                    return False
                if resp.status >= 400:
                    raise TronityConnectionError(f"/auth/refresh returned {resp.status}")
                if (morsel := resp.cookies.get("sid")) is not None and morsel.value:
                    self._set_sid(morsel.value)
                return True
        except (aiohttp.ClientError, TimeoutError) as err:
            raise TronityConnectionError(f"refresh failed: {err}") from err

    async def _recover(self, failed_sid: str | None, attempt: int) -> None:
        """Make the session usable again after a 401: refresh first, then a full login."""
        async with self._lock:
            if self._sid != failed_sid:
                return  # another task already recovered
            if attempt == 0 and await self.refresh():
                return
            self._set_sid(None)
            await self._login()

    async def logout(self) -> None:
        """Invalidate the session on the server."""
        if not self._sid:
            return
        try:
            await self.request("POST", "/v1/users/logout", json={"deviceId": "web"}, relogin=False)
        except (TronityApiError, TronityConnectionError, TronityAuthError):
            _LOGGER.debug("Logout failed, dropping session anyway")
        self._set_sid(None)

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        relogin: bool = True,
    ) -> Any:
        """Perform an authenticated API request and return the decoded JSON (or ``None``)."""
        if self._sid is None:
            if not relogin:
                raise TronityAuthError("not logged in")
            await self._ensure_login()
        url = f"{self.api_url}{path}"
        for attempt in range(3):
            sid = self._sid
            try:
                async with self._api_session().request(
                    method,
                    url,
                    params=params,
                    json=json,
                    headers=self._headers({"Content-Type": "application/json"} if json else None),
                    timeout=REQUEST_TIMEOUT,
                ) as resp:
                    status = resp.status
                    text = await resp.text()
            except (aiohttp.ClientError, TimeoutError) as err:
                raise TronityConnectionError(f"{method} {path} failed: {err}") from err

            if status == 401:
                if not relogin or attempt == 2:
                    raise TronityAuthError(f"{method} {path}: unauthorized")
                await self._recover(sid, attempt)
                continue
            if status >= 500 or status == 429:
                raise TronityConnectionError(f"{method} {path} returned {status}")
            if status >= 400:
                raise TronityApiError(f"{method} {path} returned {status}: {text[:200]}", status)
            if not text:
                return None
            try:
                return jsonlib.loads(text)
            except ValueError as err:
                raise TronityApiError(f"{method} {path}: invalid JSON", status) from err
        raise TronityAuthError(f"{method} {path}: unauthorized")  # pragma: no cover
