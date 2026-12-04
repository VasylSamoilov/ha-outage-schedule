// outage-schedule-card — hourly outage grid for the `outage_schedule` integration.
// Bundled with the integration and loaded automatically; no separate install or resource needed.
//
//   type: custom:outage-schedule-card
//   entity: sensor.outage_schedule_status                 # optional (default shown)
//   match_entity: sensor.outage_schedule_schedule_match   # optional: schedule vs. real grid banner
//   updated_entity: sensor.outage_schedule_schedule_updated  # optional
//   title: My title                                       # optional
//   actual: true                                          # optional: bar under today with the real outages
//   grid_entity: binary_sensor.x                          # optional: defaults to the integration's "Actual grid state"
//   grid_on_means: power_lost | power_present             # optional: defaults to the integration's setting
//   language: uk | en                                     # optional (default: HA user language)

const I18N = {
  uk: {
    title: "Графік відключень",
    group: "черга",
    updated: "оновлено",
    wd: ["Нд", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"],
    hours: "год",
    min: "хв",
    status: { waiting: "графік ще не опубліковано", no_outages: "без відключень", emergency: "аварійні відключення", unknown: "немає даних" },
    cell: { full: "світла немає", first: "немає перші 30 хв", second: "немає другі 30 хв", none: "світло є" },
    legend: ["світло є", "світла немає", "перші 30 хв", "другі 30 хв"],
    forecast: "можливі (прогноз)",
    forecastCell: "можливе відключення (прогноз)",
    emergency: "Аварійні відключення — графік не діє",
    offUntil: "За графіком світла немає до",
    next: "Наступне відключення:",
    noMoreTomorrowWaiting: "Сьогодні більше немає · завтра ще не опубліковано",
    noMore: "Відключень за графіком більше немає",
    overrun: (since, end, delay) => `Світла немає з <b>${since}</b> — за графіком мало з'явитися о <b>${end}</b>, затримка <b>${delay}</b>`,
    unplanned: (since, dur) => `Позапланове відключення: світла немає${since ? ` з <b>${since}</b> (${dur})` : ""}`,
    powerDuring: (end) => `Світло є, хоча за графіком немає до <b>${end}</b> — можуть вимкнути будь-коли`,
    notFound: (e) => `Сутність ${e} не знайдено. Налаштуйте інтеграцію «Outage Schedule».`,
    actual: "фактично не було світла",
    actualLine: (list, tot) => `Фактично світла не було: <b>${list}</b> (${tot})`,
    now: "зараз",
    actualCell: (a, b) => `${a}–${b}: фактично не було світла`,
    locale: "uk-UA",
  },
  en: {
    title: "Outage schedule",
    group: "group",
    updated: "updated",
    wd: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
    hours: "h",
    min: "min",
    status: { waiting: "schedule not published yet", no_outages: "no outages", emergency: "emergency shutdowns", unknown: "no data" },
    cell: { full: "no power", first: "no power, first 30 min", second: "no power, second 30 min", none: "power" },
    legend: ["power", "no power", "first 30 min", "second 30 min"],
    forecast: "possible (forecast)",
    forecastCell: "possible outage (forecast)",
    emergency: "Emergency shutdowns — schedule not in effect",
    offUntil: "Scheduled outage until",
    next: "Next outage:",
    noMoreTomorrowWaiting: "No more today · tomorrow not published yet",
    noMore: "No more scheduled outages",
    overrun: (since, end, delay) => `No power since <b>${since}</b> — scheduled to return at <b>${end}</b>, <b>${delay}</b> late`,
    unplanned: (since, dur) => `Unplanned outage: no power${since ? ` since <b>${since}</b> (${dur})` : ""}`,
    powerDuring: (end) => `Power is on, though an outage is scheduled until <b>${end}</b> — it may go off any time`,
    notFound: (e) => `Entity ${e} not found. Set up the “Outage Schedule” integration.`,
    actual: "actually no power",
    actualLine: (list, tot) => `Actually no power: <b>${list}</b> (${tot})`,
    now: "now",
    actualCell: (a, b) => `${a}–${b}: actually no power`,
    locale: "en-GB",
  },
};

// "2026-12-04T06:00:00+02:00" -> ["2026-12-04", 360]: the schedule's own wall clock, independent of browser TZ
const wall = (iso) => [iso.slice(0, 10), +iso.slice(11, 13) * 60 + +iso.slice(14, 16)];
const abs = ([d, m]) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)) / 60000 + m;
const pad = (n) => String(n).padStart(2, "0");
const OFF = "var(--oc-off, #6b7280)";
const REAL = "var(--oc-real, #ea580c)";

