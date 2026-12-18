"""Mobile and scroll fixes for the Second Brain dashboard.

The dashboard is one HTML string in dashboard.py. This module applies a small,
tested patch at import time (called from second_brain/__init__.py before api.py
reads DASHBOARD_HTML):

- tables scroll sideways inside their own box instead of widening the page;
- 16px inputs on phones stop the browser auto-zoom jump;
- the 60-second refresh pauses while the owner reads, scrolls, or types;
- open/closed panels and the scroll position survive a refresh;
- native arrow / PageUp / PageDown / Home / End scrolling is no longer
  interrupted by the page redrawing under the reader;
- wheel events are never intercepted: native smooth scrolling and sideways
  wheel scrolling over tables work as the browser intends;
- an optional page spacing selector (Compact / Default / Roomy) changes how
  much content each native scroll step crosses;
- the dashboard says the truth: all 20 LSF positions are empty, no agent runs
  and no report is generated.
"""
from __future__ import annotations

from . import dashboard as _dashboard

_CSS_INSERT = """
  /* Mobile scroll and table stability */
  html { -webkit-text-size-adjust:100%; scroll-behavior:smooth; }
  body { overflow-x:hidden; }
  .tablewrap { width:100%; max-width:100%; overflow-x:auto; overscroll-behavior-x:contain; -webkit-overflow-scrolling:touch; }
  html[data-scroll-pace="compact"] main { padding-top:12px; padding-bottom:40px; }
  html[data-scroll-pace="compact"] section { padding:10px 12px; margin-bottom:10px; }
  html[data-scroll-pace="compact"] th, html[data-scroll-pace="compact"] td { padding:4px 6px; line-height:1.3; }
  html[data-scroll-pace="roomy"] main { padding-top:24px; padding-bottom:80px; }
  html[data-scroll-pace="roomy"] section { padding:20px; margin-bottom:24px; }
  html[data-scroll-pace="roomy"] th, html[data-scroll-pace="roomy"] td { padding:10px; line-height:1.6; }
  html[data-scroll-pace="roomy"] details .body { line-height:1.6; }
  th, td { overflow-wrap:anywhere; }
  section { scroll-margin-top:12px; }
  details summary { scroll-margin-top:12px; }
  @media (max-width:600px) {
    header { padding:12px; gap:10px; }
    header h1 { font-size:17px; }
    main { padding:12px 10px 56px; }
    section { padding:12px; }
    button { min-height:40px; touch-action:manipulation; }
    input, select, textarea { font-size:16px !important; }
    .cards { grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
    .card { padding:10px 12px; }
    .card .v { font-size:20px; }
    .socialbox .row > div { min-width:0 !important; flex:1 1 100%; }
    details { padding:10px 12px; }
    details summary { padding:3px 0; }
  }
"""

_OLD_LOAD = """async function load() {
  document.getElementById('error').textContent = '';
  const r = await api('/overview');
  if (!r.ok) { document.getElementById('error').textContent = 'Not allowed. Log in as admin first. (' + r.status + ')'; return; }
  const d = await r.json();
  render(d);
  loadVaultAndLeads(d);
}"""

