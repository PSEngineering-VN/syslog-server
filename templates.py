"""HTML templates for the syslog collector/hub web UI."""

BASE_CSS = """
  :root {
    --bg: #0f1419; --panel: #1a2129; --border: #2a323c;
    --text: #e6e6e6; --muted: #8a9199; --accent: #4da3ff;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font: 13px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    height: 100vh; display: flex; flex-direction: column;
  }
  a { color: var(--accent); }
  header {
    padding: 10px 14px; background: var(--panel);
    border-bottom: 1px solid var(--border);
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  }
  header h1 { font-size: 14px; margin: 0; color: var(--accent); font-weight: 600; }
  header .status { color: var(--muted); font-size: 12px; }
  header .status.live::before {
    content: ""; display: inline-block; width: 8px; height: 8px;
    background: #4ade80; border-radius: 50%; margin-right: 6px;
    animation: pulse 1.5s ease-in-out infinite;
  }
  @keyframes pulse { 50% { opacity: 0.3; } }
  header .status.paused::before {
    content: ""; display: inline-block; width: 8px; height: 8px;
    background: #f59e0b; border-radius: 50%; margin-right: 6px;
  }
  input, select, button {
    background: #0f1419; color: var(--text); border: 1px solid var(--border);
    padding: 5px 9px; border-radius: 4px; font: inherit;
  }
  button { cursor: pointer; }
  button:hover { border-color: var(--accent); }
  #filter { width: 220px; }
  main { flex: 1; overflow: auto; padding: 0; }
  table { width: 100%; border-collapse: collapse; }
  thead th {
    position: sticky; top: 0; background: var(--panel); z-index: 1;
    text-align: left; padding: 6px 10px; border-bottom: 1px solid var(--border);
    font-weight: 600; font-size: 11px; text-transform: uppercase;
    letter-spacing: 0.5px; color: var(--muted);
  }
  tbody td { padding: 5px 10px; border-bottom: 1px solid #141a20; vertical-align: top; }
  tbody tr:hover { background: #141a20; }
  tbody tr.sel { background: #1f2a36; }
  tbody tr.flagged { box-shadow: inset 3px 0 0 var(--flag-color, #f59e0b); }
  td.msg { white-space: pre-wrap; word-break: break-word; max-width: 600px; }
  td.time, td.src { color: var(--muted); white-space: nowrap; font-size: 12px; }
  td.sev { font-weight: 600; text-transform: uppercase; font-size: 11px; }
  .sev-emerg, .sev-alert, .sev-crit { color: #ff6b6b; }
  .sev-err { color: #ff9b6b; }
  .sev-warning { color: #ffd86b; }
  .sev-notice { color: #a3e635; }
  .sev-info { color: #6bc1ff; }
  .sev-debug { color: #8a9199; }
  #detail {
    max-height: 180px; overflow: auto; padding: 10px 14px;
    background: var(--panel); border-top: 1px solid var(--border);
    font-size: 12px; white-space: pre-wrap;
  }
  #detail:empty { display: none; }
  footer {
    padding: 6px 14px; background: var(--panel);
    border-top: 1px solid var(--border);
    color: var(--muted); font-size: 11px;
    display: flex; justify-content: space-between;
  }
  #rulesPanel, #uploadPanel {
    display: none; padding: 10px 14px; background: var(--panel);
    border-bottom: 1px solid var(--border); gap: 8px; flex-wrap: wrap;
    align-items: center;
  }
  #rulesPanel.open, #uploadPanel.open { display: flex; }
  .rule-chip {
    display: inline-flex; align-items: center; gap: 6px;
    border: 1px solid var(--border); border-radius: 4px; padding: 3px 8px;
  }
  .rule-chip .swatch { width: 10px; height: 10px; border-radius: 50%; }
  .rule-chip button { padding: 1px 6px; font-size: 11px; }
  .wslist { list-style: none; margin: 0; padding: 0; }
  .wslist li {
    padding: 10px 14px; border-bottom: 1px solid var(--border);
    display: flex; justify-content: space-between; align-items: center;
  }
  .wslist .meta { color: var(--muted); font-size: 11px; }
  .card { max-width: 720px; margin: 24px auto; padding: 0 14px; }
  .report-table { border-collapse: collapse; margin-bottom: 18px; }
  .report-table td, .report-table th { padding: 4px 12px; border-bottom: 1px solid var(--border); }
  .modal-overlay {
    display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.5);
    align-items: center; justify-content: center; z-index: 10;
  }
  .modal-overlay.open { display: flex; }
  .modal {
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
    max-width: 560px; width: 90%; max-height: 80vh; overflow: auto;
    padding: 18px 22px; position: relative;
  }
  .modal h2 { margin-top: 0; color: var(--accent); font-size: 15px; }
  .modal h3 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; color: var(--muted); margin-bottom: 4px; }
  .modal p, .modal li { font-size: 12px; line-height: 1.6; }
  .modal .close {
    position: absolute; top: 10px; right: 10px; border: none; background: none;
    color: var(--muted); font-size: 16px; padding: 2px 8px;
  }
  .dl-links { display: flex; gap: 8px; }
"""

