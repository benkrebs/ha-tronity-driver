# TRONITY Driver for Home Assistant (unofficial)

> [!IMPORTANT]
> **This is an independent community project. It is not developed, endorsed, supported or affiliated with
> TRONITY GmbH.** "TRONITY" is used only to describe which service the software works with; all trademarks
> belong to their owners. The integration uses an undocumented internal API of the portal – **use it at your
> own risk** and read the [disclaimer](#disclaimer-and-legal-notes) first.

## Who this is for

This integration is **only for drivers of a company fleet** whose employer reimburses home charging through
the **TRONITY Driver** portal. Check the address you sign in at:

| You sign in at … | Use |
|---|---|
| **`https://lim.tronity.io`** (TRONITY Driver, fleet home-charging reimbursement) | this integration |
| another `*.tronity.io` driver portal of your fleet | possibly this integration – try it with *Portal URL*, no guarantee |
| `https://app.tronity.io` or the TRONITY mobile app (private TRONITY account) | **not this integration** – use the official [TRONITY app](https://www.tronity.io/tronity-app/app-uebersicht) ([iOS](https://apps.apple.com/de/app/tronity/id1549509183), [Android](https://play.google.com/store/apps/details?id=com.tronity)) and the official [TRONITY Home Assistant integration](https://github.com/tronity/homeassistant) published by TRONITY |
| `https://fleet.tronity.io` (fleet manager) | not supported |

## What it does

Brings your **TRONITY Driver** portal into Home Assistant and **compares the reimbursed home charges with the
energy your own meter measured**.

- Every TRONITY vehicle becomes a device: last charge (energy, cost, place, category), monthly/yearly energy and
  refund, home charging rate, odometer, a calendar with all charges, and an event entity for new charges.
- Add any number of **charge points** (Shelly plug, wallbox, sub-meter …) and **map vehicles** to their Home
  Assistant entities (state of charge, location, charging status). Several vehicles can share a charge point,
  and a vehicle can use several charge points (e.g. Shelly and wallbox side by side).
- Per home charge: measured vs. billed energy, deviation in %, kWh and money, and a configurable "conspicuous"
  threshold (sliders). Measured home charging that has no reimbursed charge in TRONITY is detected as well.
- **Charges missing in TRONITY:** charges the vehicle itself reported in Home Assistant (charging status / state
  of charge) – at home or anywhere else – without a TRONITY charge at that time are listed as open items.
- Long-term statistics back-dated to when charging happened (Energy dashboard ready).

The integration only reads your own data with your own login, polls gently (default every 30 minutes) and
reuses the login for days.

<!-- ha-marketplace:exclude-start -->
## Installation

**Marketplace / HACS:** add `https://github.com/benkrebs/ha-tronity-driver` as a custom repository (category
*Integration*), install *TRONITY Driver (unofficial)*, then add the integration under *Settings → Devices &
services*.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=tronity_driver)

**Manual:** copy `custom_components/tronity_driver` into your `config/custom_components` folder and restart.
<!-- ha-marketplace:exclude-end -->

## Configuration

1. **Account** – email, password and portal URL of the TRONITY Driver portal.
2. **Charge point** (button *Add charge point* on the integration page) – the cumulative energy sensor
   (kWh) that measures home charging; optionally a power sensor (exact session boundaries), the zone, and an
   electricity price (entity or fixed) for the actual cost. Add as many as you have (Shelly now, wallbox
   later); a removed charge point keeps its history.
3. **Vehicle mapping** (button *Map vehicle*) – pick the TRONITY vehicle; the matching Home Assistant vehicle
   device is suggested via the VIN and its state-of-charge, location and charging entities are pre-filled.
   Leave *Charge points* empty to allow every charge point, including ones added later.
   A measured session only counts for the vehicle with evidence: a TRONITY charge of that vehicle at the same
   time, its charging status or a rising state of charge. Other cars using the same charge point are shown as
   *unassigned / other vehicles*. With charging status or SoC the integration also detects the vehicle's own
   charges (incl. location) and reports those TRONITY does not have.
4. **Options** – polling interval, manufacturer sync, **contract start** (default: day of the first TRONITY
   charge; everything before it is ignored), deviation thresholds, time tolerance, waiting time for TRONITY,
   session detection (minimum power, pause, minimum energy) and history import.

## Dashboard card

The integration brings its own card – no extra installation. Add *TRONITY Driver* in the card picker or:

```yaml
type: custom:tronity-driver-card
vin: WBA00000000000001   # optional (default: first vehicle), or `entity: sensor.x3_…`
default_tab: overview    # overview | history | charges | statistics
default_period: month    # month | quarter | year | all
charges_view: table      # table | gallery
```

Every view has a period bar: previous / next / today and month, quarter, year or all. The button in the header
reads the portal and reconciles right away (same as `tronity_driver.refresh`).

- **Overview:** home charging of the period as a flow *per vehicle → measured → billed* (kWh and €) with
  losses and TRONITY delta, refund, *billing missing* and *missing in TRONITY* (click → the matching charges),
  balance with an electricity price.
- **History:** charts for energy (vehicle, measured, billed), refund vs. actual cost and deviation, and a table
  per month/quarter/year with the deltas below the values (green positive, red negative; %, kWh, €).
- **Charges:** table or gallery; per charge *per vehicle (battery) / measured / billed (kWh, €)* with the deltas
  below the values (%, kWh, €), charge point and charging power. Place pills *Home*, your Home Assistant zones
  (e.g. *Work*) and *Other* are all active by default – deselect one to hide its charges; the sums of the shown
  charges are on top. Status filter *all / not reimbursed / missing in TRONITY*, sorting (newest, amount). Open
  items explain why (charge missing in TRONITY, home rate missing, TRONITY not synced yet) and which evidence
  links them to the vehicle.
- **Statistics:** energy charged and differences (TRONITY vs. measured, loss measured vs. vehicle, TRONITY vs.
  vehicle) per week, month, quarter or year; charging speed classes with energy, average power and losses; a
  scatter plot of the loss against the charging power. The place pills apply here as well.

## Long-term data

Nothing is thrown away: charges and vehicles stay when a vehicle leaves TRONITY (vehicle change), the sessions
of a removed charge point (e.g. Shelly replaced by a wallbox) keep counting for the past, and every
reconciliation result (per charge and per month) is archived – deviations, refunds and unreimbursed energy
remain available in the card, the actions and the long-term statistics. For vehicles that are still mapped,
the archive is rebuilt from the complete current result on every reconciliation, so figures of an older
version or from before the contract start do not linger.

## Entities

| Device | Highlights |
|---|---|
| Vehicle (always) | last charge energy/cost/end/category/location, last home charge, charges & home charges this month, energy/home energy/refund this month, last month, this year, average home charge, billed charging losses, charging time, home rate, odometer, calendar, charge events |
| Vehicle (mapped) | *Home charging* state (`charging`, `waiting`, `ok`, `deviation`, `not_reimbursed`, `tronity_only`, `no_data`), charging at home, last deviation (% / kWh / money), monthly deviation, measured home energy and sessions, not reimbursed count/energy/amount, actual cost and refund balance (with a price), reconciliation finding |
| Charge point | charging, current session energy and vehicle, last session, sessions/energy this month, unassigned energy |

Events (`event` entity and bus event `tronity_driver_event`): `new_charge`, `new_home_charge`, `deviation`,
`not_reimbursed`, `tronity_only`.

## Actions

- `tronity_driver.refresh` – read the portal and reconcile now.
- `tronity_driver.get_charges` – all charges of a period (VIN, place, energy, rate, cost) as response data.
- `tronity_driver.get_reconciliation` – per-charge reconciliation, unreimbursed sessions, charges the vehicle
  reported (with their TRONITY status) and monthly figures.

```yaml
automation:
  - alias: Notify about reimbursement deviations
    triggers:
      - trigger: state
        entity_id: event.x3_charge_events
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.event_type in ['deviation', 'not_reimbursed'] }}"
    actions:
      - action: notify.mobile_app_phone
        data:
          message: >
            {{ trigger.to_state.attributes.event_type }}:
            TRONITY {{ trigger.to_state.attributes.tronity_kwh | default('-') }} kWh,
            measured {{ trigger.to_state.attributes.ha_kwh | default(trigger.to_state.attributes.kwh) }} kWh
```

## Library and CLI

The portal client is a separate package, [`tronity-driver`](lib/README.md) (the integration bundles a copy):

```bash
pip install ./lib   # or from PyPI once published
tronity-driver --secrets .secrets charges --from 2026-10-01 --home-only --format csv
```

## Development

```bash
uv venv --python 3.14 && uv pip install -e lib "pytest-homeassistant-custom-component==0.13.375" ruff mypy
.venv/bin/pytest lib/tests && .venv/bin/pytest tests
```

The integration ships its own copy of the library in `custom_components/tronity_driver/api/` (no PyPI
dependency). `lib/src/tronity_driver` is the source of truth; after changing it run
`python scripts/sync_vendor.py` (CI fails if the copy is outdated).

Releases: bump the version in `lib/pyproject.toml`, `lib/src/tronity_driver/const.py` and `manifest.json`,
sync the copy, push a tag `vX.Y.Z` – the workflow creates the GitHub release the Marketplace installs (and
publishes the library to PyPI if the repository variable `PUBLISH_PYPI` is `true`).

## Disclaimer and legal notes

*Not legal advice – the following describes the author's understanding (German/EU law) and how the project
was built. If in doubt, ask TRONITY or your fleet manager before using it.*

- **No affiliation.** This project is not provided, endorsed or supported by TRONITY GmbH or by any fleet or
  employer. Do not contact TRONITY support about it; report problems in this repository.
- **Use at your own risk.** The software is provided "as is", without warranty of any kind (see
  [LICENSE](LICENSE)). The authors are not liable for damage, data loss, blocked accounts, wrong figures or
  any financial consequences.
- **Undocumented API.** The portal has no public API. The integration talks to the same internal endpoints
  that the portal's web page uses in your browser; they can change or be shut down at any time, which will
  break the integration.
- **How the API was analysed.** Only by observing the network traffic of the author's own, regular browser
  login and by reading the JavaScript that the portal sends to every browser. No program was decompiled, no
  access control, rate limit or copy protection is circumvented, and no data of other users is accessed –
  the integration signs in with *your* credentials exactly like the browser does and identifies itself with
  its own User-Agent. Observing and testing how a program works as a lawful user (§ 69d (3) UrhG,
  Art. 5 (3) Directive 2009/24/EC) and gaining know-how by observing a publicly available product
  (§ 3 (1) no. 2 GeschGehG) are generally permitted. This repository contains no code, logos or other
  assets of TRONITY; [docs/API.md](docs/API.md) only describes the observed interface for interoperability.
- **TRONITY terms of use.** TRONITY's general terms ([AGB](https://www.tronity.io/agb), version 1.2 of
  25.05.2023, section 10) permit individual use only and prohibit retrieving, evaluating or storing content
  "in systematic or automated form"; TRONITY reserves the right to block the account and to claim damages.
  Your fleet contract or employer policies may contain further rules. Automated polling by this integration
  can therefore breach your contract with TRONITY even though it only reads your own data. **You alone are
  responsible for checking whether you may use it** – ask TRONITY or your fleet manager for consent if in
  doubt. The integration keeps the load low (one login reused for days, polling every 10–360 min,
  manufacturer sync at most hourly, read-only apart from login/logout and that sync trigger).
