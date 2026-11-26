"""Command line interface."""

from __future__ import annotations

import asyncio
import json

import pytest
from aiohttp import web

from tronity_driver import cli


def test_read_secrets(tmp_path):
    path = tmp_path / ".secrets"
    path.write_text("User: me@example.com\nPasswd=s3cr3t:x\nURL: lim.tronity.io\nother: 1\n")
    assert cli.read_secrets(path) == {
        "email": "me@example.com",
        "password": "s3cr3t:x",
        "portal_url": "lim.tronity.io",
    }


@pytest.fixture
def secrets(tmp_path, monkeypatch):
    path = tmp_path / "secrets"
    path.write_text("User: a@b.c\nPasswd=pw\n")
    monkeypatch.setattr(cli, "CACHE_FILE", tmp_path / "cache" / "session.json")
    return path


async def _run(argv: list[str]) -> int:
    return await asyncio.to_thread(cli.main, argv)


async def test_commands(portal, load_json, load_text, secrets, capsys):
    portal.mock_login(load_text("idp_login.html"))
    portal.add("GET", "/v1/users/me", lambda r: web.json_response(load_json("users_me.json")))
    portal.add("GET", "/v1/vehicles", lambda r: web.json_response(load_json("vehicles.json")))
    portal.add("GET", "/v1/cards", lambda r: web.json_response(load_json("cards.json")))
    portal.add("GET", "/v1/charges", lambda r: web.json_response(load_json("charges.json")))
    portal.add(
        "POST", "/v1/charges/stats-month", lambda r: web.json_response(load_json("stats_month.json")[:1])
    )
    portal.add("POST", "/v1/users/logout", lambda r: web.json_response({}, status=201))
    base = ["--secrets", str(secrets), "--api-url", portal.url]

    assert await _run([*base, "login"]) == 0
    assert "driver@example.com" in capsys.readouterr().out
    assert json.loads(cli.CACHE_FILE.read_text()) == {f"a@b.c|{portal.url}": "SID1"}

    assert (
        await _run(
            [
                *base,
                "--format",
                "json",
                "charges",
                "--home-only",
                "--from",
                "2026-10-01",
                "--to",
                "2026-11-30",
                "--vehicle",
                "WBA00000000000001",
            ]
        )
        == 0
    )
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 5
    assert {r["category"] for r in rows} == {"home"}
    assert rows[0]["vin"] == "WBA00000000000001"
    assert rows[0]["rate"] == "Laden Zuhause 2026"

    assert await _run([*base, "charges"]) == 0
    assert "Musterstadt" in capsys.readouterr().out
    assert await _run([*base, "--format", "csv", "vehicles"]) == 0
    assert capsys.readouterr().out.startswith("id,vin,name")
    assert await _run([*base, "cards"]) == 0
    assert "Laden Zuhause 2026" in capsys.readouterr().out
    assert await _run([*base, "stats", "--month", "2026-11"]) == 0
    assert "58.918" in capsys.readouterr().out
    assert await _run([*base, "logout"]) == 0
    assert json.loads(cli.CACHE_FILE.read_text()) == {}
    # only one login for all commands thanks to the session cache
    assert len(portal.calls("POST", "/auth/finalize")) == 1


async def test_error_exit(portal, secrets, capsys):
    portal.add("POST", "/auth/login", lambda r: web.Response(status=503))
    assert await _run(["--secrets", str(secrets), "--api-url", portal.url, "--no-cache", "login"]) == 1
    assert "error:" in capsys.readouterr().err
