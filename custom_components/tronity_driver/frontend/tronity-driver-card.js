/*
 * TRONITY Driver card – charges, reimbursement and reconciliation of one vehicle.
 * Served and registered automatically by the tronity_driver integration.
 *
 *   type: custom:tronity-driver-card
 *   vin: WBA…            # optional, default: first vehicle (or use `entity`)
 *   entity: sensor.x3_…  # optional, any entity of the vehicle
 *   title: My car        # optional
 *   default_tab: overview | history | charges | statistics
 *   default_period: month | quarter | year | all
 *   charges_view: table | gallery
 */
const VERSION = "0.5.3";

const TEXT = {
  de: {
    overview: "Übersicht", history: "Verlauf", charges: "Ladungen", statistics: "Statistik", week: "Woche", weekShort: "KW",
    month: "Monat", quarter: "Quartal", year: "Jahr", all: "Alle", today: "Heute", allTime: "Gesamter Zeitraum", total: "gesamt",
    vehicle: "Laut Fahrzeug", vehicleShort: "Fahrzeug", measured: "Gemessen", billed: "Abgerechnet",
    vehicleSub: "in die Batterie", measuredSub: "Zähler", refund: "Erstattung", refunded: "erstattet",
    vsVehicle: "zu Fahrzeug", vsMeasured: "zu gemessen", homeCharges: "Heimladungen", chargesCount: "Ladungen",
    billingMissing: "Abrechnung fehlt", balance: "Saldo", actualCost: "Tatsächliche Kosten",
    otherVehicles: "andere Fahrzeuge", noHomeCharges: "Keine Heimladungen im Zeitraum",
    missingAlert: "Heimladung(en) ohne Abrechnung – ansehen", period: "Zeitraum", date: "Datum", place: "Ort",
    soc: "SoC", status: "Status", home: "Zuhause", otherPlaces: "Sonstige", sortDate: "Neueste", sortKwh: "Menge",
    table: "Tabelle", gallery: "Galerie", energy: "Energie", money: "Erstattung", deviation: "Abweichung",
    none: "Keine Daten", noCharges: "Keine Ladungen im Zeitraum", loading: "Lade …",
    notFound: "Kein TRONITY-Fahrzeug gefunden", retired: "Nicht mehr im Portal", chargingAt: "Lädt an",
    notMapped: "Abgleich nicht eingerichtet – Fahrzeug unter der Integration zuordnen.",
    homeRateMissing: "Heimtarif fehlt", evidenceLabel: "Beleg", tariff: "Heimtarif",
    refresh: "Daten aktualisieren", updated: "Stand", refreshFailed: "Aktualisierung fehlgeschlagen",
    item: "Vorgang", items: "Vorgänge", statusAll: "Alle", unpaid: "Nicht erstattet", tronityMissing: "Fehlt in TRONITY", allPlaces: "Alle Orte",
    vehicleReported: "Vom Fahrzeug gemeldet", viaStatus: "Ladestatus", viaSoc: "Ladezustand", estimated: "geschätzt",
    why_vehicle: "TRONITY hat zu dieser Zeit keine Ladung",
    vehicleDetectionOff: "Ladestatus oder Ladezustand in der Fahrzeugzuordnung hinterlegen, dann erscheinen auch Ladungen, die TRONITY fehlen.",
    missingKpiSub: "vom Fahrzeug gemeldet, ohne TRONITY-Ladung", contractSince: "Vertrag ab",
    contractNote: "Ladungen davor werden ignoriert (Optionen der Integration)",
    energyCharged: "Lademenge", difference: "Unterschied", tronityVsMeasured: "TRONITY zu gemessen",
    lossVsVehicle: "Verlust (gemessen zu Fahrzeug)", tronityVsVehicle: "TRONITY zu Fahrzeug",
    speed: "Ladegeschwindigkeit", speedClass: "Leistung", count: "Anzahl", avgPower: "Ø kW", lossMeasured: "Verlust gemessen",
    surcharge: "TRONITY-Aufschlag", lossVsSpeed: "Verlust und Ladegeschwindigkeit", noSpeed: "Keine Leistungsdaten im Zeitraum",
    statsFootnote: "Leistung: gemessen am Ladepunkt, sonst laut TRONITY · Unterschiede nur über Ladungen mit beiden Werten · Orte über die Pillen ein-/ausblenden",
    evidence: { tronity: "TRONITY-Ladung", charging: "Ladestatus „lädt“", soc: "Ladezustand stieg" },
    why_geofence: "TRONITY hat die Ladung, aber ohne Heimtarif (Geofence/Adresse prüfen)",
    why_pending: "TRONITY hat noch keine Fahrzeugdaten danach – letzte Synchronisierung",
    why_missing: "In TRONITY fehlt die Ladung",
    footnote: "Δ unter „Gemessen“: zu Fahrzeug (Ladeverlust) · unter „Abgerechnet“: zu gemessen (sonst zu Fahrzeug) · Δ € unter „Erstattung“: TRONITY zu gemessen, zum Heimtarif",
    states: {
      charging: "Lädt zu Hause", waiting: "Wartet auf TRONITY", ok: "Abgeglichen", deviation: "Abweichung",
      not_reimbursed: "Nicht erstattet", tronity_only: "Nicht gemessen", no_data: "Keine Messdaten",
    },
    stateHelp: {
      charging: "Das Fahrzeug lädt gerade an einem Ladepunkt zu Hause. Nach dem Ladeende wird die Ladung mit TRONITY abgeglichen.",
      waiting: "Der Zähler hat eine Ladung gemessen, TRONITY hat dazu noch keine Ladung. Die Integration wartet, bis TRONITY mit dem Fahrzeughersteller synchronisiert hat (Wartezeit in den Optionen).",
      ok: "Die letzte Heimladung ist abgeglichen: abgerechnete und gemessene Energie stimmen innerhalb der Schwelle überein.",
      deviation: "Bei der letzten Heimladung weichen abgerechnete und gemessene Energie stärker voneinander ab als die eingestellte Schwelle.",
      not_reimbursed: "Der Zähler hat eine Ladung dieses Fahrzeugs gemessen, für die TRONITY keine Heimladung erstattet.",
      tronity_only: "TRONITY hat eine Heimladung, aber für dieses Fahrzeug wurde im Zeitfenster der Ladung am Ladepunkt (fast) nichts gemessen. Die Details unten zeigen, was der Zähler in dieser Zeit gemessen hat und warum es nicht zugeordnet wurde.",
      no_data: "Für das Zeitfenster der Heimladung fehlen noch Messdaten eines Ladepunkts (noch nicht verarbeitet oder Zähler nicht erreichbar).",
    },
    showItem: "Vorgang anzeigen", close: "Schließen", stateTitle: "Status der letzten Heimladung", window: "Zeitfenster",
    diag_nothing: "Am Ladepunkt wurde im Zeitfenster {window} nichts gemessen – Fahrzeug an anderer Steckdose geladen, Zähler aus oder Ladestrom nicht über diesen Zähler?",
    diag_session: "Gemessen {kwh} kWh ({time}, {cp})",
    diag_self_outside: "diesem Fahrzeug zugeordnet, aber außerhalb des Zeitfensters {window}",
    diag_other: "einem anderen Fahrzeug zugeordnet",
    diag_gap: "Messdaten von {cp} erst bis {until}",
    diag_reason: {
      no_evidence: "keinem Fahrzeug zugeordnet: kein Beleg (weder passende TRONITY-Ladung noch Ladestatus oder steigender Ladezustand)",
      ambiguous: "keinem Fahrzeug zugeordnet: mehrdeutig zwischen mehreren Fahrzeugen",
      charging_elsewhere: "nicht zugeordnet: laut TRONITY lud das Fahrzeug zu dieser Zeit woanders",
      away: "nicht zugeordnet: laut Standort war das Fahrzeug nicht in der Zone des Ladepunkts",
      discharging: "nicht zugeordnet: der Ladezustand des Fahrzeugs ist gefallen",
      not_charging: "nicht zugeordnet: der Ladestatus meldete „lädt nicht“",
    },
    categories: { home: "Zuhause", company: "Firma", public: "Öffentlich", private: "Privat", supercharger: "Supercharger", unassigned: "Ohne Tarif" },
  },
  en: {
    overview: "Overview", history: "History", charges: "Charges", statistics: "Statistics", week: "Week", weekShort: "W",
    month: "Month", quarter: "Quarter", year: "Year", all: "All", today: "Today", allTime: "All time", total: "total",
    vehicle: "Per vehicle", vehicleShort: "vehicle", measured: "Measured", billed: "Billed",
    vehicleSub: "into the battery", measuredSub: "meter", refund: "Refund", refunded: "refunded",
    vsVehicle: "vs. vehicle", vsMeasured: "vs. measured", homeCharges: "home charges", chargesCount: "charges",
    billingMissing: "Billing missing", balance: "Balance", actualCost: "Actual cost",
    otherVehicles: "other vehicles", noHomeCharges: "No home charges in this period",
    missingAlert: "home charge(s) without billing – show", period: "Period", date: "Date", place: "Place",
    soc: "SoC", status: "Status", home: "Home", otherPlaces: "Other", sortDate: "Newest", sortKwh: "Amount",
    table: "Table", gallery: "Gallery", energy: "Energy", money: "Refund", deviation: "Deviation",
    none: "No data", noCharges: "No charges in this period", loading: "Loading …",
    notFound: "No TRONITY vehicle found", retired: "No longer in the portal", chargingAt: "Charging at",
    notMapped: "Reconciliation not set up – map the vehicle in the integration.",
    homeRateMissing: "Home rate missing", evidenceLabel: "Evidence", tariff: "Home rate",
    refresh: "Refresh data", updated: "As of", refreshFailed: "Refresh failed",
    item: "item", items: "items", statusAll: "All", unpaid: "Not reimbursed", tronityMissing: "Missing in TRONITY", allPlaces: "All places",
    vehicleReported: "Reported by the vehicle", viaStatus: "charging status", viaSoc: "state of charge", estimated: "estimated",
    why_vehicle: "TRONITY has no charge at that time",
    vehicleDetectionOff: "Add the charging status or state of charge to the vehicle mapping to also see charges TRONITY is missing.",
    missingKpiSub: "reported by the vehicle, no TRONITY charge", contractSince: "Contract since",
    contractNote: "earlier charges are ignored (integration options)",
    energyCharged: "Energy charged", difference: "Difference", tronityVsMeasured: "TRONITY vs. measured",
    lossVsVehicle: "Loss (measured vs. vehicle)", tronityVsVehicle: "TRONITY vs. vehicle",
    speed: "Charging speed", speedClass: "Power", count: "Count", avgPower: "avg kW", lossMeasured: "Measured loss",
    surcharge: "TRONITY surcharge", lossVsSpeed: "Loss and charging speed", noSpeed: "No power data in this period",
    statsFootnote: "Power: measured at the charge point, else per TRONITY · differences only over charges with both values · toggle places with the pills",
    evidence: { tronity: "TRONITY charge", charging: "charging status", soc: "state of charge rose" },
    why_geofence: "TRONITY has the charge, but without home rate (check geofence/address)",
    why_pending: "TRONITY has no vehicle data after that yet – last sync",
    why_missing: "The charge is missing in TRONITY",
    footnote: "Δ below “Measured”: vs. vehicle (losses) · below “Billed”: vs. measured (else vs. vehicle) · Δ € below “Refund”: TRONITY vs. measured at the home rate",
    states: {
      charging: "Charging at home", waiting: "Waiting for TRONITY", ok: "Reconciled", deviation: "Deviation",
      not_reimbursed: "Not reimbursed", tronity_only: "Not measured", no_data: "No measurements",
    },
    stateHelp: {
      charging: "The vehicle is charging at a charge point at home. After the charge ends it is reconciled with TRONITY.",
      waiting: "The meter measured a charge that TRONITY does not have yet. The integration waits until TRONITY has synced with the manufacturer (waiting time in the options).",
      ok: "The latest home charge is reconciled: billed and measured energy agree within the threshold.",
      deviation: "For the latest home charge, billed and measured energy differ by more than the configured threshold.",
      not_reimbursed: "The meter measured a charge of this vehicle that TRONITY does not reimburse as a home charge.",
      tronity_only: "TRONITY has a home charge, but (almost) nothing was measured for this vehicle at the charge point during the charge's time window. The details below show what the meter measured at that time and why it was not assigned.",
      no_data: "Measurements of a charge point are still missing for the time window of the home charge (not processed yet or meter unavailable).",
    },
    showItem: "Show charge", close: "Close", stateTitle: "Status of the latest home charge", window: "Time window",
    diag_nothing: "Nothing was measured at the charge point during {window} – charged at another socket, meter off or charging current not passing this meter?",
    diag_session: "Measured {kwh} kWh ({time}, {cp})",
    diag_self_outside: "assigned to this vehicle, but outside the time window {window}",
    diag_other: "assigned to another vehicle",
    diag_gap: "measurements of {cp} only until {until}",
    diag_reason: {
      no_evidence: "not assigned to any vehicle: no evidence (no matching TRONITY charge, charging status or rising state of charge)",
      ambiguous: "not assigned to any vehicle: ambiguous between several vehicles",
      charging_elsewhere: "not assigned: according to TRONITY the vehicle was charging elsewhere at that time",
      away: "not assigned: according to its location the vehicle was not in the charge point's zone",
      discharging: "not assigned: the vehicle's state of charge fell",
      not_charging: "not assigned: the charging status reported “not charging”",
    },
    categories: { home: "Home", company: "Company", public: "Public", private: "Private", supercharger: "Supercharger", unassigned: "No rate" },
  },
};

