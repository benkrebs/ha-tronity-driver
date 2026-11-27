# Architektur (final)

## 1. Überblick

```mermaid
flowchart LR
  subgraph TRONITY
    IDP[identity-*.tronity.io<br/>Cognito Managed Login]
    API[api-*.tronity.io /v1]
  end
  subgraph lib["PyPI: tronity-driver (HA-unabhängig)"]
    AUTH[auth.py] --> IDP
    AUTH --> API
    CLIENT[client.py] --> AUTH
    MODELS[models.py]
    SESS[sessions.py<br/>Session-Erkennung]
    REC[reconcile.py<br/>Zuordnung · Matching · Aggregate]
    CLI[cli.py] --> CLIENT
  end
  subgraph HA["custom_components/tronity_driver"]
    CF[config_flow.py<br/>Konto · Optionen · Subentries]
    COORD[coordinator.py<br/>TronityCoordinator]
    RM[reconciliation.py<br/>ReconciliationCoordinator]
    REC_ADP[recorder_data.py]
    LIVE[live.py<br/>ChargePointTracker]
    ENT[sensor · binary_sensor · calendar · event]
    STATS[statistics.py]
    STORE[(Store)]
  end
  METER[Zähler/Leistung<br/>Shelly · Wallbox] --> LIVE
  METER --> REC_ADP
  VEH[HA-Fahrzeug<br/>SoC · Ort · Ladestatus] --> REC_ADP
  VEH --> LIVE
  COORD --> CLIENT
  RM --> REC_ADP
  RM --> SESS
  RM --> REC
  COORD --> RM
  LIVE --> RM
  COORD --> ENT
  RM --> ENT
  LIVE --> ENT
  RM --> STATS
  COORD --> STATS
  COORD <--> STORE
  RM <--> STORE
```

## 2. Repository

```
ha-tronity-driver/
├─ custom_components/tronity_driver/      # einziger Ordner unter custom_components (Marketplace)
│  ├─ __init__.py  manifest.json  const.py  models.py (Runtime-Data)
│  ├─ config_flow.py  coordinator.py  reconciliation.py  recorder_data.py  live.py
│  ├─ entity.py  sensor.py  binary_sensor.py  calendar.py  event.py
│  ├─ statistics.py  services.py  services.yaml  diagnostics.py  icons.json
│  ├─ translations/{en,de}.json
│  └─ brand/{icon,icon@2x,logo}.png
├─ lib/                                   # PyPI-Paket tronity-driver
│  ├─ pyproject.toml
│  ├─ src/tronity_driver/{__init__,auth,client,models,exceptions,sessions,reconcile,cli,__main__}.py
│  └─ tests/
├─ tests/                                 # HA-Tests (pytest-homeassistant-custom-component)
├─ docs/  SPEC.md ARCHITECTURE.md PLAN.md API.md
├─ hacs.json  README.md  LICENSE  pyproject.toml (Dev/Lint/Test)
└─ .github/workflows/{ci.yml,release.yml}
```

Die Integration enthält eine Kopie der Bibliothek unter `custom_components/tronity_driver/api/`
(`scripts/sync_vendor.py`, CI prüft Gleichheit); `manifest.json` hat keine Requirements.
Release: Tag `vX.Y.Z` → GitHub-Release (Marketplace); PyPI-Upload der Bibliothek optional (`PUBLISH_PYPI`).

## 3. Bibliothek

### 3.1 Auth

`TronityAuth(session, email, password, portal_url, api_url=None, sid=None, on_sid_change=None)`

* `login()`: `POST /auth/login` → Cognito-Formular per **eigener kurzlebiger ClientSession** (eigener CookieJar) →
  `POST` Formular (csrf, username, password, cognitoAsfData) → Redirect-Code → `POST /auth/finalize` → `sid` aus
  `Set-Cookie`. Antwort 200 mit Formular → Fehlertext → `TronityAuthError`; Code-/TOTP-Feld → `TronityMfaRequiredError`;
  Formular/Redirect fehlt → `TronityLoginFlowError`.
* `request()`: sendet `Cookie: sid=…` explizit (kein Shared-Jar), bei 401 → `refresh()` → bei 401 `login()`; ein Retry.
  `asyncio.Lock` serialisiert Login/Refresh. Neue `sid` → `on_sid_change(sid)`.

### 3.2 Client & Modelle

`TronityClient(auth)`: `get_user`, `get_driver`, `get_vehicles`, `get_cards`, `get_addresses`, `get_charges(vehicle_id,
start, end)`, `get_charge`, `get_stats`, `get_stats_month`, `get_stats_year`, `trigger_sync`, `logout`.
Modelle: `@dataclass(frozen=True, slots=True)` mit `from_api()` (unbekannte Felder ignoriert) und `raw` für Persistenz.

