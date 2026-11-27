# TRONITY Driver – Schnittstellenbeschreibung (inoffiziell)

Stand: 2026-11-26, ermittelt durch Beobachtung des Netzwerkverkehrs des eigenen, regulären Browser-Logins und aus
dem JavaScript, das `https://lim.tronity.io` an jeden Browser ausliefert (Vue 3 + Vuetify, generierter
OpenAPI-Client); verifiziert per Login mit dem eigenen Konto. **Keine offizielle, dokumentierte API** – kann sich
ohne Ankündigung ändern.

> **Rechtlicher Hinweis:** Inoffizielle Beschreibung zur Herstellung der Interoperabilität, nicht von der
> TRONITY GmbH autorisiert. Kein Code, keine Grafiken oder sonstigen Inhalte von TRONITY; keine Umgehung von
> Zugangs- oder Schutzmechanismen, kein Zugriff auf fremde Daten. Die [AGB von TRONITY](https://www.tronity.io/agb)
> (Ziffer 10) untersagen systematische/automatisierte Abrufe – siehe
> [Disclaimer im README](../README.md#disclaimer-and-legal-notes). Beispielwerte sind anonymisiert.

## 1. Systemlandschaft

| Komponente | URL | Rolle |
|---|---|---|
| Portal (SPA "TRONITY Driver") | `https://lim.tronity.io` | statisches Frontend |
| Backend-API (NestJS, `@nestjsx/crud`) | `https://api-lim.tronity.io` | REST, JSON |
| Identity Provider | `https://identity-lim.tronity.io` | AWS Cognito *Managed Login* (Custom Domain) |

Das Frontend leitet die API-Basis aus dem Hostnamen ab (`*.tronity.io` → `https://api-lim.tronity.io`,
sonst `https://api-lim.tronity.dev`). Swagger/OpenAPI ist nicht öffentlich erreichbar.

## 2. Authentifizierung

Authorization-Code-Flow mit PKCE, **PKCE-Verifier und State liegen serverseitig** im Backend. Ergebnis ist
ein HttpOnly-Session-Cookie `sid` auf `api-lim.tronity.io`.

```mermaid
sequenceDiagram
  participant C as Client
  participant API as api-lim.tronity.io
  participant IDP as identity-lim.tronity.io (Cognito)
  C->>API: POST /auth/login {"lang":"de"}
  API-->>C: 201 {"url": "https://identity-lim…/login?state=…&client_id=…&code_challenge=…"}
  C->>IDP: GET url  (Cookies: XSRF-TOKEN, cognito, page-data)
  IDP-->>C: HTML-Formular #primary-form (hidden: csrf, cognitoAsfData)
  C->>IDP: POST form action  csrf, username, password, cognitoAsfData=""
  IDP-->>C: 302 Location: https://lim.tronity.io/auth/callback?code=…&state=…
  C->>API: POST /auth/finalize?lang=de {"code":…, "state":…}
  API-->>C: 201 {"expiresAt": <ms>}  Set-Cookie: sid=…; Max-Age=259200 (3 Tage)
```

* `expiresAt` = Ablauf des internen Access-Tokens (~60 min).
* `POST /auth/refresh` (mit Cookie) verlängert serverseitig; Antwort `{"expiresAt": …}`. Das Frontend ruft es bei
  `401` einmalig auf und wiederholt den Request mit Header `X-Retry: 1`.
* `POST /auth/finalize?mobile=true` liefert `401` (anderer Redirect-URI der Mobile-App) → **nicht nutzen**.
* MFA ist für den Account aktuell **nicht aktiv** (Login läuft ohne weiteren Schritt durch). Cognito unterstützt
  TOTP (`/v1/users/2fa/associate-software`) – bei Aktivierung käme ein zusätzlicher Formular-Schritt.
* `cognitoAsfData` (Advanced Security Fingerprint) darf leer sein.
* Logout: `POST /v1/users/logout {"deviceId":"web"}` → `{"url": <Cognito-Logout>}`; danach ist `sid` ungültig.
* `GET /v1/users/sessions` listet alle aktiven Sessions (UserAgent, IP) – **jeder Login erzeugt eine neue Session**,
  daher Session wiederverwenden statt pro Abfrage neu einzuloggen.
* `POST /authentication` erwartet `grant_type` (Client-Credentials der offiziellen TRONITY-Platform-API) – nicht vom
  Portal genutzt, für uns ohne App-Registrierung nicht verwendbar.

## 3. Abfragesyntax (`@nestjsx/crud`)

`GET` auf Collections akzeptiert: `s` (JSON-Filter), `filter`, `or`, `sort` (`feld,ASC|DESC`), `join`, `fields`,
`limit` (`0` = alle), `page`, `offset`. Antwort paginiert:
`{"data": [...], "count", "total", "page", "pageCount"}` (bei `/v1/cards`, `/v1/addresses` nur Array).

Beispiel (exakt wie das Portal):
```
GET /v1/charges?s={"$and":[{"vehicleId":"<id>"},{"startTime":{"$gte":<ms>}},{"startTime":{"$lte":<ms>}}]}
               &sort=startTime,ASC&limit=0
```

## 4. Relevante Endpunkte (read-only Nutzung)

| Methode | Pfad | Inhalt |
|---|---|---|
| GET | `/v1/users/me` | Benutzer, Einheiten, Währung, Fleet-Zugehörigkeit |
| GET | `/v1/drivers` | Fahrerprofil: `fleetId`, `partner` ("BMW"), Zahlungsempfänger, IBAN/BIC |
| GET | `/v1/vehicles` | Fahrzeuge (paginiert) |
| GET | `/v1/charges` | Ladevorgänge (crud-Filter s.o.) |
| GET | `/v1/charges/{id}` | Einzelladung, zusätzlich `distanceBetweenCharges` |
| POST | `/v1/charges/stats` | `{vehicleId, from, to}` → Summen (kWh, cost, homeCost, totalHome/Company/Public, ac/dc, duration) |
| POST | `/v1/charges/stats-month?timezone=Europe/Berlin` | `{vehicleId, from, to}` → je Monat inkl. `homeKWh`, `homeCost`, `days[]` |
| POST | `/v1/charges/stats-year?timezone=…` | `{vehicleId}` → je Jahr |
| GET | `/v1/charges/refresh-bmw/{vehicleId}` | stößt BMW-Datenabgleich an (Portal: max. 1×/h, `staleTime` 3600 s) |
| GET | `/v1/cards` | "Ladetarife" (Heimladetarif inkl. Preis, Adresse, Radius, Gültigkeit) |
| GET | `/v1/addresses` | hinterlegte Adressen (Heimadresse) |
| GET | `/v1/documents` | Dokumente/Belege (aktuell leer) |
| POST | `/v1/charges/report`, `/v1/vehicles/report` | PDF-Reports (nicht untersucht, nicht benötigt) |

Schreibende Endpunkte (`POST/PATCH/DELETE` auf charges, cards, merge, comment …) existieren, werden **nicht** genutzt.

## 5. Datenmodell (beobachtet)

### Vehicle
| Feld | Beispiel | Bedeutung |
|---|---|---|
| `id` | UUID | interne Fahrzeug-ID |
| `vin` | `WBA00000000000001` | Fahrgestellnummer |
| `displayName`, `manufacture`, `model` | `X3`, `BMW`, `X3` | |
| `kWh` | `19.7` | Batteriekapazität (netto) |
| `fleetId`, `fleetName` | `Example Fleet` | Flotte (Erstattungsgeber) |
| `useTCU` | `true` | Heimladungen werden über TRONITY Charging Unit (Modell) bewertet |
| `offline`, `pause`, `archive`, `valid`, `payed` | bool | Status |
| `lastSyncAt` | ISO | letzter Datenabgleich mit OEM |

### Charge
| Feld | Beispiel | Bedeutung |
|---|---|---|
| `id` | `6ac6e6c9…` (24 hex) | stabile ID |
| `vehicleId` | UUID | Zuordnung Fahrzeug (→ VIN) |
| `startTime`, `endTime` | ms epoch UTC | |
| `startLevel`, `endLevel` | % | SoC |
| `kWh` | `19.306` | Energie in die Batterie (OEM-Daten) |
| `kWhBill` | `23.49` | Netzseitig geschätzte Energie inkl. Ladeverluste (ungerundet) |
| `kWhFinal` | `23.489` | **abgerechnete Energie** (Portal zeigt `kWhFinal ?? kWhBill ?? kWh`) |
| `kWhTCU` / `kWhOEM` | `true`/`null` | Quelle der Energie (TCU-Modell vs. OEM) |
| `batterykWh` | `19.7` | Kapazität zum Ladezeitpunkt |
| `avgkW`, `ac` | `2`, `true` | mittlere Leistung, AC/DC |
| `cost` | `7.98626` | Kosten = `kWhFinal × Tarifpreis`; nur gesetzt, wenn ein Tarif (Card) greift |
| `cardId` | `<cardUUID>-<UUID>` | zugeordneter Ladetarif → `card.category` (Home/Company/Public/Private/Supercharger) |
| `location`, `latitude`, `longitude` | GeoJSON | Ladeort |
| `address` | JSON-String | `{line1, line2, postcode, city, country}` |
| `odometer` | km | Kilometerstand |
| `outTemp`, `pv`, `renewable`, `co2`, `co2Saved` | | Zusatzinfos |
| `manually`, `changed`, `locked`, `rulesValid`, `outage`, `errors` | | Status/Plausibilität |
| `createdAt`, `updatedAt` | ISO | für inkrementellen Abgleich |

**Heimladung** = Ladung mit `cardId` einer Card mit `category == "Home"` (Geofence: Card-Adresse + `radius`).
Ladungen ohne Card zählen in den Stats als `totalPublic` (z. B. Laden am Arbeitsplatz) und haben `cost = null`.

### Card (Ladetarif)
`name` ("Laden Zuhause 2026"), `category` ("Home"), `currency`, `prices[] {ac, price, unit:"kWh", timezone}`,
`flat`, `base`, `startDate`/`endDate`, `address`, `addressLocation`, `radius`, `vehicleId`, `fleet`, `active`.

## 6. Beobachtungen (eigenes Konto, Okt–Nov 2026)

* Heimladungen haben einen Tarif (Card `Home`); Ladungen außerhalb aller Tarif-Geofences haben keinen Tarif und
  keine Kosten.
* `kWhFinal / kWh` lag bei den beobachteten Heimladungen bei etwa 1,2 – 1,3, d. h. die abgerechnete Energie enthält
  einen modellierten Ladeverlust. Deshalb ist der Vergleich mit einem eigenen Zähler in Home Assistant aufschlussreich.
* TRONITY splittet Sessions (z. B. 16:48–17:26 und 17:26–06:57 am selben Ort) → Abgleich muss n:m-fähig sein.
* Geocoding schwankt (am selben Ort wechselnde Straßennamen), Zuordnung erfolgt trotzdem über die Card.
* `stats-month.homeKWh` = Σ `kWhFinal` der Heimladungen, `homeCost` = Σ `cost` → Erstattungsbetrag.
