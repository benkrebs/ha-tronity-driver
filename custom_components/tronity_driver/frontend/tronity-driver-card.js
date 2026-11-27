/*
 * TRONITY Driver card – charges, reimbursement and reconciliation of one vehicle.
 * Served and registered automatically by the tronity_driver integration.
 *
 *   type: custom:tronity-driver-card
 *   vin: WBA…            # optional, default: first vehicle (or use `entity`)
 *   entity: sensor.x3_…  # optional, any entity of the vehicle
 *   title: My car        # optional
 *   months: 13           # months in the history chart
 *   charges: 15          # rows in the charges list
 *   default_tab: overview | history | charges
 */
const VERSION = "0.3.0";

const TEXT = {
  de: {
    overview: "Übersicht", history: "Verlauf", charges: "Ladungen",
    refund: "Erstattung", thisMonth: "diesen Monat", lastMonth: "Vormonat",
    homeEnergy: "Heimladung (TRONITY)", measured: "Gemessen", deviation: "Abweichung",
    notReimbursed: "Nicht erstattet", actualCost: "Tatsächliche Kosten", balance: "Saldo",
    homeCharges: "Heimladungen", chargesCount: "Ladungen", losses: "Ladeverlust",
    lossesMeasured: "Ladeverluste (gemessen)", lossesModel: "Ladeverluste (TRONITY-Modell)", model: "TRONITY-Aufschlag",
    battery: "Batterie", billed: "Abgerechnet", otherVehicles: "andere Fahrzeuge",
    vehicle: "Laut Fahrzeug", vehicleShort: "Fahrzeug", vehicleSub: "in die Batterie", measuredSub: "Zähler", tronityVsMeasured: "TRONITY vs. gemessen",
    tronityVsMeasuredShort: "Δ TRONITY", energyFlow: "Heimladen", noHomeCharges: "Keine Heimladungen",
    billingMissing: "Abrechnung fehlt", missingAlert: "Heimladung(en) ohne Abrechnung – ansehen",
    homeRateMissing: "Heimtarif fehlt", all: "Alle", home: "Zuhause", otherPlaces: "Andere Orte",
    sortDate: "Neueste", sortKwh: "Menge", evidenceLabel: "Beleg",
    evidence: { tronity: "TRONITY-Ladung", charging: "Ladestatus „lädt“", soc: "Ladezustand stieg" },
    why_geofence: "TRONITY hat die Ladung, aber ohne Heimtarif (Geofence/Adresse prüfen)",
    why_pending: "TRONITY hat noch keine Fahrzeugdaten danach – letzte Synchronisierung",
    why_missing: "In TRONITY fehlt die Ladung",
    historyNote: "Laut Fahrzeug und gemessen beziehen sich auf abgeglichene Heimladungen",
    tariff: "Heimtarif", lifetime: "Gesamt seit", energy: "Energie", money: "Erstattung",
    tronity: "TRONITY", measuredShort: "Gemessen", cost: "Kosten", none: "Keine Daten",
    chargingAt: "Lädt an", since: "seit", notMapped: "Abgleich nicht eingerichtet – Fahrzeug unter der Integration zuordnen.",
    retired: "Nicht mehr im Portal", openSessions: "Gemessene Heimladungen ohne Erstattung",
    noCharges: "Keine Ladungen", loading: "Lade …", notFound: "Kein TRONITY-Fahrzeug gefunden",
    hint_geofence: "TRONITY hat zur gleichen Zeit eine Ladung ohne Heimtarif",
    states: {
      charging: "Lädt zu Hause", waiting: "Wartet auf TRONITY", ok: "Abgeglichen",
      deviation: "Abweichung", not_reimbursed: "Nicht erstattet", tronity_only: "Nicht gemessen",
      no_data: "Keine Messdaten",
    },
    categories: {
      home: "Zuhause", company: "Firma", public: "Öffentlich", private: "Privat",
      supercharger: "Supercharger", unassigned: "Ohne Tarif",
    },
  },
  en: {
    overview: "Overview", history: "History", charges: "Charges",
    refund: "Refund", thisMonth: "this month", lastMonth: "last month",
    homeEnergy: "Home charging (TRONITY)", measured: "Measured", deviation: "Deviation",
    notReimbursed: "Not reimbursed", actualCost: "Actual cost", balance: "Balance",
    homeCharges: "home charges", chargesCount: "charges", losses: "Losses",
    lossesMeasured: "Charging losses (measured)", lossesModel: "Charging losses (TRONITY model)", model: "TRONITY surcharge",
    battery: "battery", billed: "Billed", otherVehicles: "other vehicles",
    vehicle: "Per vehicle", vehicleShort: "vehicle", vehicleSub: "into the battery", measuredSub: "meter", tronityVsMeasured: "TRONITY vs. measured",
    tronityVsMeasuredShort: "Δ TRONITY", energyFlow: "Home charging", noHomeCharges: "No home charges",
    billingMissing: "Billing missing", missingAlert: "home charge(s) without billing – show",
    homeRateMissing: "Home rate missing", all: "All", home: "Home", otherPlaces: "Other places",
    sortDate: "Newest", sortKwh: "Amount", evidenceLabel: "Evidence",
    evidence: { tronity: "TRONITY charge", charging: "charging status", soc: "state of charge rose" },
    why_geofence: "TRONITY has the charge, but without home rate (check geofence/address)",
    why_pending: "TRONITY has no vehicle data after that yet – last sync",
    why_missing: "The charge is missing in TRONITY",
    historyNote: "per vehicle and measured refer to reconciled home charges",
    tariff: "Home rate", lifetime: "Total since", energy: "Energy", money: "Refund",
    tronity: "TRONITY", measuredShort: "Measured", cost: "Cost", none: "No data",
    chargingAt: "Charging at", since: "since", notMapped: "Reconciliation not set up – map the vehicle in the integration.",
    retired: "No longer in the portal", openSessions: "Measured home charging without refund",
    noCharges: "No charges", loading: "Loading …", notFound: "No TRONITY vehicle found",
    hint_geofence: "TRONITY has a charge without home rate at the same time",
    states: {
      charging: "Charging at home", waiting: "Waiting for TRONITY", ok: "Reconciled",
      deviation: "Deviation", not_reimbursed: "Not reimbursed", tronity_only: "Not measured",
      no_data: "No measurements",
    },
    categories: {
      home: "Home", company: "Company", public: "Public", private: "Private",
      supercharger: "Supercharger", unassigned: "No rate",
    },
  },
};