const STATE_COLOR = {
  charging: "var(--tdc-blue)", waiting: "var(--tdc-muted)", ok: "var(--tdc-green)", deviation: "var(--tdc-amber)",
  not_reimbursed: "var(--tdc-red)", tronity_only: "var(--tdc-amber)", no_data: "var(--tdc-muted)",
};
const STATE_ICON = {
  charging: "mdi:battery-charging-high", waiting: "mdi:timer-sand", ok: "mdi:check-circle", deviation: "mdi:alert",
  not_reimbursed: "mdi:cash-remove", tronity_only: "mdi:help-circle", no_data: "mdi:database-off",
};
// month figures that are added up for quarters, years and "all"
const SUMS = [
  "charges", "home_charges", "energy_kwh", "home_kwh", "refund", "hours", "home_battery_kwh", "home_billed_with_battery_kwh",
  "matched_battery_kwh", "measured_kwh", "measured_sessions", "matched_tronity_kwh", "matched_measured_kwh", "deviation_kwh",
  "deviation_cost", "not_reimbursed_count", "not_reimbursed_kwh", "not_reimbursed_cost", "actual_cost", "balance", "other_vehicles_kwh",
  "tronity_missing_count", "tronity_missing_kwh",
];

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ym = (y, m) => `${y}-${String(m).padStart(2, "0")}`;
const parseYm = (key) => key.split("-").map(Number);
const addMonths = (key, n) => { const [y, m] = parseYm(key); const i = y * 12 + (m - 1) + n; return ym(Math.floor(i / 12), (i % 12) + 1); };
const has = (v) => v !== null && v !== undefined;
/** ``YYYY-MM`` of a timestamp in local time (like TRONITY: a charge belongs to the month it started in). */
const ymOf = (iso) => { const dt = new Date(iso); return ym(dt.getFullYear(), dt.getMonth() + 1); };
/** Stable key of a row (charge, measured session, vehicle report). */
const rowKey = (row) => `${row.type}:${row.type === "missing" ? row.item.session_id : row.item.id}`;
const fill = (text, values) => text.replace(/\{(\w+)\}/g, (_, k) => values[k] ?? "");

class TronityDriverCard extends HTMLElement {
  static getConfigElement() { return document.createElement("tronity-driver-card-editor"); }
  static getStubConfig() { return { default_period: "month", charges_view: "table" }; }

  setConfig(config) {
    this._config = { default_tab: "overview", default_period: "month", charges_view: "table", ...config };
    this._tab ??= this._config.default_tab;
    this._mode ??= "energy";
    this._periodMode ??= this._config.default_period;
    this._view ??= this._config.charges_view;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._data = undefined;
    this._fetch();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._fetch();
  }

  getCardSize() { return 9; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }
  connectedCallback() { this._timer = setInterval(() => this._fetch(), 60000); }
  disconnectedCallback() { clearInterval(this._timer); }