class OutageScheduleCard extends HTMLElement {
  static getStubConfig() {
    return { entity: "sensor.outage_schedule_status" };
  }

  setConfig(config) {
    this._cfg = {
      entity: "sensor.outage_schedule_status",
      match_entity: "sensor.outage_schedule_schedule_match",
      updated_entity: "sensor.outage_schedule_schedule_updated",
      actual: true,
      ...config,
    };
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._key = null;
  }

  set hass(hass) {
    this._hass = hass;
    const c = this._cfg;
    const key = [c.entity, c.match_entity, c.updated_entity]
      .map((e) => hass.states[e] && hass.states[e].last_updated)
      .concat(this._now().join("|"), hass.language)
      .join("|");
    if (key !== this._key) {
      this._key = key;
      this._render();
    }
    this._maybeLoadActual();
  }

  // grid entity and what its "on" means: card config first, then the integration's options (via the match sensor)
  _grid() {
    const c = this._cfg;
    if (c.actual === false) return null;
    const mt = this._hass.states[c.match_entity];
    const ma = (mt && mt.attributes) || {};
    const ge = c.grid_entity || ma.grid_entity;
    const gs = ge && this._hass.states[ge];
    if (!gs) return null;
    let lostOn = true;
    if (c.grid_on_means) lostOn = c.grid_on_means !== "power_present";
    else if (ma.grid_on_means) lostOn = ma.grid_on_means !== "power_present";
    else if (typeof ma.grid_lost === "boolean" && ["on", "off"].includes(gs.state)) lostOn = (gs.state === "on") === ma.grid_lost;
    return { ge, gs, lostOn };
  }

  // today's history of the grid entity, refreshed when it changes and every 10 minutes
  _maybeLoadActual() {
    const g = this._grid();
    if (!g || !this._hass.callWS) return;
    const [nd] = this._now();
    const sig = `${g.ge}|${g.gs.last_changed}|${nd}`;
    if (this._actSig === sig && Date.now() - (this._actAt || 0) < 600000) return;
    if (this._actBusy) return;
    this._actBusy = true;
    this._actSig = sig;
    this._actAt = Date.now();
    this._hass
      .callWS({
        type: "history/history_during_period",
        start_time: new Date(Date.now() - 26 * 3600000).toISOString(),
        end_time: new Date(Date.now() + 60000).toISOString(),
        entity_ids: [g.ge],
        minimal_response: true,
        no_attributes: true,
      })
      .then((r) => {
        const list = (r && r[g.ge]) || [];
        this._act = { ge: g.ge, lostOn: g.lostOn, pts: list.map((x) => [x.lu * 1000, x.s]) };
        this._key = null;
        this._render();
      })
      .catch(() => {})
      .finally(() => (this._actBusy = false));
  }

  // [[startMin, endMin]] of today (wall clock) when the grid was lost, up to now
  _actualToday(nd, nm) {
    const g = this._grid();
    if (!g || !this._act || this._act.ge !== g.ge) return null;
    const day0 = abs([nd, 0]);
    const out = [];
    const pts = this._act.pts.concat([[Date.now(), null]]);
    for (let i = 0; i < pts.length - 1; i++) {
      const s = pts[i][1];
      if (!["on", "off"].includes(s) || (s === "on") !== g.lostOn) continue;
      const a = abs(this._tzWall(pts[i][0])) - day0;
      const b = abs(this._tzWall(pts[i + 1][0])) - day0;
      const lo = Math.max(0, a), hi = Math.min(nm, b, 1440);
      if (hi > lo) {
        if (out.length && lo - out[out.length - 1][1] <= 0) out[out.length - 1][1] = hi;
        else out.push([lo, hi]);
      }
    }
    return out;
  }

