# Spezifikation: TRONITY Driver → Home Assistant (final, v1.0)

## 1. Ziel

1. **Bibliothek + CLI `tronity-driver`** (PyPI): liest aus dem TRONITY-Driver-Portal (z. B. `lim.tronity.io`) alle
   Fahrzeuge, Ladevorgänge (Ort, Zeit, SoC, kWh, Tarif, Preis, Kosten, VIN) und Erstattungssummen aus und enthält den
   HA-unabhängigen Abgleichsalgorithmus.
2. **Home-Assistant-Integration `tronity_driver`** (Marketplace/HACS): jedes TRONITY-Fahrzeug als Gerät mit
   Entitäten, Kalender, Ereignissen, Langzeitstatistiken.
3. **Abgleich** der von TRONITY erstatteten Heimladungen gegen die in Home Assistant gemessene Energie – flexibel
   konfigurierbar für beliebige Energiequellen (Shelly, Wallbox, Zwischenzähler) und **mehrere Fahrzeuge**, die über
   HA-Signale (Ort, Ladezustand, Ladestatus) den Messungen zugeordnet werden.

Die Integration richtet sich an alle TRONITY-Driver-Nutzer (nicht nur an diese Installation): komplette UI-Konfiguration,
keine YAML, de/en-Übersetzungen.

## 2. Entscheidungen

| Thema | Entscheidung | Begründung |
|---|---|---|
| Portalzugriff | interne REST-API + headless Cognito-Login | keine Browser-Abhängigkeit, verifiziert (siehe [API.md](API.md)) |
| Paketierung | Bibliothek `tronity-driver` (Quelle `lib/`) wird **in die Integration kopiert** (`custom_components/tronity_driver/api/`, per Skript + CI-Check synchron); PyPI-Veröffentlichung optional | Installation ohne externe Abhängigkeit (Entscheidung nach erstem Install-Fehler ohne PyPI-Paket); CLI bleibt separat nutzbar |
| Repo-Struktur | Marketplace-konform: `custom_components/tronity_driver/`, `hacs.json`, `README.md`, `brand/` im Integrationsordner; Bibliothek unter `lib/` (wird vom Marketplace ignoriert) | Marketplace installiert nur den ersten Ordner unter `custom_components/` |
| Mindestversion | Home Assistant 2026.10, Python 3.14 (Integration), Python ≥ 3.12 (Bibliothek/CLI) | Config-Subentries, `probatio`-Schemas, Marketplace ab 2026.11 |
| Konfiguration | Haupteintrag = TRONITY-Konto; **Subentries** „Ladepunkt“ und „Fahrzeugzuordnung“ | übersichtliche UI, beliebig viele Ladepunkte/Fahrzeuge, einzeln editierbar |
| HA-Messdaten | eigenes, persistentes **Session-Log** je Ladepunkt, gespeist aus dem Recorder (Zustände, Fallback Stundenstatistik) | unabhängig vom Recorder-Purge (Default 10 Tage); Backfill nach Ausfall |

## 3. Begriffe

| Begriff | Definition |
|---|---|
| Ladung | `Charge` aus TRONITY |
| Heimladung | Ladung mit Ladetarif (Card) `category == "Home"` |
| abgerechnete Energie | `kWhFinal ?? kWhBill ?? kWh` |
| Erstattung | `cost` einer Heimladung |
| Erstattungspreis | `cost / kWhFinal`, sonst Preis der aktiven Home-Card |
| Ladepunkt | HA-Energiequelle (kumulativer kWh-Zähler, optional Leistung, Zone, Strompreis) |
| Session | aus dem Ladepunkt-Zähler erkannter zusammenhängender Ladezeitraum mit Energieprofil |
| Zuordnung | Session → Fahrzeug über HA-Signale und zeitliche Überlappung mit TRONITY-Ladungen |

## 4. Funktionale Anforderungen

### 4.1 Bibliothek `tronity_driver`

