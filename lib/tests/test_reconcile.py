"""Reconciliation of TRONITY home charges against measured sessions."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from tronity_driver import Card, Charge
from tronity_driver.reconcile import (
    CandidateSignals,
    ChargeInput,
    ChargeStatus,
    Coverage,
    HomeChargingState,
    LoggedSession,
    ReconcileSettings,
    UnreimbursedStatus,
    VehicleConfig,
    attribute_session,
    month_key,
    reconcile,
)
from tronity_driver.sessions import MeterSession

TZ = ZoneInfo("Europe/Berlin")
T0 = datetime(2026, 11, 24, 17, 0, tzinfo=UTC)  # 18:00 local
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
COVER = {"cp1": Coverage(datetime(2026, 10, 1, tzinfo=UTC), NOW)}


def session(
    start: datetime,
    hours: float,
    kwh: float,
    *,
    cp: str = "cp1",
    price: float | None = None,
    signals: dict[str, CandidateSignals] | None = None,
) -> LoggedSession:
    end = start + timedelta(hours=hours)
    steps = max(1, int(hours * 4))
    profile = tuple((start + (end - start) * i / steps, kwh * i / steps) for i in range(steps + 1))
    return LoggedSession(
        charge_point_id=cp,
        session=MeterSession(start=start, end=end, kwh=kwh, profile=profile),
        price=price,
        signals=signals or {},
    )


def home(cid: str, start: datetime, hours: float, kwh: float, vehicle: str = "A") -> ChargeInput:
    return ChargeInput(
        id=cid,
        vehicle_id=vehicle,
        start=start,
        end=start + timedelta(hours=hours),
        kwh=kwh,
        is_home=True,
        cost=round(kwh * 0.34, 5),
        price=0.34,
    )


def other(cid: str, start: datetime, hours: float, kwh: float, vehicle: str = "A") -> ChargeInput:
    return ChargeInput(
        id=cid,
        vehicle_id=vehicle,
        start=start,
        end=start + timedelta(hours=hours),
        kwh=kwh,
        is_home=False,
    )


VEHICLE_A = VehicleConfig("A", refund_price=0.34)


def run(charges, sessions, vehicles=(VEHICLE_A,), coverage=COVER, **settings):
    return reconcile(
        vehicles=list(vehicles),
        charges=list(charges),
        sessions=list(sessions),
        coverage=coverage,
        now=NOW,
        tz=TZ,
        settings=ReconcileSettings(**settings),
    )


def test_deviation_and_ok():
    charge = home("c1", T0, 12, 23.49)
    result = run([charge], [session(T0 + timedelta(minutes=5), 11.8, 21.0)])
    match = result.charges[0]
    assert match.status is ChargeStatus.DEVIATION
    assert match.ha_kwh == pytest.approx(21.0)
    assert match.delta_kwh == pytest.approx(2.49)
    assert match.delta_percent == pytest.approx(2.49 / 21 * 100)
    assert match.delta_cost == pytest.approx(2.49 * 0.34)
    assert result.unreimbursed == []

    result = run([charge], [session(T0 + timedelta(minutes=5), 11.8, 22.0)])
    assert result.charges[0].status is ChargeStatus.OK
    # a stricter threshold flags it
    result = run([charge], [session(T0 + timedelta(minutes=5), 11.8, 22.0)], deviation_percent=5)
    assert result.charges[0].status is ChargeStatus.DEVIATION
    # an absolute minimum keeps small charges quiet
    small = home("c2", T0, 1, 1.2)
    result = run([small], [session(T0, 1, 1.0)], deviation_kwh=0.5)
    assert result.charges[0].status is ChargeStatus.OK


def test_split_tronity_charges_share_one_session():
    first = home("c1", T0, 0.6, 1.339)
    second = home("c2", T0 + timedelta(hours=0.6), 13.5, 11.409)
    result = run([first, second], [session(T0, 14.1, 12.5)])
    measured = {m.charge_id: m.ha_kwh for m in result.charges}
    assert measured["c1"] + measured["c2"] == pytest.approx(12.5)
    assert measured["c1"] == pytest.approx(12.5 * 0.6 / 14.1, rel=0.05)
    assert result.unreimbursed == []
    assert result.sessions[0].matched_kwh == pytest.approx(12.5)


CHARGING = {"A": CandidateSignals(zone=1.0, charging=1.0)}


def test_unreimbursed_waiting_and_geofence():
    old = session(T0, 3, 6.0, signals=CHARGING)
    recent = session(NOW - timedelta(hours=2), 1, 2.0, signals=CHARGING)
    result = run([], [old, recent])
    statuses = {u.session_id: u.status for u in result.unreimbursed}
    assert statuses[old.id] is UnreimbursedStatus.NOT_REIMBURSED
    assert statuses[recent.id] is UnreimbursedStatus.WAITING
    not_reimbursed = next(u for u in result.unreimbursed if u.session_id == old.id)
    assert not_reimbursed.cost == pytest.approx(6.0 * 0.34)
    assert not_reimbursed.hint is None

    # TRONITY saw the charge but without home rate – evidence even without HA signals
    result = run([other("pub", T0, 3, 6.1)], [session(T0, 3, 6.0)])
    assert result.unreimbursed[0].hint == "geofence"
    assert result.unreimbursed[0].tronity_charge_id == "pub"

    month = result.vehicle_month("A", "2026-11")
    assert month.not_reimbursed_count == 1
    assert month.not_reimbursed_kwh == pytest.approx(6.0)


def test_partial_unreimbursed_energy():
    charge = home("c1", T0, 2, 4.0)
    long_session = session(T0, 3.5, 7.0)  # 1.5 more hours than TRONITY knows
    result = run([charge], [long_session])
    assert result.unreimbursed[0].kwh == pytest.approx(7.0 - result.charges[0].ha_kwh)


def test_overlapping_charges_do_not_double_count():
    first = home("c1", T0, 4, 8.0)
    second = home("c2", T0 + timedelta(hours=3), 4, 8.0)  # overlaps the first by one hour
    result = run([first, second], [session(T0, 7, 14.0)])
    total = sum(m.ha_kwh for m in result.charges)
    assert total == pytest.approx(14.0)
    assert result.charges[0].window_end == result.charges[1].window_start


def test_partial_coverage_is_no_data():
    vehicles = (VehicleConfig("A", refund_price=0.34),)
    # cp2 exists, but its log only reaches into the middle of the charge
    coverage = {
        "cp1": COVER["cp1"],
        "cp2": Coverage(datetime(2026, 10, 1, tzinfo=UTC), T0 + timedelta(hours=1)),
    }
    result = run([home("c1", T0, 3, 6.5)], [session(T0, 3, 6.0)], vehicles=vehicles, coverage=coverage)
    assert result.charges[0].status is ChargeStatus.NO_DATA


def test_replaced_charge_point_keeps_history():
    """A Shelly replaced by a wallbox: old charges stay matched, new ones use the wallbox."""
    switch = T0 + timedelta(days=1)
    coverage = {
        "shelly": Coverage(datetime(2026, 10, 1, tzinfo=UTC), switch, active_until=switch),
        "wallbox": Coverage(switch, NOW),
    }
    charges = [home("old", T0, 3, 6.5), home("new", T0 + timedelta(days=2), 3, 6.5)]
    sessions = [session(T0, 3, 6.0, cp="shelly"), session(T0 + timedelta(days=2), 3, 6.2, cp="wallbox")]
    result = run(charges, sessions, coverage=coverage)
    status = {m.charge_id: (m.status, round(m.ha_kwh or 0, 1)) for m in result.charges}
    assert status == {"old": (ChargeStatus.OK, 6.0), "new": (ChargeStatus.OK, 6.2)}


def test_tronity_only_and_no_data():
    charge = home("c1", T0, 10, 20.0)
    assert run([charge], []).charges[0].status is ChargeStatus.TRONITY_ONLY
    no_cover = {"cp1": Coverage(T0 + timedelta(days=1), NOW)}
    assert run([charge], [], coverage=no_cover).charges[0].status is ChargeStatus.NO_DATA
    assert run([charge], [], coverage={}).charges[0].status is ChargeStatus.NO_DATA
    tiny = home("c2", T0, 1, 0.1)
    assert run([tiny], []).charges[0].status is ChargeStatus.OK


def test_two_vehicles_one_charge_point():
    vehicles = (VehicleConfig("A", refund_price=0.34), VehicleConfig("B", refund_price=0.30))
    signals = {
        "A": CandidateSignals(zone=1.0, charging=1.0, soc_delta=60),
        "B": CandidateSignals(zone=0.0),
    }
    result = run([], [session(T0, 3, 6.0, signals=signals)], vehicles=vehicles)
    assert result.sessions[0].vehicle_id == "A"
    assert result.sessions[0].reason == "evidence"

    # being at home is no evidence; charging is
    both_home = {"A": CandidateSignals(zone=1.0), "B": CandidateSignals(zone=1.0, charging=1.0)}
    result = run([], [session(T0, 3, 6.0, signals=both_home)], vehicles=vehicles)
    assert result.sessions[0].vehicle_id == "B"
    assert result.sessions[0].reason == "evidence"

    both_charging = {
        "A": CandidateSignals(zone=1.0, charging=1.0, soc_delta=40),
        "B": CandidateSignals(zone=1.0, charging=1.0),
    }
    result = run([], [session(T0, 3, 6.0, signals=both_charging)], vehicles=vehicles)
    assert (result.sessions[0].vehicle_id, result.sessions[0].reason) == ("A", "signals")

    result = run([], [session(T0, 3, 6.0)], vehicles=vehicles)
    assert result.sessions[0].vehicle_id is None
    assert result.sessions[0].reason == "no_evidence"
    assert result.charge_point_month("cp1", "2026-11").unassigned_kwh == pytest.approx(6.0)

    # a TRONITY home charge of B at that time decides
    result = run([home("b1", T0, 3, 6.5, vehicle="B")], [session(T0, 3, 6.0)], vehicles=vehicles)
    assert result.sessions[0].vehicle_id == "B"
    assert result.charges[0].ha_kwh == pytest.approx(6.0)


def test_other_vehicle_at_same_charge_point_is_ignored():
    """An i3 (not in TRONITY) charging at the X3's charge point must not count for the X3."""
    x3_charge = home("c1", T0, 10, 23.5)
    x3 = session(T0 + timedelta(minutes=10), 9, 20.0)
    i3 = session(T0 + timedelta(days=1), 4, 8.0, signals={"A": CandidateSignals(zone=1.0)})
    result = run([x3_charge], [x3, i3])
    assert [s.vehicle_id for s in result.sessions] == ["A", None]
    assert result.unreimbursed == []
    month = result.vehicle_month("A", "2026-11")
    assert (month.measured_sessions, month.measured_kwh) == (1, 20.0)
    assert result.charge_point_month("cp1", "2026-11").unassigned_kwh == pytest.approx(8.0)