  connectedCallback() {
    this._timer = setInterval(() => this._hass && (this.hass = this._hass), 30000);
  }
  disconnectedCallback() {
    clearInterval(this._timer);
  }

  _t() {
    const lang = (this._cfg.language || (this._hass && this._hass.language) || "en").slice(0, 2);
    return I18N[lang] || I18N.en;
  }

  _tzWall(ms) {
    const p = Object.fromEntries(
      new Intl.DateTimeFormat("en-CA", {
        timeZone: this._hass.config.time_zone, year: "numeric", month: "2-digit", day: "2-digit",
        hour: "2-digit", minute: "2-digit", hourCycle: "h23",
      }).formatToParts(new Date(ms)).map((x) => [x.type, x.value])
    );
    return [`${p.year}-${p.month}-${p.day}`, +p.hour * 60 + +p.minute];
  }
  _now() {
    return this._hass ? this._tzWall(Date.now()) : ["", 0];
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    const T = this._t();
    const st = this._hass.states[this._cfg.entity];
    if (!st) {
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:16px">${T.notFound(this._cfg.entity)}</div></ha-card>`;
      return;
    }
    const a = st.attributes;
    const intervals = a.intervals || [];
    const [nd, nm] = this._now();
    const nowW = [nd, nm];
    const nowA = abs(nowW);

    // split intervals into per-day minute segments
    const split = (list) => {
      const out = [];
      for (const [s, e] of list) {
        const [sd, sm] = wall(s);
        const [ed, em] = wall(e);
        if (sd === ed) out.push([sd, sm, em]);
        else {
          out.push([sd, sm, 1440]);
          if (em > 0) out.push([ed, 0, em]);
        }
      }
      return out;
    };
    const seg = split(intervals);
    const fseg = split(a.probable_intervals || []);
    const hit = (sg, d, s, e) => sg.some((g) => g[0] === d && g[1] < e && g[2] > s);
    const off = (d, s, e) => hit(seg, d, s, e);
    const dayName = (d) => T.wd[new Date(d + "T12:00:00").getDay()];
    const hmW = ([d, m]) => `${d === nd ? "" : dayName(d) + " "}${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
    const hm = (iso) => hmW(wall(iso));
    // an end at the next midnight reads "24:00" rather than "Sat 00:00"
    const hmEnd = (iso) => {
      const [d, m] = wall(iso);
      const prev = new Date(Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)) - 86400000).toISOString().slice(0, 10);
      return m === 0 && prev === nd ? "24:00" : hm(iso);
    };
    const dur = (min) => {
      min = Math.max(0, Math.round(min));
      const h = Math.floor(min / 60), m = min % 60;
      return h ? `${h} ${T.hours} ${pad(m)} ${T.min}` : `${m} ${T.min}`;
    };

    // grid
    const curH = Math.floor(nm / 60);
    const hdr = Array.from({ length: 24 }, (_, h) => `<div class="h${h === curH ? " cur" : ""}${h % 3 ? " o" : ""}">${pad(h)}</div>`).join("");
    const days = [[a.today_date, a.today_status], [a.tomorrow_date, a.tomorrow_status]].filter((x) => x[0]);
    const hours = (mins) => `${(mins / 60).toFixed(mins % 60 ? 1 : 0)} ${T.hours}`;
    let forecastShown = false;
    const actToday = this._actualToday(nd, nm);
    let actualShown = false;
    const rows = days.map(([d, status]) => {
      const label = `<div class="lbl"><b>${dayName(d)}</b><span>${d.slice(8, 10)}.${d.slice(5, 7)}</span></div>`;
      const daySeg = seg.filter((g) => g[0] === d);
      const dayF = fseg.filter((g) => g[0] === d);
      // not published yet, but Yasno's weekly forecast has possible outages for that day
      if (status === "waiting" && dayF.length) {
        forecastShown = true;
        const cells = Array.from({ length: 24 }, (_, h) => {
          const f = hit(dayF, d, h * 60, h * 60 + 30);
          const l = hit(dayF, d, h * 60 + 30, h * 60 + 60);
          const kind = f && l ? "full" : f ? "first" : l ? "second" : "none";
          const title = `${pad(h)}:00–${pad(h + 1)}:00: ${kind === "none" ? T.cell.none : T.forecastCell}`;
          return `<div class="c" title="${title}">${kind === "none" ? "" : `<i class="fc ${kind}"></i>`}</div>`;
        }).join("");
        const mins = dayF.reduce((s, g) => s + g[2] - g[1], 0);
        return `<div class="row fcrow">${label}<div class="cells">${cells}</div><div class="tot">≈${hours(mins)}</div></div>`;
      }
      if (status !== "schedule" && !(status === "emergency" && daySeg.length))
        return `<div class="row">${label}<div class="msg">${T.status[status] || status || T.status.unknown}</div></div>`;
      const cells = Array.from({ length: 24 }, (_, h) => {
        const f = off(d, h * 60, h * 60 + 30);
        const l = off(d, h * 60 + 30, h * 60 + 60);
        const kind = f && l ? "full" : f ? "first" : l ? "second" : "none";
        const past = d < nd || (d === nd && (h + 1) * 60 <= nm);
        const cls = ["c", kind, past ? "past" : "", d === nd && h === curH ? "cur" : ""].join(" ");
        const title = `${pad(h)}:00–${pad(h + 1)}:00: ${T.cell[kind]}`;
        return `<div class="${cls}" title="${title}">${kind === "full" ? '<ha-icon icon="mdi:flash-off"></ha-icon>' : ""}</div>`;
      }).join("");
      const mins = daySeg.reduce((s, g) => s + g[2] - g[1], 0);
      const tot = mins ? hours(mins) : "—";
      let actRow = "";
      const act = d === nd ? actToday : null;
      if (act) {
        actualShown = true;
        const hmm = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
        const bars = act.map(([s, e]) => `<i style="left:${(s / 14.4).toFixed(2)}%;width:${(Math.max(e - s, 4) / 14.4).toFixed(2)}%" title="${T.actualCell(hmm(s), hmm(Math.round(e)))}"></i>`).join("");
        const am = act.reduce((s, [a1, b1]) => s + b1 - a1, 0);
        actRow = `<div class="row act"><div class="lbl"></div><div class="abar"><b class="fut" style="left:${(nm / 14.4).toFixed(2)}%"></b>${bars}</div><div class="tot">${am ? hours(Math.round(am)) : ""}</div></div>`;
      }
      return `<div class="row">${label}<div class="cells">${cells}</div><div class="tot">${tot}</div></div>${actRow}`;
    }).join("");

    // schedule line
    const curI = intervals.find(([s, e]) => abs(wall(s)) <= nowA && abs(wall(e)) > nowA);
    const nextI = intervals.find(([s]) => abs(wall(s)) > nowA);
    let plan;
    if (curI) plan = `<ha-icon icon="mdi:flash-off"></ha-icon> ${T.offUntil} <b>${hmEnd(curI[1])}</b>`;
    else if (nextI) {
      const [sd] = wall(nextI[0]);
      const [ed, em] = wall(nextI[1]);
      const end = sd === ed ? hm(nextI[1]).split(" ").pop() : em === 0 ? (hmEnd(nextI[1]) === "24:00" ? "24:00" : hm(nextI[1]).split(" ").pop()) : hm(nextI[1]);
      plan = `<ha-icon icon="mdi:clock-alert-outline"></ha-icon> ${T.next} <b>${hm(nextI[0])}–${end}</b>`;
    } else if (a.tomorrow_status === "waiting") plan = `<ha-icon icon="mdi:clock-outline"></ha-icon> ${T.noMoreTomorrowWaiting}`;
    else plan = `<ha-icon icon="mdi:check-circle-outline"></ha-icon> ${T.noMore}`;

    // schedule vs. reality (computed by the integration: sensor.*_schedule_match)
    let real = "";
    const mt = this._hass.states[this._cfg.match_entity];
    if (mt && !["unknown", "unavailable"].includes(mt.state)) {
      const ma = mt.attributes;
      const sinceW = ma.grid_since ? this._tzWall(Date.parse(ma.grid_since)) : null;
      if (mt.state === "overrun" && ma.planned_end)
        real = `<div class="alert bad"><ha-icon icon="mdi:alert"></ha-icon><span>${T.overrun(sinceW ? hmW(sinceW) : "—", hmEnd(ma.planned_end), dur(ma.delay_min))}</span></div>`;
      else if (mt.state === "unplanned")
        real = `<div class="alert bad"><ha-icon icon="mdi:alert"></ha-icon><span>${T.unplanned(sinceW && hmW(sinceW), sinceW && dur(nowA - abs(sinceW)))}</span></div>`;
      else if (mt.state === "power_during_outage" && ma.planned_end)
        real = `<div class="alert good"><ha-icon icon="mdi:flash"></ha-icon><span>${T.powerDuring(hmEnd(ma.planned_end))}</span></div>`;
    }
    // emergency shutdowns: the published schedule does not apply today
    const emergency = a.today_status === "emergency";
    if (emergency)
      real = `<div class="alert bad"><ha-icon icon="mdi:alert-octagon"></ha-icon><span class="strong">${T.emergency}</span></div>` + real;
    let actLine = "";
    if (actToday && actToday.length) {
      const g = this._grid();
      const lostNow = g && ["on", "off"].includes(g.gs.state) && (g.gs.state === "on") === g.lostOn;
      const hmm = (m) => `${pad(Math.floor(m / 60))}:${pad(Math.round(m) % 60)}`;
      const list = actToday.map(([s, e], i) => `<span class="nw">${hmm(s)}–${lostNow && i === actToday.length - 1 && e >= nm - 1 ? T.now : hmm(e)}</span>`).join(", ");
      const am = actToday.reduce((s, [a1, b1]) => s + b1 - a1, 0);
      actLine = `<div class="plan actl"><ha-icon icon="mdi:transmission-tower-off"></ha-icon><span>${T.actualLine(list, `<span class="nw">${hours(Math.round(am))}</span>`)}</span></div>`;
    }
    const line = real + ((real && curI) || emergency ? "" : `<div class="plan">${plan}</div>`) + actLine;

    const upd = this._hass.states[this._cfg.updated_entity];
    const updTxt = upd && !["unknown", "unavailable"].includes(upd.state)
      ? new Date(upd.state).toLocaleString(T.locale, { timeZone: this._hass.config.time_zone, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })
      : "—";

    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 14px 16px 12px; }
        .top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 10px; }
        .title { font-size: 16px; font-weight: 600; white-space: nowrap; }
        .sub { font-size: 12px; color: var(--secondary-text-color); text-align: right; white-space: nowrap; }
        .wrap { container-type: inline-size; }
        @container (max-width: 520px) {
          .top { flex-direction: column; align-items: flex-start; gap: 2px; }
          .sub { text-align: left; }
        }
        .grid { display: flex; flex-direction: column; gap: 6px; container-type: inline-size; }
        .row { display: flex; align-items: center; gap: 6px; }
        .lbl { width: 38px; flex: none; display: flex; flex-direction: column; line-height: 1.1; font-size: 13px; }
        .lbl span { font-size: 10px; color: var(--secondary-text-color); }
        .hours, .cells { flex: 1; min-width: 0; display: grid; grid-template-columns: repeat(24, minmax(0, 1fr)); }
        .hours { margin-left: 44px; margin-right: 58px; }
        .h { font-size: 9px; text-align: center; color: var(--secondary-text-color); white-space: nowrap; overflow: visible; }
        @container (max-width: 520px) {
          .h.o { visibility: hidden; }
          .h { text-align: left; }
        }
        .h.cur { color: var(--primary-text-color); font-weight: 700; }
        .cells { border: 1px solid var(--divider-color); border-radius: 6px; overflow: hidden; height: 30px; }
        .c { border-left: 1px solid var(--divider-color); display: flex; align-items: center; justify-content: center; }
        .c:first-child { border-left: none; }
        .c.full { background: ${OFF}; }
        .c.first { background: linear-gradient(90deg, ${OFF} 50%, transparent 50%); }
        .c.second { background: linear-gradient(90deg, transparent 50%, ${OFF} 50%); }
        .c.past { opacity: .35; }
        .c { position: relative; }
        .fc { position: absolute; top: 0; bottom: 0; left: 0; width: 100%; opacity: .7;
              background: repeating-linear-gradient(135deg, ${OFF} 0 2px, transparent 2px 5px); }
        .fc.first { width: 50%; }
        .fc.second { left: 50%; width: 50%; }
        .fcrow .cells { border-style: dashed; }
        .legend .hatch { background: repeating-linear-gradient(135deg, ${OFF} 0 2px, transparent 2px 5px); opacity: .7; }
        .c.cur { box-shadow: inset 0 0 0 2px var(--primary-color); }
        .c ha-icon { --mdc-icon-size: 14px; color: #fff; }
        .tot { width: 52px; flex: none; white-space: nowrap; text-align: right; font-size: 11px; color: var(--secondary-text-color); }
        .msg { flex: 1; height: 30px; display: flex; align-items: center; padding: 0 10px; font-size: 13px;
               border: 1px dashed var(--divider-color); border-radius: 6px; color: var(--secondary-text-color); }
        .line { margin-top: 12px; font-size: 14px; display: flex; flex-direction: column; gap: 8px; }
        .plan { display: flex; align-items: center; gap: 6px; }
        .line ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color); }
        .alert { display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 8px; }
        .alert ha-icon { --mdc-icon-size: 20px; flex: none; color: inherit; }
        .alert.bad { background: rgba(219, 68, 55, .12); color: var(--error-color, #db4437); }
        .alert.good { background: rgba(67, 160, 71, .12); color: var(--success-color, #43a047); }
        .alert b { color: var(--primary-text-color); }
        .alert .strong { font-weight: 600; }
        .row.act { margin-top: -3px; }
        .abar { flex: 1; position: relative; height: 8px; border-radius: 3px; overflow: hidden; border: 1px solid var(--divider-color); }
        .abar i { position: absolute; top: 0; bottom: 0; background: ${REAL}; }
        .abar .fut { position: absolute; top: 0; bottom: 0; right: 0; opacity: .35;
                     background: repeating-linear-gradient(135deg, var(--divider-color) 0 2px, transparent 2px 5px); }
        .row.act .tot { color: ${REAL}; }
        .line .actl ha-icon { color: ${REAL}; }
        .nw { white-space: nowrap; }
        .actl { font-size: 13px; color: var(--secondary-text-color); }
        .actl b { color: var(--primary-text-color); font-weight: 500; }
        .legend { margin-top: 8px; display: flex; gap: 14px; font-size: 11px; color: var(--secondary-text-color); flex-wrap: wrap; }
        .legend i { display: inline-block; width: 14px; height: 12px; border: 1px solid var(--divider-color); border-radius: 2px; vertical-align: -2px; margin-right: 4px; }
      </style>
      <ha-card><div class="wrap">
        <div class="top">
          <div class="title">${this._cfg.title || T.title}</div>
          <div class="sub">${T.group} ${a.group || "—"} · ${T.updated} ${updTxt}</div>
        </div>
        <div class="grid">
          <div class="hours">${hdr}</div>
          ${rows}
        </div>
        <div class="line">${line}</div>
        <div class="legend">
          <span><i></i>${T.legend[0]}</span>
          <span><i style="background:${OFF}"></i>${T.legend[1]}</span>
          <span><i style="background:linear-gradient(90deg,${OFF} 50%,transparent 50%)"></i>${T.legend[2]}</span>
          <span><i style="background:linear-gradient(90deg,transparent 50%,${OFF} 50%)"></i>${T.legend[3]}</span>
          ${forecastShown ? `<span><i class="hatch"></i>${T.forecast}</span>` : ""}
          ${actualShown ? `<span><i style="background:${REAL};height:6px;vertical-align:1px"></i>${T.actual}</span>` : ""}
        </div>
      </div></ha-card>`;
  }

  getCardSize() {
    return 4;
  }
  getGridOptions() {
    return { columns: 12, rows: "auto", min_columns: 6 };
  }
}

if (!customElements.get("outage-schedule-card")) {
  customElements.define("outage-schedule-card", OutageScheduleCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "outage-schedule-card",
    name: "Outage schedule",
    description: "Hourly outage grid for the Outage Schedule (Yasno / DTEK) integration",
    preview: true,
  });
}
