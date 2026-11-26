"""Command line interface: ``tronity-driver``."""

from __future__ import annotations

import argparse
import asyncio
import csv
import getpass
import io
import json
import os
import re
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import aiohttp

from .auth import TronityAuth, derive_api_url, normalize_portal_url
from .client import TronityClient
from .const import DEFAULT_PORTAL_URL, __version__
from .exceptions import TronityError
from .models import Card, Charge, Vehicle

CACHE_FILE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / ("tronity-driver/session.json")

_KEYS = {
    "user": "email",
    "username": "email",
    "email": "email",
    "passwd": "password",
    "password": "password",
    "pw": "password",
    "url": "portal_url",
    "portal": "portal_url",
    "portal_url": "portal_url",
}


def read_secrets(path: Path) -> dict[str, str]:
    """Parse a ``key: value`` / ``key=value`` file (e.g. ``User:``, ``Passwd=``, ``URL:``)."""
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"\s*([\w-]+)\s*[:=]\s*(.*?)\s*$", line)
        if match and (key := _KEYS.get(match.group(1).lower())):
            values[key] = match.group(2)
    return values


def _credentials(args: argparse.Namespace) -> tuple[str, str, str]:
    values: dict[str, str] = {}
    secrets = Path(args.secrets) if args.secrets else Path(".secrets")
    if secrets.is_file():
        values = read_secrets(secrets)
    elif args.secrets:
        raise SystemExit(f"secrets file not found: {secrets}")
    email = os.environ.get("TRONITY_USER") or values.get("email") or input("E-Mail: ")
    password = os.environ.get("TRONITY_PASSWORD") or values.get("password") or getpass.getpass()
    portal = args.url or os.environ.get("TRONITY_URL") or values.get("portal_url")
    return email, password, normalize_portal_url(portal or DEFAULT_PORTAL_URL)


def _load_sid(email: str, api_url: str) -> str | None:
    try:
        cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    sid = cache.get(f"{email}|{api_url}")
    return sid if isinstance(sid, str) else None


def _store_sid(email: str, api_url: str, sid: str | None) -> None:
    try:
        cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    key = f"{email}|{api_url}"
    if sid:
        cache[key] = sid
    else:
        cache.pop(key, None)
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")
    CACHE_FILE.chmod(0o600)


def _local(dt: datetime) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M")


def _num(value: float | None, digits: int = 2) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def charge_row(charge: Charge, vehicles: dict[str, Vehicle], cards: dict[str, Card]) -> dict[str, Any]:
    """Flat representation of a charge for CSV/JSON/table output."""
    vehicle = vehicles.get(charge.vehicle_id)
    card = cards.get(charge.card_id or "")
    return {
        "id": charge.id,
        "start": charge.start.isoformat(),
        "end": charge.end.isoformat(),
        "vehicle": vehicle.name if vehicle else charge.vehicle_id,
        "vin": vehicle.vin if vehicle else None,
        "category": charge.category(cards).value,
        "rate": card.name if card else None,
        "location": str(charge.address) if charge.address else None,
        "latitude": charge.latitude,
        "longitude": charge.longitude,
        "soc_start": charge.start_level,
        "soc_end": charge.end_level,
        "kwh_battery": charge.kwh,
        "kwh_grid_estimated": charge.kwh_bill,
        "kwh_billed": charge.energy_kwh,
        "loss_factor": charge.loss_factor,
        "avg_kw": charge.avg_kw,
        "ac": charge.ac,
        "price_per_kwh": charge.price_per_kwh,
        "cost": charge.cost,
        "currency": card.currency if card else None,
        "odometer_km": charge.odometer,
        "duration_min": round(charge.duration.total_seconds() / 60),
    }


def _table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    cells = [[header for _, header in columns]]
    for row in rows:
        cells.append(["" if row.get(key) is None else str(row[key]) for key, _ in columns])
    widths = [max(len(line[i]) for line in cells) for i in range(len(columns))]
    lines = ["  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)) for line in cells]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


def _output(rows: list[dict[str, Any]], fmt: str, columns: list[tuple[str, str]]) -> None:
    if fmt == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False, default=str))
    elif fmt == "csv":
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0]) if rows else [])
        writer.writeheader()
        writer.writerows(rows)
        print(buffer.getvalue(), end="")
    else:
        print(_table(rows, columns))


def _date(value: str) -> date:
    return date.fromisoformat(value)


