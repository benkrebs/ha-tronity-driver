"""Model parsing."""

from __future__ import annotations

from datetime import UTC, datetime

from tronity_driver import Card, Charge, ChargeCategory, MonthStats, Stats, User, Vehicle


def test_vehicle(vehicles_payload):
    vehicle = Vehicle.from_api(vehicles_payload["data"][0])
    assert vehicle.vin == "WBA00000000000001"
    assert vehicle.name == "X3"
    assert vehicle.battery_kwh == 19.7
    assert vehicle.fleet_name == "Example Fleet"
    assert vehicle.use_tcu is True
    assert vehicle.last_sync_at == datetime(2026, 11, 26, 15, 1, 29, tzinfo=UTC)


def test_card(cards_payload):
    card = Card.from_api(cards_payload[0])
    assert card.category is ChargeCategory.HOME
    assert card.price_per_kwh(True) == 0.34
    assert card.price_per_kwh(False) == 0.34
    assert card.is_valid_at(datetime(2026, 6, 1, tzinfo=UTC))
    assert not card.is_valid_at(datetime(2027, 6, 1, tzinfo=UTC))
    assert card.latitude == 48.1


def test_charges(charges_payload, cards_payload):
    cards = {c.id: c for c in map(Card.from_api, cards_payload)}
    charges = [Charge.from_api(row) for row in charges_payload["data"]]
    assert len(charges) == 19
    home = [c for c in charges if c.is_home(cards)]
    assert len(home) == 5
    assert sum(c.cost or 0 for c in home) == sum(c.cost or 0 for c in charges)
    first_home = home[0]
    assert first_home.category(cards) is ChargeCategory.HOME
    assert first_home.energy_kwh == first_home.kwh_final
    assert first_home.price_per_kwh is not None
    assert round(first_home.price_per_kwh, 2) == 0.34
    assert first_home.loss_factor is not None and first_home.loss_factor > 1
    assert str(first_home.address) == "Musterstraße 1, 12345 Musterstadt"
    work = next(c for c in charges if not c.is_home(cards))
    assert work.category(cards) is ChargeCategory.UNASSIGNED
    assert work.start.tzinfo is UTC
    assert work.duration.total_seconds() > 0


def test_charge_energy_fallbacks():
    base = {"id": "1", "vehicleId": "v", "startTime": 0, "endTime": 3_600_000}
    assert Charge.from_api({**base, "kWh": 5}).energy_kwh == 5
    assert Charge.from_api({**base, "kWh": 5, "kWhBill": 6}).energy_kwh == 6
    assert Charge.from_api({**base, "kWh": 5, "kWhBill": 6, "kWhFinal": 6.1}).energy_kwh == 6.1
    empty = Charge.from_api({**base, "endTime": None})
    assert empty.energy_kwh == 0 and empty.loss_factor is None and empty.price_per_kwh is None
    assert empty.end == empty.start


def test_stats_and_user(load_json):
    stats = Stats.from_api(load_json("stats.json"))
    assert stats.total_home == 5 and round(stats.home_cost, 2) == 24.37
    months = [MonthStats.from_api(row) for row in load_json("stats_month.json")]
    assert (months[0].year, months[0].month) == (2026, 11)
    assert round(months[0].home_kwh, 3) == 58.918
    assert len(months[0].charges_per_day) == 30
    user = User.from_api(load_json("users_me.json"))
    assert user.currency == "EUR" and user.name == "Max Mustermann"