_NEW_LOAD = """const uiState = { open: new Map(), scrollY: 0 };
function detailsKey(el) {
  const box = el.parentElement;
  const boxId = box ? (box.id || box.tagName) : 'doc';
  const sum = el.querySelector(':scope > summary');
  const label = sum ? sum.textContent.replace(/\\s+/g, ' ').trim().slice(0, 140) : '';
  const siblings = box ? Array.prototype.filter.call(box.children, x => x.tagName === 'DETAILS') : [el];
  let n = 0;
  if (label) {
    for (const s of siblings) {
      const t = s.querySelector(':scope > summary');
      if (t && t.textContent.replace(/\\s+/g, ' ').trim().slice(0, 140) === label) { if (s === el) break; n++; }
    }
  } else {
    n = siblings.indexOf(el);
  }
  return boxId + '|' + label + '|' + n;
}
document.addEventListener('toggle', (e) => {
  const el = e.target;
  if (el && el.tagName === 'DETAILS') uiState.open.set(detailsKey(el), el.open);
}, true);
function applyUiState(keepScroll) {
  document.querySelectorAll('details').forEach(el => {
    const k = detailsKey(el);
    if (uiState.open.has(k)) el.open = uiState.open.get(k);
    else uiState.open.set(k, el.open);
  });
  if (keepScroll) { try { window.scrollTo({top: uiState.scrollY, behavior: 'instant'}); } catch (e) { window.scrollTo(0, uiState.scrollY); } }
}
function wrapTables(root) {
  (root || document).querySelectorAll('table').forEach(t => {
    if (t.parentElement && !t.parentElement.classList.contains('tablewrap')) {
      const w = document.createElement('div');
      w.className = 'tablewrap';
      t.parentNode.insertBefore(w, t);
      w.appendChild(t);
    }
  });
}
new MutationObserver(() => wrapTables(document)).observe(document.body, { childList: true, subtree: true });
wrapTables(document);
let lastUserAt = Date.now();
function markUser() { lastUserAt = Date.now(); uiState.scrollY = window.scrollY; }
['pointerdown', 'touchstart', 'keydown', 'scroll'].forEach(ev => window.addEventListener(ev, markUser, { passive: true }));
document.addEventListener('input', (e) => { if (e.target && e.target.dataset) { e.target.dataset.dirty = '1'; } markUser(); });
function userIsBusy() {
  const a = document.activeElement;
  if (a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return true;
  if (document.querySelector('[data-dirty="1"]')) return true;
  return Date.now() - lastUserAt < 180000;
}
async function load(ev, opts) {
  const keep = !(opts && opts.reset);
  uiState.scrollY = keep ? window.scrollY : 0;
  document.getElementById('error').textContent = '';
  const r = await api('/overview');
  if (!r.ok) { document.getElementById('error').textContent = 'Not allowed. Log in as admin first. (' + r.status + ')'; return; }
  const d = await r.json();
  render(d);
  applyUiState(false);
  await Promise.allSettled([loadVaultAndLeads(d), loadOutreach(), loadSocial()]);
  wrapTables(document);
  applyUiState(keep);
}"""

_OLD_RENDER_TAIL = """  loadOutreach();
  loadSocial();
}"""

_NEW_RENDER_TAIL = """}"""

_OLD_BOOT = """load();
loadSeo();
setInterval(load, 60000);"""

_NEW_BOOT = """(function setupScrollPace() {
  if (!window.matchMedia || !window.matchMedia('(pointer:fine)').matches) return;
  const modes = { compact: 'Compact spacing (faster)', 'default': 'Default spacing', roomy: 'Roomy spacing (gentler)' };
  let mode = 'default';
  try { mode = localStorage.getItem('sbScrollPace') || 'default'; } catch (e) {}
  if (!(mode in modes)) mode = 'default';
  function apply() { document.documentElement.setAttribute('data-scroll-pace', mode); }
  apply();
  const sel = document.createElement('select');
  sel.id = 'scrollPace';
  sel.title = 'Page spacing: changes how much content each native scroll step crosses. It does not capture the mouse wheel.';
  sel.setAttribute('aria-label', 'Page spacing');
  sel.style.cssText = 'background:#22304f;color:var(--text);border:1px solid var(--line);border-radius:8px;padding:7px 8px;font:inherit;';
  Object.keys(modes).forEach(v => {
    const o = document.createElement('option'); o.value = v; o.textContent = modes[v]; sel.appendChild(o);
  });
  sel.value = mode;
  sel.addEventListener('change', () => {
    mode = sel.value in modes ? sel.value : 'default';
    try { localStorage.setItem('sbScrollPace', mode); } catch (e) {}
    apply();
  });
  const header = document.querySelector('header');
  if (header) header.insertBefore(sel, document.getElementById('refreshBtn') || null);
})();
load(null, {reset:true});
loadSeo();
setInterval(() => { if (document.visibilityState === 'visible' && !userIsBusy()) load(); }, 60000);"""


def _replace_once(html: str, old: str, new: str) -> str:
    if html.count(old) != 1:
        raise RuntimeError("dashboard_ui patch anchor missing or not unique")
    return html.replace(old, new, 1)