HOME = (48.1, 11.8, 50.0)
WORK = (48.2, 11.57)


def located(charge: ChargeInput, where: tuple[float, ...]) -> ChargeInput:
    from dataclasses import replace

    return replace(charge, latitude=where[0], longitude=where[1])


def test_session_at_home_while_tronity_says_work_is_another_car():
    """The i3 charges at home during the day while the X3 charges at work (TRONITY)."""
    work = located(other("work", T0, 9, 18.0), WORK)
    i3 = session(T0 + timedelta(hours=2), 3, 6.0, signals={"A": CandidateSignals(zone=None, soc_delta=60)})
    result = reconcile(
        vehicles=[VEHICLE_A],
        charges=[work],
        sessions=[i3],
        coverage=COVER,
        now=NOW,
        tz=TZ,
        charge_point_locations={"cp1": HOME},
    )
    assert result.sessions[0].vehicle_id is None
    assert result.unreimbursed == []


def test_geofence_only_for_charges_at_the_charge_point():
    at_home = located(other("nohome", T0, 3, 6.4), HOME)
    logged = session(T0, 3, 6.0)
    result = reconcile(
        vehicles=[VEHICLE_A],
        charges=[at_home],
        sessions=[logged],
        coverage=COVER,
        now=NOW,
        tz=TZ,
        charge_point_locations={"cp1": HOME},
    )
    item = result.unreimbursed[0]
    assert (item.hint, item.tronity_charge_id, item.evidence) == ("geofence", "nohome", ["tronity"])