- **Results are indicative.** Deviations are computed from your own Home Assistant sensors (e.g. a Shelly
  plug), which are usually not calibrated meters under German weights-and-measures law (MessEG). Figures
  of this integration are not a legally binding basis for billing or reimbursement claims; clarify
  discrepancies with your fleet manager using the official portal data.
- **Privacy.** Credentials, session cookie and all data stay in your Home Assistant instance and are only
  sent to the TRONITY servers. Diagnostics downloads redact personal data.
- **Rights holders.** If TRONITY GmbH objects to this project, please open an issue or write to
  mail@benkrebs.de – the project will be adjusted or taken down.

**Kurzfassung (Deutsch):** Inoffizielles Community-Projekt, nicht von der TRONITY GmbH. Nur für
Flotten-Fahrer, die sich im *TRONITY Driver*-Portal (`https://lim.tronity.io`) anmelden – private
TRONITY-Nutzer verwenden die offizielle [TRONITY-App](https://www.tronity.io/tronity-app/app-uebersicht) und die
offizielle [Home-Assistant-Integration von TRONITY](https://github.com/tronity/homeassistant). Die Integration
nutzt eine undokumentierte interne Schnittstelle; automatisierte Abrufe können gegen die
[AGB von TRONITY](https://www.tronity.io/agb) (Ziffer 10) verstoßen und zur Sperrung des Kontos führen.
Nutzung auf eigene Gefahr und eigene Verantwortung, ohne Gewährleistung. Messwerte aus Home Assistant sind
nicht geeicht und keine verbindliche Abrechnungsgrundlage.

## License

[MIT](LICENSE) – free to use, copy, modify and distribute, also commercially, as long as the copyright and
license notice are kept. The library in `lib/` is MIT licensed as well ([lib/LICENSE](lib/LICENSE)).
