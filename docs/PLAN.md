# Umsetzungsplanung (final)

| Phase | Inhalt | Abnahme | Status |
|---|---|---|---|
| 0 | Repo-Gerüst: Monorepo, `hacs.json`, `pyproject` (lib + dev), ruff/mypy/pytest, CI, anonymisierte Fixtures | `pytest` grün, Lint grün | umgesetzt |
| 1 | Bibliothek: Modelle, Auth, Client, CLI | Live: CLI listet alle Ladungen mit VIN/Ort/Tarif/kWh/Kosten; keine neue Portal-Session bei Wiederholung | umgesetzt |
| 2 | Bibliothek: Session-Erkennung + Abgleich | Unit-Tests aller Szenarien aus ARCHITECTURE §5 | umgesetzt |
| 3 | Integration Basis: Config-Flow, Reauth/Reconfigure, Optionen (Schieberegler), Coordinator, Store, Fahrzeug-Entitäten, Kalender, Events, Diagnostics, Übersetzungen, Brand | Flows/Setup-Tests grün | umgesetzt |
| 4 | Subentries Ladepunkt/Fahrzeug, Live-Tracker, Recorder-Adapter, Abgleich-Coordinator, Abgleich-Entitäten, Statistiken, Aktionen | Tests mit simulierter Historie grün | umgesetzt |
| 5 | README, Release-Workflow, Review | CI/Release-Pipeline vorhanden | umgesetzt |
| 5b | v0.2.0: Dashboard-Karte, WebSocket-API, Datenerhalt (Fahrzeugwechsel, Ladepunkt-Tausch, Archiv), robuster Fahrzeug-Flow | Tests + Vorschau | umgesetzt |
| 6 | Inbetriebnahme: GitHub-Repo, PyPI Trusted Publisher, Release `v0.1.0`, Installation über Marketplace, Ladepunkt (Shelly) + Fahrzeug konfigurieren, 1–2 Wochen Beobachtung, Schwellen justieren | echte Heimladungen abgeglichen | offen (Nutzer) |
| 7 | Ausbaustufen: MFA/TOTP, Aufteilung paralleler Ladungen an einem Zähler, Wallbox-spezifische Sessiondaten (RFID/Fahrzeug-ID) als zusätzliches Zuordnungssignal | – | Backlog |

## Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Interne API/Login-Seite ändert sich | gekapselte Auth, `TronityLoginFlowError` → Repair-Issue, Fixtures für schnelle Anpassung |
| MFA wird erzwungen | Erkennung + Repair; TOTP in Phase 7 |
| Recorder purged, bevor Abgleich lief | persistentes Session-Log, Fallback Stundenstatistik, Backfill |
| Mehrdeutige Zuordnung bei mehreren Fahrzeugen ohne Signale | Energie als „nicht zugeordnet“ am Ladepunkt sichtbar; Signale (Ort/Ladestatus/SoC) konfigurieren |
| PyPI-Release fehlt → Installation scheitert | Release-Workflow veröffentlicht lib vor GitHub-Release; CI prüft Versionsgleichheit |