def test_waiting_while_tronity_has_not_synced():
    vehicle = VehicleConfig("A", refund_price=0.34, synced_until=T0 - timedelta(hours=1))
    logged = session(T0, 3, 6.0, signals={"A": CandidateSignals(charging=1.0, soc_delta=55)})
    result = run([], [logged], vehicles=(vehicle,))
    item = result.unreimbursed[0]
    assert item.status is UnreimbursedStatus.WAITING  # days old, but TRONITY has no data yet
    assert item.hint == "tronity_not_synced"
    assert item.evidence == ["charging", "soc"]
    assert item.soc_delta == 55


def test_charge_point_restriction():
    vehicles = (VehicleConfig("A", charge_point_ids=("cp2",)), VehicleConfig("B"))
    charging = {"A": CandidateSignals(charging=1.0), "B": CandidateSignals(charging=1.0)}
    result = run([], [session(T0, 3, 6.0, signals=charging)], vehicles=vehicles)
    assert result.sessions[0].vehicle_id == "B"


def test_attribute_session_exclusions():
    logged = session(
        T0,
        2,
        4.0,
        signals={
            "A": CandidateSignals(soc_delta=-5),
            "B": CandidateSignals(charging=0.0, soc_delta=0),
            "C": CandidateSignals(charging=0.0, soc_delta=0),
        },
    )
    assert attribute_session(logged, ["A", "B"]) == (None, "no_evidence")
    assert attribute_session(logged, ["A", "B", "C"], {"C": 0.8}) == ("C", "evidence")
    # a short overlap with a TRONITY charge is not enough
    assert attribute_session(logged, ["C"], {"C": 0.3}) == (None, "not_charging")
    # a single candidate names the rule that ruled it out
    assert attribute_session(logged, ["A"], {"A": 1.0}) == (None, "discharging")
    assert attribute_session(logged, ["C"], {"C": 1.0}, {"C": 0.9}) == (None, "charging_elsewhere")
    away = session(T0, 2, 4.0, signals={"D": CandidateSignals(zone=0.0)})
    assert attribute_session(away, ["D"], {"D": 1.0}) == (None, "away")
    assert attribute_session(session(T0, 2, 4.0), ["E"]) == (None, "no_evidence")