APP_JS = r"""
const MAX_ROWS = 2000;
const rowsEl = document.getElementById('rows');
const filterEl = document.getElementById('filter');
const sevEl = document.getElementById('sev');
const pauseBtn = document.getElementById('pause');
const clearBtn = document.getElementById('clear');
const exportBtn = document.getElementById('export');
const statusEl = document.getElementById('status');
const countEl = document.getElementById('count');
const detailEl = document.getElementById('detail');

let messages = [];
let paused = false;
let selectedId = null;
let rules = [];

const SEV_ORDER = ['emerg','alert','crit','err','warning','notice','info','debug'];

function matches(m) {
  const txt = filterEl.value.trim().toLowerCase();
  if (txt && !m.message.toLowerCase().includes(txt) && !m.source.toLowerCase().includes(txt)) return false;
  const sev = sevEl.value;
  if (sev !== 'all' && m.severity) {
    return SEV_ORDER.indexOf(m.severity) <= SEV_ORDER.indexOf(sev);
  }
  return true;
}

function matchesRule(m, r) {
  if (r.text && !m.message.toLowerCase().includes(r.text.toLowerCase())) return false;
  if (r.severity_max && r.severity_max !== 'all' && m.severity) {
    return SEV_ORDER.indexOf(m.severity) <= SEV_ORDER.indexOf(r.severity_max);
  }
  return true;
}

function flagFor(m) {
  for (const r of rules) {
    if (matchesRule(m, r)) return r.color || '#f59e0b';
  }
  return null;
}

function rowHtml(m) {
  const sevClass = m.severity ? `sev-${m.severity}` : '';
  const t = m.time.split('T')[1] || m.time;
  const flag = flagFor(m);
  const style = flag ? ` style="--flag-color:${flag}"` : '';
  const cls = (m.id === selectedId ? 'sel ' : '') + (flag ? 'flagged' : '');
  return `<tr data-id="${m.id}" class="${cls}"${style}>
    <td class="time">${t}</td>
    <td class="src">${m.source}</td>
    <td>${m.facility}</td>
    <td class="sev ${sevClass}">${m.severity}</td>
    <td class="msg">${escapeHtml(m.message)}</td>
  </tr>`;
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function render() {
  const filtered = messages.filter(matches);
  const slice = filtered.slice(-MAX_ROWS);
  rowsEl.innerHTML = slice.map(rowHtml).join('');
  countEl.textContent = `${filtered.length} of ${messages.length} messages`;
  if (!paused) window.scrollTo(0, document.body.scrollHeight);
}

function append(m) {
  messages.push(m);
  if (messages.length > MAX_ROWS * 2) messages = messages.slice(-MAX_ROWS);
  if (!paused && matches(m)) {
    rowsEl.insertAdjacentHTML('beforeend', rowHtml(m));
    while (rowsEl.children.length > MAX_ROWS) rowsEl.removeChild(rowsEl.firstChild);
    const main = document.querySelector('main');
    main.scrollTop = main.scrollHeight;
    countEl.textContent = `${messages.filter(matches).length} of ${messages.length} messages`;
  }
}

rowsEl.addEventListener('click', e => {
  const tr = e.target.closest('tr');
  if (!tr) return;
  const id = Number(tr.dataset.id);
  const m = messages.find(x => x.id === id);
  if (!m) return;
  selectedId = id;
  document.querySelectorAll('tr.sel').forEach(r => r.classList.remove('sel'));
  tr.classList.add('sel');
  let extra = '';
  if (m.fields && Object.keys(m.fields).length) {
    extra = '\n' + Object.entries(m.fields).map(([k,v]) => `${k}=${v}`).join(' ');
  }
  detailEl.textContent = `[${m.time}] ${m.source}  facility=${m.facility} severity=${m.severity} priority=${m.priority ?? ''} format=${m.format}${extra}\n${m.raw}`;
});

filterEl.addEventListener('input', render);
sevEl.addEventListener('change', render);

pauseBtn.addEventListener('click', () => {
  paused = !paused;
  pauseBtn.textContent = paused ? 'Resume' : 'Pause';
  statusEl.className = 'status ' + (paused ? 'paused' : 'live');
});

clearBtn.addEventListener('click', () => {
  if (!confirm('Clear all messages?')) return;
  messages = [];
  selectedId = null;
  detailEl.textContent = '';
  render();
});

exportBtn.addEventListener('click', () => {
  const blob = new Blob([JSON.stringify(messages, null, 2)], {type: 'application/json'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `syslog-${new Date().toISOString().replace(/[:.]/g,'-')}.json`;
  a.click();
  URL.revokeObjectURL(url);
});

function loadRules() {
  const panel = document.getElementById('rulesList');
  if (!panel) return;
  fetch(BASE + '/rules').then(r => r.json()).then(list => {
    rules = list;
    panel.innerHTML = list.map(r => `<span class="rule-chip">
        <span class="swatch" style="background:${r.color}"></span>
        ${escapeHtml(r.name)}
        <button data-apply="${r.id}">apply</button>
        <button data-del="${r.id}">x</button>
      </span>`).join('') || '<span style="color:var(--muted)">no saved rules yet</span>';
    render();
  });
}

const rulesToggle = document.getElementById('rulesToggle');
if (rulesToggle) {
  rulesToggle.addEventListener('click', () => {
    document.getElementById('rulesPanel').classList.toggle('open');
    loadRules();
  });
  document.getElementById('ruleForm').addEventListener('submit', e => {
    e.preventDefault();
    const name = document.getElementById('ruleName').value.trim();
    const text = document.getElementById('ruleText').value.trim();
    const severity_max = document.getElementById('ruleSev').value;
    const color = document.getElementById('ruleColor').value;
    if (!name) return;
    fetch(BASE + '/rules', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name, text, severity_max, color}),
    }).then(() => {
      document.getElementById('ruleForm').reset();
      loadRules();
    });
  });
  document.getElementById('rulesList').addEventListener('click', e => {
    const applyId = e.target.dataset.apply;
    const delId = e.target.dataset.del;
    if (applyId) {
      const r = rules.find(x => x.id === applyId);
      if (r) { filterEl.value = r.text || ''; sevEl.value = r.severity_max || 'all'; render(); }
    }
    if (delId) {
      fetch(BASE + '/rules/' + delId, {method: 'DELETE'}).then(loadRules);
    }
  });
}

const uploadToggle = document.getElementById('uploadToggle');
if (uploadToggle) {
  uploadToggle.addEventListener('click', () => {
    document.getElementById('uploadPanel').classList.toggle('open');
  });
  document.getElementById('uploadForm').addEventListener('submit', e => {
    e.preventDefault();
    const fileInput = document.getElementById('uploadFile');
    const status = document.getElementById('uploadStatus');
    if (!fileInput.files.length) return;
    const fd = new FormData();
    fd.append('file', fileInput.files[0]);
    status.textContent = 'uploading…';
    fetch(BASE + '/upload', {method: 'POST', body: fd})
      .then(r => r.json())
      .then(res => {
        status.textContent = `imported ${res.imported} messages`;
        fileInput.value = '';
        fetch(BASE + '/history').then(r => r.json()).then(rows => { messages = rows; render(); });
      })
      .catch(() => { status.textContent = 'upload failed'; });
  });
}

fetch(BASE + '/history').then(r => r.json()).then(rows => {
  messages = rows;
  render();
  const es = new EventSource(BASE + '/stream');
  es.onopen = () => { statusEl.textContent = 'live'; statusEl.className = 'status live'; };
  es.onerror = () => { statusEl.textContent = 'disconnected'; statusEl.className = 'status'; };
  es.onmessage = e => append(JSON.parse(e.data));
});
if (document.getElementById('rulesList')) loadRules();

const helpToggle = document.getElementById('helpToggle');
const helpModal = document.getElementById('helpModal');
if (helpToggle && helpModal) {
  helpToggle.addEventListener('click', () => helpModal.classList.add('open'));
  helpModal.addEventListener('click', e => { if (e.target === helpModal) helpModal.classList.remove('open'); });
  const closeBtn = helpModal.querySelector('.close');
  if (closeBtn) closeBtn.addEventListener('click', () => helpModal.classList.remove('open'));
}
"""