  get _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return TEXT[lang] || TEXT.en;
  }
  get _locale() { return this._hass?.locale?.language || this._hass?.language || "en"; }

  _msg(type) {
    const msg = { type, months: 0, charges: 5000 };
    if (this._config.vin) msg.vin = this._config.vin;
    if (this._config.entity) msg.entity_id = this._config.entity;
    return msg;
  }

  async _fetch() {
    if (!this._hass || !this._config || this._loading || this._refreshing) return;
    this._loading = true;
    try {
      this._data = await this._hass.callWS(this._msg("tronity_driver/dashboard"));
      this._anchor ??= this._data.current_month.month;
      this._error = undefined;
    } catch (err) {
      this._error = err?.code === "not_found" ? this._t.notFound : err?.message || String(err);
    } finally {
      this._loading = false;
      this._render();
    }
  }

  /** Read the portal and reconcile now, then show the fresh data. */
  async _refresh() {
    if (!this._hass || !this._config || this._refreshing) return;
    this._refreshing = true;
    this._refreshError = undefined;
    try {
      this._data = await this._hass.callWS(this._msg("tronity_driver/refresh"));
      this._anchor ??= this._data.current_month.month;
      this._error = undefined;
    } catch (err) {
      this._refreshError = err?.message || String(err);
    } finally {
      this._refreshing = false;
      this._render();
    }
  }

  // ------------------------------------------------------------------ formatting
  _num(v, digits = 1) {
    if (!has(v)) return "–";
    return new Intl.NumberFormat(this._locale, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
  }
  _money(v, digits = 2) {
    if (!has(v)) return "–";
    return new Intl.NumberFormat(this._locale, { style: "currency", currency: this._data?.currency || "EUR", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);
  }
  _signed(v, fmt) { return has(v) ? (v > 0 ? "+" : v < 0 ? "−" : "±") + fmt(Math.abs(v)) : "–"; }
  _monthLabel(key, style = "short") {
    const [y, m] = parseYm(key);
    const options = style === "long" ? { month: "long", year: "numeric" } : style === "compact" ? { month: "short", year: "2-digit" } : { month: "short" };
    return new Intl.DateTimeFormat(this._locale, options).format(new Date(y, m - 1, 1));
  }
  _date(iso) { return new Intl.DateTimeFormat(this._locale, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(iso)); }
  _day(iso) { return new Intl.DateTimeFormat(this._locale, { weekday: "short", day: "2-digit", month: "2-digit", year: "2-digit" }).format(new Date(iso)); }
  _plainDate(day) {
    const [y, m, dd] = day.split("-").map(Number);
    return new Intl.DateTimeFormat(this._locale, { day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(y, m - 1, dd));
  }
  _time(iso) { return new Intl.DateTimeFormat(this._locale, { hour: "2-digit", minute: "2-digit" }).format(new Date(iso)); }

  /** Δ of value against base: "+11,5 %" and "+5,42 kWh · +1,84 €" – green if positive, red if negative. */
  _delta(value, base, cost = undefined, withMoney = true) {
    if (!has(value) || !base) return "";
    const diff = value - base, pct = (diff / base) * 100;
    const money = this._deltaMoney(diff, cost);
    const cls = diff > 0.0005 ? "pos" : diff < -0.0005 ? "neg" : "zero";
    const pctText = this._signed(pct, (x) => `${this._num(x, 1)} %`);
    const rest = `${this._signed(diff, (x) => `${this._num(x, 2)} kWh`)}${withMoney && has(money) ? ` · ${this._signed(money, (x) => this._money(x))}` : ""}`;
    return `<div class="d ${cls}"><b>${pctText}</b><br>${rest}</div>`;
  }

  _deltaMoney(diff, cost) {
    return has(cost) ? cost : has(this._data?.tariff) && has(diff) ? diff * this._data.tariff : null;
  }

  /** Money delta alone (for the refund column of tables). */
  _moneyDelta(value, base, cost) {
    if (!has(value) || !base) return "";
    const money = this._deltaMoney(value - base, cost);
    if (!has(money)) return "";
    return `<div class="d ${money > 0.005 ? "pos" : money < -0.005 ? "neg" : "zero"}">Δ ${this._signed(money, (x) => this._money(x))}</div>`;
  }

  // ------------------------------------------------------------------ periods
  _range() {
    const mode = this._periodMode, a = this._anchor || this._data.current_month.month, [y, m] = parseYm(a);
    const t = this._t;
    if (mode === "quarter") {
      const q = Math.floor((m - 1) / 3), from = ym(y, q * 3 + 1);
      return { from, to: addMonths(from, 2), label: `Q${q + 1} ${y}` };
    }
    if (mode === "year") return { from: ym(y, 1), to: ym(y, 12), label: String(y) };
    if (mode === "all") return { from: "0000-00", to: "9999-99", label: t.allTime };
    return { from: a, to: a, label: this._monthLabel(a, "long") };
  }
  _shift(dir) {
    const step = { month: 1, quarter: 3, year: 12 }[this._periodMode];
    if (!step) return;
    const next = addMonths(this._anchor, dir * step);
    const months = this._data.months;
    if (next < months[0].month.slice(0, 7) && dir < 0 && this._periodMode === "month") return;
    if (next > this._data.current_month.month) return;
    this._anchor = next;
  }
  _inRange(key, range = this._range()) { return key >= range.from && key <= range.to; }
  _aggregate(rows) {
    const out = {};
    for (const f of SUMS) {
      const vals = rows.map((r) => r[f]).filter(has);
      out[f] = vals.length ? vals.reduce((a, b) => a + b, 0) : null;
    }
    out.deviation_percent = out.matched_measured_kwh ? (out.deviation_kwh / out.matched_measured_kwh) * 100 : null;
    if (!has(out.actual_cost)) out.balance = null;
    return out;
  }
  _buckets() {
    // history granularity follows the period type
    const months = this._data.months, mode = this._periodMode, anchor = this._anchor;
    const group = (keyOf, labelOf, filter) => {
      const map = new Map();
      for (const m of months.filter(filter)) {
        const k = keyOf(m.month);
        if (!map.has(k)) map.set(k, []);
        map.get(k).push(m);
      }
      return [...map.entries()].map(([k, rows]) => ({ key: k, label: labelOf(k, rows), ...this._aggregate(rows) }));
    };
    if (mode === "quarter") {
      const end = this._range().to, start = addMonths(end, -23);
      return group((k) => { const [y, m] = parseYm(k); return `${y}-Q${Math.floor((m - 1) / 3) + 1}`; },
        (k) => k.replace("-", " "), (m) => m.month >= start && m.month <= end);
    }
    if (mode === "year") return group((k) => k.slice(0, 4), (k) => k, (m) => m.month <= this._range().to);
    if (mode === "all") return group((k) => k, (k) => this._monthLabel(k, "compact"), () => true);
    const start = addMonths(anchor, -11);
    return group((k) => k, (k) => this._monthLabel(k, "compact"), (m) => m.month >= start && m.month <= anchor);
  }

  // ------------------------------------------------------------------ render
  _render() {
    if (!this.shadowRoot) return;
    const t = this._t;
    let body;
    if (this._error) body = `<div class="empty">${esc(this._error)}</div>`;
    else if (!this._data) body = `<div class="empty">${t.loading}</div>`;
    else {
      const views = { history: () => this._history(), charges: () => this._chargesView(), statistics: () => this._statistics() };
      const content = (views[this._tab] || (() => this._overview()))();
      body = this._header() + this._tabs() + this._periodBar() + `<div class="content">${content}</div>` + (this._dialog ? this._stateDialog() : "");
    }
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${body}</ha-card>`;
    const on = (sel, fn) => this.shadowRoot.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => { fn(el.dataset); this._render(); }));
    on("[data-tab]", (d) => { this._tab = d.tab; });
    on("[data-mode]", (d) => { this._mode = d.mode; });
    on("[data-status]", (d) => { this._statusFilter = d.status; });
    on("[data-place]", (d) => {
      const hidden = new Set(this._hidden || []);
      if (d.place === "*") hidden.clear();
      else if (hidden.has(d.place)) hidden.delete(d.place);
      else hidden.add(d.place);
      this._hidden = hidden;
    });
    on("[data-gran]", (d) => { this._gran = d.gran; });
    on("[data-sort]", (d) => { this._sort = d.sort; });
    on("[data-view]", (d) => { this._view = d.view; });
    on("[data-pmode]", (d) => { this._periodMode = d.pmode; });
    on("[data-shift]", (d) => { if (d.shift === "now") this._anchor = this._data.current_month.month; else this._shift(Number(d.shift)); });
    on("[data-goto]", (d) => {
      this._tab = "charges";
      this._hidden = new Set();
      if (d.goto === "home") {
        // refund: the home charges of the period
        this._statusFilter = "all";
        this._hidden = new Set([...this._allRows().map((r) => r.place), "other"].filter((p) => p !== "home"));
      } else this._statusFilter = d.goto;
    });
    on("[data-dialog]", (d) => { this._dialog = d.dialog === "open"; });
    on("[data-show-item]", () => { this._dialog = false; this._showItem(this._data.state_item); });
    on("[data-refresh]", () => { this._refresh(); });
    this.shadowRoot.querySelector(".dialog")?.addEventListener("click", (ev) => ev.stopPropagation());
    if (this._focus) {
      const el = this.shadowRoot.querySelector(`[data-key="${CSS.escape(this._focus)}"]`);
      this._focus = undefined;
      if (el) { el.classList.add("focus"); el.scrollIntoView({ behavior: "smooth", block: "center" }); }
    }
  }

  /** Open the charges view on the month of an item and highlight it. */
  _showItem(item) {
    if (!item) return;
    this._tab = "charges";
    this._periodMode = "month";
    this._anchor = ymOf(item.start);
    this._statusFilter = "all";
    this._hidden = new Set();
    this._focus = `${item.type}:${item.id}`;
  }

  _stateDialog() {
    const d = this._data, t = this._t, state = d.state, item = d.state_item;
    const row = item ? this._allRows().find((r) => rowKey(r) === `${item.type}:${item.id}`) : null;
    let detail = "";
    if (row) {
      const lines = [`<b>${esc(this._day(row.start))} ${esc(this._time(row.start))}–${esc(this._time(row.end))}</b> · ${this._placeLine(row)}`];
      const kwh = row.type === "missing" ? row.measured : row.billed;
      if (has(kwh)) lines.push(`${this._num(kwh, 2)} kWh${has(row.measured) && row.type === "charge" ? ` · ${t.measured} ${this._num(row.measured, 2)} kWh` : ""}`);
      const why = row.type === "missing" ? this._reason(row.item) : this._diagnosisText(row.item);
      if (why) lines.push(esc(why));
      detail = `<div class="dialog-item">${lines.map((l) => `<div>${l}</div>`).join("")}</div>`;
    }
    return `<div class="backdrop" data-dialog="close">
      <div class="dialog" role="dialog" aria-modal="true">
        <div class="dialog-title"><span class="chip" style="--c:${STATE_COLOR[state]}"><ha-icon icon="${STATE_ICON[state]}"></ha-icon>${esc(t.states[state] || state)}</span><span>${t.stateTitle}</span></div>
        <p>${esc(t.stateHelp[state] || "")}</p>
        ${detail}
        <div class="dialog-actions">
          ${row ? `<button class="primary" data-show-item>${t.showItem}</button>` : ""}
          <button data-dialog="close">${t.close}</button>
        </div>
      </div>
    </div>`;
  }

  /** Why a home charge has no measurement (from the diagnosis the integration sends). */
  _diagnosisText(c) {
    const t = this._t, dg = c?.diagnosis;
    if (!dg) return "";
    const span = (a, b) => `${this._date(a)}–${this._time(b)}`;
    const window = span(dg.window_start, dg.window_end);
    const parts = (dg.coverage_gaps || []).map((g) => fill(t.diag_gap, { cp: this._cpName(g.charge_point) || g.charge_point, until: this._date(g.until) }));
    const sessions = dg.sessions || [];
    if (!sessions.length) parts.push(fill(t.diag_nothing, { window }));
    for (const s of sessions) {
      const head = fill(t.diag_session, { kwh: this._num(s.kwh, 2), time: span(s.start, s.end), cp: this._cpName(s.charge_point) || s.charge_point });
      const why = s.vehicle === "self" ? fill(t.diag_self_outside, { window })
        : s.vehicle === "other" ? `${t.diag_other}${s.vehicle_name ? ` (${s.vehicle_name})` : ""}`
        : t.diag_reason[s.reason] || s.reason;
      parts.push(`${head}: ${why}`);
    }
    return parts.join(" · ");
  }

  _header() {
    const d = this._data, t = this._t, v = d.vehicle, state = d.state;
    const chip = state ? `<button class="chip link" data-dialog="open" title="${esc(t.stateTitle)}" style="--c:${STATE_COLOR[state]}"><ha-icon icon="${STATE_ICON[state]}"></ha-icon>${esc(t.states[state] || state)}<ha-icon class="info" icon="mdi:information-outline"></ha-icon></button>` : "";
    const retired = v.in_portal ? "" : `<span class="chip" style="--c:var(--tdc-muted)">${t.retired}</span>`;
    const meta = [v.manufacturer, v.model, v.fleet].filter(Boolean).map(esc).join(" · ");
    const stamp = d.updated ? `${t.updated} ${this._date(d.updated)}` : "";
    const refresh = `<button class="icon refresh ${this._refreshing ? "spin" : ""} ${this._refreshError ? "failed" : ""}" data-refresh ${this._refreshing ? "disabled" : ""}
      title="${esc(this._refreshError ? `${t.refreshFailed}: ${this._refreshError}` : `${t.refresh} · ${stamp}`)}" aria-label="${esc(t.refresh)}"><ha-icon icon="${this._refreshError ? "mdi:sync-alert" : "mdi:refresh"}"></ha-icon></button>`;
    const live = d.live?.charging
      ? `<div class="live"><span class="pulse"></span>${t.chargingAt} ${esc(d.live.charge_point)} · ${this._num(d.live.kwh, 2)} kWh</div>` : "";
    return `
      <div class="header">
        <div class="avatar"><ha-icon icon="mdi:car-electric"></ha-icon></div>
        <div class="title">
          <div class="name">${esc(this._config.title || v.name)}</div>
          <div class="meta">${meta}${d.tariff ? ` · ${t.tariff} ${this._money(d.tariff, 3)}/kWh` : ""}</div>
        </div>
        <div class="chips">${retired}${chip}</div>
        ${refresh}
      </div>${live}`;
  }

  _tabs() {
    const t = this._t;
    return `<div class="tabs">${["overview", "history", "charges", "statistics"].map((tab) =>
      `<button class="tab ${this._tab === tab ? "active" : ""}" data-tab="${tab}">${t[tab]}</button>`).join("")}</div>`;
  }

  _periodBar() {
    const t = this._t, r = this._range(), mode = this._periodMode;
    const canShift = mode !== "all";
    const atNow = this._inRange(this._data.current_month.month, r);
    return `
      <div class="periodbar">
        <div class="nav">
          <button class="icon" data-shift="-1" ${canShift ? "" : "disabled"} title="‹"><ha-icon icon="mdi:chevron-left"></ha-icon></button>
          <span class="plabel">${esc(r.label)}</span>
          <button class="icon" data-shift="1" ${canShift && !atNow ? "" : "disabled"} title="›"><ha-icon icon="mdi:chevron-right"></ha-icon></button>
          <button class="now ${atNow ? "hidden" : ""}" data-shift="now">${t.today}</button>
        </div>
        <div class="segmented small">${["month", "quarter", "year", "all"].map((m) =>
          `<button class="${mode === m ? "active" : ""}" data-pmode="${m}">${t[m]}</button>`).join("")}</div>
      </div>`;
  }

  _kpi(label, value, sub = "", color = "", icon = "", goto = "") {
    const tag = goto ? "button" : "div";
    return `<${tag} class="kpi ${goto ? "link" : ""}" ${goto ? `data-goto="${goto}"` : ""} ${color ? `style="--accent:${color}"` : ""}>
      <div class="kpi-label">${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ""}${label}${goto ? `<ha-icon class="go" icon="mdi:chevron-right"></ha-icon>` : ""}</div>
      <div class="kpi-value">${value}</div>${sub ? `<div class="kpi-sub">${sub}</div>` : ""}</${tag}>`;
  }

  /** The three energy figures of a period with their deltas. */
  _figures(p) {
    const reconciled = this._data.vehicle.reconciled && p.matched_measured_kwh;
    return {
      reconciled,
      battery: reconciled ? p.matched_battery_kwh : p.home_battery_kwh,
      measured: reconciled ? p.matched_measured_kwh : null,
      billed: reconciled ? p.matched_tronity_kwh : p.home_kwh,
      billedCompared: reconciled ? p.matched_tronity_kwh : p.home_billed_with_battery_kwh,
      billedTotal: p.home_kwh,
    };
  }

  _overview() {
    const d = this._data, t = this._t, r = this._range();
    const rows = d.months.filter((m) => this._inRange(m.month, r));
    const p = this._aggregate(rows);
    const f = this._figures(p);
    const node = (icon, label, value, sub, color, delta) => `
      <div class="node" style="--c:${color}">
        <div class="node-label"><ha-icon icon="${icon}"></ha-icon>${label}</div>
        <div class="node-value">${has(value) ? `${this._num(value, 1)} <small>kWh</small>` : "–"}</div>
        <div class="node-sub">${sub}</div>
        ${delta || ""}
      </div>`;
    let flow;
    if (!f.battery && !f.billed) flow = `<div class="empty">${t.noHomeCharges}</div>`;
    else {
      const nodes = [node("mdi:car-battery", t.vehicle, f.battery, t.vehicleSub, "var(--tdc-muted)", "")];
      if (f.reconciled) {
        nodes.push(node("mdi:meter-electric", t.measured, f.measured, `${t.measuredSub} · ${t.vsVehicle}`, "var(--tdc-teal)", this._delta(f.measured, f.battery)));
        const total = Math.abs((f.billedTotal || 0) - (f.billed || 0)) > 0.05 ? ` · ${t.total} ${this._num(f.billedTotal, 1)} kWh` : "";
        nodes.push(node("mdi:cash-check", t.billed, f.billed, `<b>${this._money(p.refund)}</b> ${t.refunded}${total} · ${t.vsMeasured}`, "var(--tdc-primary)",
          this._delta(f.billedCompared, f.measured, p.deviation_cost)));
      } else {
        nodes.push(node("mdi:cash-check", t.billed, f.billed, `<b>${this._money(p.refund)}</b> ${t.refunded} · ${t.vsVehicle}`, "var(--tdc-primary)",
          this._delta(f.billedCompared, f.battery)));
      }
      flow = `<div class="flow flow-${nodes.length}">${nodes.join("")}</div>`;
    }
    const periodRows = this._periodRows(r);
    const unpaid = this._sums(periodRows.filter((row) => row.unpaid));
    const tronityMissing = periodRows.filter((row) => row.missing);
    const kpis = [
      this._kpi(t.refund, this._money(p.refund), `${p.home_charges || 0} ${t.homeCharges} · ${p.charges || 0} ${t.chargesCount}`, "var(--tdc-green)", "mdi:cash-refund", p.home_charges ? "home" : ""),
    ];
    if (d.vehicle.reconciled || unpaid.count) {
      kpis.push(this._kpi(t.billingMissing, `${this._num(unpaid.unpaidKwh, 1)} kWh`,
        `${this._money(unpaid.lost)} · ${unpaid.count} ${unpaid.count === 1 ? t.item : t.items}${p.other_vehicles_kwh ? ` · ${t.otherVehicles}: ${this._num(p.other_vehicles_kwh)} kWh` : ""}`,
        unpaid.count ? "var(--tdc-red)" : "var(--tdc-muted)", "mdi:cash-remove", "unpaid"));
    }
    if (d.vehicle_detection?.enabled || tronityMissing.length) {
      const kwh = tronityMissing.reduce((a, row) => a + (row.measured ?? row.battery ?? 0), 0);
      kpis.push(this._kpi(t.tronityMissing, String(tronityMissing.length), `${kwh ? `≈ ${this._num(kwh, 1)} kWh · ` : ""}${t.missingKpiSub}`,
        tronityMissing.length ? "var(--tdc-amber)" : "var(--tdc-muted)", "mdi:car-search", "missing"));
    }
    if (d.vehicle.reconciled) {
      if (has(p.actual_cost)) {
        kpis.push(this._kpi(t.balance, this._signed(p.balance, (x) => this._money(x)), `${t.actualCost}: ${this._money(p.actual_cost)}`,
          (p.balance || 0) >= 0 ? "var(--tdc-green)" : "var(--tdc-red)", "mdi:scale-balance"));
      }
    }
    const alert = unpaid.count
      ? `<button class="alert" data-goto="unpaid"><ha-icon icon="mdi:alert-circle"></ha-icon>${unpaid.count} ${t.missingAlert}</button>` : "";
    const hint = d.vehicle.reconciled ? "" : `<div class="hint"><ha-icon icon="mdi:information-outline"></ha-icon>${t.notMapped}</div>`;
    const contract = d.contract_start ? `<div class="footnote">${t.contractSince} ${this._plainDate(d.contract_start)} · ${t.contractNote}</div>` : "";
    return `${flow}${alert}<div class="kpis">${kpis.join("")}</div>${hint}${contract}`;
  }

  _history() {
    const t = this._t;
    const buckets = this._buckets();
    const modes = [["energy", t.energy], ["refund", t.money], ["deviation", t.deviation]];
    const rows = buckets.slice().reverse().filter((b) => b.charges || b.measured_kwh);
    const cell = (value, delta) => `<td><div class="v">${has(value) ? this._num(value, 1) : "–"}</div>${delta}</td>`;
    return `
      <div class="segmented">${modes.map(([k, l]) => `<button class="${this._mode === k ? "active" : ""}" data-mode="${k}">${l}</button>`).join("")}</div>
      ${this._chart(buckets, this._mode)}
      <div class="scroll"><table class="grid">
        <thead><tr><th>${t.period}</th><th>${t.vehicleShort[0].toUpperCase() + t.vehicleShort.slice(1)}</th><th>${t.measured}</th><th>${t.billed}</th><th>${t.refund}</th></tr></thead>
        <tbody>${rows.map((b) => {
          const f = this._figures(b);
          return `<tr>
            <td class="l">${esc(b.label)}</td>
            ${cell(f.battery, "")}
            ${cell(f.measured, f.reconciled ? this._delta(f.measured, f.battery, undefined, false) : "")}
            ${cell(f.billed, (f.reconciled ? this._delta(f.billedCompared, f.measured, undefined, false) : this._delta(f.billedCompared, f.battery, undefined, false))
              + (f.reconciled && Math.abs((f.billedTotal || 0) - (f.billed || 0)) > 0.05 ? `<div class="sub">${t.total} ${this._num(f.billedTotal, 1)}</div>` : ""))}
            <td><div class="v">${this._money(b.refund)}</div>${f.reconciled ? this._moneyDelta(f.billedCompared, f.measured, b.deviation_cost) : ""}</td>
          </tr>`;
        }).join("") || `<tr><td colspan="5" class="empty">${t.none}</td></tr>`}</tbody>
      </table></div>
      <div class="footnote">kWh · ${t.footnote}</div>`;
  }

  _chart(buckets, mode) {
    const t = this._t;
    if (mode === "refund") {
      return this._bars(buckets, [{ key: "refund", color: "var(--tdc-green)", label: t.refund }, { key: "actual_cost", color: "var(--tdc-muted)", label: t.actualCost }],
        { unit: (v) => this._money(v, 0) });
    }
    if (mode === "deviation") {
      return this._bars(buckets, [{ key: "deviation_percent", color: null, label: t.deviation }], { unit: (v) => `${this._num(v, 0)} %`, signed: true });
    }
    return this._bars(buckets, [
      { key: "matched_battery_kwh", alt: "home_battery_kwh", color: "var(--tdc-muted)", label: t.vehicleShort },
      { key: "matched_measured_kwh", color: "var(--tdc-teal)", label: t.measured },
      { key: "matched_tronity_kwh", alt: "home_kwh", color: "var(--tdc-primary)", label: t.billed },
    ], { unit: (v) => this._num(v, 0), legendUnit: "kWh" });
  }

  /** Grouped bar chart. series: {key, alt?, color (null = green/red by sign), label}. */
  _bars(buckets, series, { unit, signed = false, legendUnit = "" }) {
    const t = this._t;
    const W = 640, H = 200, L = 44, R = 8, T = 10, B = 24;
    const n = buckets.length || 1, slot = (W - L - R) / n;
    const val = (b, s) => (has(b[s.key]) ? b[s.key] : s.alt ? b[s.alt] : null);
    series = series.filter((s) => buckets.some((b) => val(b, s)));
    if (!series.length) return `<div class="empty chart-empty">${t.none}</div>`;
    const values = buckets.flatMap((b) => series.map((s) => val(b, s) || 0));
    let max = Math.max(...values.map(Math.abs), signed ? 1 : 1);
    const step = Math.pow(10, Math.floor(Math.log10(max)));
    max = Math.ceil(max / step) * step;
    const min = signed ? -max : 0;
    const y = (v) => T + ((max - v) / (max - min)) * (H - T - B);
    const out = [];
    for (const v of signed ? [-max, 0, max] : [0, max / 2, max]) {
      out.push(`<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="${v === 0 ? "axis" : "gridline"}"/>`);
      out.push(`<text x="${L - 6}" y="${y(v) + 4}" class="ylabel">${esc(unit(v))}</text>`);
    }
    const groupW = slot * 0.74, barW = groupW / series.length, every = Math.ceil(n / 12);
    buckets.forEach((b, i) => {
      series.forEach((s, j) => {
        const v = val(b, s);
        if (!has(v)) return;
        const x = L + i * slot + (slot - groupW) / 2 + j * barW;
        const top = y(Math.max(v, 0)), bottom = y(Math.min(v, 0));
        const color = s.color || (v >= 0 ? "var(--tdc-green)" : "var(--tdc-red)");
        out.push(`<rect x="${x + 0.5}" y="${top}" width="${Math.max(barW - 1, 1)}" height="${Math.max(bottom - top, v ? 1 : 0)}" rx="2" fill="${color}"><title>${esc(b.label)} · ${esc(s.label)}: ${esc(unit(v))}</title></rect>`);
      });
      if (i % every === 0) out.push(`<text x="${L + i * slot + slot / 2}" y="${H - 6}" class="xlabel">${esc(b.label)}</text>`);
    });
    const legend = `<div class="legend">${series.map((s) => `<span><i style="background:${s.color || "var(--tdc-green)"}"></i>${esc(s.label)}</span>`).join("")}${legendUnit ? `<span>${legendUnit}</span>` : ""}</div>`;
    return `<svg viewBox="0 0 ${W} ${H}" class="chart" preserveAspectRatio="none">${out.join("")}</svg>${legend}`;
  }

  // ------------------------------------------------------------------ rows (charges, open items, vehicle reports)
  _placeName(id) {
    const t = this._t;
    if (!id || id === "other") return t.otherPlaces;
    if (id === "home") return t.home;
    return (this._data.zones || []).find((z) => z.id === id)?.name || id;
  }

  _cpName(id) { return id ? (this._data.charge_points || []).find((c) => c.id === id)?.title || null : null; }

  /** Places with a charge point (home and zones of other charge points). */
  get _homePlaces() { return new Set(["home", ...(this._data.charge_points || []).map((c) => c.place)]); }

  /** Every charge, open item and vehicle report as a uniform row. */
  _allRows() {
    const d = this._data, homes = this._homePlaces, rows = [];
    for (const c of d.charges) {
      const measured = has(c.measured_kwh) ? Number(c.measured_kwh) : null;
      rows.push({
        type: "charge", item: c, start: c.start, end: c.end, place: c.place || "other", cp: c.charge_point,
        battery: c.battery_kwh, measured, usable: has(measured) && measured > 0.05, billed: c.kwh, cost: c.cost, power: c.power_kw,
        unpaid: !!c.billing_missing, unpaidKwh: c.kwh, lost: c.billing_missing && has(d.tariff) ? c.kwh * d.tariff : null, missing: false, waiting: false,
      });
    }
    for (const u of d.not_reimbursed || []) {
      const open = u.status === "not_reimbursed";
      rows.push({
        type: "missing", item: u, start: u.start, end: u.end, place: u.place || "home", cp: u.charge_point,
        battery: null, measured: u.kwh, usable: false, billed: 0, cost: 0, lost: u.cost, unpaidKwh: u.kwh, power: u.power_kw,
        unpaid: open, missing: open && u.hint !== "geofence", waiting: !open,
      });
    }
    for (const v of d.vehicle_charges || []) {
      const missing = v.status === "missing", place = v.place || "other";
      rows.push({
        type: "vehicle", item: v, start: v.start, end: v.end, place, cp: v.charge_point,
        battery: v.kwh, estimated: true, measured: has(v.measured_kwh) ? Number(v.measured_kwh) : null, usable: false, billed: 0, cost: 0,
        lost: missing && homes.has(place) && has(v.kwh) && has(d.tariff) ? v.kwh * d.tariff : null, power: v.power_kw,
        unpaidKwh: has(v.measured_kwh) ? Number(v.measured_kwh) : v.kwh,
        unpaid: missing && homes.has(place), missing, waiting: !missing,
      });
    }
    return rows;
  }

  _periodRows(range = this._range()) { return this._allRows().filter((r) => this._inRange(ymOf(r.start), range)); }
  _visible(row) { return !(this._hidden || new Set()).has(row.place); }
  _statusOk(row, status = this._statusFilter || "all") { return status === "all" || (status === "unpaid" ? row.unpaid : row.missing); }

  /** Toggle pills of the places (all active by default; a deselected place hides its rows). */
  _placePills(rows) {
    const counts = {};
    for (const r of rows) counts[r.place] = (counts[r.place] || 0) + 1;
    const known = new Set(["home", ...this._allRows().map((r) => r.place), "other"]);
    const zones = [...known].filter((k) => k !== "home" && k !== "other").sort((a, b) => this._placeName(a).localeCompare(this._placeName(b)));
    const hidden = this._hidden || new Set();
    const pills = ["home", ...zones, "other"].map((k) =>
      `<button class="pill toggle ${hidden.has(k) ? "" : "active"}" data-place="${esc(k)}" aria-pressed="${!hidden.has(k)}">${hidden.has(k) ? "" : `<ha-icon icon="mdi:check"></ha-icon>`}${esc(this._placeName(k))}<span>${counts[k] || 0}</span></button>`);
    if (hidden.size) pills.push(`<button class="pill reset" data-place="*">${this._t.allPlaces}</button>`);
    return `<div class="pills">${pills.join("")}</div>`;
  }

  _toolbar(rows) {
    const t = this._t, status = this._statusFilter || "all";
    const placed = rows.filter((r) => this._visible(r));
    const counts = { all: placed.length, unpaid: placed.filter((r) => r.unpaid).length, missing: placed.filter((r) => r.missing).length };
    const seg = [["all", t.statusAll], ["unpaid", t.unpaid], ["missing", t.tronityMissing]].map(([k, l]) =>
      `<button class="${status === k ? "active" : ""} ${k !== "all" && counts[k] ? "warn" : ""}" data-status="${k}">${esc(l)}<span class="count">${counts[k]}</span></button>`).join("");
    return `
      ${this._placePills(rows.filter((r) => this._statusOk(r)))}
      <div class="toolbar">
        <div class="segmented small status">${seg}</div>
        <div class="tools">
          <div class="segmented small">
            <button class="${this._sort !== "kwh" ? "active" : ""}" data-sort="date">${t.sortDate}</button>
            <button class="${this._sort === "kwh" ? "active" : ""}" data-sort="kwh">${t.sortKwh}</button>
          </div>
          <div class="segmented small">
            <button class="${this._view !== "gallery" ? "active" : ""}" data-view="table" title="${t.table}"><ha-icon icon="mdi:table"></ha-icon></button>
            <button class="${this._view === "gallery" ? "active" : ""}" data-view="gallery" title="${t.gallery}"><ha-icon icon="mdi:view-grid-outline"></ha-icon></button>
          </div>
        </div>
      </div>`;
  }

  /** Sums of rows; deltas only over rows that have both values. */
  _sums(rows) {
    const s = { count: rows.length, battery: 0, measured: 0, billed: 0, cost: 0, lost: 0, unpaid: 0, unpaidKwh: 0,
      pairMB: [0, 0], pairBM: [0, 0], pairBB: [0, 0], hasBattery: false, hasMeasured: false };
    for (const r of rows) {
      if (has(r.battery)) { s.battery += r.battery; s.hasBattery = true; }
      if (has(r.measured)) { s.measured += r.measured; s.hasMeasured = true; }
      s.billed += r.billed || 0;
      s.cost += r.cost || 0;
      if (r.unpaid) { s.unpaid += 1; s.unpaidKwh += r.unpaidKwh || 0; s.lost += r.lost || 0; }
      if (r.type !== "charge") continue;
      if (r.usable && has(r.battery)) { s.pairMB[0] += r.measured; s.pairMB[1] += r.battery; }
      if (r.usable && has(r.billed)) { s.pairBM[0] += r.billed; s.pairBM[1] += r.measured; }
      if (has(r.battery) && has(r.billed)) { s.pairBB[0] += r.billed; s.pairBB[1] += r.battery; }
    }
    return s;
  }

  _summary(rows) {
    const t = this._t, s = this._sums(rows);
    const cell = (label, value, delta = "", cls = "") => `<div class="sum ${cls}"><span>${label}</span><b>${value}</b>${delta}</div>`;
    const billedDelta = s.pairBM[1] ? this._delta(s.pairBM[0], s.pairBM[1], undefined, false) : this._delta(s.pairBB[0], s.pairBB[1], undefined, false);
    return `<div class="sums">
      ${cell(t.chargesCount[0].toUpperCase() + t.chargesCount.slice(1), String(s.count))}
      ${cell(t.vehicleShort[0].toUpperCase() + t.vehicleShort.slice(1), s.hasBattery ? `${this._num(s.battery, 1)} <small>kWh</small>` : "–")}
      ${cell(t.measured, s.hasMeasured ? `${this._num(s.measured, 1)} <small>kWh</small>` : "–", s.pairMB[1] ? this._delta(s.pairMB[0], s.pairMB[1], undefined, false) : "")}
      ${cell(t.billed, `${this._num(s.billed, 1)} <small>kWh</small>`, billedDelta)}
      ${cell(t.refund, this._money(s.cost))}
      ${s.unpaid ? cell(t.unpaid, `${this._num(s.unpaidKwh, 1)} <small>kWh</small>`, s.lost ? `<div class="d neg">−${this._money(s.lost)}</div>` : "", "warn") : ""}
    </div>`;
  }

  _chargeFigures(c, withMoney = true) {
    const measured = has(c.measured_kwh) ? Number(c.measured_kwh) : null;
    const usable = has(measured) && measured > 0.05;
    return {
      measured,
      usable,
      measuredDelta: usable ? this._delta(measured, c.battery_kwh, undefined, withMoney) : "",
      billedDelta: usable ? this._delta(c.kwh, measured, c.deviation_cost, withMoney) : has(measured) ? "" : this._delta(c.kwh, c.battery_kwh, undefined, withMoney),
      moneyDelta: usable ? this._moneyDelta(c.kwh, measured, c.deviation_cost) : "",
    };
  }

  _status(row) {
    const t = this._t, item = row.item;
    if (row.type === "missing") return { color: STATE_COLOR[item.status], text: t.states[item.status] || item.status };
    if (row.type === "vehicle") return row.missing ? { color: "var(--tdc-amber)", text: t.tronityMissing } : { color: STATE_COLOR.waiting, text: t.states.waiting };
    if (item.billing_missing) return { color: "var(--tdc-red)", text: t.homeRateMissing };
    if (item.status) return { color: STATE_COLOR[item.status], text: t.states[item.status] || item.status };
    return null;
  }

  _reason(u) {
    const t = this._t;
    const reasons = (u.evidence || []).map((e) => t.evidence[e] + (e === "soc" && u.soc_delta ? ` (+${this._num(u.soc_delta, 0)} %)` : ""));
    const why = u.hint === "geofence" ? t.why_geofence
      : u.tronity_pending || u.hint === "tronity_not_synced" ? `${t.why_pending} ${this._data.tronity_synced_until ? this._date(this._data.tronity_synced_until) : "–"}`
      : t.why_missing;
    return `${why}${reasons.length ? ` · ${t.evidenceLabel}: ${reasons.join(", ")}` : ""}`;
  }

  _vehicleReason(v) {
    const t = this._t;
    const via = v.source === "soc" ? t.viaSoc : t.viaStatus;
    const soc = has(v.soc_start) && has(v.soc_end) ? ` ${this._num(v.soc_start, 0)}→${this._num(v.soc_end, 0)} %` : "";
    const why = v.status === "waiting" ? `${t.why_pending} ${this._data.tronity_synced_until ? this._date(this._data.tronity_synced_until) : "–"}` : t.why_vehicle;
    return `${t.vehicleReported} (${via}${soc}) · ${why}`;
  }

  _placeLine(row) {
    const parts = [this._placeName(row.place)];
    const cp = this._cpName(row.cp);
    if (cp) parts.push(cp);
    return parts.map(esc).join(" · ");
  }

  _power(row) { return has(row.power) && row.power > 0 ? `${this._num(row.power, 1)} kW` : ""; }

  _table(rows) {
    const t = this._t;
    const body = rows.map((row) => {
      const st = this._status(row);
      const status = st ? `<span class="st" style="--c:${st.color}">${esc(st.text)}</span>` : "";
      const when = `<td class="l"><div class="v">${esc(this._day(row.start))}</div><div class="sub">${esc(this._time(row.start))}–${esc(this._time(row.end))}</div>${status}</td>`;
      if (row.type === "missing") {
        const u = row.item;
        return `<tr class="warn" data-key="${esc(rowKey(row))}">${when}
          <td class="l">${this._placeLine(row)}<div class="sub wrap">${[this._power(row), esc(this._reason(u))].filter(Boolean).join(" · ")}</div></td>
          <td><div class="v">–</div></td>
          <td><div class="v">${this._num(u.kwh, 2)}</div></td>
          <td><div class="v">${this._num(0, 2)}</div></td>
          <td><div class="v">${this._money(0)}</div>${has(u.cost) ? `<div class="d neg">−${this._money(u.cost)}</div>` : ""}</td>
        </tr>`;
      }
      if (row.type === "vehicle") {
        const v = row.item;
        return `<tr class="${row.missing ? "warn amber" : ""}" data-key="${esc(rowKey(row))}">${when}
          <td class="l">${this._placeLine(row)}<div class="sub wrap">${[this._power(row), esc(this._vehicleReason(v))].filter(Boolean).join(" · ")}</div></td>
          <td><div class="v">${has(v.kwh) ? `≈ ${this._num(v.kwh, 2)}` : "–"}</div>${has(v.kwh) ? `<div class="sub">${t.estimated}</div>` : ""}</td>
          <td><div class="v">${has(row.measured) ? this._num(row.measured, 2) : "–"}</div></td>
          <td><div class="v">–</div></td>
          <td><div class="v">–</div>${has(row.lost) ? `<div class="d neg">−${this._money(row.lost)}</div>` : ""}</td>
        </tr>`;
      }
      const c = row.item, f = this._chargeFigures(c, false);
      const sub = [esc(t.categories[c.category] || c.category), `${c.soc_start ?? "?"}→${c.soc_end ?? "?"} %`, this._power(row)].filter(Boolean).join(" · ");
      const diag = this._diagnosisText(c);
      return `<tr class="${c.billing_missing ? "warn" : diag ? "warn amber" : ""}" data-key="${esc(rowKey(row))}">${when}
        <td class="l">${this._placeLine(row)}<div class="sub">${sub}</div>${diag ? `<div class="sub wrap">${esc(diag)}</div>` : ""}</td>
        <td><div class="v">${this._num(c.battery_kwh, 2)}</div></td>
        <td><div class="v">${has(f.measured) ? this._num(f.measured, 2) : "–"}</div>${f.measuredDelta}</td>
        <td><div class="v">${this._num(c.kwh, 2)}</div>${f.billedDelta}</td>
        <td><div class="v">${has(c.cost) ? this._money(c.cost) : "–"}</div>${f.moneyDelta}</td>
      </tr>`;
    }).join("");
    return `<div class="scroll"><table class="grid charges-table">
      <thead><tr><th>${t.date}</th><th>${t.place}</th><th>${t.vehicleShort[0].toUpperCase() + t.vehicleShort.slice(1)}</th><th>${t.measured}</th><th>${t.billed}</th><th>${t.refund}</th></tr></thead>
      <tbody>${body}</tbody></table></div>`;
  }

  _gallery(rows) {
    const t = this._t;
    const fig = (label, value, delta, extra = "") => `<div class="fig"><span>${label}</span><b>${has(value) ? this._num(value, 2) : "–"}</b>${extra}${delta}</div>`;
    return `<div class="gallery">${rows.map((row) => {
      const st = this._status(row);
      const status = st ? `<span class="st" style="--c:${st.color}">${esc(st.text)}</span>` : "";
      const head = `<div class="tile-head"><b>${esc(this._date(row.start))}</b>${status}</div>`;
      if (row.type === "missing") {
        const u = row.item;
        return `<div class="tile warn" data-key="${esc(rowKey(row))}">${head}
          <div class="tile-place">${this._placeLine(row)}${this._power(row) ? ` · ${this._power(row)}` : ""}</div>
          <div class="figs">${fig(t.vehicleShort, null, "")}${fig(t.measured, u.kwh, "")}${fig(t.billed, 0, has(u.cost) ? `<div class="d neg">−${this._money(u.cost)}</div>` : "")}</div>
          <div class="tile-foot">${esc(this._reason(u))}</div>
        </div>`;
      }
      if (row.type === "vehicle") {
        const v = row.item;
        return `<div class="tile ${row.missing ? "warn amber" : ""}" data-key="${esc(rowKey(row))}">${head}
          <div class="tile-place">${this._placeLine(row)}${this._power(row) ? ` · ${this._power(row)}` : ""}</div>
          <div class="figs">${fig(t.vehicleShort, v.kwh, "", has(v.kwh) ? `<em>${t.estimated}</em>` : "")}${fig(t.measured, row.measured, "")}${fig(t.billed, null, has(row.lost) ? `<div class="d neg">−${this._money(row.lost)}</div>` : "")}</div>
          <div class="tile-foot">${esc(this._vehicleReason(v))}</div>
        </div>`;
      }
      const c = row.item, f = this._chargeFigures(c), diag = this._diagnosisText(c);
      return `<div class="tile ${c.billing_missing ? "warn" : diag ? "warn amber" : ""}" data-key="${esc(rowKey(row))}">${head}
        <div class="tile-place">${this._placeLine(row)} · ${esc(t.categories[c.category] || c.category)} · ${c.soc_start ?? "?"}→${c.soc_end ?? "?"} %${this._power(row) ? ` · ${this._power(row)}` : ""}</div>
        <div class="figs">
          ${fig(t.vehicleShort, c.battery_kwh, "")}
          ${fig(t.measured, f.measured, f.measuredDelta)}
          ${fig(t.billed, c.kwh, f.billedDelta, has(c.cost) ? `<em>${this._money(c.cost)}</em>` : "")}
        </div>
        ${diag ? `<div class="tile-foot">${esc(diag)}</div>` : ""}
        ${c.location ? `<div class="tile-foot">${esc(c.location)}</div>` : ""}
      </div>`;
    }).join("")}</div>`;
  }

  _chargesView() {
    const t = this._t, d = this._data;
    const all = this._periodRows();
    const rows = all.filter((r) => this._visible(r) && this._statusOk(r));
    rows.sort(this._sort === "kwh" ? (a, b) => ((b.billed || b.measured || b.battery || 0) - (a.billed || a.measured || a.battery || 0)) : (a, b) => (a.start < b.start ? 1 : -1));
    const list = !rows.length ? `<div class="empty">${t.noCharges}</div>` : this._view === "gallery" ? this._gallery(rows) : this._table(rows);
    const hint = d.vehicle.reconciled && !d.vehicle_detection?.enabled ? `<div class="hint"><ha-icon icon="mdi:information-outline"></ha-icon>${t.vehicleDetectionOff}</div>` : "";
    return `${this._toolbar(all)}${rows.length ? this._summary(rows) : ""}${list}${hint}<div class="footnote">kWh · ${t.footnote}</div>`;
  }

  // ------------------------------------------------------------------ statistics
  _granularity() {
    if (this._gran) return this._gran;
    return { month: "week", quarter: "week", year: "month", all: "month" }[this._periodMode] || "month";
  }

  /** Bucket key and label of a timestamp for a granularity (local time). */
  _bucketOf(iso, gran) {
    const dt = new Date(iso);
    if (gran === "week") {
      const monday = new Date(dt.getFullYear(), dt.getMonth(), dt.getDate() - ((dt.getDay() + 6) % 7));
      return this._weekKey(monday);
    }
    const key = ym(dt.getFullYear(), dt.getMonth() + 1);
    return this._groupKey(key, gran);
  }
  _groupKey(monthKey, gran) {
    const [y, m] = parseYm(monthKey);
    if (gran === "quarter") return `${y}-Q${Math.floor((m - 1) / 3) + 1}`;
    if (gran === "year") return String(y);
    return monthKey;
  }
  _weekKey(monday) { return `${monday.getFullYear()}-${String(monday.getMonth() + 1).padStart(2, "0")}-${String(monday.getDate()).padStart(2, "0")}`; }
  _bucketLabel(key, gran) {
    if (gran === "week") {
      const [y, m, d] = key.split("-").map(Number);
      const date = new Date(Date.UTC(y, m - 1, d + 3)); // Thursday decides the ISO week
      const first = new Date(Date.UTC(date.getUTCFullYear(), 0, 4));
      const week = 1 + Math.round(((date - first) / 86400000 - 3 + ((first.getUTCDay() + 6) % 7)) / 7);
      return `${this._t.weekShort} ${week}`;
    }
    if (gran === "month") return this._monthLabel(key, "compact");
    return key.replace("-", " ");
  }

  /** Continuous bucket keys covering the selected period (up to today). */
  _bucketKeys(gran) {
    const r = this._range(), now = this._data.current_month.month;
    const first = this._periodMode === "all" ? this._data.months[0]?.month || now : r.from;
    const last = r.to > now ? now : r.to;
    const keys = [];
    if (gran === "week") {
      const [y, m] = parseYm(first), [ly, lm] = parseYm(last);
      const start = new Date(y, m - 1, 1), end = new Date(ly, lm, 0), today = new Date();
      const stop = end < today ? end : today;
      const cursor = new Date(start.getFullYear(), start.getMonth(), start.getDate() - ((start.getDay() + 6) % 7));
      while (cursor <= stop) { keys.push(this._weekKey(cursor)); cursor.setDate(cursor.getDate() + 7); }
      return keys;
    }
    for (let k = first; k <= last; k = addMonths(k, 1)) {
      const g = this._groupKey(k, gran);
      if (keys[keys.length - 1] !== g) keys.push(g);
    }
    return keys;
  }

  _statBuckets(rows, gran) {
    const map = new Map(this._bucketKeys(gran).map((k) => [k, []]));
    for (const r of rows) {
      const k = this._bucketOf(r.start, gran);
      if (map.has(k)) map.get(k).push(r);
    }
    return [...map.entries()].map(([key, items]) => {
      const s = this._sums(items);
      return {
        key, label: this._bucketLabel(key, gran), sums: s, count: items.length,
        battery: s.hasBattery ? s.battery : null, measured: s.hasMeasured ? s.measured : null, billed: s.billed || null,
        diff_billed: s.pairBM[1] ? s.pairBM[0] - s.pairBM[1] : null,
        diff_loss: s.pairMB[1] ? s.pairMB[0] - s.pairMB[1] : null,
        diff_model: s.pairBB[1] ? s.pairBB[0] - s.pairBB[1] : null,
      };
    });
  }

  _statistics() {
    const t = this._t, gran = this._granularity();
    const rows = this._periodRows().filter((r) => this._visible(r));
    const buckets = this._statBuckets(rows, gran);
    const grans = ["week", "month", "quarter", "year"].map((g) => `<button class="${gran === g ? "active" : ""}" data-gran="${g}">${t[g]}</button>`).join("");
    const energy = this._bars(buckets, [
      { key: "battery", color: "var(--tdc-muted)", label: t.vehicleShort },
      { key: "measured", color: "var(--tdc-teal)", label: t.measured },
      { key: "billed", color: "var(--tdc-primary)", label: t.billed },
    ], { unit: (v) => this._num(v, 0), legendUnit: "kWh" });
    const diff = this._bars(buckets, [
      { key: "diff_billed", color: "var(--tdc-primary)", label: t.tronityVsMeasured },
      { key: "diff_loss", color: "var(--tdc-teal)", label: t.lossVsVehicle },
      { key: "diff_model", color: "var(--tdc-muted)", label: t.tronityVsVehicle },
    ], { unit: (v) => this._num(v, 1), signed: true, legendUnit: "kWh" });
    const cell = (value, delta = "") => `<td><div class="v">${has(value) ? this._num(value, 1) : "–"}</div>${delta}</td>`;
    const table = buckets.slice().reverse().filter((b) => b.count).map((b) => {
      const s = b.sums;
      const billedDelta = s.pairBM[1] ? this._delta(s.pairBM[0], s.pairBM[1], undefined, false) : this._delta(s.pairBB[0], s.pairBB[1], undefined, false);
      return `<tr><td class="l">${esc(b.label)}<div class="sub">${b.count} ${t.chargesCount}</div></td>
        ${cell(b.battery)}${cell(b.measured, s.pairMB[1] ? this._delta(s.pairMB[0], s.pairMB[1], undefined, false) : "")}${cell(b.billed, billedDelta)}
        <td><div class="v">${this._money(s.cost)}</div></td></tr>`;
    }).join("") || `<tr><td colspan="5" class="empty">${t.none}</td></tr>`;
    return `
      ${this._placePills(this._periodRows())}
      <div class="segmented small gran">${grans}</div>
      <h3>${t.energyCharged}</h3>${energy}
      <h3>${t.difference}</h3>${diff}
      <div class="scroll"><table class="grid">
        <thead><tr><th>${t.period}</th><th>${t.vehicleShort[0].toUpperCase() + t.vehicleShort.slice(1)}</th><th>${t.measured}</th><th>${t.billed}</th><th>${t.refund}</th></tr></thead>
        <tbody>${table}</tbody></table></div>
      ${this._speedStats(rows)}
      <div class="footnote">kWh · ${t.statsFootnote}</div>`;
  }

  /** Charging speed classes, losses per class and a scatter plot loss vs. power. */
  _speedStats(rows) {
    const t = this._t;
    const classes = [[0, 2.3, "< 2,3"], [2.3, 3.7, "2,3–3,7"], [3.7, 7.4, "3,7–7,4"], [7.4, 11.1, "7,4–11"], [11.1, 22.1, "11–22"], [22.1, Infinity, "> 22"]];
    const charged = rows.filter((r) => has(r.power) && r.power > 0);
    if (!charged.length) return `<h3>${t.speed}</h3><div class="empty">${t.noSpeed}</div>`;
    const stats = classes.map(([lo, hi, label]) => {
      const items = charged.filter((r) => r.power >= lo && r.power < hi);
      const s = this._sums(items);
      const energy = items.reduce((a, r) => a + (r.measured ?? r.battery ?? r.billed ?? 0), 0);
      const hours = items.reduce((a, r) => a + (r.power ? (r.measured ?? r.battery ?? r.billed ?? 0) / r.power : 0), 0);
      return {
        label: `${label} kW`, count: items.length, energy, avg: hours ? energy / hours : null,
        loss: s.pairMB[1] ? (s.pairMB[0] / s.pairMB[1] - 1) * 100 : null,
        model: s.pairBB[1] ? (s.pairBB[0] / s.pairBB[1] - 1) * 100 : null,
      };
    }).filter((c) => c.count);
    const pct = (v) => (has(v) ? `${this._signed(v, (x) => this._num(x, 1))} %` : "–");
    const table = stats.map((c) => `<tr><td class="l">${esc(c.label)}</td><td><div class="v">${c.count}</div></td><td><div class="v">${this._num(c.energy, 1)}</div></td>
      <td><div class="v">${has(c.avg) ? this._num(c.avg, 1) : "–"}</div></td><td><div class="v ${has(c.loss) ? "lossv" : ""}">${pct(c.loss)}</div></td><td><div class="v">${pct(c.model)}</div></td></tr>`).join("");
    const bars = this._bars(stats.map((c) => ({ label: c.label, energy: c.energy })), [{ key: "energy", color: "var(--tdc-teal)", label: t.energy }], { unit: (v) => this._num(v, 0), legendUnit: "kWh" });
    return `
      <h3>${t.speed}</h3>${bars}
      <div class="scroll"><table class="grid">
        <thead><tr><th>${t.speedClass}</th><th>${t.count}</th><th>kWh</th><th>${t.avgPower}</th><th>${t.lossMeasured}</th><th>${t.surcharge}</th></tr></thead>
        <tbody>${table}</tbody></table></div>
      <h3>${t.lossVsSpeed}</h3>${this._scatter(charged)}`;
  }

  _scatter(rows) {
    const t = this._t;
    const points = [];
    for (const r of rows) {
      if (r.type !== "charge" || !has(r.battery) || r.battery < 0.5) continue;
      if (r.usable) points.push({ x: r.power, y: (r.measured / r.battery - 1) * 100, kind: "measured", r });
      if (has(r.billed) && r.billed > 0) points.push({ x: r.power, y: (r.billed / r.battery - 1) * 100, kind: "model", r });
    }
    if (!points.length) return `<div class="empty">${t.noSpeed}</div>`;
    const W = 640, H = 220, L = 44, R = 12, T = 10, B = 28;
    const maxX = Math.max(4, ...points.map((p) => p.x)) * 1.08;
    const ys = points.map((p) => p.y);
    let maxY = Math.max(5, ...ys), minY = Math.min(0, ...ys);
    maxY = Math.ceil(maxY / 5) * 5; minY = Math.floor(minY / 5) * 5;
    const x = (v) => L + (v / maxX) * (W - L - R);
    const y = (v) => T + ((maxY - v) / (maxY - minY)) * (H - T - B);
    const out = [];
    for (const v of [minY, 0, (maxY + minY) / 2, maxY].filter((v, i, a) => a.indexOf(v) === i)) {
      out.push(`<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="${v === 0 ? "axis" : "gridline"}"/><text x="${L - 6}" y="${y(v) + 4}" class="ylabel">${this._num(v, 0)} %</text>`);
    }
    const step = maxX > 30 ? 10 : maxX > 12 ? 5 : maxX > 6 ? 2 : 1;
    for (let v = 0; v <= maxX; v += step) out.push(`<text x="${x(v)}" y="${H - 8}" class="xlabel">${v} kW</text>`);
    for (const p of points) {
      const cls = p.kind === "measured" ? "pt-measured" : "pt-model";
      out.push(`<circle cx="${x(p.x)}" cy="${y(p.y)}" r="${p.kind === "measured" ? 5 : 4}" class="${cls}"><title>${esc(this._day(p.r.start))} · ${this._num(p.x, 1)} kW · ${p.kind === "measured" ? t.lossVsVehicle : t.tronityVsVehicle}: ${this._num(p.y, 1)} %</title></circle>`);
    }
    return `<svg viewBox="0 0 ${W} ${H}" class="chart" preserveAspectRatio="none">${out.join("")}</svg>
      <div class="legend"><span><i class="dot measured"></i>${t.lossVsVehicle}</span><span><i class="dot model"></i>${t.tronityVsVehicle}</span></div>`;
  }
}

const STYLE = `
  :host {
    --tdc-primary: var(--primary-color, #03a9f4);
    --tdc-teal: #26a69a;
    --tdc-green: var(--success-color, #43a047);
    --tdc-amber: var(--warning-color, #ffa000);
    --tdc-red: var(--error-color, #db4437);
    --tdc-blue: var(--info-color, #039be5);
    --tdc-muted: var(--secondary-text-color, #8a8a8a);
    --tdc-surface: color-mix(in srgb, var(--primary-text-color, #000) 4%, transparent);
  }
  ha-card { position: relative; padding: 16px; overflow: hidden; }
  button { font: inherit; }
  .header { display: flex; align-items: center; gap: 12px; }
  .avatar { width: 44px; height: 44px; border-radius: 14px; display: grid; place-items: center; flex: none; color: #fff;
    background: linear-gradient(135deg, var(--tdc-primary), var(--tdc-teal)); }
  .title { flex: 1; min-width: 0; }
  .name { font-size: 1.25rem; font-weight: 600; line-height: 1.2; }
  .meta { color: var(--tdc-muted); font-size: .85rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
  .chip { display: inline-flex; align-items: center; gap: 4px; padding: 4px 10px; border-radius: 999px; font-size: .8rem; font-weight: 500;
    color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
  .chip ha-icon { --mdc-icon-size: 16px; }
  .live { margin-top: 10px; padding: 8px 12px; border-radius: 12px; font-size: .9rem; display: flex; align-items: center; gap: 8px;
    background: color-mix(in srgb, var(--tdc-blue) 12%, transparent); color: var(--tdc-blue); }
  .pulse { width: 10px; height: 10px; border-radius: 50%; background: var(--tdc-blue); animation: pulse 1.6s infinite; }
  @keyframes pulse { 0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--tdc-blue) 60%, transparent); } 70% { box-shadow: 0 0 0 10px transparent; } 100% { box-shadow: 0 0 0 0 transparent; } }
  .tabs { display: flex; gap: 4px; overflow-x: auto; scrollbar-width: none; margin: 14px 0 10px; border-bottom: 1px solid var(--divider-color); }
  .tab { background: none; border: none; color: var(--tdc-muted); padding: 8px 12px; cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; }
  .tab.active { color: var(--tdc-primary); border-bottom-color: var(--tdc-primary); font-weight: 600; }
  .periodbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; margin-bottom: 12px; }
  .nav { display: flex; align-items: center; gap: 4px; }
  .plabel { min-width: 120px; text-align: center; font-weight: 600; }
  button.icon { border: none; background: var(--tdc-surface); color: var(--primary-text-color); width: 30px; height: 30px; border-radius: 8px; cursor: pointer; display: grid; place-items: center; }
  button.icon ha-icon { --mdc-icon-size: 20px; }
  button.icon[disabled] { opacity: .35; cursor: default; }
  button.refresh { flex: none; background: none; color: var(--tdc-muted); }
  button.refresh:hover { color: var(--tdc-primary); background: var(--tdc-surface); }
  button.refresh.failed { color: var(--tdc-red); }
  button.refresh.spin[disabled] { opacity: 1; color: var(--tdc-primary); }
  button.refresh.spin ha-icon { animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  button.now { border: 1px solid var(--divider-color); background: none; color: var(--tdc-primary); border-radius: 8px; padding: 4px 10px; cursor: pointer; font-size: .8rem; }
  button.now.hidden { visibility: hidden; }
  .segmented { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--tdc-surface); margin-bottom: 8px; }
  .segmented button { border: none; background: none; padding: 6px 12px; border-radius: 8px; cursor: pointer; color: var(--tdc-muted); display: inline-flex; align-items: center; }
  .segmented button.active { background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 1px 3px rgba(0,0,0,.15); }
  .segmented.small { margin-bottom: 0; } .segmented.small button { padding: 4px 10px; font-size: .8rem; }
  .segmented ha-icon { --mdc-icon-size: 18px; }
  .flow { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px; }
  .flow.flow-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .node { position: relative; padding: 12px; border-radius: 14px; background: color-mix(in srgb, var(--c) 10%, var(--tdc-surface));
    border: 1px solid color-mix(in srgb, var(--c) 25%, transparent); }
  .flow .node:not(:last-child)::after { content: "›"; position: absolute; right: -10px; top: 38px; transform: translateX(50%); font-size: 1.3rem; color: var(--tdc-muted); }
  .node-label { font-size: .75rem; color: var(--tdc-muted); display: flex; gap: 4px; align-items: center; }
  .node-label ha-icon { --mdc-icon-size: 16px; color: var(--c); }
  .node-value { font-size: 1.4rem; font-weight: 650; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .node-value small { font-size: .65em; font-weight: 500; color: var(--tdc-muted); }
  .node-sub { font-size: .72rem; color: var(--tdc-muted); margin-top: 2px; }
  .node-sub b { color: var(--primary-text-color); }
  .node .d { margin-top: 6px; }
  .d { font-size: .72rem; line-height: 1.35; font-variant-numeric: tabular-nums; color: var(--tdc-muted); }
  .d.pos { color: var(--tdc-green); } .d.neg { color: var(--tdc-red); }
  .d b { font-size: .8rem; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
  .kpi { position: relative; padding: 12px; border-radius: 14px; background: var(--tdc-surface); overflow: hidden; }
  .kpi::before { content: ""; position: absolute; inset: 0 auto 0 0; width: 4px; background: var(--accent, var(--tdc-primary)); }
  .kpi-label { font-size: .78rem; color: var(--tdc-muted); display: flex; align-items: center; gap: 4px; }
  .kpi-label ha-icon { --mdc-icon-size: 16px; color: var(--accent, var(--tdc-primary)); }
  .kpi-value { font-size: 1.35rem; font-weight: 600; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .kpi-sub { font-size: .78rem; color: var(--tdc-muted); margin-top: 2px; }
  button.kpi { border: none; font: inherit; color: inherit; text-align: left; cursor: pointer; width: 100%; }
  button.kpi:hover { background: color-mix(in srgb, var(--accent) 10%, var(--tdc-surface)); }
  .kpi-label .go { margin-left: auto; color: var(--tdc-muted); }
  .alert { width: 100%; margin: 0 0 12px; display: flex; align-items: center; gap: 8px; padding: 10px 12px; border: none; border-radius: 12px; cursor: pointer;
    text-align: left; color: var(--tdc-red); background: color-mix(in srgb, var(--tdc-red) 12%, transparent); }
  .hint { margin-top: 12px; display: flex; gap: 8px; align-items: center; font-size: .85rem; color: var(--tdc-muted); }
  .chart { width: 100%; height: auto; display: block; }
  .chart .gridline { stroke: var(--divider-color); stroke-dasharray: 3 4; }
  .chart .axis { stroke: var(--divider-color); }
  .chart .xlabel { fill: var(--tdc-muted); font-size: 11px; text-anchor: middle; }
  .chart .ylabel { fill: var(--tdc-muted); font-size: 11px; text-anchor: end; }
  .chart rect:hover { opacity: .75; }
  .legend { display: flex; flex-wrap: wrap; gap: 14px; justify-content: center; font-size: .78rem; color: var(--tdc-muted); margin: 4px 0 8px; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 5px; vertical-align: -1px; }
  .scroll { overflow-x: auto; }
  table.grid { width: 100%; border-collapse: collapse; font-size: .85rem; font-variant-numeric: tabular-nums; }
  table.grid th { text-align: right; color: var(--tdc-muted); font-weight: 500; font-size: .75rem; padding: 6px 6px; border-bottom: 1px solid var(--divider-color); white-space: nowrap; }
  table.grid td { text-align: right; vertical-align: top; padding: 7px 6px; border-bottom: 1px solid color-mix(in srgb, var(--divider-color) 60%, transparent); }
  table.grid th:first-child, table.grid td.l, table.grid th:nth-child(2) { text-align: left; }
  .charges-table .st { display: block; margin-top: 2px; white-space: normal; }
  .charges-table td.l .sub { white-space: normal; max-width: 220px; }
  table.grid tr.warn td { background: color-mix(in srgb, var(--tdc-red) 8%, transparent); }
  table.grid .v { font-weight: 600; white-space: nowrap; }
  table.grid .d { white-space: nowrap; }
  .sub { font-size: .72rem; color: var(--tdc-muted); white-space: nowrap; }
  .sub.wrap { white-space: normal; max-width: 260px; }
  .st { font-size: .75rem; font-weight: 600; color: var(--c); white-space: nowrap; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .tools { display: flex; gap: 6px; }
  .pills { display: flex; flex-wrap: wrap; gap: 6px; }
  .pill { border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color); border-radius: 999px; padding: 4px 10px; font-size: .8rem; cursor: pointer; display: inline-flex; gap: 6px; align-items: center; }
  .pill span { font-size: .72rem; color: var(--tdc-muted); }
  .pill.active { background: var(--tdc-primary); border-color: var(--tdc-primary); color: #fff; } .pill.active span { color: rgba(255,255,255,.85); }
  .pill ha-icon { --mdc-icon-size: 14px; margin-right: -2px; }
  .pill.toggle:not(.active) { border-style: dashed; color: var(--tdc-muted); text-decoration: line-through; }
  .pill.toggle:not(.active) span { text-decoration: none; }
  .pill.reset { border: none; color: var(--tdc-primary); }
  .pills { margin-bottom: 8px; }
  .segmented .count { margin-left: 6px; font-size: .72rem; opacity: .7; }
  .segmented button.warn:not(.active) { color: var(--tdc-red); }
  .sums { display: grid; grid-template-columns: repeat(auto-fit, minmax(76px, 1fr)); gap: 6px; margin: 0 0 10px; padding: 8px 10px; border-radius: 12px; background: var(--tdc-surface); }
  .sum { display: flex; flex-direction: column; font-variant-numeric: tabular-nums; min-width: 0; }
  .sum span { font-size: .7rem; color: var(--tdc-muted); }
  .sum b { font-size: 1rem; white-space: nowrap; }
  .sum b small { font-size: .7em; font-weight: 500; color: var(--tdc-muted); }
  .sum.warn b, .sum.warn span { color: var(--tdc-red); }
  table.grid tr.warn.amber td { background: color-mix(in srgb, var(--tdc-amber) 10%, transparent); }
  .tile.warn.amber { background: color-mix(in srgb, var(--tdc-amber) 11%, transparent); }
  .content h3 { font-size: .85rem; font-weight: 600; margin: 14px 0 4px; color: var(--primary-text-color); }
  .gran { margin-bottom: 4px; }
  .chart .pt-measured { fill: var(--tdc-teal); fill-opacity: .85; }
  .chart .pt-model { fill: none; stroke: var(--tdc-primary); stroke-width: 1.5; }
  .legend .dot { border-radius: 50%; }
  .legend .dot.measured { background: var(--tdc-teal); }
  .legend .dot.model { background: none; border: 1.5px solid var(--tdc-primary); width: 8px; height: 8px; }
  .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px; }
  .tile { padding: 12px; border-radius: 14px; background: var(--tdc-surface); display: flex; flex-direction: column; gap: 6px; }
  .tile.warn { background: color-mix(in srgb, var(--tdc-red) 9%, transparent); }
  .tile-head { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
  .tile-place, .tile-foot { font-size: .75rem; color: var(--tdc-muted); }
  .figs { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .fig { display: flex; flex-direction: column; font-variant-numeric: tabular-nums; }
  .fig span { font-size: .68rem; color: var(--tdc-muted); }
  .fig b { font-size: .95rem; }
  .fig em { font-style: normal; font-size: .75rem; font-weight: 600; }
  .footnote { font-size: .72rem; color: var(--tdc-muted); margin-top: 8px; }
  .empty { color: var(--tdc-muted); text-align: center; padding: 16px; }
  .chart-empty { padding: 32px; }
  @media (max-width: 460px) { .node-value { font-size: 1.1rem; } .node { padding: 10px; } .flow { gap: 6px; } }
  .chip.link { border: none; cursor: pointer; }
  .chip.link:hover { filter: brightness(.95); }
  .chip .info { --mdc-icon-size: 14px; opacity: .7; }
  .backdrop { position: absolute; inset: 0; z-index: 5; display: flex; align-items: flex-start; justify-content: center; padding: 56px 12px 12px;
    background: color-mix(in srgb, var(--card-background-color, #fff) 40%, rgba(0, 0, 0, .45)); }
  .dialog { width: min(480px, 100%); background: var(--card-background-color, #fff); color: var(--primary-text-color); border-radius: 14px;
    padding: 16px; box-shadow: 0 8px 32px rgba(0, 0, 0, .3); }
  .dialog-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-weight: 500; }
  .dialog p { margin: 12px 0; line-height: 1.45; font-size: .9rem; }
  .dialog-item { display: grid; gap: 4px; padding: 10px 12px; border-radius: 10px; background: var(--tdc-surface); font-size: .85rem; line-height: 1.4; }
  .dialog-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
  .dialog-actions button { border: none; border-radius: 8px; padding: 8px 14px; cursor: pointer; background: var(--tdc-surface); color: var(--primary-text-color); }
  .dialog-actions button.primary { background: var(--tdc-primary); color: #fff; }
  tr.focus, .tile.focus { outline: 2px solid var(--tdc-primary); outline-offset: -2px; }

`;

class TronityDriverCardEditor extends HTMLElement {
  setConfig(config) { this._config = config; this._render(); }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) hass.callWS({ type: "tronity_driver/vehicles" }).then((v) => { this._vehicles = v; this._render(); }).catch(() => {});
    if (this._form) this._form.hass = hass;
  }

  _render() {
    if (!this._hass || !this._config) return;
    const de = (this._hass.language || "en").startsWith("de");
    const L = de
      ? { vin: "Fahrzeug", title: "Titel", default_tab: "Start-Reiter", default_period: "Start-Zeitraum", charges_view: "Ladungen anzeigen als" }
      : { vin: "Vehicle", title: "Title", default_tab: "Default tab", default_period: "Default period", charges_view: "Show charges as" };
    const opt = (pairs) => ({ select: { mode: "dropdown", options: pairs.map(([value, label]) => ({ value, label })) } });
    const schema = [
      { name: "vin", selector: { select: { mode: "dropdown", options: (this._vehicles || []).map((v) => ({ value: v.vin, label: `${v.name} (${v.vin})` })) } } },
      { name: "title", selector: { text: {} } },
      { name: "default_tab", selector: opt([["overview", de ? "Übersicht" : "Overview"], ["history", de ? "Verlauf" : "History"], ["charges", de ? "Ladungen" : "Charges"], ["statistics", de ? "Statistik" : "Statistics"]]) },
      { name: "default_period", selector: opt([["month", de ? "Monat" : "Month"], ["quarter", de ? "Quartal" : "Quarter"], ["year", de ? "Jahr" : "Year"], ["all", de ? "Alle" : "All"]]) },
      { name: "charges_view", selector: opt([["table", de ? "Tabelle" : "Table"], ["gallery", de ? "Galerie" : "Gallery"]]) },
    ];
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        this._config = { ...ev.detail.value };
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = schema;
    this._form.data = { default_tab: "overview", default_period: "month", charges_view: "table", ...this._config };
    this._form.computeLabel = (s) => L[s.name] || s.name;
  }
}

customElements.get("tronity-driver-card") || customElements.define("tronity-driver-card", TronityDriverCard);
customElements.get("tronity-driver-card-editor") || customElements.define("tronity-driver-card-editor", TronityDriverCardEditor);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "tronity-driver-card")) {
  window.customCards.push({
    type: "tronity-driver-card",
    name: "TRONITY Driver (unofficial)",
    description: "Charges, reimbursement and reconciliation of a TRONITY Driver vehicle – community project, not by TRONITY",
    preview: true,
    documentationURL: "https://github.com/benkrebs/ha-tronity-driver",
  });
}
console.info(`%c TRONITY-DRIVER-CARD %c ${VERSION} `, "color:#fff;background:#105e78;font-weight:700", "color:#105e78");