### 3.3 Session-Erkennung (`sessions.py`)

Input: kumulative Zählerstände `[(t, kWh)]` (Zustände oder Stundenstatistik `state`), optional Leistung `[(t, W)]`.

1. Inkremente `d = v1 − v0` (Reset: `v1 < v0` → `d = v1`); Rate `d / Δt`.
2. **Ohne Leistung:** Inkrement zählt als Laden, wenn Rate ≥ Mindestleistung. Das erste Inkrement nach einer
   Ruhephase (Zähler meldet nur Änderungen) wird mit der Leistung des folgenden Inkrements auf den echten Beginn
   zurückgerechnet. **Mit Leistung:** Ladeintervalle = Leistung ≥ Mindestleistung; Energie aus
   Zählerständen interpoliert.
3. Cluster mit Pausen ≤ max. Pause → Session (start, end, kWh, Profil `[(t, kWh kumuliert ab 0)]` auf 5 min verdichtet).
4. Session ist **final**, wenn `end < now − max. Pause`; offene Session → `resume_at = start` (wird beim nächsten Lauf neu
   gelesen). Sessions < Mindestenergie werden verworfen.

### 3.4 Abgleich (`reconcile.py`)

Reine Funktionen auf serialisierbaren Dataclasses:

* `attribute_session(session, candidates: list[CandidateSignals], tronity_overlap: dict[vehicle, float])` → `vehicle_id | None, reason`.
* `reconcile(vehicles, charges, sessions, coverage, settings, now, tz)` →
  `ReconcileResult{charges: [ChargeMatch], unreimbursed: [UnreimbursedEnergy], vehicles: {id: VehicleSummary},
  charge_points: {id: ChargePointSummary}, sessions: [SessionAssignment]}`.
* Fenster: `[start − tol, end + tol]`, zu benachbarten Ladungen desselben Fahrzeugs in der Mitte geteilt.
  `energy_between(session, a, b)` interpoliert das Profil linear.
* Status/Schwellen gemäß SPEC R4–R6; Monatsaggregate je Fahrzeug (`month`, `previous_month`) und Ladepunkt.
* `not_before` (Vertragsstart): Ladungen und Sessions davor werden ignoriert.
* `reported_charges` (je Fahrzeug, aus `vehicle.py`): vom Fahrzeug selbst gemeldete Ladungen (Ladestatus/SoC)
  werden gegen alle TRONITY-Ladungen des Fahrzeugs geprüft → `VehicleChargeMatch` mit Status `matched`,
  `measured` (schon als nicht erstattete Session gelistet), `missing` oder `waiting`.

### 3.5 Fahrzeug-Ladungen (`vehicle.py`)

`detect_vehicle_charges(charging, soc, now, battery_kwh)`: Ladeintervalle aus dem Ladestatus (Pausen ≤ 30 min
zusammengefasst; ohne SoC-Anstieg verworfen), sonst Abschnitte steigenden Ladezustands (≥ 2 Prozentpunkte).
Energie ≈ ΔSoC × Akkukapazität. Die Integration liest die Daten inkrementell aus dem Recorder (SoC vor der
Recorder-Aufbewahrung aus Stundenstatistiken), ergänzt den Ort über den Tracker und speichert sie dauerhaft im
Session-Store (`vehicles`).

## 4. Integration

### 4.1 Laufzeitobjekte (`entry.runtime_data: TronityRuntimeData`)

| Objekt | Aufgabe |
|---|---|
| `TronityCoordinator` (DataUpdateCoordinator) | Portal-Abruf, Ladungs-Cache (Store), Sync-Trigger, neue Ladungen → Events, Statistik-Import TRONITY |
| `ReconciliationCoordinator` (DataUpdateCoordinator, 10 min) | Session-Log-Ingestion je Ladepunkt (Recorder), Signale, `reconcile()`, Events, Statistik-Import Abgleich |
| `ChargePointTracker` je Ladepunkt | State-Listener auf Zähler/Leistung, Live-Status, Live-Zuordnung; Session-Ende → Abgleich in 60 s |
| `TronityStore` | ein `Store` je Eintrag (`sid`, Ladungen, Sync-Zeiten, gemeldete Events, Statistik-Stunden) + Session-Store |

### 4.2 Datenfluss Abgleich

```mermaid
sequenceDiagram
  participant RC as ReconciliationCoordinator
  participant R as Recorder
  participant L as lib
  participant S as Store
  RC->>S: Session-Log (processed_until je Ladepunkt)
  RC->>R: Zählerstände seit processed_until (Zustände; älter als Purge → Statistik 'state' stündlich)
  RC->>L: detect_sessions() → finale Sessions + resume_at
  RC->>R: Signale je Session/Kandidat (Zone, Ladestatus, SoC)
  RC->>S: Sessions anhängen, processed_until = resume_at (log_start = erster Zählerwert)
  RC->>L: reconcile(Ladungen aus TronityCoordinator, Session-Log)
  RC-->>RC: Events für neue Status, Statistik-Import, Entitäten
```