def _help_modal(mode: str, download_links: dict | None) -> str:
    if mode == "collector":
        body = """
<h3>What this is</h3>
<p>A portable syslog collector. It listens for UDP syslog traffic and shows it live in this page, optionally writing a rotating log file to disk.</p>
<h3>Using it at a customer site</h3>
<ul>
  <li>Point the customer's device (firewall, switch, etc.) at this machine's LAN IP, port 5514 (syslog UDP).</li>
  <li>Messages appear here live. Filter by text or max severity; click a row for full detail.</li>
  <li>When done, click <b>Export JSON</b> to save the session — upload that file to a workspace on the syslog hub for shared analysis and reporting.</li>
</ul>
<h3>Stopping</h3>
<p>Ctrl+C in the terminal, or close the app if running as the portable binary. Nothing is installed outside its working directory unless you ran the optional background-service installer.</p>
"""
    else:
        body = """
<h3>What this is</h3>
<p>A shared workspace for analyzing syslog data collected from customer environments. Each workspace is isolated — your uploads and saved rules don't affect anyone else's.</p>
<h3>Typical workflow</h3>
<ul>
  <li>At the customer site, run the portable collector (download it below) and point their devices at it over UDP 5514.</li>
  <li>When you're done, click <b>Export JSON</b> in the collector's UI to save the session.</li>
  <li>Back here, create or open a workspace and use <b>Upload</b> to import that file (or any plain-text syslog dump).</li>
  <li>Use <b>Rules</b> to save named filter presets that highlight recurring patterns (e.g. auth failures).</li>
  <li>Use <b>Report</b> for a severity/facility/source summary to drop into a customer deliverable.</li>
</ul>
"""
    downloads = ""
    if download_links:
        downloads = f"""
<h3>Portable collector downloads</h3>
<div class="dl-links">
  <a href="{download_links['macos']}"><button type="button">macOS</button></a>
  <a href="{download_links['windows']}"><button type="button">Windows</button></a>
</div>
"""
    return f"""
<div class="modal-overlay" id="helpModal">
  <div class="modal">
    <button class="close" aria-label="close">x</button>
    <h2>How this works</h2>
    {body}
    {downloads}
  </div>
</div>"""


