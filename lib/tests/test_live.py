"""Smoke test against the real portal: ``pytest lib/tests -m live`` (reads ../.secrets)."""

from __future__ import annotations

from pathlib import Path

import aiohttp
import pytest

from tronity_driver import TronityAuth, TronityClient
from tronity_driver.cli import read_secrets

SECRETS = Path(__file__).parents[2] / ".secrets"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not SECRETS.is_file(), reason="no .secrets file"),
]


async def test_live_roundtrip():
    secrets = read_secrets(SECRETS)
    async with aiohttp.ClientSession() as session:
        auth = TronityAuth(
            session, secrets["email"], secrets["password"], secrets.get("portal_url", "lim.tronity.io")
        )
        client = TronityClient(auth)
        try:
            user = await client.get_user()
            vehicles = await client.get_vehicles()
            cards = {c.id: c for c in await client.get_cards()}
            assert user.id
            assert vehicles
            charges = await client.get_charges(vehicles[0].id)
            assert all(c.vehicle_id == vehicles[0].id for c in charges)
            assert any(c.is_home(cards) for c in charges) or not cards
        finally:
            await client.logout()
