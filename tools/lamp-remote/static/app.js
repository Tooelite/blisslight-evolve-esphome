// Lamp Remote - UI logic as an Alpine.js component.
//
// Structure mirrors the Android app (Bliss Lite): one reactive state object
// (here in x-data, there LampViewModel/LampUiState) that the markup binds to
// declaratively. The Python backend owns the lamp connection (EspHomeLink /
// EspHomeSession analog: api_loop in app.py) and exposes JSON:
//   GET  /api/state    snapshot: conn, device, entities, last_command, events, logs,
//                      setup_required (first start), target host/port (never the key)
//   POST /api/setup    first-run setup form, only while config.local.yaml is missing
//   POST /api/command  service call, result shown as command feedback

function lampRemote() {
  const body = document.body;

  // same grouping as the Android app (LampEntities: NEBULA / LASER / MOTOR + button)
  const groupTitles = {
    button: 'Cable button', nebula: 'Nebula', laser: 'Laser', motor: 'Motor',
    light: 'Lights', fan: 'Fan', switch: 'Switches', other: 'Other',
  };
  const groupOrder = ['button', 'nebula', 'laser', 'motor', 'light', 'fan', 'switch', 'other'];

  return {
    // injected by Flask from config.local.yaml (data-* attributes on <body>)
    pollMs: parseInt(body.dataset.pollMs, 10) || 500,
    readOnly: body.dataset.readOnly === 'true',

    // state (the LampUiState analog)
    conn: { status: 'connecting' },
    device: {},
    entities: {},
    lastCommand: null,
    lastUpdate: '-',
    events: [],
    logs: [],
    rawText: '',
    eventsText: '',
    logsText: '',

    // first-run setup form (shown only while config.local.yaml does not exist)
    setupRequired: false,
    setup: { host: '', port: 6053, apiKey: '' },
    setupBusy: false,
    setupError: '',

    // Alpine calls init() automatically once the component is mounted
    init() {
      this.refresh();
      setInterval(() => this.refresh(), this.pollMs);
    },

    async refresh() {
      try {
        const r = await fetch('/api/state');
        const d = await r.json();
        this.conn = d.conn;
        this.device = d.device;
        this.entities = d.entities;
        this.lastCommand = d.last_command;
        this.lastUpdate = d.last_update || '-';
        this.events = d.events || [];
        this.logs = d.logs || [];
        this.setupRequired = d.setup_required === true;
        this.rawText = JSON.stringify(d, null, 1);
        this.eventsText = this.events.slice().reverse()
          .map((ev) => `${ev.ts}  ${ev.name || ev.entity_id}: ${ev.from} -> ${ev.to}`)
          .join('\n');
        this.logsText = this.logs
          .map((l) => `${l.ts} [${l.level || ''}] ${l.tag ? l.tag + ': ' : ''}${l.message}`)
          .join('\n');
      } catch (err) {
        this.conn = { status: 'reconnecting', detail: String(err), next_retry_in: null };
      }
    },

    // entities grouped by function, button group first
    get groups() {
      const byGroup = {};
      for (const [key, e] of Object.entries(this.entities)) {
        (byGroup[e.group] = byGroup[e.group] || []).push(Object.assign({ key }, e));
      }
      return groupOrder
        .filter((g) => byGroup[g])
        .map((g) => ({
          key: g,
          title: groupTitles[g] || g,
          entities: byGroup[g].slice().sort((a, b) => (a.name || '').localeCompare(b.name || '')),
        }));
    },

    get connText() {
      const c = this.conn;
      if (c.status === 'connected') return '● connected';
      if (c.status === 'connecting') return '● connecting…';
      if (c.status === 'unconfigured') return '○ not configured (setup below)';
      const inS = (c.next_retry_in === null || c.next_retry_in === undefined) ? '-' : c.next_retry_in;
      return `○ reconnect in ${inS} s (${c.detail || ''})`;
    },
    get connTagClass() {
      const c = this.conn;
      if (c.status === 'connected') return 'is-success';
      if (c.status === 'connecting' || c.status === 'unconfigured') return 'is-warning';
      return 'is-danger';
    },
    get deviceText() {
      const d = this.device;
      if (!d || !d.name) return 'no connection';
      return `${d.name} · ESPHome ${d.esphome_version || '?'} · MAC ${d.mac || '?'} · last state update ${this.lastUpdate}`;
    },
    get feedbackText() {
      const lc = this.lastCommand;
      if (!lc || !lc.service) return '';
      return `${lc.ts} ${lc.service} → ${lc.entity_id}: ${lc.ok ? 'OK' : 'ERROR: ' + lc.error}`;
    },
    get feedbackClass() {
      const lc = this.lastCommand;
      if (!lc || !lc.service) return 'is-size-7 min-feedback';
      return 'is-size-7 min-feedback ' + (lc.ok ? 'has-text-success' : 'has-text-danger');
    },

    // per-entity helpers used by the card markup
    isOn(e) { return e.state === 'on' || e.state === true || e.state === 'ON'; },
    stateText(e) { const s = e.state; return (s === undefined || s === null) ? '-' : String(s); },
    stateTagClass(e) { return this.isOn(e) ? 'is-success' : 'is-light'; },
    brightness(e) { return Math.round(((e.attrs && e.attrs.brightness) ?? 255) / 255 * 100); },
    speed(e) { return (e.attrs && e.attrs.percentage) ?? (this.isOn(e) ? 50 : 0); },
    sortedAttrs(e) {
      return Object.entries(e.attrs || {}).sort((a, b) => a[0].localeCompare(b[0]));
    },
    fmtVal(v) { return typeof v === 'object' ? JSON.stringify(v) : String(v); },

    // ESPHome service calls address entities as "<domain>.<object_id>"
    // (the Android app uses the same object ids in LampEntities)
    entityId(e) {
      return e.object_id ? `${e.type}.${e.object_id}` : String(e.key);
    },

    // first-run setup: POST host/port/api_key; the backend validates, writes
    // config.local.yaml (mode 600) and connects. Only allowed while the file
    // does not exist yet, so this form disappears after a successful save.
    async saveSetup() {
      this.setupBusy = true;
      this.setupError = '';
      try {
        const r = await fetch('/api/setup', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            host: this.setup.host,
            port: Number(this.setup.port) || 6053,
            api_key: this.setup.apiKey,
          }),
        });
        const d = await r.json();
        if (!r.ok) {
          this.setupError = d.error || ('HTTP ' + r.status);
        } else {
          this.setupRequired = false;
          this.setup.apiKey = '';   // do not keep the key in the form
        }
      } catch (err) {
        this.setupError = String(err);
      }
      this.setupBusy = false;
      await this.refresh();
    },

    // POST a service call, then refresh so the result is visible immediately
    async cmd(e, service, data = {}) {
      if (this.readOnly) return;
      const entityId = this.entityId(e);
      await fetch('/api/command', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ entity_id: entityId, service, data: Object.assign({ entity_id: entityId }, data) }),
      });
      await this.refresh();
    },
  };
}
