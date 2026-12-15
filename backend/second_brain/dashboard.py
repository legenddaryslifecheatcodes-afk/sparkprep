"""Upper-management dashboard for the Second Brain (served at /api/second-brain/dashboard).

Uses the admin login cookie. Shows the 20-agent team, the loop, reports, leads and the Lead Vault
(the vault section only appears when the server allows vault access for the viewer).
"""

DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SparkPrep Second Brain</title>
<style>
  :root { --bg:#0b1020; --panel:#131a2e; --line:#243050; --text:#e8ecf6; --muted:#8e9bb8; --gold:#f2c14e; --green:#4ade80; --red:#f87171; --blue:#60a5fa; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }
  header { padding:18px 24px; border-bottom:1px solid var(--line); display:flex; gap:16px; align-items:center; flex-wrap:wrap; }
  header h1 { margin:0; font-size:20px; }
  header .sub { color:var(--muted); font-size:12px; }
  .grow { flex:1; }
  main { padding:20px 24px 64px; max-width:1400px; margin:0 auto; }
  .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-bottom:18px; }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
  .card .k { color:var(--muted); font-size:12px; }
  .card .v { font-size:22px; font-weight:700; margin-top:2px; }
  .card .v.gold { color:var(--gold); } .card .v.green { color:var(--green); } .card .v.blue { color:var(--blue); }
  section { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px 16px; margin-bottom:16px; }
  section h2 { margin:0 0 10px; font-size:15px; display:flex; align-items:center; gap:8px; }
  section h2 .tag { font-size:11px; color:var(--muted); font-weight:400; }
  button { background:var(--gold); color:#1a1300; border:0; border-radius:8px; padding:8px 14px; font-weight:700; cursor:pointer; }
  button.alt { background:#22304f; color:var(--text); }
  button:disabled { opacity:.5; cursor:default; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--muted); font-weight:600; font-size:12px; }
  .pill { display:inline-block; padding:1px 8px; border-radius:99px; font-size:11px; background:#22304f; color:var(--text); margin:1px 2px 1px 0; }
  .pill.hot { background:#5b1a1a; color:#fecaca; } .pill.warm { background:#5b3b12; color:#fde68a; }
  .pill.cold { background:#17324f; color:#bfdbfe; } .pill.nurture { background:#2a2f45; color:#cbd5e1; }
  .pill.ok { background:#123a24; color:#bbf7d0; } .pill.fail { background:#4c1d1d; color:#fecaca; }
  .muted { color:var(--muted); } .small { font-size:12px; }
  .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
  @media (max-width:900px) { .grid2 { grid-template-columns:1fr; } }
  details { border:1px solid var(--line); border-radius:8px; padding:8px 10px; margin-bottom:8px; background:#0f1629; }
  details summary { cursor:pointer; font-weight:600; }
  details .body { margin-top:8px; font-size:13px; }
  ul { margin:4px 0 8px 18px; padding:0; }
  .msg { color:var(--gold); font-size:13px; }
  a { color:var(--blue); }
</style>
</head>
<body>
<header>
  <div>
    <h1>Legenddary SparkPrep &mdash; Second Brain</h1>
    <div class="sub">20-agent team + overseer &middot; one perpetual loop &middot; Lead Vault</div>
  </div>
  <div class="grow"></div>
  <span id="status" class="msg"></span>
  <button id="runBtn">Run loop now</button>
  <button id="refreshBtn" class="alt">Refresh</button>
</header>
<main>
  <div id="error" class="msg"></div>
  <div class="cards" id="cards"></div>

  <div class="grid2">
    <section>
      <h2>Teams <span class="tag" id="teamTag"></span></h2>
      <div id="teams"></div>
    </section>
    <section>
      <h2>Latest loop cycles <span class="tag">Marketing → Promotions → Leads → Sales → Acquisitions → Second Brain</span></h2>
      <div id="cycles"></div>
      <h2 style="margin-top:14px">Recent agent tasks</h2>
      <div id="tasks"></div>
    </section>
  </div>

  <section>
    <h2>Reports <span class="tag">Acquisitions daily / weekly / monthly + Second Brain oversight and 2 daily reports</span></h2>
    <div id="reports"></div>
  </section>

  <section id="vaultSection" style="display:none">
    <h2>Lead Vault <span class="tag">Restricted: Leads team, Acquisitions Manager, Second Brain, upper management</span></h2>
    <div id="vault"></div>
  </section>

  <section id="leadsSection" style="display:none">
    <h2>Leads <span class="tag">Hottest first</span></h2>
    <div id="leads"></div>
  </section>
</main>
<script>
const api = (path, opts) => fetch('/api/second-brain' + path, Object.assign({credentials:'include'}, opts || {}));
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const money = (n) => '$' + Number(n || 0).toFixed(2);
function list(items) { return (items && items.length) ? '<ul>' + items.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '<div class="muted small">None.</div>'; }
function pill(text, cls) { return '<span class="pill ' + (cls || '') + '">' + esc(text) + '</span>'; }

async function load() {
  document.getElementById('error').textContent = '';
  const r = await api('/overview');
  if (!r.ok) { document.getElementById('error').textContent = 'Not allowed. Log in as admin first. (' + r.status + ')'; return; }
  const d = await r.json();
  render(d);
  loadVaultAndLeads(d);
}

function render(d) {
  const m = d.metrics || {}, leads = m.leads || {}, rev = m.revenue || {};
  document.getElementById('status').textContent = d.running ? 'Loop is running now...' : (d.scheduler_running ? 'Scheduler on' : 'Scheduler off');
  document.getElementById('runBtn').disabled = !!d.running;
  document.getElementById('cards').innerHTML = [
    card('Team size', d.team_size, 'gold'),
    card('Leads', (leads.total || 0), 'blue'),
    card('Hot leads', ((leads.by_bucket || {}).hot || 0), 'gold'),
    card('In vault', d.vault_access ? (leads.vault || 0) : 'hidden', 'gold'),
    card('Paid revenue', money(rev.total_dollars), 'green'),
    card('Free checks', (m.free_checks || {}).total || 0, ''),
    card('Page views today', (m.traffic || {}).todays_pageviews || 0, ''),
    card('AI model', d.llm_configured ? 'Claude on' : 'rules only', d.llm_configured ? 'green' : ''),
  ].join('');

  const teams = {};
  (d.agents || []).forEach(a => { (teams[a.team] = teams[a.team] || []).push(a); });
  const agentCount = (d.agents || []).filter(a => a.team !== 'brain').length;
  const hasOverseer = (d.agents || []).some(a => a.team === 'brain');
  document.getElementById('teamTag').textContent = agentCount + ' agents' + (hasOverseer ? ' + overseer' : '');
  document.getElementById('teams').innerHTML = Object.keys(teams).map(t =>
    '<div style="margin-bottom:10px"><b>' + esc(t) + '</b> <span class="muted small">(' + teams[t].length + ')</span>' +
    '<table>' + teams[t].map(a => '<tr><td><b>' + esc(a.name) + '</b><div class="muted small">' + esc(a.title) + '</div></td><td>' + pill(a.id) + (a.reports_to ? '<div class="muted small">reports to ' + esc(a.reports_to) + '</div>' : '') + '</td></tr>').join('') + '</table></div>'
  ).join('') || '<div class="muted">No agents seeded yet.</div>';

  document.getElementById('cycles').innerHTML = (d.latest_cycles || []).map(c =>
    '<div style="margin-bottom:8px">' + pill('#' + esc(c.number), c.status === 'done' ? 'ok' : (c.status === 'failed' ? 'fail' : '')) +
    ' ' + esc(c.trigger) + ' <span class="muted small">' + esc((c.started_at || '').replace('T', ' ').slice(0, 19)) + ' UTC</span>' +
    (c.stats && c.stats.tasks ? '<div class="muted small">tasks ' + esc(c.stats.tasks_done) + '/' + esc(c.stats.tasks) + ', findings ' + esc(c.stats.findings || 0) + ', strategies ' + esc(c.stats.strategies || 0) + ', handoffs ' + esc(c.stats.handoffs || 0) + ', Claude calls ' + esc(c.stats.llm_calls || 0) + '</div>' : '') +
    '</div>'
  ).join('') || '<div class="muted">No loop cycle has run yet.</div>';

  document.getElementById('tasks').innerHTML = '<table><tr><th>Agent</th><th>Stage</th><th>Status</th><th>Summary</th></tr>' +
    (d.recent_tasks || []).slice(0, 12).map(t =>
      '<tr><td>' + esc(t.agent_name) + '</td><td>' + esc(t.stage) + '</td><td>' + pill(t.status, t.status === 'done' ? 'ok' : 'fail') +
      (t.engine === 'claude' ? ' ' + pill('Claude') : '') + '</td><td class="small">' + esc(t.summary || t.error || '') + '</td></tr>'
    ).join('') + '</table>';

  document.getElementById('reports').innerHTML = (d.latest_reports || []).map(repHtml).join('') || '<div class="muted">No reports yet.</div>';
}

function card(k, v, cls) { return '<div class="card"><div class="k">' + esc(k) + '</div><div class="v ' + (cls || '') + '">' + esc(v) + '</div></div>'; }

function repHtml(r) {
  const b = r.body || {};
  const kind = r.kind === 'oversight' ? 'Second Brain' : r.kind === 'brain_daily' ? 'Second Brain daily' : r.kind;
  let bodyHtml = '<div>' + esc(b.summary || '') + '</div>';
  if (b.what_worked) bodyHtml += '<b>What worked</b>' + list(b.what_worked);
  if (b.what_failed) bodyHtml += '<b>What failed</b>' + list(b.what_failed);
  if (b.weaknesses) bodyHtml += '<b>Weaknesses</b>' + list(b.weaknesses);
  if (b.needs_attention) bodyHtml += '<b>Needs more attention</b>' + list(b.needs_attention);
  if (b.feedback_to_marketing) bodyHtml += '<b>Feedback to Marketing</b><div>' + esc(b.feedback_to_marketing) + '</div>';
  if (b.department_status) {
    const ds = b.department_status || {};
    bodyHtml += '<b>Department status</b><ul>' + Object.keys(ds).map(k => '<li><b>' + esc(k) + ':</b> ' + esc(ds[k]) + '</li>').join('') + '</ul>';
  }
  if (b.risks) bodyHtml += '<b>Risks</b>' + list(b.risks);
  if (b.actions) bodyHtml += '<b>Actions</b>' + list(b.actions);
  return '<details><summary>' + pill(kind) + ' ' + esc(r.title || '') + ' <span class="muted small">' + esc((r.created_at || '').replace('T', ' ').slice(0, 16)) + '</span></summary><div class="body">' + bodyHtml + '</div></details>';
}

async function loadVaultAndLeads(d) {
  if (d.vault_access) {
    document.getElementById('vaultSection').style.display = '';
    const rv = await api('/vault');
    if (rv.ok) {
      const v = await rv.json();
      document.getElementById('vault').innerHTML = v.vault.length ? ('<table><tr><th>Lead</th><th>Score</th><th>Tags</th><th>Reason</th><th>Next action</th><th>Status</th></tr>' +
        v.vault.map(x => '<tr><td><b>' + esc(x.email) + '</b><div class="muted small">' + esc(x.name || '') + ' ' + esc(x.source || '') + '</div></td><td>' + pill(x.score, 'hot') + '</td><td>' + (x.tags || []).map(t => pill(t)).join('') + '</td><td class="small">' + esc(x.reason || '') + '</td><td class="small">' + esc(x.next_action || '') + '</td><td>' + pill(x.status || '') + '</td></tr>').join('') + '</table>') : '<div class="muted">No hot lead in the vault yet.</div>';
    }
  }
  const rl = await api('/leads');
  if (rl.ok) {
    const l = await rl.json();
    document.getElementById('leadsSection').style.display = '';
    document.getElementById('leads').innerHTML = l.leads.length ? ('<table><tr><th>Lead</th><th>Score</th><th>Bucket</th><th>Status</th><th>Tags</th><th>Source</th><th>Next action</th></tr>' +
      l.leads.slice(0, 60).map(x => '<tr><td><b>' + esc(x.email) + '</b></td><td>' + esc(x.score) + '</td><td>' + pill(x.bucket, x.bucket) + '</td><td>' + pill(x.status || '') + '</td><td>' + (x.tags || []).map(t => pill(t)).join('') + '</td><td class="small">' + esc(x.source || '') + '</td><td class="small">' + esc(x.next_action || '') + '</td></tr>').join('') + '</table>') : '<div class="muted">No leads yet.</div>';
  }
}

document.getElementById('runBtn').addEventListener('click', async () => {
  const r = await api('/cycle/run', {method:'POST'});
  const j = await r.json();
  if (!j.ok) document.getElementById('status').textContent = j.reason || 'Could not start';
  else { document.getElementById('status').textContent = 'Loop started...'; setTimeout(load, 2500); }
});
document.getElementById('refreshBtn').addEventListener('click', load);
load();
setInterval(load, 60000);
</script>
</body>
</html>
"""
