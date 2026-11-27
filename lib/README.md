# tronity-driver (unofficial)

> **Independent community project – not developed, endorsed or supported by TRONITY GmbH.** For fleet drivers
> who use the *TRONITY Driver* portal (`https://lim.tronity.io`); private TRONITY users should use the official
> [TRONITY app](https://www.tronity.io/tronity-app/app-uebersicht) and TRONITY's
> [Home Assistant integration](https://github.com/tronity/homeassistant). The portal API is undocumented and
> automated access may conflict with the [TRONITY terms](https://www.tronity.io/agb) (section 10). Use at your
> own risk – see the [disclaimer](https://github.com/benkrebs/ha-tronity-driver#disclaimer-and-legal-notes).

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
License: [MIT](LICENSE).