def test_aggregates_with_price():
    charges = [home("c1", T0, 10, 22.0), home("c2", T0 + timedelta(days=1), 10, 11.0)]
    sessions = [
        session(T0, 10, 20.0, price=0.30),
        session(T0 + timedelta(days=1), 10, 10.0, price=0.30),
    ]
    result = run(charges, sessions)
    month = result.vehicle_month("A", "2026-11")
    assert month.home_charges == 2
    assert month.matched_charges == 2
    assert month.tronity_home_kwh == pytest.approx(33.0)
    assert month.matched_ha_kwh == pytest.approx(30.0)
    assert month.deviation_kwh == pytest.approx(3.0)
    assert month.deviation_percent == pytest.approx(10.0)
    assert month.deviation_cost == pytest.approx(3.0 * 0.34)
    assert month.refund == pytest.approx(33.0 * 0.34)
    assert month.actual_cost == pytest.approx(9.0)
    assert month.balance == pytest.approx(33.0 * 0.34 - 9.0)
    assert month.measured_sessions == 2
    assert month.status_counts == {"ok": 2}
    assert result.charges[0].actual_cost == pytest.approx(6.0)
    cp_month = result.charge_point_month("cp1", "2026-11")
    assert (cp_month.sessions, cp_month.kwh, cp_month.actual_cost) == (2, 30.0, pytest.approx(9.0))
    assert result.vehicle_month("A", "2020-01").home_charges == 0
    json.dumps(result.as_dict())


def test_home_charging_state_and_lookups():
    charge = home("c1", T0, 10, 23.0)
    later = session(T0 + timedelta(days=2), 2, 4.0, signals=CHARGING)
    result = run([charge], [session(T0, 10, 22.5), later])
    state, item = result.home_charging_state("A")
    assert state is HomeChargingState.NOT_REIMBURSED
    assert item is not None and item.start == later.start
    assert result.last_match("A").charge_id == "c1"
    assert result.last_match("A", matched_only=True).charge_id == "c1"
    assert result.last_session("cp1").session_id == later.id
    assert result.home_charging_state("X") == (None, None)
    assert result.last_match("X") is None
    assert result.last_session("nope") is None