async def _run(args: argparse.Namespace) -> int:
    email, password, portal = _credentials(args)
    api_url = args.api_url or derive_api_url(portal)
    sid = None if args.no_cache else _load_sid(email, api_url)
    rows: list[dict[str, Any]]
    async with aiohttp.ClientSession() as session:
        auth = TronityAuth(
            session,
            email,
            password,
            portal,
            api_url,
            sid=sid,
            on_sid_change=None if args.no_cache else lambda s: _store_sid(email, api_url, s),
        )
        client = TronityClient(auth)

        try:
            if args.command == "login":
                user = await client.get_user()
                print(f"OK – logged in as {user.email} ({user.partner or 'no fleet'})")
            elif args.command == "logout":
                await client.logout()
                print("Logged out")
            elif args.command == "vehicles":
                vehicle_list = await client.get_vehicles()
                rows = [
                    {
                        "id": v.id,
                        "vin": v.vin,
                        "name": v.name,
                        "manufacturer": v.manufacturer,
                        "model": v.model,
                        "battery_kwh": v.battery_kwh,
                        "fleet": v.fleet_name,
                        "tcu": v.use_tcu,
                        "last_sync": v.last_sync_at.isoformat() if v.last_sync_at else None,
                    }
                    for v in vehicle_list
                ]
                _output(
                    rows,
                    args.format,
                    [(k, k) for k in ("name", "vin", "model", "fleet", "battery_kwh", "last_sync")],
                )
            elif args.command == "cards":
                rows = [
                    {
                        "id": c.id,
                        "name": c.name,
                        "category": c.category.value,
                        "price_ac": c.price_per_kwh(True),
                        "price_dc": c.price_per_kwh(False),
                        "currency": c.currency,
                        "valid_from": c.start_date.isoformat() if c.start_date else None,
                        "valid_to": c.end_date.isoformat() if c.end_date else None,
                        "radius": c.radius,
                        "active": c.active,
                    }
                    for c in await client.get_cards()
                ]
                _output(
                    rows,
                    args.format,
                    [(k, k) for k in ("name", "category", "price_ac", "currency", "valid_from", "valid_to")],
                )
            elif args.command == "charges":
                vehicles = {v.id: v for v in await client.get_vehicles()}
                cards = {c.id: c for c in await client.get_cards()}
                vehicle_id = None
                if args.vehicle:
                    matches = [v for v in vehicles.values() if args.vehicle in (v.vin, v.id, v.name)]
                    if not matches:
                        raise SystemExit(f"unknown vehicle {args.vehicle}")
                    vehicle_id = matches[0].id
                start = datetime.combine(args.date_from, time.min).astimezone() if args.date_from else None
                end = (
                    datetime.combine(args.date_to + timedelta(days=1), time.min).astimezone()
                    if args.date_to
                    else None
                )
                charges = await client.get_charges(vehicle_id, start, end)
                if args.home_only:
                    charges = [c for c in charges if c.is_home(cards)]
                rows = [charge_row(c, vehicles, cards) for c in charges]
                if args.format == "table":
                    for row in rows:
                        row["start"] = _local(datetime.fromisoformat(row["start"]))
                        row["soc"] = f"{row['soc_start']}→{row['soc_end']}"
                        row["kwh_billed"] = _num(row["kwh_billed"])
                        row["kwh_battery"] = _num(row["kwh_battery"])
                        row["cost"] = _num(row["cost"])
                _output(
                    rows,
                    args.format,
                    [
                        ("start", "Start"),
                        ("duration_min", "Min"),
                        ("vehicle", "Vehicle"),
                        ("category", "Category"),
                        ("location", "Location"),
                        ("soc", "SoC"),
                        ("kwh_battery", "kWh batt"),
                        ("kwh_billed", "kWh billed"),
                        ("cost", "Cost"),
                    ],
                )
            elif args.command == "stats":
                month = args.month or datetime.now(UTC).astimezone().strftime("%Y-%m")
                first = datetime.strptime(month, "%Y-%m").astimezone()
                last = (first + timedelta(days=32)).replace(day=1) - timedelta(milliseconds=1)
                rows = []
                for vehicle in await client.get_vehicles():
                    for stat in await client.get_stats_month(vehicle.id, first, last):
                        rows.append(
                            {
                                "vehicle": vehicle.name,
                                "vin": vehicle.vin,
                                "month": f"{stat.year}-{stat.month:02d}",
                                "charges": stat.total,
                                "home_charges": stat.total_home,
                                "kwh": round(stat.kwh, 3),
                                "home_kwh": round(stat.home_kwh, 3),
                                "refund": round(stat.home_cost, 2),
                            }
                        )
                _output(
                    rows,
                    args.format,
                    [
                        (k, k)
                        for k in (
                            "vehicle",
                            "month",
                            "charges",
                            "home_charges",
                            "kwh",
                            "home_kwh",
                            "refund",
                        )
                    ],
                )
        finally:
            await client.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Argument parser."""
    parser = argparse.ArgumentParser(prog="tronity-driver", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--secrets", help="file with User:/Passwd=/URL: lines (default ./.secrets)")
    parser.add_argument("--url", help=f"portal URL (default {DEFAULT_PORTAL_URL})")
    parser.add_argument("--api-url", help="API URL (default derived from the portal URL)")
    parser.add_argument("--no-cache", action="store_true", help="do not reuse/store the session")
    parser.add_argument("--format", choices=["table", "csv", "json"], default="table")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("login", help="check the credentials")
    sub.add_parser("logout", help="end the cached portal session")
    sub.add_parser("vehicles", help="list vehicles")
    sub.add_parser("cards", help="list charging rates")
    charges = sub.add_parser("charges", help="list charges")
    charges.add_argument("--from", dest="date_from", type=_date, help="YYYY-MM-DD (local)")
    charges.add_argument("--to", dest="date_to", type=_date, help="YYYY-MM-DD inclusive")
    charges.add_argument("--vehicle", help="VIN, id or name")
    charges.add_argument("--home-only", action="store_true", help="only reimbursable home charges")
    stats = sub.add_parser("stats", help="monthly statistics incl. reimbursement")
    stats.add_argument("--month", help="YYYY-MM (default: current month)")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except TronityError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
