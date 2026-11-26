# tronity-driver

Async Python client and CLI for the TRONITY Driver portal (e.g. `https://lim.tronity.io`): vehicles, charging
sessions (time, place, SoC, energy, tariff, cost, VIN), monthly reimbursement statistics – plus pure helpers to
detect charging sessions from energy-meter readings and reconcile them against TRONITY home charges.

Uses the portal's internal API (not officially documented). Read-only, apart from login/refresh/logout and the
OEM sync trigger the portal itself uses.

```bash
pip install tronity-driver
tronity-driver --secrets .secrets charges --from 2026-10-01 --format csv
```

```python
import aiohttp
from tronity_driver import TronityAuth, TronityClient

async with aiohttp.ClientSession() as session:
    client = TronityClient(TronityAuth(session, "me@example.com", "secret"))
    for vehicle in await client.get_vehicles():
        charges = await client.get_charges(vehicle_id=vehicle.id)
```

Used by the Home Assistant integration [ha-tronity-driver](https://github.com/benkrebs/ha-tronity-driver).