def test_unconfigured_vehicle_ignored():
    result = run([home("x1", T0, 2, 4.0, vehicle="X")], [])
    assert result.charges == []


def test_charge_input_from_charge(load_json):
    cards = {c.id: c for c in map(Card.from_api, load_json("cards.json"))}
    charges = [Charge.from_api(r) for r in load_json("charges.json")["data"]]
    inputs = [ChargeInput.from_charge(c, cards) for c in charges]
    homes = [i for i in inputs if i.is_home]
    assert len(homes) == 5
    assert all(i.price == pytest.approx(0.34) for i in homes)
    assert all(i.price is None for i in inputs if not i.is_home)


def test_logged_session_roundtrip():
    logged = session(T0, 2, 4.0, price=0.3, signals={"A": CandidateSignals(zone=1, soc_delta=12)})
    assert LoggedSession.from_dict(json.loads(json.dumps(logged.as_dict()))) == logged
    assert logged.id == f"cp1:{T0.isoformat()}"
    assert month_key(datetime(2026, 11, 30, 23, 30, tzinfo=UTC), TZ) == "2026-12"


def test_not_before_ignores_charges_and_sessions_before_the_contract():
    before = session(T0 - timedelta(days=30), 3, 6.0, signals=CHARGING)
    after = session(T0, 3, 6.0, signals=CHARGING)
    early = home("early", T0 - timedelta(days=20), 3, 6.0)
    result = reconcile(
        vehicles=[VEHICLE_A],
        charges=[early],
        sessions=[before, after],
        coverage={"cp1": Coverage(datetime(2026, 9, 1, tzinfo=UTC), NOW)},
        now=NOW,
        tz=TZ,
        not_before=T0 - timedelta(days=1),
    )
    assert [u.session_id for u in result.unreimbursed] == [after.id]
    assert result.charges == []
    assert [s.session_id for s in result.sessions] == [after.id]
    assert "2026-10" not in result.vehicle_months.get("A", {})


def test_reported_vehicle_charges():
    from tronity_driver.reconcile import VehicleChargeStatus
    from tronity_driver.vehicle import VehicleCharge

    def reported(start: datetime, hours: float, place: str | None = None) -> VehicleCharge:
        return VehicleCharge(
            start=start,
            end=start + timedelta(hours=hours),
            source="charging",
            soc_start=20,
            soc_end=60,
            kwh=7.9,
            place=place,
        )

    at_work = other("work", T0 - timedelta(days=2), 8, 17.0)
    measured = session(T0, 3, 6.0, signals=CHARGING)
    vehicle = {
        "A": [
            reported(T0 - timedelta(days=2, minutes=-5), 7.5, "work"),  # TRONITY has it
            reported(T0, 3, "home"),  # measured, TRONITY missing → already unreimbursed
            reported(T0 - timedelta(days=1), 2, None),  # public, missing in TRONITY
            reported(NOW - timedelta(hours=3), 1, None),  # too recent
            reported(T0 - timedelta(days=60), 2, None),  # before the contract
        ],
        "B": [reported(T0, 1)],  # not reconciled
    }
    result = reconcile(
        vehicles=[VEHICLE_A],
        charges=[at_work],
        sessions=[measured],
        coverage=COVER,
        now=NOW,
        tz=TZ,
        reported_charges=vehicle,
        not_before=datetime(2026, 10, 1, tzinfo=UTC),
    )
    statuses = [(m.place, m.status) for m in result.vehicle_charges]
    assert statuses == [
        ("work", VehicleChargeStatus.MATCHED),
        (None, VehicleChargeStatus.MISSING),
        ("home", VehicleChargeStatus.MEASURED),
        (None, VehicleChargeStatus.WAITING),
    ]
    assert result.vehicle_charges[0].tronity_charge_id == "work"
    assert result.vehicle_charges[2].session_id == measured.id
    assert result.vehicle_charges[2].charge_point_id == "cp1"
    month = result.vehicle_month("A", "2026-11")
    assert month.tronity_missing_count == 1
    assert month.tronity_missing_kwh == pytest.approx(7.9)
    assert result.vehicle_charges[1].id.startswith("A:")