| ID | Anforderung |
|---|---|
| A1 | Login E-Mail/Passwort; Portal-URL konfigurierbar (Default `https://lim.tronity.io`), API-URL abgeleitet (`https://api-<sub>.tronity.io`) oder explizit. |
| A2 | Session: `sid` wiederverwenden/exportieren, `401` → Refresh → Re-Login (einmal), Lock gegen parallele Logins, Logout. |
| A3 | Abruf: Benutzer, Fahrer/Fleet, Fahrzeuge, Ladetarife, Adressen, Ladungen (Zeitraum/Fahrzeug), Einzelladung, Stats gesamt/Monat/Jahr, BMW-Sync-Trigger. |
| A4 | Typisierte, tolerante Modelle mit abgeleiteten Feldern (Kategorie, `is_home`, abgerechnete Energie, Verlustfaktor, Adresse, Erstattungspreis). |
| A5 | Fehlerklassen: `TronityAuthError`, `TronityMfaRequiredError`, `TronityLoginFlowError`, `TronityApiError`, `TronityConnectionError`. |
| A6 | Session-Erkennung aus Zählerreihen (`detect_sessions`), optional mit Leistungsreihe. |
| A7 | Abgleich (`reconcile`): Zuordnung Session → Fahrzeug, Matching gegen Heimladungen, Status, Monatsaggregate – rein, deterministisch, JSON-serialisierbar. |
| A8 | CLI `tronity-driver`: `login`, `vehicles`, `cards`, `charges [--from --to --vehicle --home-only --format table/csv/json]`, `stats [--month]`, `logout`; Credentials aus `--secrets`, Env oder Prompt; Session-Cache (0600). |

### 4.2 Integration – Konfiguration (UI)

**Haupteintrag (Config-Flow):** E-Mail, Passwort, Portal-URL (erweitert: API-URL). Validierung per Login, `unique_id` =
TRONITY-User-ID. Reauth bei ungültigen Zugangsdaten, Reconfigure für URL/Passwort.

**Optionen (Schieberegler, in Abschnitten):**

| Abschnitt | Option | Bereich | Default |
|---|---|---|---|
| Abruf | Abrufintervall TRONITY | 10–360 min | 30 |
| | BMW-/OEM-Sync anstoßen | an/aus | an |
| | Sync-Intervall | 60–1440 min | 60 |
| Abgleich | Auffällig ab Abweichung | 0–50 % | 10 |
| | und mindestens | 0–5 kWh | 0,5 |
| | Zeittoleranz Ladefenster | 0–60 min | 10 |
| | Wartezeit auf TRONITY-Ladung | 1–72 h | 12 |
| Session-Erkennung | Mindestleistung | 50–3000 W | 300 |
| | Max. Pause innerhalb einer Session | 5–120 min | 20 |
| | Mindestenergie je Session | 0,1–5 kWh | 0,5 |
| | Rückwirkender Import beim Einrichten | 7–400 Tage | 62 |

**Subentry „Ladepunkt“ (beliebig viele):** Name, Energiezähler (`sensor`, `device_class: energy`, Pflicht), Leistung
(`sensor`, `power`, optional), Zone (Default `zone.home`), Strompreis: Entität (€/kWh) *oder* Festpreis (optional).
`unique_id` = Zähler-Entität. Wechsel Shelly → Wallbox: neuen Ladepunkt anlegen, alten behalten (Historie bleibt) oder löschen.

**Subentry „Fahrzeugzuordnung“ (je TRONITY-Fahrzeug höchstens eine):** TRONITY-Fahrzeug (Auswahl, VIN), HA-Fahrzeuggerät
(optional; automatisch vorgeschlagen, wenn ein Gerät die VIN als Identifier/Seriennummer trägt), danach mit Vorschlägen
aus diesem Gerät: Ladezustand (`sensor`, `battery`), Ort (`device_tracker`/`person`), Ladestatus (`binary_sensor`
oder `sensor`), erlaubte Ladepunkte (Mehrfachauswahl, leer = alle). `unique_id` = VIN.

Jede Änderung an Optionen/Subentries lädt den Eintrag neu.

### 4.3 Integration – Datenabruf & Persistenz

