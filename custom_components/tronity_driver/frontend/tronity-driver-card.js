/*
 * TRONITY Driver card – charges, reimbursement and reconciliation of one vehicle.
 * Served and registered automatically by the tronity_driver integration.
 *
 *   type: custom:tronity-driver-card
 *   vin: WBA…            # optional, default: first vehicle (or use `entity`)
 *   entity: sensor.x3_…  # optional, any entity of the vehicle
 *   title: My car        # optional
 *   default_tab: overview | history | charges
 *   default_period: month | quarter | year | all
 *   charges_view: table | gallery
 */
const VERSION = "0.4.1";

const TEXT = {
  de: {
    overview: "Übersicht", history: "Verlauf", charges: "Ladungen",
    month: "Monat", quarter: "Quartal", year: "Jahr", all: "Alle", today: "Heute", allTime: "Gesamter Zeitraum", total: "gesamt",
    vehicle: "Laut Fahrzeug", vehicleShort: "Fahrzeug", measured: "Gemessen", billed: "Abgerechnet",
    vehicleSub: "in die Batterie", measuredSub: "Zähler", refund: "Erstattung", refunded: "erstattet",
    vsVehicle: "zu Fahrzeug", vsMeasured: "zu gemessen", homeCharges: "Heimladungen", chargesCount: "Ladungen",
    billingMissing: "Abrechnung fehlt", balance: "Saldo", actualCost: "Tatsächliche Kosten",
    otherVehicles: "andere Fahrzeuge", noHomeCharges: "Keine Heimladungen im Zeitraum",
    missingAlert: "Heimladung(en) ohne Abrechnung – ansehen", period: "Zeitraum", date: "Datum", place: "Ort",
    soc: "SoC", status: "Status", home: "Zuhause", otherPlaces: "Andere Orte", sortDate: "Neueste", sortKwh: "Menge",
    table: "Tabelle", gallery: "Galerie", energy: "Energie", money: "Erstattung", deviation: "Abweichung",
    none: "Keine Daten", noCharges: "Keine Ladungen im Zeitraum", loading: "Lade …",
    notFound: "Kein TRONITY-Fahrzeug gefunden", retired: "Nicht mehr im Portal", chargingAt: "Lädt an",
    notMapped: "Abgleich nicht eingerichtet – Fahrzeug unter der Integration zuordnen.",
    homeRateMissing: "Heimtarif fehlt", evidenceLabel: "Beleg", tariff: "Heimtarif",
    refresh: "Daten aktualisieren", updated: "Stand", refreshFailed: "Aktualisierung fehlgeschlagen",
    evidence: { tronity: "TRONITY-Ladung", charging: "Ladestatus „lädt“", soc: "Ladezustand stieg" },
    why_geofence: "TRONITY hat die Ladung, aber ohne Heimtarif (Geofence/Adresse prüfen)",
    why_pending: "TRONITY hat noch keine Fahrzeugdaten danach – letzte Synchronisierung",
    why_missing: "In TRONITY fehlt die Ladung",
    footnote: "Δ unter „Gemessen“: zu Fahrzeug (Ladeverlust) · unter „Abgerechnet“: zu gemessen (sonst zu Fahrzeug) · Δ € unter „Erstattung“: TRONITY zu gemessen, zum Heimtarif",
    states: {
      charging: "Lädt zu Hause", waiting: "Wartet auf TRONITY", ok: "Abgeglichen", deviation: "Abweichung",
      not_reimbursed: "Nicht erstattet", tronity_only: "Nicht gemessen", no_data: "Keine Messdaten",
    },
    categories: { home: "Zuhause", company: "Firma", public: "Öffentlich", private: "Privat", supercharger: "Supercharger", unassigned: "Ohne Tarif" },
  },
  en: {
    overview: "Overview", history: "History", charges: "Charges",
    month: "Month", quarter: "Quarter", year: "Year", all: "All", today: "Today", allTime: "All time", total: "total",
    vehicle: "Per vehicle", vehicleShort: "vehicle", measured: "Measured", billed: "Billed",
    vehicleSub: "into the battery", measuredSub: "meter", refund: "Refund", refunded: "refunded",
    vsVehicle: "vs. vehicle", vsMeasured: "vs. measured", homeCharges: "home charges", chargesCount: "charges",
    billingMissing: "Billing missing", balance: "Balance", actualCost: "Actual cost",
    otherVehicles: "other vehicles", noHomeCharges: "No home charges in this period",
    missingAlert: "home charge(s) without billing – show", period: "Period", date: "Date", place: "Place",
    soc: "SoC", status: "Status", home: "Home", otherPlaces: "Other places", sortDate: "Newest", sortKwh: "Amount",
    table: "Table", gallery: "Gallery", energy: "Energy", money: "Refund", deviation: "Deviation",
    none: "No data", noCharges: "No charges in this period", loading: "Loading …",
    notFound: "No TRONITY vehicle found", retired: "No longer in the portal", chargingAt: "Charging at",
    notMapped: "Reconciliation not set up – map the vehicle in the integration.",
    homeRateMissing: "Home rate missing", evidenceLabel: "Evidence", tariff: "Home rate",
    refresh: "Refresh data", updated: "As of", refreshFailed: "Refresh failed",
    evidence: { tronity: "TRONITY charge", charging: "charging status", soc: "state of charge rose" },
    why_geofence: "TRONITY has the charge, but without home rate (check geofence/address)",
    why_pending: "TRONITY has no vehicle data after that yet – last sync",
    why_missing: "The charge is missing in TRONITY",
    footnote: "Δ below “Measured”: vs. vehicle (losses) · below “Billed”: vs. measured (else vs. vehicle) · Δ € below “Refund”: TRONITY vs. measured at the home rate",
    states: {
      charging: "Charging at home", waiting: "Waiting for TRONITY", ok: "Reconciled", deviation: "Deviation",
      not_reimbursed: "Not reimbursed", tronity_only: "Not measured", no_data: "No measurements",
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
];

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ym = (y, m) => `${y}-${String(m).padStart(2, "0")}`;
const parseYm = (key) => key.split("-").map(Number);
const addMonths = (key, n) => { const [y, m] = parseYm(key); const i = y * 12 + (m - 1) + n; return ym(Math.floor(i / 12), (i % 12) + 1); };
const has = (v) => v !== null && v !== undefined;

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
      const content = this._tab === "history" ? this._history() : this._tab === "charges" ? this._chargesView() : this._overview();
      body = this._header() + this._tabs() + this._periodBar() + `<div class="content">${content}</div>`;
    }
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${body}</ha-card>`;
    const on = (sel, fn) => this.shadowRoot.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => { fn(el.dataset); this._render(); }));
    on("[data-tab]", (d) => { this._tab = d.tab; });
    on("[data-mode]", (d) => { this._mode = d.mode; });
    on("[data-filter]", (d) => { this._filter = d.filter; });
    on("[data-sort]", (d) => { this._sort = d.sort; });
    on("[data-view]", (d) => { this._view = d.view; });
    on("[data-pmode]", (d) => { this._periodMode = d.pmode; });
    on("[data-shift]", (d) => { if (d.shift === "now") this._anchor = this._data.current_month.month; else this._shift(Number(d.shift)); });
    on("[data-goto]", (d) => { this._tab = "charges"; this._filter = d.goto; });
    on("[data-refresh]", () => { this._refresh(); });
  }

  _header() {
    const d = this._data, t = this._t, v = d.vehicle, state = d.state;
    const chip = state ? `<span class="chip" style="--c:${STATE_COLOR[state]}"><ha-icon icon="${STATE_ICON[state]}"></ha-icon>${esc(t.states[state] || state)}</span>` : "";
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
    return `<div class="tabs">${["overview", "history", "charges"].map((tab) =>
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

  _kpi(label, value, sub = "", color = "", icon = "") {
    return `<div class="kpi" ${color ? `style="--accent:${color}"` : ""}>
      <div class="kpi-label">${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ""}${label}</div>
      <div class="kpi-value">${value}</div>${sub ? `<div class="kpi-sub">${sub}</div>` : ""}</div>`;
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
    const missing = (d.not_reimbursed || []).filter((u) => u.status === "not_reimbursed" && this._inRange(u.start.slice(0, 7), r));
    const kpis = [
      this._kpi(t.refund, this._money(p.refund), `${p.home_charges || 0} ${t.homeCharges} · ${p.charges || 0} ${t.chargesCount}`, "var(--tdc-green)", "mdi:cash-refund"),
    ];
    if (d.vehicle.reconciled) {
      kpis.push(this._kpi(t.billingMissing, `${this._num(p.not_reimbursed_kwh || 0, 1)} kWh`,
        `${this._money(p.not_reimbursed_cost || 0)}${p.other_vehicles_kwh ? ` · ${t.otherVehicles}: ${this._num(p.other_vehicles_kwh)} kWh` : ""}`,
        (p.not_reimbursed_kwh || 0) > 0 ? "var(--tdc-red)" : "var(--tdc-muted)", "mdi:cash-remove"));
      if (has(p.actual_cost)) {
        kpis.push(this._kpi(t.balance, this._signed(p.balance, (x) => this._money(x)), `${t.actualCost}: ${this._money(p.actual_cost)}`,
          (p.balance || 0) >= 0 ? "var(--tdc-green)" : "var(--tdc-red)", "mdi:scale-balance"));
      }
    }
    const alert = missing.length
      ? `<button class="alert" data-goto="missing"><ha-icon icon="mdi:alert-circle"></ha-icon>${missing.length} ${t.missingAlert}</button>` : "";
    const hint = d.vehicle.reconciled ? "" : `<div class="hint"><ha-icon icon="mdi:information-outline"></ha-icon>${t.notMapped}</div>`;
    return `${flow}${alert}<div class="kpis">${kpis.join("")}</div>${hint}`;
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
    const W = 640, H = 200, L = 44, R = 8, T = 10, B = 24;
    const n = buckets.length || 1, slot = (W - L - R) / n;
    let series, unit, signed = false;
    if (mode === "refund") {
      series = [{ key: "refund", color: "var(--tdc-green)", label: t.refund }, { key: "actual_cost", color: "var(--tdc-muted)", label: t.actualCost }];
      unit = (v) => this._money(v, 0);
    } else if (mode === "deviation") {
      series = [{ key: "deviation_percent", color: null, label: t.deviation }];
      unit = (v) => `${this._num(v, 0)} %`;
      signed = true;
    } else {
      series = [
        { key: "matched_battery_kwh", alt: "home_battery_kwh", color: "var(--tdc-muted)", label: t.vehicleShort },
        { key: "matched_measured_kwh", color: "var(--tdc-teal)", label: t.measured },
        { key: "matched_tronity_kwh", alt: "home_kwh", color: "var(--tdc-primary)", label: t.billed },
      ];
      unit = (v) => this._num(v, 0);
    }
    const val = (b, s) => (has(b[s.key]) ? b[s.key] : s.alt ? b[s.alt] : null);
    series = series.filter((s) => buckets.some((b) => val(b, s)));
    if (!series.length) return `<div class="empty chart-empty">${t.none}</div>`;
    const values = buckets.flatMap((b) => series.map((s) => val(b, s) || 0));
    let max = Math.max(...values.map(Math.abs), signed ? 5 : 1);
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
    const legend = `<div class="legend">${series.map((s) => `<span><i style="background:${s.color || "var(--tdc-green)"}"></i>${esc(s.label)}</span>`).join("")}${mode === "energy" ? "<span>kWh</span>" : ""}</div>`;
    return `<svg viewBox="0 0 ${W} ${H}" class="chart" preserveAspectRatio="none">${out.join("")}</svg>${legend}`;
  }

  // ------------------------------------------------------------------ charges
  _placeName(id) {
    const t = this._t;
    if (!id) return t.otherPlaces;
    if (id === "home") return t.home;
    return (this._data.zones || []).find((z) => z.id === id)?.name || id;
  }

  _periodItems() {
    const r = this._range(), d = this._data;
    return {
      charges: d.charges.filter((c) => this._inRange(c.start.slice(0, 7), r)),
      missing: (d.not_reimbursed || []).filter((u) => this._inRange(u.start.slice(0, 7), r)),
    };
  }

  _toolbar(items) {
    const t = this._t;
    const counts = { all: items.charges.length + items.missing.length, missing: items.missing.length, other: 0 };
    for (const c of items.charges) {
      const key = c.place || "other";
      counts[key] = (counts[key] || 0) + 1;
      if (c.billing_missing) counts.missing += 1;
    }
    counts.home = (counts.home || 0) + items.missing.length;
    const zones = Object.keys(counts).filter((k) => !["all", "missing", "home", "other"].includes(k));
    const pills = [["all", t.all], ["home", t.home], ...zones.map((z) => [z, this._placeName(z)]), ["other", t.otherPlaces], ["missing", t.billingMissing]]
      .filter(([k]) => k === "all" || counts[k])
      .map(([k, l]) => `<button class="pill ${(this._filter || "all") === k ? "active" : ""} ${k === "missing" ? "pill-warn" : ""}" data-filter="${k}">${esc(l)}<span>${counts[k] || 0}</span></button>`)
      .join("");
    return `
      <div class="toolbar">
        <div class="pills">${pills}</div>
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

  /** Charges and open items of the period as uniform rows. */
  _rows(items) {
    const f = this._filter || "all";
    const rows = [];
    if (["all", "home", "missing"].includes(f)) {
      for (const u of items.missing) rows.push({ type: "missing", start: u.start, kwh: u.kwh, item: u });
    }
    for (const c of items.charges) {
      const match = f === "all" || (f === "missing" ? c.billing_missing : f === "other" ? !c.place : c.place === f);
      if (match) rows.push({ type: "charge", start: c.start, kwh: c.kwh, item: c });
    }
    rows.sort(this._sort === "kwh" ? (a, b) => (b.kwh || 0) - (a.kwh || 0) : (a, b) => (a.start < b.start ? 1 : -1));
    return rows;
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
    const t = this._t;
    if (row.type === "missing") return { color: STATE_COLOR[row.item.status], text: t.states[row.item.status] || row.item.status };
    const c = row.item;
    if (c.billing_missing) return { color: "var(--tdc-red)", text: t.homeRateMissing };
    if (c.status) return { color: STATE_COLOR[c.status], text: t.states[c.status] || c.status };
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

  _table(rows) {
    const t = this._t;
    const body = rows.map((row) => {
      const st = this._status(row);
      const status = st ? `<span class="st" style="--c:${st.color}">${esc(st.text)}</span>` : "";
      if (row.type === "missing") {
        const u = row.item;
        return `<tr class="warn">
          <td class="l"><div class="v">${esc(this._day(u.start))}</div><div class="sub">${esc(this._time(u.start))}–${esc(this._time(u.end))}</div>${status}</td>
          <td class="l">${t.home}<div class="sub wrap">${esc(this._reason(u))}</div></td>
          <td><div class="v">–</div></td>
          <td><div class="v">${this._num(u.kwh, 2)}</div></td>
          <td><div class="v">${this._num(0, 2)}</div></td>
          <td><div class="v">${this._money(0)}</div>${has(u.cost) ? `<div class="d neg">−${this._money(u.cost)}</div>` : ""}</td>
        </tr>`;
      }
      const c = row.item, f = this._chargeFigures(c, false);
      return `<tr class="${c.billing_missing ? "warn" : ""}">
        <td class="l"><div class="v">${esc(this._day(c.start))}</div><div class="sub">${esc(this._time(c.start))}–${esc(this._time(c.end))}</div>${status}</td>
        <td class="l">${esc(this._placeName(c.place))}<div class="sub">${esc(t.categories[c.category] || c.category)} · ${c.soc_start ?? "?"}→${c.soc_end ?? "?"} %</div></td>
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
      if (row.type === "missing") {
        const u = row.item;
        return `<div class="tile warn">
          <div class="tile-head"><b>${esc(this._date(u.start))}</b>${status}</div>
          <div class="tile-place">${t.home}</div>
          <div class="figs">${fig(t.vehicleShort, null, "")}${fig(t.measured, u.kwh, "")}${fig(t.billed, 0, has(u.cost) ? `<div class="d neg">−${this._money(u.cost)}</div>` : "")}</div>
          <div class="tile-foot">${esc(this._reason(u))}</div>
        </div>`;
      }
      const c = row.item, f = this._chargeFigures(c);
      return `<div class="tile ${c.billing_missing ? "warn" : ""}">
        <div class="tile-head"><b>${esc(this._date(c.start))}</b>${status}</div>
        <div class="tile-place">${esc(this._placeName(c.place))} · ${esc(t.categories[c.category] || c.category)} · ${c.soc_start ?? "?"}→${c.soc_end ?? "?"} %</div>
        <div class="figs">
          ${fig(t.vehicleShort, c.battery_kwh, "")}
          ${fig(t.measured, f.measured, f.measuredDelta)}
          ${fig(t.billed, c.kwh, f.billedDelta, has(c.cost) ? `<em>${this._money(c.cost)}</em>` : "")}
        </div>
        ${c.location ? `<div class="tile-foot">${esc(c.location)}</div>` : ""}
      </div>`;
    }).join("")}</div>`;
  }

  _chargesView() {
    const t = this._t;
    const items = this._periodItems();
    const rows = this._rows(items);
    const list = !rows.length ? `<div class="empty">${t.noCharges}</div>` : this._view === "gallery" ? this._gallery(rows) : this._table(rows);
    return `${this._toolbar(items)}${list}<div class="footnote">kWh · ${t.footnote}</div>`;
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
  ha-card { padding: 16px; overflow: hidden; }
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
  .tabs { display: flex; gap: 4px; margin: 14px 0 10px; border-bottom: 1px solid var(--divider-color); }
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
  .charges-table .st { display: block; margin-top: 2px; }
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
  .pill-warn:not(.active) { border-color: color-mix(in srgb, var(--tdc-red) 50%, transparent); color: var(--tdc-red); }
  .pill-warn.active { background: var(--tdc-red); border-color: var(--tdc-red); }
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
      { name: "default_tab", selector: opt([["overview", de ? "Übersicht" : "Overview"], ["history", de ? "Verlauf" : "History"], ["charges", de ? "Ladungen" : "Charges"]]) },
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
    name: "TRONITY Driver",
    description: "Charges, reimbursement and reconciliation of a TRONITY vehicle",
    preview: true,
    documentationURL: "https://github.com/benkrebs/ha-tronity-driver",
  });
}
console.info(`%c TRONITY-DRIVER-CARD %c ${VERSION} `, "color:#fff;background:#105e78;font-weight:700", "color:#105e78");