### 4.3 Recorder-Zugriff (`recorder_data.py`)

* `state_changes_during_period(include_start_time_state=True)` im Recorder-Executor; Zustandswerte in kWh
  normalisiert (Wh/kWh/MWh über `unit_of_measurement`).
* Bereiche älter als `purge_keep_days` → `statistics_during_period(period="hour", types={"state"}, units={"energy":"kWh"})`.
* Signale: Ort (`device_tracker`/`person`: Zustand = Zonenname bzw. `home`; mit `latitude/longitude` → Distanz ≤
  Zonenradius), Ladestatus (`on`, `charging`, `true`, …), SoC (`float`).

### 4.4 Entitäten

* `TronityVehicleEntity` (TronityCoordinator), `VehicleReconEntity` (ReconciliationCoordinator + Tracker),
  `ChargePointEntity`; deklarative `EntityDescription`s mit `value_fn`/`attr_fn`.
* Ladepunkt-Entitäten werden mit `config_subentry_id` angelegt (fallen beim Löschen der Subentry weg). Abgleich-
  Entitäten eines Fahrzeugs liegen auf dessen Gerät im Haupteintrag (ein Gerät gehört genau einer Subentry) und werden
  beim Laden entfernt, wenn die Fahrzeugzuordnung gelöscht wurde.
* Geräte: Fahrzeug `identifiers={(DOMAIN, vin)}`, Ladepunkt `identifiers={(DOMAIN, "cp_<subentry_id>")}`.
* Große Attribute über `_unrecorded_attributes` vom Recorder ausgeschlossen.

### 4.5 Statistiken (`statistics.py`)

`async_add_external_statistics` (`mean_type` NONE/ARITHMETIC, `unit_class` energy bzw. None). Pro Statistik werden
Stundenwerte vollständig neu berechnet; geschrieben werden alle Stunden mit Beitrag plus zuvor geschriebene Stunden
(aus dem Store), sodass Änderungen/Löschungen konsistent werden. Import nur bei geändertem Inhalts-Hash.

### 4.6 Persistenz

```json
// tronity_driver.<entry_id>
{"sid": "...", "charges": {"<id>": {...raw...}}, "last_full_fetch": "...", "last_sync": {"<vehicle>": "..."},
 "notified": ["charge:<id>", "status:<id>:deviation", ...], "stat_hours": {"<statistic_id>": ["2026-11-01T07:00:00+00:00", ...]}}
// tronity_driver.<entry_id>.sessions
{"charge_points": {"<subentry_id>": {"log_start": "<erster Zählerwert>", "processed_until": "...", "quality": "state|hour",
  "sessions": [{"id": "...", "start": "...", "end": "...", "kwh": 23.1, "profile": [[ts, kwh], ...],
                "price": 0.31, "signals": {"<vehicle_id>": {"zone": 1.0, "charging": 0.9, "soc_delta": 82}}}]}}}
```

### 4.7 Fehlerbehandlung

| Situation | Verhalten |
|---|---|
| `TronityAuthError` | `ConfigEntryAuthFailed` → Reauth |
| `TronityMfaRequiredError` / `TronityLoginFlowError` | `ConfigEntryError` + Repair-Issue |
| Netz/5xx | `UpdateFailed` |
| Zähler-Entität fehlt / falsche Einheit | Ladepunkt-Entitäten `unavailable`, Repair-Issue, Abgleich für diesen Ladepunkt pausiert |
| Recorder nicht verfügbar | Abgleich `UpdateFailed`, TRONITY-Entitäten unberührt |

## 5. Tests

* **lib:** Modelle (anonymisierte Echtdaten), Auth (Login OK, falsches Passwort, MFA, Flow geändert, 401→Refresh→Relogin),
  Client-Queries, Session-Erkennung (Shelly-Raster, Stundenraster, Leistungssensor, Reset, offene Session),
  Abgleich (ok/deviation/tronity_only/no_data, geteilte Ladungen, nicht erstattet/waiting/geofence, zwei Fahrzeuge an einem
  Ladepunkt, Aggregate). Live-Smoke-Test `pytest -m live` mit `.secrets`.
* **Integration:** Config-/Reauth-/Optionen-/Subentry-Flows, Setup/Unload, Entitätswerte, Kalender, Events, Aktionen,
  Diagnostics, Abgleich mit simulierter Recorder-Historie.