| ID | Anforderung |
|---|---|
| H1 | Polling im Abrufintervall: Benutzer, Fahrer, Fahrzeuge, Ladetarife, Ladungen (letzte 62 Tage; Vollabruf beim Start und 1×/Tag), Monats-/Jahresstats je Fahrzeug. |
| H2 | OEM-Sync-Trigger (`refresh-bmw`) je Fahrzeug höchstens im Sync-Intervall. |
| H3 | Persistenz: `sid`, Ladungs-Cache, Session-Logs je Ladepunkt (dauerhaft; Profile älter als 400 Tage werden verdichtet), bereits gemeldete Ereignisse, geschriebene Statistikstunden. HA-Neustart erzeugt keinen neuen Portal-Login. |
| H4 | Auth-Fehler → Reauth; Portal-/Netzfehler → Entitäten behalten letzte Werte bis Coordinator-Fehler; geänderter Login-Flow → Repair-Issue. |

### 4.4 Abgleich

| ID | Anforderung |
|---|---|
| R1 | **Session-Log:** je Ladepunkt werden Zählerstände aus dem Recorder seit `processed_until` gelesen (Zustände; älter als Purge → Stundenstatistik), Sessions erkannt (Mindestleistung, Pause, Mindestenergie; mit Leistungssensor genauere Grenzen) und mit 5-min-Energieprofil gespeichert. Erstimport rückwirkend (Option). |
| R2 | **Signale je Session und Kandidat** (Fahrzeuge, denen der Ladepunkt erlaubt ist) aus der Recorder-Historie: Anteil der Zeit in der Zone, Anteil „lädt“, SoC-Zuwachs. |
| R3 | **Zuordnung nur mit Beleg:** Eine Session gehört einem Fahrzeug nur, wenn eine TRONITY-Ladung dieses Fahrzeugs **am Ladepunkt** (Heimtarif oder Position in der Zone + 250 m) mindestens 50 % der Session abdeckt, sein Ladestatus „lädt“ meldet oder sein SoC steigt. „Ist zu Hause“ allein reicht nicht (anderes Auto am selben Ladepunkt, z. B. i3 ohne TRONITY). Ausgeschlossen: Fahrzeug nachweislich nicht in der Zone, SoC sinkt, oder TRONITY zeigt zur selben Zeit eine Ladung an einem anderen Ort (z. B. Arbeit). Mehrere belegte Kandidaten: Score 3·Überlappung + 2·Ladestatus + 2·SoC + 1·Zone, Vorsprung ≥ 0,5; sonst „nicht zugeordnet“ (= anderes Fahrzeug). |
| R4 | **Matching je Heimladung:** HA-Energie der zugeordneten Sessions im Fenster `[start − Toleranz, end + Toleranz]` (zu Nachbarladungen in der Mitte begrenzt, Profil-Interpolation). Ergebnis: `ha_kwh`, `Δ kWh = TRONITY − HA`, `Δ % = Δ/HA`, `Δ € = Δ kWh × Erstattungspreis`, tatsächliche Kosten (falls Preis konfiguriert). |
| R5 | **Status je Heimladung:** `ok`, `deviation` (|Δ %| > Schwelle **und** |Δ kWh| > Schwelle), `tronity_only` (keine HA-Energie), `no_data` (nicht jeder erlaubte Ladepunkt hat lückenlose Daten für das Fenster – das Log beginnt erst mit dem ersten Zählerwert und rückt nur bei verfügbarem Zähler vor). |
| R6 | **Nicht erstattete Energie:** Session-Energie eines Fahrzeugs außerhalb aller Heimladungsfenster ≥ Mindestenergie → `waiting` (innerhalb Wartezeit) bzw. `not_reimbursed`; Hinweis `geofence`, wenn TRONITY zur selben Zeit eine Nicht-Heim-Ladung hat. Wert in € = kWh × Erstattungspreis der aktiven Home-Card. Sessions nach der letzten TRONITY-Synchronisierung (`lastSyncAt`) bleiben `waiting` (Hinweis „TRONITY noch nicht synchronisiert“). |
| R7 | **Monatsaggregate** je Fahrzeug und je Ladepunkt (lokale Zeitzone), siehe §5. |
| R8 | **Ereignisse** (einmalig je Ladung/Session): neue Ladung, neue Heimladung, Abweichung, nicht erstattet, nur TRONITY. |
| R9 | Abgleich läuft nach jedem TRONITY-Abruf, alle 10 min und 1 min nach Ende einer Live-Session. |

### 4.5 Live-Status