_EMPTY_UI_REPLACEMENTS = [
    (
        '<div class="sub">20-agent team + overseer &middot; one perpetual loop &middot; Lead Vault</div>',
        '<div class="sub">The LSF Department: 20 empty positions &middot; no agents run &middot; no reports written</div>',
    ),
    (
        '<button id="runBtn">Run loop now</button>',
        '<button id="runBtn" disabled title="No agent runs while all 20 LSF positions are empty">Loop paused</button>',
    ),
    (
        '<h2>Latest loop cycles <span class="tag">Marketing → Promotions → Leads → Sales → Acquisitions → Second Brain</span></h2>',
        '<h2>LSF loop <span class="tag">Paused: all 20 positions are empty. No agent runs.</span></h2>',
    ),
    (
        '<h2 style="margin-top:14px">Recent agent tasks</h2>',
        '<h2 style="margin-top:14px">Recent agent tasks <span class="tag">None: no agent exists</span></h2>',
    ),
    (
        '<h2>Reports <span class="tag">By department, then totals. Goal: sales. No sale = FAILED productivity.</span></h2>',
        '<h2>Reports <span class="tag">No reports: all 20 LSF positions are empty and the overseer is not built.</span></h2>',
    ),
    (
        '<h2>Promotions public content <span class="tag">Ready to publish: Facebook, Instagram, TikTok, X, YouTube, LinkedIn and author/publisher forums</span></h2>',
        '<h2>Promotions public content <span class="tag">Empty: no Promotions agent runs</span></h2>',
    ),
    (
        "  document.getElementById('status').textContent = d.running ? 'Loop is running now...' : (d.scheduler_running ? 'Scheduler on' : 'Scheduler off');\n  document.getElementById('runBtn').disabled = !!d.running;",
        "  document.getElementById('status').textContent = 'All 20 LSF positions are empty. No agent runs.';\n  document.getElementById('runBtn').disabled = true;",
    ),
    (
        "    card('Team size', d.team_size, 'gold'),",
        "    card('Empty positions', (d.positions || {}).empty != null ? d.positions.empty : d.team_size, 'gold'),\n    card('Filled positions', (d.positions || {}).filled || 0, ''),",
    ),
    (
        "    card('AI model', d.llm_configured ? (d.llm_provider === 'groq' ? 'Groq on' : (d.llm_provider === 'claude' ? 'Claude on' : 'AI on')) : 'rules only', d.llm_configured ? 'green' : ''),",
        "    card('LSF status', 'Empty - no agents', ''),",
    ),
    (
        "  document.getElementById('teamTag').textContent = agentCount + ' agents' + (hasOverseer ? ' + overseer' : '');",
        "  document.getElementById('teamTag').textContent = agentCount + ' open positions · 0 filled' + (hasOverseer ? ' · overseer empty' : '');",
    ),
    (
        "    '<table>' + teams[t].map(a => '<tr><td><b>' + esc(a.name) + '</b><div class=\"muted small\">' + esc(a.title) + '</div></td><td>' + pill(a.id) + (a.reports_to ? '<div class=\"muted small\">reports to ' + esc(a.reports_to) + '</div>' : '') + '</td></tr>').join('') + '</table></div>'",
        "    '<table>' + teams[t].map(a => '<tr><td><b>' + esc(a.title || 'Open position') + '</b><div class=\"muted small\">' + esc(a.name || 'Open position') + '</div></td><td>' + pill('EMPTY', 'pending') + (a.reports_to ? '<div class=\"muted small\">reports to ' + esc(a.reports_to) + '</div>' : '') + '</td></tr>').join('') + '</table></div>'",
    ),
    (
        "  ).join('') || '<div class=\"muted\">No agents seeded yet.</div>';",
        "  ).join('') || '<div class=\"muted\">No positions seeded yet.</div>';",
    ),
    (
        "  document.getElementById('publicContent').innerHTML = (d.latest_public_content || []).map(contentHtml).join('') || '<div class=\"muted\">No public content yet. Promotions writes posts, video scripts, poster briefs, forum posts and engagement replies in each cycle.</div>';",
        "  document.getElementById('publicContent').innerHTML = (d.latest_public_content || []).map(contentHtml).join('') || '<div class=\"muted\">No public content. Promotions is empty; no agent writes posts.</div>';",
    ),
    (
        "  if (!items.length) { el.innerHTML = '<div class=\"muted\">No sales outreach draft yet. Sales creates a draft after a lead moves into sales.</div>'; return; }",
        "  if (!items.length) { el.innerHTML = '<div class=\"muted\">No sales outreach. Sales is empty; no draft is created automatically.</div>'; return; }",
    ),
]


def build_html(html: str) -> str:
    html = _replace_once(html, "</style>", _CSS_INSERT + "</style>")
    html = _replace_once(html, _OLD_LOAD, _NEW_LOAD)
    html = _replace_once(html, _OLD_RENDER_TAIL, _NEW_RENDER_TAIL)
    html = _replace_once(html, _OLD_BOOT, _NEW_BOOT)
    for old, new in _EMPTY_UI_REPLACEMENTS:
        html = _replace_once(html, old, new)
    return html


def apply() -> None:
    if getattr(_dashboard, "_ui_patched", False):
        return
    _dashboard.DASHBOARD_HTML = build_html(_dashboard.DASHBOARD_HTML)
    _dashboard._ui_patched = True