const STATE_COLOR = {
  charging: "var(--tdc-blue)", waiting: "var(--tdc-muted)", ok: "var(--tdc-green)",
  deviation: "var(--tdc-amber)", not_reimbursed: "var(--tdc-red)", tronity_only: "var(--tdc-amber)",
  no_data: "var(--tdc-muted)",
};
const STATE_ICON = {
  charging: "mdi:battery-charging-high", waiting: "mdi:timer-sand", ok: "mdi:check-circle",
  deviation: "mdi:alert", not_reimbursed: "mdi:cash-remove", tronity_only: "mdi:help-circle",
  no_data: "mdi:database-off",
};

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class TronityDriverCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("tronity-driver-card-editor");
  }

  static getStubConfig() {
    return { months: 13, charges: 15 };
  }

  setConfig(config) {
    this._config = { months: 13, charges: 15, default_tab: "overview", ...config };
    this._tab = this._tab || this._config.default_tab;
    this._mode = this._mode || "energy";
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._data = undefined;
    this._fetch();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._fetch();
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    this._timer = setInterval(() => this._fetch(), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  get _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return TEXT[lang] || TEXT.en;
  }

  async _fetch() {
    if (!this._hass || !this._config || this._loading) return;
    this._loading = true;
    try {
      const msg = { type: "tronity_driver/dashboard", months: Number(this._config.months) || 13, charges: Number(this._config.charges) || 0 };
      if (this._config.vin) msg.vin = this._config.vin;
      if (this._config.entity) msg.entity_id = this._config.entity;
      this._data = await this._hass.callWS(msg);
      this._error = undefined;
    } catch (err) {
      this._error = err?.code === "not_found" ? this._t.notFound : err?.message || String(err);
    } finally {
      this._loading = false;
      this._render();
    }
  }

  // ---------------------------------------------------------------- formatting
  get _locale() {
    return this._hass?.locale?.language || this._hass?.language || "en";
  }

  _num(value, digits = 1) {
    if (value === null || value === undefined) return "–";
    return new Intl.NumberFormat(this._locale, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
  }

  _money(value, digits = 2) {
    if (value === null || value === undefined) return "–";
    return new Intl.NumberFormat(this._locale, { style: "currency", currency: this._data?.currency || "EUR", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
  }

  _signed(value, fmt) {
    if (value === null || value === undefined) return "–";
    return (value > 0 ? "+" : "") + fmt(value);
  }

  _monthLabel(key, long = false, compact = false) {
    const [y, m] = key.split("-").map(Number);
    const options = compact ? { month: "short", year: "2-digit" } : { month: long ? "long" : "short", ...(long ? { year: "numeric" } : {}) };
    return new Intl.DateTimeFormat(this._locale, options).format(new Date(y, m - 1, 1));
  }

  _date(iso) {
    return new Intl.DateTimeFormat(this._locale, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
  }

  _deviationColor(percent) {
    if (percent === null || percent === undefined) return "var(--tdc-muted)";
    const a = Math.abs(percent), limit = this._data?.deviation_threshold || 10;
    if (a <= limit / 2) return "var(--tdc-green)";
    if (a <= limit) return "var(--tdc-amber)";
    return "var(--tdc-red)";
  }

  // ---------------------------------------------------------------- render
  _render() {
    if (!this.shadowRoot) return;
    const t = this._t;
    let body;
    if (this._error) body = `<div class="empty">${esc(this._error)}</div>`;
    else if (!this._data) body = `<div class="empty">${t.loading}</div>`;
    else body = this._header() + this._tabs() + `<div class="content">${this._tab === "history" ? this._history() : this._tab === "charges" ? this._chargeList() : this._overview()}</div>`;
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${body}</ha-card>`;
    this.shadowRoot.querySelectorAll("[data-tab]").forEach((el) =>
      el.addEventListener("click", () => { this._tab = el.dataset.tab; this._render(); }));
    this.shadowRoot.querySelectorAll("[data-mode]").forEach((el) =>
      el.addEventListener("click", () => { this._mode = el.dataset.mode; this._render(); }));
    this.shadowRoot.querySelectorAll("[data-filter]").forEach((el) =>
      el.addEventListener("click", () => { this._filter = el.dataset.filter; this._render(); }));
    this.shadowRoot.querySelectorAll("[data-sort]").forEach((el) =>
      el.addEventListener("click", () => { this._sort = el.dataset.sort; this._render(); }));
    this.shadowRoot.querySelectorAll("[data-goto]").forEach((el) =>
      el.addEventListener("click", () => { this._tab = "charges"; this._filter = el.dataset.goto; this._render(); }));
  }

  _header() {
    const d = this._data, t = this._t, v = d.vehicle;
    const state = d.state;
    const chip = state
      ? `<span class="chip" style="--c:${STATE_COLOR[state]}"><ha-icon icon="${STATE_ICON[state]}"></ha-icon>${esc(t.states[state] || state)}</span>`
      : "";
    const meta = [v.manufacturer, v.model, v.fleet].filter(Boolean).map(esc).join(" · ");
    const live = d.live?.charging
      ? `<div class="live"><span class="pulse"></span>${t.chargingAt} ${esc(d.live.charge_point)} · ${this._num(d.live.kwh, 2)} kWh</div>`
      : "";
    const retired = v.in_portal ? "" : `<span class="chip" style="--c:var(--tdc-muted)">${t.retired}</span>`;
    return `
      <div class="header">
        <div class="avatar"><ha-icon icon="mdi:car-electric"></ha-icon></div>
        <div class="title">
          <div class="name">${esc(this._config.title || v.name)}</div>
          <div class="meta">${meta}${d.tariff ? ` · ${t.tariff} ${this._money(d.tariff, 3)}/kWh` : ""}</div>
        </div>
        <div class="chips">${retired}${chip}</div>
      </div>${live}`;
  }

  _tabs() {
    const t = this._t;
    return `<div class="tabs">${["overview", "history", "charges"].map((tab) =>
      `<button class="tab ${this._tab === tab ? "active" : ""}" data-tab="${tab}">${t[tab]}</button>`).join("")}</div>`;
  }

  _kpi(label, value, sub = "", color = "", icon = "") {
    return `<div class="kpi" ${color ? `style="--accent:${color}"` : ""}>
      <div class="kpi-label">${icon ? `<ha-icon icon="${icon}"></ha-icon>` : ""}${label}</div>
      <div class="kpi-value">${value}</div>
      ${sub ? `<div class="kpi-sub">${sub}</div>` : ""}
    </div>`;
  }

  _delta(value, base, neutral = false) {
    // absolute and relative difference as a chip; only TRONITY vs. meter is judged by the threshold
    if (value === null || value === undefined || !base) return "";
    const diff = value - base, pct = (diff / base) * 100, unit = "kWh";
    const color = neutral ? "var(--tdc-blue)" : this._deviationColor(pct);
    return `<span class="delta" style="--c:${color}">${this._signed(diff, (x) => `${this._num(x, 2)} ${unit}`)} · ${this._signed(pct, (x) => `${this._num(x)} %`)}</span>`;
  }

  _flow(m) {
    // vehicle (battery, OEM data) → meter → TRONITY billing, for the home charges of the month
    const t = this._t, d = this._data;
    const reconciled = d.vehicle.reconciled && m.matched_measured_kwh;
    const battery = reconciled ? m.matched_battery_kwh : m.home_battery_kwh;
    const measured = reconciled ? m.matched_measured_kwh : null;
    const billed = reconciled ? m.matched_tronity_kwh : m.home_billed_with_battery_kwh;
    if (!battery && !billed) return `<div class="flow empty">${t.noHomeCharges}</div>`;
    const node = (icon, label, value, sub, color) => `
      <div class="node" style="--c:${color}">
        <div class="node-label"><ha-icon icon="${icon}"></ha-icon>${label}</div>
        <div class="node-value">${value === null || value === undefined ? "–" : `${this._num(value, 1)} <small>kWh</small>`}</div>
        ${sub ? `<div class="node-sub">${sub}</div>` : ""}
      </div>`;
    const step = (title, chip) => `<div class="step"><span>${title}</span>${chip || "<span class='delta muted'>–</span>"}</div>`;
    const nodes = [node("mdi:car-battery", t.vehicle, battery, t.vehicleSub, "var(--tdc-muted)")];
    const steps = [];
    if (reconciled) {
      nodes.push(node("mdi:meter-electric", t.measured, measured, t.measuredSub, "var(--tdc-teal)"));
      steps.push(step(`${t.losses} <i>(${t.vehicleShort} → ${t.measuredSub})</i>`, this._delta(measured, battery, true)));
      steps.push(step(`${t.tronityVsMeasured}`, this._delta(billed, measured)));
    } else {
      steps.push(step(`${t.model} <i>(${t.vehicleShort} → TRONITY)</i>`, this._delta(billed, battery, true)));
    }
    nodes.push(node("mdi:cash-check", t.billed, billed, `<b>${this._money(m.refund)}</b> ${t.refund.toLowerCase()}`, "var(--tdc-primary)"));
    return `<div class="flow flow-${nodes.length}">${nodes.join("")}</div><div class="steps">${steps.join("")}</div>`;
  }

  _overview() {
    const d = this._data, t = this._t, m = d.current_month, p = d.previous_month, tot = d.totals;
    const reconciled = d.vehicle.reconciled;
    const missing = (d.not_reimbursed || []).filter((u) => u.status === "not_reimbursed");
    const missingKwh = m.not_reimbursed_kwh || 0;
    const kpis = [
      this._kpi(`${t.refund} · ${t.thisMonth}`, this._money(m.refund), `${t.lastMonth}: ${this._money(p.refund)}`, "var(--tdc-green)", "mdi:cash-refund"),
      this._kpi(t.homeCharges, `${m.home_charges}`, `${m.charges} ${t.chargesCount} · ${this._num(m.home_kwh)} kWh ${t.billed.toLowerCase()}`, "var(--tdc-primary)", "mdi:home-lightning-bolt"),
    ];
    if (reconciled) {
      kpis.push(this._kpi(t.billingMissing, `${this._num(missingKwh, 1)} kWh`,
        `${this._money(m.not_reimbursed_cost || 0)}${m.other_vehicles_kwh ? ` · ${t.otherVehicles}: ${this._num(m.other_vehicles_kwh)} kWh` : ""}`,
        missingKwh > 0 ? "var(--tdc-red)" : "var(--tdc-muted)", "mdi:cash-remove"));
      if (m.actual_cost !== null && m.actual_cost !== undefined) {
        kpis.push(this._kpi(t.balance, this._signed(m.balance, (x) => this._money(x)), `${t.actualCost}: ${this._money(m.actual_cost)}`,
          (m.balance || 0) >= 0 ? "var(--tdc-green)" : "var(--tdc-red)", "mdi:scale-balance"));
      }
    }
    const hint = reconciled ? "" : `<div class="hint"><ha-icon icon="mdi:information-outline"></ha-icon>${t.notMapped}</div>`;
    const alert = missing.length
      ? `<button class="alert" data-goto="missing"><ha-icon icon="mdi:alert-circle"></ha-icon>${missing.length} ${t.missingAlert}</button>`
      : "";
    return `
      <div class="section-label">${t.energyFlow} · ${esc(this._monthLabel(m.month, true))}</div>
      ${this._flow(m)}
      ${alert}
      <div class="kpis">${kpis.join("")}</div>
      <div class="mini">${this._chart(d.months.slice(-6), "energy", true)}</div>
      ${hint}
      <div class="totals">
        <span>${t.lifetime} ${esc(this._monthLabel(tot.since, true))}</span>
        <span><b>${this._money(tot.refund)}</b> ${t.refund}</span>
        <span><b>${this._num(tot.home_kwh, 0)} kWh</b> ${t.billed}</span>
        ${reconciled ? `<span style="color:${this._deviationColor(tot.deviation_percent)}"><b>${this._signed(tot.deviation_percent, (x) => `${this._num(x)} %`)}</b> ${t.tronityVsMeasured}</span>` : ""}
      </div>`;
  }

  _history() {
    const t = this._t, d = this._data;
    const modes = [["energy", t.energy], ["refund", t.money], ["deviation", t.deviation]];
    const rows = d.months.slice().reverse().filter((m) => m.charges || m.measured_kwh);
    return `
      <div class="segmented">${modes.map(([key, label]) =>
        `<button class="${this._mode === key ? "active" : ""}" data-mode="${key}">${label}</button>`).join("")}</div>
      ${this._chart(d.months, this._mode, false)}
      <table class="months">
        <thead><tr><th></th><th>${t.vehicle}</th><th>${t.measured}</th><th>${t.billed}</th><th>${t.tronityVsMeasuredShort}</th><th>${t.refund}</th></tr></thead>
        <tbody>${rows.map((m) => `<tr>
          <td>${esc(this._monthLabel(m.month, false, true))}</td>
          <td>${this._num(m.matched_battery_kwh ?? m.home_battery_kwh)}</td>
          <td>${m.matched_measured_kwh === null || m.matched_measured_kwh === undefined ? "–" : this._num(m.matched_measured_kwh)}</td>
          <td>${this._num(m.home_kwh)}</td>
          <td style="color:${this._deviationColor(m.deviation_percent)}">${this._signed(m.deviation_percent, (x) => `${this._num(x)} %`)}</td>
          <td>${this._money(m.refund)}</td></tr>`).join("") || `<tr><td colspan="6" class="empty">${t.none}</td></tr>`}</tbody>
      </table>
      <div class="footnote">kWh · ${t.historyNote}</div>`;
  }

  _chart(months, mode, compact) {
    const t = this._t;
    const W = 640, H = compact ? 120 : 220, L = compact ? 8 : 44, R = 8, T = 10, B = 24;
    const n = months.length || 1, slot = (W - L - R) / n;
    let series, unit, signed = false;
    if (mode === "refund") {
      series = [{ key: "refund", color: "var(--tdc-green)", label: t.refund }, { key: "actual_cost", color: "var(--tdc-muted)", label: t.actualCost }];
      unit = (v) => this._money(v, 0);
    } else if (mode === "deviation") {
      series = [{ key: "deviation_percent", color: null, label: t.deviation }];
      unit = (v) => `${this._num(v, 0)} %`;
      signed = true;
    } else {
      series = [{ key: "home_kwh", color: "var(--tdc-primary)", label: t.tronity }, { key: "measured_kwh", color: "var(--tdc-teal)", label: t.measuredShort }];
      unit = (v) => `${this._num(v, 0)}`;
    }
    series = series.filter((s) => months.some((m) => m[s.key] !== null && m[s.key] !== undefined && m[s.key] !== 0));
    if (!series.length) return `<div class="empty chart-empty">${t.none}</div>`;
    const values = months.flatMap((m) => series.map((s) => m[s.key] || 0));
    let max = Math.max(...values.map((v) => Math.abs(v)), signed ? 5 : 1);
    const step = Math.pow(10, Math.floor(Math.log10(max)));
    max = Math.ceil(max / step) * step;
    const min = signed ? -max : 0;
    const y = (v) => T + ((max - v) / (max - min)) * (H - T - B);
    const grid = [];
    const ticks = signed ? [-max, -max / 2, 0, max / 2, max] : [0, max / 2, max];
    for (const v of ticks) {
      grid.push(`<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="${v === 0 ? "axis" : "grid"}"/>`);
      if (!compact) grid.push(`<text x="${L - 6}" y="${y(v) + 4}" class="ylabel">${esc(unit(v))}</text>`);
    }
    const bars = [];
    const groupW = slot * 0.7, barW = groupW / series.length;
    months.forEach((m, i) => {
      series.forEach((s, j) => {
        const v = m[s.key];
        if (v === null || v === undefined) return;
        const x = L + i * slot + (slot - groupW) / 2 + j * barW;
        const top = y(Math.max(v, 0)), bottom = y(Math.min(v, 0));
        const color = s.color || this._deviationColor(v);
        bars.push(`<rect x="${x + 1}" y="${top}" width="${Math.max(barW - 2, 1)}" height="${Math.max(bottom - top, v ? 1 : 0)}" rx="3" fill="${color}"><title>${esc(this._monthLabel(m.month, true))} · ${esc(s.label)}: ${esc(unit(v))}</title></rect>`);
      });
      if (!compact || i % 2 === n % 2) {
        bars.push(`<text x="${L + i * slot + slot / 2}" y="${H - 6}" class="xlabel">${esc(this._monthLabel(m.month))}</text>`);
      }
    });
    const legend = series.length > 1 || !compact
      ? `<div class="legend">${series.map((s) => `<span><i style="background:${s.color || "var(--tdc-amber)"}"></i>${esc(s.label)}</span>`).join("")}${mode === "energy" ? "<span class='unit'>kWh</span>" : ""}</div>`
      : "";
    return `<svg viewBox="0 0 ${W} ${H}" class="chart" preserveAspectRatio="none">${grid.join("")}${bars.join("")}</svg>${legend}`;
  }

  _placeName(id) {
    const t = this._t;
    if (!id) return t.otherPlaces;
    if (id === "home") return t.home;
    return (this._data.zones || []).find((z) => z.id === id)?.name || id;
  }

  _filters() {
    const d = this._data, t = this._t;
    const counts = { all: d.charges.length, missing: 0 };
    for (const c of d.charges) {
      const key = c.place || "other";
      counts[key] = (counts[key] || 0) + 1;
      if (c.billing_missing) counts.missing += 1;
    }
    counts.missing += (d.not_reimbursed || []).length;
    const zones = Object.keys(counts).filter((k) => !["all", "missing", "home", "other"].includes(k));
    const pills = [["all", t.all], ["home", t.home], ...zones.map((z) => [z, this._placeName(z)]), ["other", t.otherPlaces], ["missing", t.billingMissing]];
    return pills
      .filter(([key]) => key === "all" || counts[key])
      .map(([key, label]) => `<button class="pill ${this._filter === key ? "active" : ""} ${key === "missing" ? "pill-warn" : ""}" data-filter="${key}">${esc(label)}<span>${counts[key] || 0}</span></button>`)
      .join("");
  }

  _chargeRow(c) {
    const t = this._t;
    const measured = c.measured_kwh !== null && c.measured_kwh !== undefined ? Number(c.measured_kwh) : null;
    const badge = c.billing_missing
      ? `<span class="badge" style="--c:var(--tdc-red)">${t.homeRateMissing}</span>`
      : c.status && !["ok", "deviation"].includes(c.status)
        ? `<span class="badge" style="--c:${STATE_COLOR[c.status]}">${esc(t.states[c.status] || c.status)}</span>`
        : "";
    const value = (label, v, extra = "") => `<div class="v"><span>${label}</span><b>${v === null || v === undefined ? "–" : `${this._num(v, 2)}`}</b>${extra}</div>`;
    const deltas = measured !== null
      ? `<span class="dl">${t.losses}</span>${this._delta(measured, c.battery_kwh, true)}<span class="dl">${t.tronityVsMeasuredShort}</span>${this._delta(c.kwh, measured)}`
      : c.battery_kwh ? `<span class="dl">${t.model}</span>${this._delta(c.kwh, c.battery_kwh, true)}` : "";
    return `
      <div class="charge ${c.billing_missing ? "warn" : ""}">
        <div class="cat cat-${esc(c.place === "home" ? "home" : c.category)}"><ha-icon icon="${c.place === "home" ? "mdi:home-lightning-bolt" : c.category === "company" ? "mdi:office-building" : "mdi:ev-station"}"></ha-icon></div>
        <div class="info">
          <div class="line1"><b>${esc(this._date(c.start))}</b><span class="place">${esc(this._placeName(c.place))}</span>${badge}</div>
          <div class="values">
            ${value(t.vehicle, c.battery_kwh)}
            ${value(t.measured, measured)}
            ${value(t.billed, c.kwh, c.cost !== null && c.cost !== undefined ? `<em>${this._money(c.cost)}</em>` : "")}
          </div>
          ${deltas ? `<div class="deltas">${deltas}</div>` : ""}
          <div class="line2">${c.soc_start ?? "?"} → ${c.soc_end ?? "?"} % · ${esc(t.categories[c.category] || c.category)}${c.location ? ` · ${esc(c.location)}` : ""}</div>
        </div>
      </div>`;
  }

  _missingRow(u) {
    const t = this._t;
    const reasons = (u.evidence || []).map((e) => t.evidence[e] + (e === "soc" && u.soc_delta ? ` (+${this._num(u.soc_delta, 0)} %)` : ""));
    const why = u.hint === "geofence" ? t.why_geofence
      : u.tronity_pending || u.hint === "tronity_not_synced" ? `${t.why_pending} ${this._data.tronity_synced_until ? this._date(this._data.tronity_synced_until) : "–"}`
      : t.why_missing;
    return `
      <div class="charge warn">
        <div class="cat cat-missing"><ha-icon icon="mdi:meter-electric"></ha-icon></div>
        <div class="info">
          <div class="line1"><b>${esc(this._date(u.start))}</b><span class="place">${t.home}</span><span class="badge" style="--c:${STATE_COLOR[u.status]}">${esc(t.states[u.status] || u.status)}</span></div>
          <div class="values">
            ${`<div class="v"><span>${t.measured}</span><b>${this._num(u.kwh, 2)}</b></div>`}
            ${`<div class="v"><span>${t.billed}</span><b>${this._num(0, 2)}</b>${u.cost !== null && u.cost !== undefined ? `<em>−${this._money(u.cost)}</em>` : ""}</div>`}
          </div>
          <div class="line2">${esc(why)}${reasons.length ? ` · ${t.evidenceLabel}: ${esc(reasons.join(", "))}` : ""}</div>
        </div>
      </div>`;
  }

  _chargeList() {
    const t = this._t, d = this._data;
    const f = this._filter || "all";
    let list = d.charges.filter((c) =>
      f === "all" ? true : f === "missing" ? c.billing_missing : f === "other" ? !c.place : c.place === f);
    if (this._sort === "kwh") list = list.slice().sort((a, b) => (b.kwh || 0) - (a.kwh || 0));
    const missing = f === "all" || f === "missing" || f === "home" ? d.not_reimbursed || [] : [];
    const sorted = this._sort === "kwh" ? missing.slice().sort((a, b) => (b.kwh || 0) - (a.kwh || 0)) : missing;
    const toolbar = `
      <div class="toolbar">
        <div class="pills">${this._filters()}</div>
        <div class="segmented small">
          <button class="${this._sort !== "kwh" ? "active" : ""}" data-sort="date">${t.sortDate}</button>
          <button class="${this._sort === "kwh" ? "active" : ""}" data-sort="kwh">${t.sortKwh}</button>
        </div>
      </div>`;
    const rows = [...sorted.map((u) => this._missingRow(u)), ...list.map((c) => this._chargeRow(c))];
    return `${toolbar}<div class="list">${rows.join("") || `<div class="empty">${t.noCharges}</div>`}</div>`;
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
  .header { display: flex; align-items: center; gap: 12px; }
  .avatar { width: 44px; height: 44px; border-radius: 14px; display: grid; place-items: center;
    background: linear-gradient(135deg, var(--tdc-primary), var(--tdc-teal)); color: #fff; flex: none; }
  .title { flex: 1; min-width: 0; }
  .name { font-size: 1.25rem; font-weight: 600; line-height: 1.2; }
  .meta { color: var(--tdc-muted); font-size: .85rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
  .chip { display: inline-flex; align-items: center; gap: 4px; padding: 4px 10px; border-radius: 999px;
    font-size: .8rem; font-weight: 500; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
  .chip ha-icon { --mdc-icon-size: 16px; }
  .live { margin-top: 10px; padding: 8px 12px; border-radius: 12px; font-size: .9rem; display: flex; align-items: center; gap: 8px;
    background: color-mix(in srgb, var(--tdc-blue) 12%, transparent); color: var(--tdc-blue); }
  .pulse { width: 10px; height: 10px; border-radius: 50%; background: var(--tdc-blue); animation: pulse 1.6s infinite; }
  @keyframes pulse { 0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--tdc-blue) 60%, transparent); }
    70% { box-shadow: 0 0 0 10px transparent; } 100% { box-shadow: 0 0 0 0 transparent; } }
  .tabs { display: flex; gap: 4px; margin: 14px 0 12px; border-bottom: 1px solid var(--divider-color); }
  .tab { background: none; border: none; color: var(--tdc-muted); padding: 8px 12px; cursor: pointer; font: inherit;
    border-bottom: 2px solid transparent; margin-bottom: -1px; }
  .tab.active { color: var(--tdc-primary); border-bottom-color: var(--tdc-primary); font-weight: 600; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
  .kpi { position: relative; padding: 12px; border-radius: 14px; background: var(--tdc-surface); overflow: hidden; }
  .kpi::before { content: ""; position: absolute; inset: 0 auto 0 0; width: 4px; background: var(--accent, var(--tdc-primary)); }
  .kpi-label { font-size: .78rem; color: var(--tdc-muted); display: flex; align-items: center; gap: 4px; }
  .kpi-label ha-icon { --mdc-icon-size: 16px; color: var(--accent, var(--tdc-primary)); }
  .kpi-value { font-size: 1.35rem; font-weight: 600; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .kpi-sub { font-size: .78rem; color: var(--tdc-muted); margin-top: 2px; }
  .compare { margin-top: 14px; display: grid; gap: 6px; }
  .compare .row { display: grid; grid-template-columns: 90px 1fr 90px; align-items: center; gap: 8px; font-size: .85rem; }
  .compare .row span:last-child { text-align: right; font-variant-numeric: tabular-nums; }
  .bar { height: 10px; border-radius: 6px; background: var(--tdc-surface); overflow: hidden; }
  .bar div { height: 100%; border-radius: 6px; transition: width .4s; }
  .mini { margin-top: 12px; }
  .chart { width: 100%; height: auto; display: block; }
  .chart .grid { stroke: var(--divider-color); stroke-dasharray: 3 4; }
  .chart .axis { stroke: var(--divider-color); }
  .chart .xlabel { fill: var(--tdc-muted); font-size: 11px; text-anchor: middle; }
  .chart .ylabel { fill: var(--tdc-muted); font-size: 11px; text-anchor: end; }
  .chart rect { transition: opacity .2s; } .chart rect:hover { opacity: .75; }
  .legend { display: flex; gap: 14px; justify-content: center; font-size: .78rem; color: var(--tdc-muted); margin-top: 4px; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 5px; vertical-align: -1px; }
  .segmented { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--tdc-surface); margin-bottom: 8px; }
  .segmented button { border: none; background: none; padding: 6px 12px; border-radius: 8px; cursor: pointer; font: inherit; color: var(--tdc-muted); }
  .segmented button.active { background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 1px 3px rgba(0,0,0,.15); }
  table.months { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: .85rem; font-variant-numeric: tabular-nums; }
  table.months th { text-align: right; color: var(--tdc-muted); font-weight: 500; padding: 6px 4px; border-bottom: 1px solid var(--divider-color); }
  table.months td { text-align: right; padding: 6px 4px; border-bottom: 1px solid color-mix(in srgb, var(--divider-color) 50%, transparent); }
  table.months th:first-child, table.months td:first-child { text-align: left; }
  .totals { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--divider-color);
    font-size: .82rem; color: var(--tdc-muted); }
  .totals b { color: var(--primary-text-color); }
  .hint { margin-top: 12px; display: flex; gap: 8px; align-items: center; font-size: .85rem; color: var(--tdc-muted); }
  .list { display: grid; gap: 8px; }
  .section-title { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: .9rem; color: var(--tdc-red); margin-top: 2px; }
  .charge { display: grid; grid-template-columns: 36px 1fr; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 12px; background: var(--tdc-surface); }
  .charge.warn { background: color-mix(in srgb, var(--tdc-red) 10%, transparent); }
  .cat { width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; background: color-mix(in srgb, var(--tdc-muted) 18%, transparent); color: var(--tdc-muted); }
  .cat-home { background: color-mix(in srgb, var(--tdc-primary) 18%, transparent); color: var(--tdc-primary); }
  .cat-company { background: color-mix(in srgb, var(--tdc-teal) 18%, transparent); color: var(--tdc-teal); }
  .info { min-width: 0; }
  .line1 { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .line2 { font-size: .78rem; color: var(--tdc-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .muted { color: var(--tdc-muted); font-size: .85rem; }
  .money { font-weight: 600; font-variant-numeric: tabular-nums; }
  .badge { font-size: .72rem; font-weight: 600; padding: 2px 8px; border-radius: 999px; color: var(--c); background: color-mix(in srgb, var(--c) 15%, transparent); }
  .empty { color: var(--tdc-muted); text-align: center; padding: 16px; }
  .section-label { font-size: .78rem; text-transform: uppercase; letter-spacing: .06em; color: var(--tdc-muted); margin-bottom: 8px; }
  .flow { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
  .flow.flow-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .node { position: relative; }
  .flow .node:not(:last-child)::after { content: "›"; position: absolute; right: -8px; top: 50%; transform: translate(50%, -50%);
    font-size: 1.2rem; color: var(--tdc-muted); z-index: 1; }
  .steps { display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 8px 0 12px; }
  .step { display: flex; align-items: center; gap: 6px; font-size: .78rem; color: var(--tdc-muted); }
  .step i { font-style: normal; opacity: .75; }
  .node { padding: 12px; border-radius: 14px; background: color-mix(in srgb, var(--c) 10%, var(--tdc-surface)); border: 1px solid color-mix(in srgb, var(--c) 25%, transparent); }
  .node-label { font-size: .75rem; color: var(--tdc-muted); display: flex; gap: 4px; align-items: center; }
  .node-label ha-icon { --mdc-icon-size: 16px; color: var(--c); }
  .node-value { font-size: 1.35rem; font-weight: 650; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .node-value small { font-size: .7em; font-weight: 500; color: var(--tdc-muted); }
  .node-sub { font-size: .75rem; color: var(--tdc-muted); margin-top: 2px; }
  .node-sub b { color: var(--primary-text-color); }
  .arrow { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; min-width: 76px; position: relative; }
  .arrow-title { font-size: .68rem; color: var(--tdc-muted); text-align: center; }
  .arrow-line { width: 100%; height: 2px; background: linear-gradient(90deg, transparent, var(--divider-color)); position: relative; }
  .arrow-line::after { content: ""; position: absolute; right: -2px; top: -4px; border: 5px solid transparent; border-left-color: var(--divider-color); }
  .delta { font-size: .72rem; font-weight: 600; padding: 2px 7px; border-radius: 999px; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .delta.muted { --c: var(--tdc-muted); }
  .alert { width: 100%; margin: 0 0 12px; display: flex; align-items: center; gap: 8px; padding: 10px 12px; border: none; border-radius: 12px; cursor: pointer; font: inherit; text-align: left;
    color: var(--tdc-red); background: color-mix(in srgb, var(--tdc-red) 12%, transparent); }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .pills { display: flex; flex-wrap: wrap; gap: 6px; }
  .pill { border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color); border-radius: 999px; padding: 5px 10px; font: inherit; font-size: .8rem; cursor: pointer; display: inline-flex; gap: 6px; align-items: center; }
  .pill span { font-size: .72rem; color: var(--tdc-muted); }
  .pill.active { background: var(--tdc-primary); border-color: var(--tdc-primary); color: #fff; }
  .pill.active span { color: rgba(255,255,255,.85); }
  .pill-warn:not(.active) { border-color: color-mix(in srgb, var(--tdc-red) 50%, transparent); color: var(--tdc-red); }
  .pill-warn.active { background: var(--tdc-red); border-color: var(--tdc-red); }
  .segmented.small { margin-bottom: 0; } .segmented.small button { padding: 4px 10px; font-size: .8rem; }
  .place { font-size: .72rem; padding: 1px 7px; border-radius: 6px; background: var(--tdc-surface); color: var(--tdc-muted); }
  .values { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin: 6px 0 4px; }
  .v { display: flex; flex-direction: column; font-variant-numeric: tabular-nums; }
  .v span { font-size: .68rem; color: var(--tdc-muted); }
  .v b { font-size: .95rem; }
  .v em { font-style: normal; font-size: .75rem; color: var(--tdc-green); font-weight: 600; }
  .deltas { display: flex; flex-wrap: wrap; gap: 4px 6px; align-items: center; margin-bottom: 4px; }
  .dl { font-size: .68rem; color: var(--tdc-muted); }
  .cat-missing { background: color-mix(in srgb, var(--tdc-red) 18%, transparent); color: var(--tdc-red); }
  .footnote { font-size: .72rem; color: var(--tdc-muted); margin-top: 6px; }
  .charge { align-items: start; }
  @media (max-width: 420px) { .node-value { font-size: 1.1rem; } .node { padding: 10px; } }
  .chart-empty { padding: 32px; }
`;

class TronityDriverCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      hass.callWS({ type: "tronity_driver/vehicles" }).then((vehicles) => { this._vehicles = vehicles; this._render(); }).catch(() => {});
    }
    if (this._form) this._form.hass = hass;
  }

  _render() {
    if (!this._hass || !this._config) return;
    const de = (this._hass.language || "en").startsWith("de");
    const labels = de
      ? { vin: "Fahrzeug", title: "Titel", months: "Monate im Verlauf", charges: "Ladungen in der Liste", default_tab: "Start-Reiter" }
      : { vin: "Vehicle", title: "Title", months: "Months in history", charges: "Charges in list", default_tab: "Default tab" };
    const schema = [
      { name: "vin", selector: { select: { mode: "dropdown", options: (this._vehicles || []).map((v) => ({ value: v.vin, label: `${v.name} (${v.vin})` })) } } },
      { name: "title", selector: { text: {} } },
      { name: "months", selector: { number: { min: 3, max: 36, mode: "slider" } } },
      { name: "charges", selector: { number: { min: 0, max: 50, mode: "box" } } },
      { name: "default_tab", selector: { select: { mode: "dropdown", options: [
        { value: "overview", label: de ? "Übersicht" : "Overview" },
        { value: "history", label: de ? "Verlauf" : "History" },
        { value: "charges", label: de ? "Ladungen" : "Charges" }] } } },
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
    this._form.data = { months: 13, charges: 15, default_tab: "overview", ...this._config };
    this._form.computeLabel = (s) => labels[s.name] || s.name;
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