def _severity_options():
    opts = ['<option value="all">all</option>']
    for s in ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]:
        opts.append(f"<option>{s}</option>")
    return "".join(opts)


def render_app_html(title: str, base_path: str, data_dir_label: str,
                     show_upload: bool, show_rules: bool, report_link: str | None,
                     mode: str = "collector", download_links: dict | None = None) -> str:
    upload_btn = '<button id="uploadToggle">Upload</button>' if show_upload else ""
    rules_btn = '<button id="rulesToggle">Rules</button>' if show_rules else ""
    report_btn = f'<a href="{report_link}"><button type="button">Report</button></a>' if report_link else ""

    upload_panel = ""
    if show_upload:
        upload_panel = """
<div id="uploadPanel">
  <form id="uploadForm">
    <input type="file" id="uploadFile" accept=".log,.json,.txt">
    <button type="submit">Import</button>
  </form>
  <span id="uploadStatus" style="color:var(--muted)"></span>
</div>"""

    rules_panel = ""
    if show_rules:
        rules_panel = """
<div id="rulesPanel">
  <form id="ruleForm" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
    <input id="ruleName" placeholder="rule name" style="width:120px">
    <input id="ruleText" placeholder="text filter">
    <select id="ruleSev">""" + _severity_options() + """</select>
    <input id="ruleColor" type="color" value="#f59e0b">
    <button type="submit">Save</button>
  </form>
  <div id="rulesList" style="display:flex;gap:6px;flex-wrap:wrap"></div>
</div>"""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>{BASE_CSS}</style>
</head>
<body>
<header>
  <h1>syslog</h1>
  <span id="status" class="status">connecting…</span>
  <input id="filter" placeholder="filter text…" autofocus>
  <label>severity ≤
    <select id="sev">{_severity_options()}</select>
  </label>
  <button id="pause">Pause</button>
  <button id="clear">Clear</button>
  <button id="export">Export JSON</button>
  {upload_btn}
  {rules_btn}
  {report_btn}
  <button id="helpToggle" title="How this works">?</button>
