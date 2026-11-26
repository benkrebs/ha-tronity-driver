"""High level client."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import aiohttp
from aiohttp import web

from tronity_driver import TronityAuth, TronityClient


def _client(session, portal, **kwargs) -> TronityClient:
    return TronityClient(TronityAuth(session, "a@b.c", "pw", api_url=portal.url, sid="S"), **kwargs)


async def test_reads(portal, load_json):
    portal.add("GET", "/v1/users/me", lambda r: web.json_response(load_json("users_me.json")))
    portal.add("GET", "/v1/drivers", lambda r: web.json_response(load_json("drivers.json")))
    portal.add("GET", "/v1/vehicles", lambda r: web.json_response(load_json("vehicles.json")))
    portal.add("GET", "/v1/cards", lambda r: web.json_response(load_json("cards.json")))
    portal.add("GET", "/v1/addresses", lambda r: web.json_response(load_json("addresses.json")))
    portal.add("POST", "/v1/charges/stats", lambda r: web.json_response(load_json("stats.json")))
    portal.add("POST", "/v1/charges/stats-month", lambda r: web.json_response(load_json("stats_month.json")))
    portal.add("POST", "/v1/charges/stats-year", lambda r: web.json_response(load_json("stats_year.json")))
    charge = load_json("charges.json")["data"][0]
    portal.add("GET", f"/v1/charges/{charge['id']}", lambda r: web.json_response(charge))
    start = datetime(2026, 10, 1, tzinfo=UTC)
    end = datetime(2026, 11, 30, tzinfo=UTC)
    async with aiohttp.ClientSession() as session:
        client = _client(session, portal)
        assert (await client.get_user()).partner == "BMW"
        assert (await client.get_driver()).payment_recipient == "Max Mustermann"
        assert [v.vin for v in await client.get_vehicles()] == ["WBA00000000000001"]
        assert (await client.get_cards())[0].name == "Laden Zuhause 2026"
        assert (await client.get_addresses())[0].latitude == 48.1
        assert (await client.get_stats("v", start, end)).total == 19
        months = await client.get_stats_month("v", start, end, timezone="Europe/Berlin")
        assert [m.month for m in months] == [11, 10]
        assert (await client.get_stats_year("v"))[0].year == 2026
        assert (await client.get_charge(charge["id"])).id == charge["id"]
    stats_call = portal.calls("POST", "/v1/charges/stats-month")[0]
    assert stats_call.query == {"timezone": "Europe/Berlin"}
    assert stats_call.json() == {"vehicleId": "v", "from": 1790812800000, "to": 1795996800000}


async def test_get_charges_filter_and_pages(portal, load_json):
    rows = load_json("charges.json")["data"]
    portal.add(
        "GET",
        "/v1/charges",
        lambda r: web.json_response({"data": rows[:10], "pageCount": 2, "page": 1}),
        lambda r: web.json_response({"data": [*rows[10:], {"id": "broken"}], "pageCount": 2}),
    )
    async with aiohttp.ClientSession() as session:
        charges = await _client(session, portal).get_charges(
            "veh", datetime(2026, 10, 1, tzinfo=UTC), datetime(2026, 11, 1, tzinfo=UTC)
        )
    assert len(charges) == 19
    first, second = portal.calls("GET", "/v1/charges")
    assert first.query["page"] == "1" and second.query["page"] == "2"
    assert first.query["sort"] == "startTime,ASC"
    assert json.loads(first.query["s"]) == {
        "$and": [
            {"vehicleId": "veh"},
            {"startTime": {"$gte": 1790812800000}},
            {"startTime": {"$lte": 1793491200000}},
        ]
    }


async def test_get_charges_unfiltered_and_list_payload(portal):
    portal.add("GET", "/v1/charges", lambda r: web.json_response([]))
    async with aiohttp.ClientSession() as session:
        assert await _client(session, portal).get_charges() == []
    assert "s" not in portal.calls("GET", "/v1/charges")[0].query


async def test_trigger_sync_rate_limit(portal):
    portal.add("GET", "/v1/charges/refresh-bmw/veh", lambda r: web.Response(text=""))
    portal.add("POST", "/v1/users/logout", lambda r: web.json_response({}, status=201))
    async with aiohttp.ClientSession() as session:
        client = _client(session, portal, sync_min_interval=timedelta(hours=1))
        assert await client.trigger_sync("veh") is True
        assert await client.trigger_sync("veh") is False
        await client.logout()
    assert len(portal.calls("GET", "/v1/charges/refresh-bmw/veh")) == 1