Je Ladepunkt: „lädt“, wenn Leistung ≥ Mindestleistung (mit Leistungssensor) bzw. der Zähler innerhalb der letzten
Pause-Zeit mit ≥ Mindestleistung gestiegen ist. Aktuelle Session-Energie und Live-Zuordnung zum Fahrzeug (aktuelle
Signale). Je Fahrzeug: „Heimladung aktiv“ und **Status Heimladevorgang** (eigene Enum-Entität):

| Zustand | Bedeutung |
|---|---|
| `charging` | Live-Session am Ladepunkt, diesem Fahrzeug zugeordnet |
| `waiting` | letzte Session beendet, TRONITY-Ladung steht noch aus |
| `ok` | letzte Heimladung abgeglichen, unauffällig |
| `deviation` | letzte Heimladung auffällig |
| `not_reimbursed` | letzte Session ohne TRONITY-Heimladung nach Wartezeit |
| `tronity_only` | letzte TRONITY-Heimladung ohne HA-Messung |
| `no_data` | keine ausreichenden HA-Daten |

### 4.6 Aktionen

`tronity_driver.refresh`, `tronity_driver.get_charges` (Zeitraum, VIN, Kategorie → Response mit allen Feldern inkl. VIN),
`tronity_driver.get_reconciliation` (Zeitraum, VIN → Ladungen mit Abgleich, nicht erstattete Sessions, Aggregate).

## 5. Entitäten

Namen per `translation_key` (de/en), `has_entity_name`. „Monat“-Werte: `state_class: total` mit `last_reset` = Monatsbeginn
(Langzeitstatistik je Monat), „letzte“-Werte ohne State-Class, Abweichungen je Ladung `measurement` (Statistik
Mittel/Min/Max).

### 5.1 Gerät je TRONITY-Fahrzeug (immer)

| Key | Einheit | Inhalt |
|---|---|---|
| `last_charge_energy` | kWh | abgerechnete Energie letzte Ladung; Attribute: alle Ladungsdetails inkl. VIN |
| `last_charge_cost` | € | |
| `last_charge_end` | Zeitstempel | |
| `last_charge_category` | Enum | home/company/public/private/supercharger/unassigned |
| `last_charge_location` | Text | |
| `last_home_charge_energy`, `last_home_charge_cost`, `last_home_charge_end` | kWh/€/Zeit | |
| `charges_month`, `home_charges_month` | Anzahl | Attribute je Kategorie |
| `energy_month`, `home_energy_month` | kWh | |
| `refund_month`, `refund_previous_month`, `refund_year` | € | |
| `home_energy_previous_month`, `home_energy_year`, `energy_year` | kWh | |
| `avg_home_charge_energy_month` | kWh | Ø je Heimladung |
| `loss_factor_month` | % | Ø Aufschlag abgerechnet vs. Batterie (Heimladungen) |
| `charging_duration_month` | h | |
| `home_tariff` | €/kWh | aktive Home-Card |
| `odometer` | km | letzte Ladung |
| `battery_capacity` (diag.) | kWh | |
| `last_sync` (diag.) | Zeitstempel | `lastSyncAt` |
| `binary_sensor.sync_stale` (diag.) | Problem | `lastSyncAt` > 24 h |
| `calendar.charges` | | alle Ladungen (+ nicht erstattete Sessions), Beschreibung inkl. Abgleich |
| `event.charge` | | `new_charge`, `new_home_charge`, `deviation`, `not_reimbursed`, `tronity_only` |

### 5.2 Zusätzlich bei Fahrzeugzuordnung (Subentry)

| Key | Einheit | Inhalt |
|---|---|---|
| `binary_sensor.home_charging` | lädt | live |
| `home_charging_state` | Enum | §4.5 |
| `last_deviation_percent`, `last_deviation_energy`, `last_deviation_cost` | %, kWh, € | letzte abgeglichene Heimladung (Statistik je Ladung) |
| `deviation_month_percent`, `deviation_month_energy`, `deviation_month_cost` | %, kWh, € | Monat |
| `measured_home_energy_month`, `measured_sessions_month` | kWh, Anzahl | zugeordnete HA-Sessions |
| `not_reimbursed_month_count`, `not_reimbursed_month_energy`, `not_reimbursed_month_cost` | Anzahl, kWh, € | |
| `actual_cost_month`, `refund_balance_month` | € | nur mit Strompreis: tatsächliche Kosten, Erstattung − Kosten |
| `binary_sensor.reconciliation_problem` | Problem | Auffälligkeiten im laufenden Monat (Attribute: Liste) |