</header>
{upload_panel}
{rules_panel}
<main>
  <table>
    <thead>
      <tr><th style="width:190px">Time</th><th style="width:150px">Source</th>
          <th style="width:90px">Facility</th><th style="width:90px">Severity</th>
          <th>Message</th></tr>
    </thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<pre id="detail"></pre>
<footer>
  <span id="count">0 messages</span>
  <span>persisting to: <code>{data_dir_label}</code></span>
</footer>
{_help_modal(mode, download_links)}
<script>
const BASE = {base_path!r};
{APP_JS}
</script>
</body>
</html>
"""


def render_hub_home(workspaces: list, download_links: dict | None = None) -> str:
    items = "".join(
        f"""<li>
          <div><a href="/w/{w['id']}">{w['name']}</a>
          <div class="meta">created {w['created']} &middot; {w['count']} messages</div></div>
          <span class="meta">{w['id']}</span>
        </li>""" for w in workspaces
    ) or '<li style="color:var(--muted)">No workspaces yet — create one below.</li>'

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Syslog Hub</title>
<style>{BASE_CSS}</style>
</head>
<body>
<header><h1>syslog hub</h1>
<button id="helpToggle" title="How this works">?</button>
</header>
<main>
<div class="card">
  <h2>Workspaces</h2>
  <ul class="wslist">{items}</ul>
  <form id="createForm" style="margin-top:16px;display:flex;gap:8px">
    <input id="wsName" placeholder="workspace name (e.g. customer-acme)" style="flex:1">
    <button type="submit">Create</button>
  </form>
</div>
</main>
{_help_modal("hub", download_links)}
<script>
const helpToggle = document.getElementById('helpToggle');
const helpModal = document.getElementById('helpModal');
if (helpToggle && helpModal) {{
  helpToggle.addEventListener('click', () => helpModal.classList.add('open'));
  helpModal.addEventListener('click', e => {{ if (e.target === helpModal) helpModal.classList.remove('open'); }});
  const closeBtn = helpModal.querySelector('.close');
  if (closeBtn) closeBtn.addEventListener('click', () => helpModal.classList.remove('open'));
}}
document.getElementById('createForm').addEventListener('submit', e => {{
  e.preventDefault();
  const name = document.getElementById('wsName').value.trim();
  if (!name) return;
  fetch('/api/workspaces', {{
    method: 'POST', headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{name}}),
  }}).then(r => r.json()).then(w => {{ window.location.href = '/w/' + w.id; }});
}});
</script>
</body>
</html>
"""


def render_report_html(report: dict, base_path: str) -> str:
    def table(title, data):
        rows = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in sorted(data.items(), key=lambda kv: -kv[1]))
        return f"<h3>{title}</h3><table class='report-table'>{rows}</table>"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Report — {report['workspace']}</title>
<style>{BASE_CSS}</style>
</head>
<body>
<header><h1>report: {report['workspace']}</h1>
<a href="{base_path}"><button type="button">Back</button></a>
<a href="{base_path}/report.json"><button type="button">Download JSON</button></a>
</header>
<main>
<div class="card">
  <p>{report['total']} messages &middot; {report['time_range']['first'] or 'n/a'} &rarr; {report['time_range']['last'] or 'n/a'}</p>
  {table('By severity', report['by_severity'])}
  {table('By facility', report['by_facility'])}
  {table('By source', report['by_source'])}
  {table('By format', report['by_format'])}
</div>
</main>
</body>
</html>
"""