### 5.3 Gerät je Ladepunkt (Subentry)

`binary_sensor.charging`, `session_energy` (laufend), `session_vehicle` (Live-Zuordnung), `last_session_energy`,
`last_session_end`, `last_session_vehicle`, `sessions_month`, `energy_month`, `unassigned_energy_month`.

### 5.4 Externe Langzeitstatistiken (je VIN)

`tronity_driver:<vin>_energy`, `_home_energy`, `_refund` (Summen, stündlich über die Ladedauer verteilt);
bei Zuordnung zusätzlich `_measured_home_energy` (aus Session-Profil), `_deviation_energy`, `_deviation_cost`
(Summen zur Endstunde) und `_deviation_percent` (Mittelwert zur Endstunde) → Verlauf der Abweichung je Ladung.

### 5.5 Dashboard-Karte

`custom:tronity-driver-card` wird von der Integration selbst ausgeliefert und registriert (kein separater
Download). Daten über WebSocket `tronity_driver/dashboard` (Fahrzeug, Live-Status, Monatswerte, Summen, letzte
Ladungen, nicht erstattete Sessions) und `tronity_driver/vehicles` (Editor). Reiter Übersicht / Verlauf /
Ladungen. Übersicht als Energiefluss *laut Fahrzeug → gemessen → abgerechnet (kWh, €)* mit Δ absolut/%; Ladungsliste mit Filterpillen (Zuhause, HA-Zonen, andere Orte, Abrechnung fehlt) und Sortierung (neueste, Menge); offene Vorgänge mit Begründung/Beleg. Farben der Abweichung richten sich nach der konfigurierten Schwelle.

### 5.6 Datenerhalt

* Fahrzeuge, die nicht mehr im Portal sind (Fahrzeugwechsel), bleiben mit allen Ladungen erhalten (Gerät und
  Entitäten zeigen die letzten Werte; Gerät kann manuell entfernt werden, Daten bleiben).
* Ladungen werden nur ersetzt/entfernt, solange ihr Fahrzeug im Portal ist.
* Gelöschte Ladepunkte werden archiviert: Sessions zählen weiter für ihre Zeit (`Coverage.active_until`).
* Archiv im Store: Abgleich je Ladung, nicht erstattete Sessions, Monatswerte je VIN – wird nie gelöscht.

## 6. Nicht-funktionale Anforderungen

* Last: ≈ 5–8 Requests je Abruf, Login nur bei Bedarf.
* Sicherheit: Passwort nur im Config-Entry, `sid` im Store, keine Secrets in Logs, Diagnostics geschwärzt.
* Qualität: ruff, mypy (Bibliothek strict), pytest; Bibliothek ≥ 85 % Coverage; HA-Tests für Flows, Setup,
  Entitäten, Aktionen, Abgleich. Orientierung an Quality-Scale „Silver“.
* Zeit: intern UTC; Monatsgrenzen in der HA-Zeitzone.

## 7. Grenzen v1

* Gleichzeitiges Laden zweier Fahrzeuge **am selben Zähler** wird nicht aufgeteilt (Session geht an den besten Kandidaten).
* MFA (TOTP) wird erkannt und gemeldet, aber noch nicht unterstützt.
* Hat TRONITY eine Heimladung gar nicht erfasst, wird sie nur erkannt, wenn Ladestatus oder SoC des Fahrzeugs in HA
  konfiguriert sind.
* Ladeverluste: TRONITY liefert die Energie in der Batterie (OEM) und rechnet über das TCU-Modell einen Aufschlag
  (bei 2-kW-Schukoladung ca. 20–28 %). Die Karte zeigt mit Zähler die gemessenen Verluste (Zähler vs. Batterie).
* Ladekurve von TRONITY ist unbekannt → TRONITY-Statistiken werden gleichmäßig über die Ladedauer verteilt.
* Energie unterhalb der Mindestleistung (Standby, Ausklingen am Ladeende) verlängert keine Session und zählt nur,
  wenn sie zwischen zwei Ladeinkrementen liegt.
