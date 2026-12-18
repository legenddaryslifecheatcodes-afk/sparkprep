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
  #seoSection h2 { flex-wrap:wrap; }
  .pill.pending { background:#5b3b12; color:#fde68a; }
  .seoform { display:grid; gap:10px; max-width:820px; }
  .seoform label { display:block; font-weight:600; margin-bottom:4px; }
  .seoform input[type=text], .seoform input[type=password], .seoform input[type=file] { width:100%; max-width:560px; background:#0f1629; color:var(--text); border:1px solid var(--line); border-radius:8px; padding:8px; font:inherit; }
  .seoform input[type=file] { padding:6px 8px; }
  .seoform input[type=file]::file-selector-button { background:var(--gold); color:#1a1300; border:0; border-radius:6px; padding:7px 10px; font-weight:700; margin-right:10px; cursor:pointer; }
  .seoform .hint { color:var(--muted); font-size:12px; margin-top:3px; }
  .seoactions { display:flex; gap:8px; flex-wrap:wrap; margin-top:4px; }
  .seoStatus { margin:4px 0 12px; font-size:13px; }
  .seoResult { margin-top:10px; font-size:13px; }
  .verdict { font-weight:800; font-size:15px; padding:8px 12px; border-radius:8px; margin:6px 0 10px; }
  .verdict.fail { background:#4c1d1d; color:#fecaca; border:1px solid #7f1d1d; }
  .verdict.win { background:#123a24; color:#bbf7d0; border:1px solid #166534; }
  .dept { border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin:10px 0; background:#0f1629; }
  .dept h4 { margin:0 0 6px; font-size:14px; color:var(--gold); }
  .dept h5 { margin:10px 0 4px; font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }
  .overseer { border:1px solid #3b4a73; border-radius:8px; padding:10px 12px; margin:10px 0; background:#101a33; }
  .overseer h5 { margin:10px 0 4px; font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }
  .outreach-item input[type=text], .outreach-item textarea { width:100%; background:#0f1629; color:var(--text); border:1px solid var(--line); border-radius:8px; padding:8px; font:inherit; margin:4px 0 8px; }
  .outreach-item textarea { resize:vertical; }
  .socialbox { border:1px solid var(--line); border-radius:8px; padding:10px 12px; background:#0f1629; margin:8px 0; }
  .socialbox h4 { margin:0 0 6px; font-size:14px; color:var(--gold); }
  .socialbox input[type=text], .socialbox input[type=password], .socialbox input[type=date], .socialbox input[type=number], .socialbox textarea, .socialbox select { width:100%; background:#0f1629; color:var(--text); border:1px solid var(--line); border-radius:8px; padding:8px; font:inherit; margin:4px 0 8px; }
  .socialbox label { display:block; font-weight:600; font-size:12px; }
  .socialbox .row { display:flex; gap:12px; flex-wrap:wrap; align-items:center; }
  .socialbox .row > label { display:flex; gap:6px; align-items:center; font-weight:600; }
  @media (max-width:600px) {
    .seoactions button { min-height:40px; flex:1 1 auto; }
    .seoform input[type=text], .seoform input[type=password] { font-size:16px; }
  }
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

  <section id="seoSection" style="display:none">
    <h2>SEO connections <span class="tag">Owner only &middot; read-only Google Search Console and Bing Webmaster</span></h2>
    <div id="seoStatus" class="seoStatus muted">Loading...</div>
    <div class="seoform">
      <div>
        <label for="seoGscFile">Google service-account JSON file</label>
        <input id="seoGscFile" type="file" accept=".json,application/json">
        <div class="hint">Upload the JSON key. It stays on the server and is never shown again. Add the service-account email as a Restricted user in Search Console.</div>
        <div id="seoGscFileNote" class="hint"></div>
      </div>
      <div>
        <label for="seoGscSite">Search Console property</label>
        <input id="seoGscSite" type="text" placeholder="sc-domain:sparkprep.legenddary.com">
        <div class="hint">Use the exact property. Leave blank to let the tool try the domain property, then the URL prefix.</div>
      </div>
      <div>
        <label for="seoBingKey">Bing Webmaster API key</label>
        <input id="seoBingKey" type="password" autocomplete="new-password" placeholder="Paste the key here">
        <div class="hint">The saved key is hidden. Leave this blank to keep the saved key.</div>
      </div>
      <div>
        <label for="seoBingSite">Bing site URL</label>
        <input id="seoBingSite" type="text" placeholder="https://sparkprep.legenddary.com/">
      </div>
      <div class="seoactions">
        <button id="seoTestBtn" class="alt" type="button">Test connections</button>
        <button id="seoSaveBtn" type="button">Save</button>
        <button id="seoClearBtn" class="alt" type="button">Remove saved settings</button>
      </div>
      <div class="hint">Remove saved settings deletes the saved Google JSON, Bing key and site URLs from this page. Server defaults apply again.</div>
      <div id="seoMsg" class="msg"></div>
      <div id="seoResult" class="seoResult"></div>
    </div>
  </section>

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
    <h2>Reports <span class="tag">By department, then totals. Goal: sales. No sale = FAILED productivity.</span></h2>
    <div id="reports"></div>
  </section>

  <section id="outreachSection">
    <h2>Sales outreach <span class="tag">Human review: edit the email, then click Send. Nothing sends automatically.</span></h2>
    <div id="outreach"><div class="muted">Loading...</div></div>
  </section>

  <section id="publicSection">
    <h2>Promotions public content <span class="tag">Ready to publish: Facebook, Instagram, TikTok, X, YouTube, LinkedIn and author/publisher forums</span></h2>
    <div id="publicContent"></div>
  </section>

  <section id="socialSection">
    <h2>LSF Social <span class="tag">Legenddary Spark Force has its own social media presence. Brand-safe or meeting-approved posts publish without per-post sign-off.</span></h2>
    <div id="socialSummary" class="muted">Loading...</div>
    <div id="socialMsg" class="msg"></div>
    <details class="socialbox" open><summary>Post to Facebook, Instagram, TikTok, X, YouTube &amp; LinkedIn without developer apps (Upload-Post)</summary>
      <div class="body">
        <div id="upStatus" class="small" style="margin-bottom:8px">Loading...</div>
        <ol class="small" style="margin:4px 0 8px 18px;padding:0;line-height:1.7">
          <li>Open <a href="https://app.upload-post.com/login" target="_blank" rel="noopener">app.upload-post.com/login</a>. Enter <b>owner@legenddary.com</b> and click <b>Send magic link</b>.</li>
          <li>Open your Zoho mail at <a href="https://mail.zoho.com" target="_blank" rel="noopener">mail.zoho.com</a> and click the Upload-Post sign-in link. The free plan needs no card.</li>
          <li>In Upload-Post, open <a href="https://app.upload-post.com/api-keys" target="_blank" rel="noopener">API Keys</a>, click <b>Generate New API Key</b>, and copy the key.</li>
          <li>In Upload-Post, open <a href="https://app.upload-post.com/manage-users" target="_blank" rel="noopener">Manage Users</a>. Connect the accounts you signed up for: <b>Facebook</b> (choose the <b>Legenddary SparkPrep</b> Page), <b>Instagram</b> (Business or Creator account), <b>TikTok</b>, <b>X</b>, <b>YouTube</b> and <b>LinkedIn</b> (pin the SparkPrep Page). Connect only the accounts you have.</li>
          <li>Paste the key below and click <b>Save &amp; check</b>. SparkPrep finds each connected account automatically.</li>
        </ol>
        <label for="upApiKey">Upload-Post API key (hidden after save)</label>
        <input id="upApiKey" type="password" autocomplete="new-password" placeholder="Paste once; leave blank to keep saved">
        <div class="seoactions">
          <button type="button" id="upSaveBtn">Save &amp; check</button>
          <button type="button" class="alt" id="upRefreshBtn">Refresh connection</button>
          <button type="button" class="alt" id="upDisconnectBtn">Disconnect</button>
        </div>
        <div id="upMsg" class="msg"></div>
        <div class="hint muted small">Upload-Post has its own approved apps, so you skip Meta and other developer forms. The free plan gives 10 posts a month across all connected platforms and does not include TikTok posting; TikTok posting needs a paid plan. Text posts go to Facebook, X and LinkedIn. Photo posts go to Facebook, Instagram, TikTok, X and LinkedIn. Video posts go to all six channels, including YouTube. SparkPrep stores the key encrypted and never shows it again. After you connect accounts in Upload-Post, click Refresh connection here.</div>
      </div>
    </details>
    <details class="socialbox"><summary>Direct Facebook &amp; Instagram connection (inside SparkPrep, needs a Meta developer app)</summary>
      <div class="body">
        <div id="metaStatus" class="small" style="margin-bottom:8px">Loading...</div>
        <div class="row">
          <div style="flex:1;min-width:220px"><label for="metaAppId">Meta App ID</label><input id="metaAppId" type="text" placeholder="Numbers from Meta App Settings &gt; Basic"></div>
          <div style="flex:1;min-width:220px"><label for="metaAppSecret">Meta App Secret (hidden after save)</label><input id="metaAppSecret" type="password" autocomplete="new-password" placeholder="Paste once; leave blank to keep saved"></div>
        </div>
        <label>Callback URL (copy this into Meta &rarr; Facebook Login &rarr; Settings &rarr; Valid OAuth Redirect URIs)</label>
        <code id="metaRedirectUri" style="display:block;background:#0f1629;border:1px solid var(--line);border-radius:8px;padding:8px;word-break:break-all;font-size:12px"></code>
        <div class="hint muted small">This exact address must match Meta by one character, including https:// and the path.</div>
        <div class="seoactions">
          <button type="button" id="metaSaveBtn">Save Meta app</button>
          <button type="button" id="metaConnectBtn">Connect Facebook &amp; Instagram</button>
          <button type="button" class="alt" id="metaDisconnectBtn">Disconnect</button>
        </div>
        <div id="metaMsg" class="msg"></div>
        <div class="hint muted small">After Connect, a Meta window opens. Log in, choose the LSF Facebook Page, allow the listed permissions, and finish. Close that tab, click Refresh here, and LSF posts directly to the Page and its linked Instagram Business account. No Postiz or Ayrshare account is needed for Facebook or Instagram. Tokens are stored encrypted and are never shown again.</div>
      </div>
    </details>
    <details class="socialbox"><summary>Other channels, webhook and auto-post settings (owner)</summary>
      <div class="body">
        <div class="row">
          <label><input type="checkbox" id="socialEnabled"> LSF social posting on</label>
          <label><input type="checkbox" id="socialAuto"> Auto-post brand-safe and meeting-approved content</label>
        </div>
        <label for="socialWebhook">Webhook address from your posting tool</label>
        <input id="socialWebhook" type="text" placeholder="https://... (copy this from your posting tool)">
        <div class="hint muted small"><b>Where does this come from?</b> A social posting tool gives you this address after you connect your LSF accounts there. For example: Postiz, Ayrshare, or a Make/Zapier webhook. SparkPrep cannot create this address for you.</div>
        <label for="socialToken">Tool password or token (optional — only if your posting tool shows one)</label>
        <input id="socialToken" type="password" autocomplete="new-password" placeholder="Paste only if your tool gives you a token">
        <div class="hint muted small"><b>Where does this come from?</b> Some posting tools give you a password or "API token" together with the webhook. Paste it here. If your tool shows no token, leave this box empty. You do not make this token in SparkPrep. The saved token is hidden after you save.</div>
        <div class="hint muted small">Optional: give one channel its own webhook if a separate tool posts to that channel. Each channel webhook comes from that tool. Leave a channel blank to use the shared webhook above. Connect each account once in your posting tool. Instagram, TikTok and YouTube need an image or video URL for each post.</div>
        <div id="socialChannelFields"></div>
        <div class="row">
          <label>Max posts per cycle <input id="socialMaxCycle" type="number" min="1" max="10" style="width:80px"></label>
          <label>Max posts per day <input id="socialMaxDay" type="number" min="1" max="50" style="width:80px"></label>
        </div>
        <div class="seoactions"><button type="button" id="socialSaveBtn">Save social settings</button><button type="button" class="alt" id="socialPublishBtn">Publish ready posts now</button></div>
      </div>
    </details>
    <details class="socialbox"><summary>Meeting approvals (already approved in a meeting)</summary>
      <div class="body">
        <label for="socialApTitle">Meeting or campaign name</label>
        <input id="socialApTitle" type="text" placeholder="December free book check campaign">
        <div class="row">
          <div style="flex:1;min-width:160px"><label for="socialApDate">Meeting date</label><input id="socialApDate" type="date"></div>
          <div style="flex:1;min-width:160px"><label for="socialApChannels">Channels (comma separated; blank = auto-post channels)</label><input id="socialApChannels" type="text" placeholder="facebook, x, linkedin"></div>
        </div>
        <label for="socialApTopics">Approved topics or keywords (comma separated)</label>
        <input id="socialApTopics" type="text" placeholder="free book check, KDP rejection, IngramSpark">
        <label for="socialApText">Exact text approved in the meeting (optional)</label>
        <textarea id="socialApText" rows="3"></textarea>
        <div class="seoactions"><button type="button" id="socialApAddBtn">Record meeting approval</button></div>
        <div id="socialApprovals"></div>
      </div>
    </details>
    <div id="socialPromotions"></div>
    <h3 style="font-size:14px;margin:14px 0 6px">Social post log</h3>
    <div id="socialPosts"></div>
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
    card('Won leads', ((leads.by_status || {}).won || 0), ((leads.by_status || {}).won ? 'green' : '')),
    card('Sales emails sent', ((m.outreach || {}).sent || 0), ((m.outreach || {}).sent ? 'green' : '')),
    card('Sales emails drafted', ((m.outreach || {}).drafted || 0), ''),
    card('Free checks', (m.free_checks || {}).total || 0, ''),
    card('Page views today', (m.traffic || {}).todays_pageviews || 0, ''),
    card('AI model', d.llm_configured ? (d.llm_provider === 'groq' ? 'Groq on' : (d.llm_provider === 'claude' ? 'Claude on' : 'AI on')) : 'rules only', d.llm_configured ? 'green' : ''),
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
    (c.stats && c.stats.tasks ? '<div class="muted small">tasks ' + esc(c.stats.tasks_done) + '/' + esc(c.stats.tasks) + ', findings ' + esc(c.stats.findings || 0) + ', public content ' + esc(c.stats.public_content || 0) + ', strategies ' + esc(c.stats.strategies || 0) + ', handoffs ' + esc(c.stats.handoffs || 0) + ', outreach drafts ' + esc(c.stats.outreach_drafted || 0) + ', sales $' + esc(Number(c.stats.sales_revenue || 0).toFixed(2)) + ', AI calls ' + esc(c.stats.llm_calls || 0) + '</div>' : '') +
    '</div>'
  ).join('') || '<div class="muted">No loop cycle has run yet.</div>';

  document.getElementById('tasks').innerHTML = '<table><tr><th>Agent</th><th>Stage</th><th>Status</th><th>Summary</th></tr>' +
    (d.recent_tasks || []).slice(0, 12).map(t =>
      '<tr><td>' + esc(t.agent_name) + '</td><td>' + esc(t.stage) + '</td><td>' + pill(t.status, t.status === 'done' ? 'ok' : 'fail') +
      (t.engine && t.engine !== 'rules' ? ' ' + pill(t.engine === 'groq' ? 'Groq' : (t.engine === 'claude' ? 'Claude' : t.engine)) : '') + '</td><td class="small">' + esc(t.summary || t.error || '') + '</td></tr>'
    ).join('') + '</table>';

  document.getElementById('reports').innerHTML = (d.latest_reports || []).map((r, i) => repHtml(r, i)).join('') || '<div class="muted">No reports yet.</div>';
  document.getElementById('publicContent').innerHTML = (d.latest_public_content || []).map(contentHtml).join('') || '<div class="muted">No public content yet. Promotions writes posts, video scripts, poster briefs, forum posts and engagement replies in each cycle.</div>';
  loadOutreach();
  loadSocial();
}

function contentHtml(c) {
  const tags = (c.hashtags || []).map(h => pill(h)).join(' ');
  return '<details><summary>' + pill(c.channel || '?') + ' ' + pill(c.format || 'post') + ' ' + esc(c.title || '') +
    (c.when ? ' <span class="muted small">' + esc(c.when) + '</span>' : '') + '</summary><div class="body">' +
    (c.hook ? '<div><b>Hook:</b> ' + esc(c.hook) + '</div>' : '') +
    '<div><b>Copy:</b><div style="white-space:pre-wrap">' + esc(c.body || '') + '</div></div>' +
    (c.asset ? '<div><b>Visual / shot list:</b> ' + esc(c.asset) + '</div>' : '') +
    (c.cta ? '<div><b>CTA:</b> ' + esc(c.cta) + '</div>' : '') +
    (c.engagement ? '<div><b>Engagement:</b> ' + esc(c.engagement) + '</div>' : '') +
    (tags ? '<div><b>Hashtags:</b> ' + tags + '</div>' : '') +
    '<div class="muted small">' + esc(c.status || 'draft_ready') + ' · ' + esc(c.agent_id || '') + '</div>' +
    '</div></details>';
}

function card(k, v, cls) { return '<div class="card"><div class="k">' + esc(k) + '</div><div class="v ' + (cls || '') + '">' + esc(v) + '</div></div>'; }

function deptHtml(key, d) {
  let h = '<div class="dept"><h4>' + esc(d.label || key) + ' <span class="muted small">(' + (d.agents || []).length + ' agent(s))</span></h4>';
  h += '<h5>What each agent did</h5>' + ((d.agents || []).length ? '<ul>' + d.agents.map(a =>
    '<li><b>' + esc(a.name || a.agent_id || '?') + '</b> ' + pill(a.status || '', a.status === 'done' ? 'ok' : 'fail') +
    (a.engine && a.engine !== 'rules' ? ' ' + pill(a.engine === 'groq' ? 'Groq' : a.engine) : '') +
    '<div class="small">' + esc(a.summary || '') + '</div>' +
    (a.error ? '<div class="small" style="color:var(--red)">Error: ' + esc(a.error) + '</div>' : '') + '</li>').join('') + '</ul>' : '<div class="muted small">No agent task.</div>');
  h += '<h5>Findings (' + (d.findings || []).length + ')</h5>' + ((d.findings || []).length ? '<ul>' + d.findings.map(f =>
    '<li><b>' + esc(f.title || '') + '</b> <span class="muted small">(' + esc(f.agent_id || '') + (f.confidence != null ? ', confidence ' + esc(f.confidence) : '') + ')</span><div class="small">' + esc(f.detail || '') + '</div></li>').join('') + '</ul>' : '<div class="muted small">None.</div>');
  h += '<h5>Recommendations (' + (d.recommendations || []).length + ')</h5>' + ((d.recommendations || []).length ? '<ul>' + d.recommendations.map(x =>
    '<li>' + pill('P' + esc(x.priority || 3), 'ok') + ' <b>' + esc(x.title || '') + '</b> <span class="muted small">(' + esc(x.agent_id || '') + ')</span><div class="small">' + esc(x.detail || '') + '</div></li>').join('') + '</ul>' : '<div class="muted small">None.</div>');
  h += '<h5>Strategies (' + (d.strategies || []).length + ')</h5>' + ((d.strategies || []).length ? d.strategies.map(x =>
    '<div style="margin-bottom:8px"><b>' + esc(x.title || '') + '</b> <span class="muted small">(' + esc(x.agent_id || '') + ')</span><div class="small" style="white-space:pre-wrap">' + esc(x.body || '') + '</div></div>').join('') : '<div class="muted small">None.</div>');
  h += '<h5>Handoffs (' + (d.handoffs || []).length + ')</h5>' + ((d.handoffs || []).length ? '<ul>' + d.handoffs.map(x =>
    '<li><b>to ' + esc(x.to_team || '') + ':</b> ' + esc(x.summary || '') + '</li>').join('') + '</ul>' : '<div class="muted small">None.</div>');
  if ((d.public_content || []).length) {
    h += '<h5>Ready-to-publish public content (' + d.public_content.length + ')</h5><ul>' + d.public_content.map(x =>
      '<li>' + pill(x.channel || '') + ' ' + pill(x.format || '') + ' ' + esc(x.title || '') + (x.when ? ' <span class="muted small">' + esc(x.when) + '</span>' : '') + '</li>').join('') + '</ul>';
  }
  return h + '</div>';
}

function totalsHtml(t, so) {
  if (!t) return '';
  const l = t.leads || {}, r = t.revenue || {}, o = t.outreach || {}, tasks = t.tasks || {}, sc = t.social || {};
  const rows = [
    ['Agent tasks', esc(tasks.done || 0) + ' done / ' + esc(tasks.failed || 0) + ' failed / ' + esc(tasks.total || 0) + ' total'],
    ['Findings', esc(t.findings || 0)],
    ['Recommendations', esc(t.recommendations || 0)],
    ['Strategies', esc(t.strategies || 0)],
    ['Handoffs', esc(t.handoffs || 0)],
    ['Ready public content', esc(t.public_content || 0)],
    ['Leads', esc(l.total || 0) + ' total: hot ' + esc(l.hot || 0) + ', warm ' + esc(l.warm || 0) + ', cold ' + esc(l.cold || 0) + ', nurture ' + esc(l.nurture || 0) + ', unclassified ' + esc(l.unclassified || 0) + '; vault ' + esc(l.vault || 0)],
    ['Lead statuses', Object.keys(l.by_status || {}).map(k => esc(k) + ' ' + esc(l.by_status[k])).join(', ') || 'none'],
    ['Paid revenue', money(r.total_dollars) + ' from ' + esc(r.paid_count || 0) + ' payment(s)'],
    ['Sales emails', esc(o.drafted || 0) + ' drafted / ' + esc(o.sent || 0) + ' sent / ' + esc(o.failed || 0) + ' failed'],
    ['LSF social posts', esc(sc.published || 0) + ' published / ' + esc(sc.needs_approval || 0) + ' need approval / ' + esc(sc.failed || 0) + ' failed' + (sc.configured ? '' : ' / publisher not connected')],
  ];
  if (so) rows.push(['Sales outcome', esc(so.label || '') + ' - ' + esc(so.summary || '')]);
  return '<h5>Totals (all departments)</h5><table>' + rows.map(x => '<tr><th>' + esc(x[0]) + '</th><td>' + x[1] + '</td></tr>').join('') + '</table>';
}

function repHtml(r, idx) {
  const b = r.body || {};
  const kind = r.kind === 'oversight' ? 'Second Brain' : r.kind === 'brain_daily' ? 'Second Brain daily' : r.kind;
  const so = b.sales_outcome || null;
  let bodyHtml = '';
  if (so) bodyHtml += '<div class="verdict ' + (so.sale_made ? 'win' : 'fail') + '">' + esc(so.label || '') + '</div>';
  bodyHtml += '<div>' + esc(b.summary || '') + '</div>';
  if (b.overseer) {
    const ov = b.overseer;
    bodyHtml += '<div class="overseer"><div><b>' + esc(ov.role || 'Read-only overseer') + '</b></div>' +
      '<div class="small">' + esc(ov.observer_note || '') + '</div>';
    if ((ov.errors_and_concerns || []).length) {
      bodyHtml += '<h5>Viewpoint: errors, concerns and wrongdoing signals</h5><ul>' + ov.errors_and_concerns.map(x =>
        '<li>' + pill(x.kind || 'concern', x.kind === 'error' || x.kind === 'failure' ? 'fail' : 'pending') + ' <b>' + esc(x.title || '') + '</b><div class="small">' + esc(x.detail || '') + '</div></li>').join('') + '</ul>';
    }
    if ((ov.recommended_recourse || []).length) {
      bodyHtml += '<h5>Recommended recourse</h5><ul>' + ov.recommended_recourse.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>';
    }
    bodyHtml += '</div>';
  }
  if (b.departments) {
    bodyHtml += '<h5>By department</h5>';
    ['marketing', 'promotions', 'leads', 'sales', 'acquisitions'].forEach(k => {
      if (b.departments[k]) bodyHtml += deptHtml(k, b.departments[k]);
    });
  }
  if (b.totals) bodyHtml += totalsHtml(b.totals, so);
  if (b.what_failed) bodyHtml += '<b>What failed</b>' + list(b.what_failed);
  if (b.what_worked) bodyHtml += '<b>What worked</b>' + list(b.what_worked);
  if (b.weaknesses) bodyHtml += '<b>Weaknesses</b>' + list(b.weaknesses);
  if (b.needs_attention) bodyHtml += '<b>Needs more attention</b>' + list(b.needs_attention);
  if (b.feedback_to_marketing) bodyHtml += '<b>Feedback to Marketing</b><div>' + esc(b.feedback_to_marketing) + '</div>';
  if (!b.departments && b.department_status) {
    const ds = b.department_status || {};
    bodyHtml += '<b>Department status</b><ul>' + Object.keys(ds).map(k => '<li><b>' + esc(k) + ':</b> ' + esc(ds[k]) + '</li>').join('') + '</ul>';
  }
  if (b.risks) bodyHtml += '<b>Risks</b>' + list(b.risks);
  if (b.actions) bodyHtml += '<b>Actions</b>' + list(b.actions);
  return '<details' + (idx === 0 ? ' open' : '') + '><summary>' + pill(kind) + ' ' + esc(r.title || '') + ' <span class="muted small">' + esc((r.created_at || '').replace('T', ' ').slice(0, 16)) + '</span></summary><div class="body">' + bodyHtml + '</div></details>';
}

async function loadOutreach() {
  const el = document.getElementById('outreach');
  const r = await api('/outreach');
  if (!r.ok) { el.innerHTML = '<div class="muted">No access to sales outreach.</div>'; return; }
  const d = await r.json();
  const items = d.outreach || [];
  if (!items.length) { el.innerHTML = '<div class="muted">No sales outreach draft yet. Sales creates a draft after a lead moves into sales.</div>'; return; }
  el.innerHTML = items.map(o => {
    const sent = o.status === 'sent';
    return '<details class="outreach-item"' + (o.status === 'draft' ? ' open' : '') + '><summary>' +
      pill(o.status || 'draft', sent ? 'ok' : (o.status === 'failed' ? 'fail' : 'pending')) + ' ' +
      '<b>' + esc(o.email || '') + '</b> <span class="muted small">' + esc(o.lead_name || o.name || '') +
      (o.score != null ? ' &middot; score ' + esc(o.score) : '') + (o.bucket ? ' &middot; ' + pill(o.bucket, o.bucket) : '') +
      (o.lead_status ? ' &middot; lead ' + pill(o.lead_status) : '') + '</span></summary><div class="body">' +
      '<div class="muted small">Interest: ' + esc(o.interest || 'not recorded') + '</div>' +
      '<label class="small"><b>Subject</b></label><input class="outreach-subject" type="text" value="' + esc(o.subject || '') + '"' + (sent ? ' disabled' : '') + '>' +
      '<label class="small"><b>Email body (human review before send)</b></label><textarea class="outreach-body" rows="12"' + (sent ? ' disabled' : '') + '>' + esc(o.body || '') + '</textarea>' +
      (o.error ? '<div class="msg">Last send error: ' + esc(o.error) + '</div>' : '') +
      '<div class="seoactions">' +
      (!sent ? '<button type="button" data-act="send" data-id="' + esc(o.id) + '">Send email</button>' : '') +
      (o.lead_id && o.lead_status !== 'won' && o.lead_status !== 'lost' ? '<button type="button" class="alt" data-act="contacted" data-lead="' + esc(o.lead_id) + '">Log contacted</button>' : '') +
      (o.lead_id && o.lead_status !== 'won' ? '<button type="button" class="alt" data-act="won" data-lead="' + esc(o.lead_id) + '">Mark won</button>' : '') +
      (o.lead_id && o.lead_status !== 'lost' ? '<button type="button" class="alt" data-act="lost" data-lead="' + esc(o.lead_id) + '">Mark lost</button>' : '') +
      '</div><div class="muted small">' + esc(o.sent_at ? 'Sent ' + o.sent_at : ('Draft created ' + (o.created_at || ''))) + '</div></div></details>';
  }).join('');
}

document.getElementById('outreach').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const act = btn.dataset.act;
  const item = btn.closest('.outreach-item');
  try {
    if (act === 'send') {
      const subject = (item.querySelector('.outreach-subject').value || '').trim();
      const body = (item.querySelector('.outreach-body').value || '').trim();
      if (!subject || !body) { alert('Subject and body are required.'); return; }
      const who = (item.querySelector('summary b') || {}).textContent || 'this lead';
      if (!confirm('Send this email to ' + who + '?')) return;
      btn.disabled = true;
      const r = await api('/outreach/' + encodeURIComponent(btn.dataset.id) + '/send', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({subject: subject, body: body})});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { alert(d.detail || 'Email send failed.'); btn.disabled = false; return; }
    } else {
      const r = await api('/leads/' + encodeURIComponent(btn.dataset.lead) + '/status', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({status: act})});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { alert(d.detail || 'Could not update lead.'); return; }
    }
    await load();
  } catch (err) {
    alert('Request failed: ' + err);
  }
});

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

let socialState = null;

function promoPostFor(item, channel) {
  return (item.posts || {})[channel] || null;
}

function refreshPromoButton(itemId) {
  const item = ((socialState || {}).promotions || []).find(x => x.id === itemId);
  if (!item) return;
  const sel = document.querySelector('select[data-promo-channel="' + itemId + '"]');
  const btn = document.querySelector('button[data-promo-publish="' + itemId + '"]');
  const media = document.querySelector('input[data-promo-media="' + itemId + '"]');
  if (!sel || !btn) return;
  const ch = sel.value;
  const post = promoPostFor(item, ch);
  btn.disabled = !!(post && post.status === 'published');
  btn.textContent = post && post.status === 'published' ? 'Published to ' + ch : (item.approved ? 'Publish to ' + ch : 'Approve & publish to ' + ch);
  if (media && post && post.media_url) media.value = post.media_url;
}

function renderPromotions(d) {
  const el = document.getElementById('socialPromotions');
  const items = d.promotions || [];
  const channels = d.channels || (d.settings || {}).channels || [];
  if (!items.length) { el.innerHTML = '<div class="muted small">No Promotions items in the latest cycle yet.</div>'; return; }
  el.innerHTML = '<h3 style="font-size:14px;margin:14px 0 6px">Promotions items - publish approved work</h3>' +
    '<div class="muted small" style="margin-bottom:8px">Brand-approved or meeting-approved items need no extra sign-off. Other items say <b>Approve &amp; publish</b>; that click is your approval. Instagram, TikTok and YouTube need an image or video URL.</div>' +
    items.map(it => {
      const defChannel = it.channel === 'multi-channel' ? 'facebook' : (it.channel || 'facebook');
      const postRows = Object.keys(it.posts || {}).map(ch => {
        const p = it.posts[ch];
        return socialStatusPill(p.status) + ' ' + pill(ch) + (p.error ? ' <span class="small">' + esc(p.error) + '</span>' : '') + (p.permalink ? ' <a href="' + esc(p.permalink) + '" target="_blank" rel="noopener">Open</a>' : '');
      }).join(' ');
      const selectedPost = (it.posts || {})[defChannel] || null;
      const btnDisabled = selectedPost && selectedPost.status === 'published';
      const btnLabel = selectedPost && selectedPost.status === 'published' ? 'Published to ' + defChannel : (it.approved ? 'Publish to ' + defChannel : 'Approve & publish to ' + defChannel);
      const opts = channels.map(ch => '<option value="' + esc(ch.key) + '"' + (ch.key === defChannel ? ' selected' : '') + '>' + esc(ch.label) + (ch.needs_media ? ' (needs image/video URL)' : '') + (ch.connected ? ' - connected' : ' - not connected') + '</option>').join('');
      return '<details class="socialbox" data-promo-id="' + esc(it.id) + '"><summary>' +
        pill(it.channel === 'multi-channel' ? 'multi-channel' : (it.channel || '')) + ' ' + pill(it.format || 'post') + ' <b>' + esc(it.title || '') + '</b> ' +
        (it.approved ? pill(it.approved_by === 'meeting_approval' ? 'meeting approved' : 'brand approved', 'ok') : pill('needs approval', 'pending')) +
        (postRows ? ' ' + postRows : '') + '</summary>' +
        '<div class="small muted">' + esc(it.approval_reason || '') + '</div>' +
        '<div class="small" style="white-space:pre-wrap;margin:8px 0">' + esc((it.body || '').slice(0, 1200)) + '</div>' +
        (it.asset ? '<div class="small"><b>Visual / shot list:</b> ' + esc(it.asset) + '</div>' : '') +
        '<div class="row" style="margin-top:8px">' +
        '<div style="flex:1;min-width:190px"><label>Channel</label><select data-promo-channel="' + esc(it.id) + '">' + opts + '</select></div>' +
        '<div style="flex:2;min-width:220px"><label>Media URL (image or video link)</label><input type="text" data-promo-media="' + esc(it.id) + '" value="' + esc((selectedPost && selectedPost.media_url) || '') + '" placeholder="https://... (needed for Instagram, TikTok, YouTube)"></div>' +
        '</div>' +
        '<div class="seoactions"><button type="button" data-promo-publish="' + esc(it.id) + '"' + (btnDisabled ? ' disabled' : '') + '>' + esc(btnLabel) + '</button></div>' +
        '<div class="muted small" data-promo-status="' + esc(it.id) + '"></div></details>';
    }).join('');
}

function socialStatusPill(status) {
  const map = {published:'ok', failed:'fail', needs_approval:'pending', ready:'pending', not_connected:'pending', held:'pending', queued:'pending'};
  return pill(String(status || '').replace(/_/g, ' '), map[status] || '');
}

function renderMeta(d) {
  const m = d.meta || {};
  const st = document.getElementById('metaStatus');
  if (!st) return;
  st.innerHTML =
    pill(m.configured ? 'Meta app saved' : 'Meta app not set', m.configured ? 'ok' : 'pending') + ' ' +
    pill(m.page_connected ? 'Facebook Page connected' : 'Facebook Page not connected', m.page_connected ? 'ok' : 'pending') + ' ' +
    pill(m.instagram_connected ? 'Instagram connected' : 'Instagram not connected', m.instagram_connected ? 'ok' : 'pending') +
    (m.page_connected ? '<div style="margin-top:4px">Page: <b>' + esc(m.page_name || m.page_id) + '</b>' +
      (m.instagram_connected ? ' &middot; Instagram: <b>@' + esc(m.ig_username || m.ig_user_id) + '</b>' : ' &middot; No Instagram Business account linked to this Page') + '</div>' : '') +
    (m.token_error ? '<div style="color:var(--red);margin-top:4px">' + esc(m.token_error) + '</div>' : '');
  document.getElementById('metaAppId').value = m.app_id || '';
  document.getElementById('metaRedirectUri').textContent = m.redirect_uri || '';
  document.getElementById('metaConnectBtn').disabled = !m.configured;
  document.getElementById('metaDisconnectBtn').style.display = (m.page_connected || m.instagram_connected) ? '' : 'none';
}

const UP_CHANNELS = [['facebook','Facebook Page'],['instagram','Instagram'],['tiktok','TikTok'],['x','X'],['youtube','YouTube'],['linkedin','LinkedIn']];
function upAccount(u, key) {
  const accts = u.accounts || {};
  if (accts[key]) return accts[key];
  if (key === 'facebook') return {connected: !!u.facebook_connected, username: u.page_name || ''};
  if (key === 'instagram') return {connected: !!u.instagram_connected, username: u.ig_username || ''};
  return {connected: !!u[key + '_connected'], username: u[key + '_username'] || ''};
}

function renderUploadPost(d) {
  const u = d.upload_post || {};
  const st = document.getElementById('upStatus');
  if (!st) return;
  const usage = u.usage || {};
  const usageText = (usage.remaining !== undefined && usage.remaining !== null)
    ? ' &middot; Uploads left this month: <b>' + esc(usage.remaining) + '</b>' + (usage.limit ? ' of ' + esc(usage.limit) : '')
    : '';
  const connected = UP_CHANNELS.filter(([key]) => upAccount(u, key).connected);
  const missing = UP_CHANNELS.filter(([key]) => !upAccount(u, key).connected);
  st.innerHTML =
    pill(u.configured ? 'Upload-Post key saved' : 'Upload-Post not set', u.configured ? 'ok' : 'pending') + ' ' +
    UP_CHANNELS.map(([key, label]) => {
      const a = upAccount(u, key);
      return pill(label + (a.connected ? ' connected' : ' not connected'), a.connected ? 'ok' : 'pending');
    }).join(' ') +
    (u.configured ? '<div style="margin-top:4px">' +
      (u.email ? 'Account: <b>' + esc(u.email) + '</b>' : '') +
      (u.plan ? ' &middot; Plan: <b>' + esc(u.plan) + '</b>' : '') + usageText +
      '<div>' + (connected.length
        ? connected.map(([key, label]) => label + ': <b>' + esc(upAccount(u, key).username || 'connected') + '</b>').join(' &middot; ')
        : 'No channel is connected yet. Connect the accounts you signed up for in Upload-Post, then click Refresh connection.') + '</div>' +
      (connected.length && missing.length
        ? '<div class="muted">Not connected yet: ' + esc(missing.map(([, label]) => label).join(', ')) + '. Add them in Upload-Post later, then click Refresh connection.</div>'
        : '') +
      '</div>' : '') +
    (u.last_error ? '<div style="color:var(--red);margin-top:4px">' + esc(u.last_error) + '</div>' : '') +
    (u.token_error ? '<div style="color:var(--red);margin-top:4px">' + esc(u.token_error) + '</div>' : '');
  document.getElementById('upRefreshBtn').disabled = !u.api_key_set;
  document.getElementById('upDisconnectBtn').style.display = u.api_key_set ? '' : 'none';
}

function renderSocial(d) {
  socialState = d;
  renderMeta(d);
  renderUploadPost(d);
  const s = d.settings || {}, c = d.counts || {};
  const channels = d.channels || s.channels || [];
  const connectedCount = channels.filter(ch => ch.connected).length;
  document.getElementById('socialSummary').innerHTML =
    pill(s.configured ? 'Publisher connected' : 'Publisher not connected', s.configured ? 'ok' : 'pending') + ' ' +
    pill(s.auto_post ? 'Auto-post on' : 'Auto-post off', s.auto_post ? 'ok' : 'pending') + ' ' +
    pill(s.enabled ? 'LSF social on' : 'LSF social paused', s.enabled ? 'ok' : 'pending') + ' ' +
    '<span class="muted small">' + esc(connectedCount) + '/' + esc(channels.length || 7) + ' channels connected &middot; ' +
    esc(d.active_approvals || 0) + ' active meeting approval(s) &middot; ' +
    esc(c.published || 0) + ' published, ' + esc(c.needs_approval || 0) + ' need approval, ' +
    esc(c.ready || 0) + ' ready, ' + esc(c.not_connected || 0) + ' not connected, ' + esc(c.failed || 0) + ' failed</span>' +
    (!s.configured ? '<div class="small" style="color:var(--gold)">Not connected: connect your channels with Upload-Post above (Facebook, Instagram, TikTok, X, YouTube, LinkedIn), or connect Facebook &amp; Instagram directly with Meta, or add a webhook for other channels. Until then, LSF approves posts but does not send them.</div>' : '');
  document.getElementById('socialEnabled').checked = !!s.enabled;
  document.getElementById('socialAuto').checked = !!s.auto_post;
  document.getElementById('socialWebhook').value = s.webhook_url || '';
  document.getElementById('socialMaxCycle').value = s.max_per_cycle || 3;
  document.getElementById('socialMaxDay').value = s.max_per_day || 6;
  document.getElementById('socialChannelFields').innerHTML = channels.map(ch => {
    const conn = (s.channel_connections || {})[ch.key] || {};
    return '<div class="row" style="align-items:flex-end;border-top:1px solid var(--line);padding-top:6px;margin-top:6px">' +
      '<div style="flex:2;min-width:220px"><label>' + esc(ch.label) + ' webhook ' +
      (ch.connected ? (ch.direct ? pill(ch.upload_post && !ch.meta_direct ? 'Upload-Post connected' : 'direct connected', 'ok') : pill(ch.own_webhook ? 'own webhook' : 'shared webhook', 'ok')) : pill('not connected', 'pending')) + '</label>' +
      '<input type="text" data-channel-url="' + esc(ch.key) + '" value="' + esc(conn.webhook_url || '') + '" placeholder="https://... (leave blank to use shared webhook)"></div>' +
      '<div style="flex:1;min-width:160px"><label>Tool token (optional; blank keeps saved)</label>' +
      '<input type="password" data-channel-token="' + esc(ch.key) + '" autocomplete="new-password" placeholder="Only if your tool shows one"></div></div>';
  }).join('');
  document.getElementById('socialApprovals').innerHTML = ((d.approvals || []).length ? '<table><tr><th>Meeting / campaign</th><th>Date</th><th>Channels</th><th>Topics</th><th>Status</th><th></th></tr>' +
    d.approvals.map(a => '<tr><td><b>' + esc(a.title || '') + '</b>' + (a.approved_text ? '<div class="muted small">Exact text approved</div>' : '') + '</td><td>' + esc(a.meeting_date || '') + '</td><td>' + (a.channels || []).map(x => pill(x)).join('') + '</td><td class="small">' + esc((a.topics || []).join(', ') || 'exact text') + '</td><td>' + pill(a.active === false ? 'revoked' : 'active', a.active === false ? 'fail' : 'ok') + '</td><td>' + (a.active === false ? '' : '<button type="button" class="alt" data-social-act="revoke" data-id="' + esc(a.id) + '">Revoke</button>') + '</td></tr>').join('') + '</table>' : '<div class="muted small">No meeting approvals recorded yet.</div>');
  renderPromotions(d);
  const posts = d.posts || [];
  document.getElementById('socialPosts').innerHTML = posts.length ? posts.map(p =>
    '<details class="socialbox"' + (p.status === 'needs_approval' || p.status === 'failed' ? ' open' : '') + '><summary>' +
    socialStatusPill(p.status) + ' ' + pill(p.channel || '') + ' <b>' + esc(p.title || '') + '</b> ' +
    '<span class="muted small">' + esc((p.created_at || '').replace('T', ' ').slice(0, 16)) + '</span></summary>' +
    '<div class="small muted">' + esc(p.approval_reason || '') + '</div>' +
    (p.detail ? '<div class="small">' + esc(p.detail) + '</div>' : '') +
    (p.error ? '<div class="msg">Last error: ' + esc(p.error) + '</div>' : '') +
    '<div style="white-space:pre-wrap;margin:8px 0">' + esc((p.body || '').slice(0, 1200)) + '</div>' +
    (p.permalink ? '<div><a href="' + esc(p.permalink) + '" target="_blank" rel="noopener">Open published post</a></div>' : '') +
    (p.status === 'needs_approval' ? '<div class="seoactions"><button type="button" data-social-act="approve" data-id="' + esc(p.id) + '">Approve and post</button></div>' : '') +
    '<div class="muted small">' + esc(p.approved_by || 'not approved') + (p.published_at ? ' &middot; published ' + esc(p.published_at) : '') + '</div>' +
    '</details>').join('') : '<div class="muted small">No LSF social posts yet. Promotions writes posts each cycle; ready posts appear here.</div>';
}

async function postSocial(path, body, msgId) {
  const msgEl = document.getElementById(msgId || 'socialMsg');
  const r = await api('/social' + path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body || {})});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) { if (msgEl) msgEl.textContent = d.detail || ('Social request failed (' + r.status + ')'); return null; }
  if (msgEl) msgEl.textContent = 'Saved.';
  renderSocial(d);
  return d;
}

async function loadSocial() {
  const r = await api('/social');
  if (!r.ok) { document.getElementById('socialSummary').innerHTML = '<span class="muted">No access to LSF social.</span>'; return; }
  const d = await r.json();
  renderSocial(d);
}

document.getElementById('upSaveBtn').addEventListener('click', async () => {
  const msg = document.getElementById('upMsg');
  const btn = document.getElementById('upSaveBtn');
  const key = (document.getElementById('upApiKey').value || '').trim();
  if (!key) { msg.textContent = 'Paste your Upload-Post API key first.'; return; }
  btn.disabled = true;
  msg.textContent = 'Checking the key and finding your Page...';
  try {
    const d = await postSocial('/uploadpost/config', {api_key: key}, 'upMsg');
    if (d) {
      document.getElementById('upApiKey').value = '';
      const u = d.upload_post || {};
      const names = UP_CHANNELS.filter(([k]) => upAccount(u, k).connected).map(([, label]) => label);
      msg.textContent = 'Saved. ' + (names.length ? 'Connected: ' + names.join(', ') + '.' : 'No channel is connected yet. Connect them in Upload-Post, then click Refresh connection.');
    }
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('upRefreshBtn').addEventListener('click', async () => {
  const msg = document.getElementById('upMsg');
  const btn = document.getElementById('upRefreshBtn');
  btn.disabled = true;
  msg.textContent = 'Checking the Upload-Post connection...';
  try {
    const d = await postSocial('/uploadpost/config', {}, 'upMsg');
    if (d) {
      const u = d.upload_post || {};
      const names = UP_CHANNELS.filter(([k]) => upAccount(u, k).connected).map(([, label]) => label);
      msg.textContent = 'Checked. ' + (names.length ? 'Connected: ' + names.join(', ') + '.' : 'No channel is connected yet.');
    }
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('upDisconnectBtn').addEventListener('click', async () => {
  const msg = document.getElementById('upMsg');
  if (!confirm('Disconnect Upload-Post and delete the saved API key from SparkPrep?')) return;
  const btn = document.getElementById('upDisconnectBtn');
  btn.disabled = true;
  msg.textContent = 'Disconnecting Upload-Post...';
  try {
    const d = await postSocial('/uploadpost/disconnect', {}, 'upMsg');
    if (d) msg.textContent = 'Upload-Post disconnected. The saved API key was cleared.';
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('metaSaveBtn').addEventListener('click', async () => {
  const msg = document.getElementById('metaMsg');
  const btn = document.getElementById('metaSaveBtn');
  const appId = (document.getElementById('metaAppId').value || '').trim();
  const secret = (document.getElementById('metaAppSecret').value || '').trim();
  const body = {};
  if (appId) body.app_id = appId;
  if (secret) body.app_secret = secret;
  if (!appId && !secret) { msg.textContent = 'Enter the Meta App ID and App Secret first.'; return; }
  btn.disabled = true;
  msg.textContent = 'Saving Meta app settings...';
  try {
    const d = await postSocial('/meta/config', body);
    if (d) {
      document.getElementById('metaAppSecret').value = '';
      msg.textContent = 'Meta app settings saved. Copy the Callback URL into Meta, then click Connect Facebook & Instagram.';
    }
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('metaConnectBtn').addEventListener('click', async () => {
  const msg = document.getElementById('metaMsg');
  const btn = document.getElementById('metaConnectBtn');
  btn.disabled = true;
  msg.textContent = 'Opening Meta...';
  const win = window.open('about:blank', '_blank');
  try {
    const r = await api('/social/meta/connect', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (win) win.close();
      msg.textContent = d.detail || ('Could not start Meta connect (' + r.status + ')');
      return;
    }
    if (win) { try { win.opener = null; } catch (e) {} win.location.href = d.authorize_url; }
    else { window.location.href = d.authorize_url; }
    msg.textContent = 'Meta opened in a new tab. Log in, choose the LSF Page, click Allow, then close that tab and click Refresh here.';
  } catch (err) {
    if (win) win.close();
    msg.textContent = 'Could not start Meta connect: ' + err;
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('metaDisconnectBtn').addEventListener('click', async () => {
  const msg = document.getElementById('metaMsg');
  if (!confirm('Disconnect Meta and delete the stored Facebook Page token from SparkPrep?')) return;
  const btn = document.getElementById('metaDisconnectBtn');
  btn.disabled = true;
  msg.textContent = 'Disconnecting Meta...';
  try {
    const d = await postSocial('/meta/disconnect', {});
    if (d) msg.textContent = 'Meta disconnected. The stored token was cleared.';
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('socialSaveBtn').addEventListener('click', async () => {
  const body = {
    enabled: document.getElementById('socialEnabled').checked,
    auto_post: document.getElementById('socialAuto').checked,
    webhook_url: (document.getElementById('socialWebhook').value || '').trim(),
    max_per_cycle: Number(document.getElementById('socialMaxCycle').value || 3),
    max_per_day: Number(document.getElementById('socialMaxDay').value || 6)
  };
  const token = (document.getElementById('socialToken').value || '').trim();
  if (token) body.webhook_token = token;
  const conns = {};
  document.querySelectorAll('#socialChannelFields [data-channel-url]').forEach(el => {
    const ch = el.dataset.channelUrl;
    const url = (el.value || '').trim();
    const tokEl = document.querySelector('#socialChannelFields [data-channel-token="' + ch + '"]');
    const chTok = tokEl ? (tokEl.value || '').trim() : '';
    conns[ch] = { webhook_url: url };
    if (!url) conns[ch].clear_token = true;
    else if (chTok) conns[ch].webhook_token = chTok;
  });
  if (Object.keys(conns).length) body.channel_connections = conns;
  const d = await postSocial('/settings', body);
  if (d) { document.getElementById('socialToken').value = ''; document.getElementById('socialMsg').textContent = 'Social settings saved.'; }
});

document.getElementById('socialPublishBtn').addEventListener('click', async () => {
  document.getElementById('socialMsg').textContent = 'Publishing ready posts...';
  const d = await postSocial('/publish', {});
  if (d) document.getElementById('socialMsg').textContent = 'Publish check finished: ' + (d.delivered || 0) + ' delivered, ' + (d.failed || 0) + ' failed.';
});

document.getElementById('socialApAddBtn').addEventListener('click', async () => {
  const body = {
    title: (document.getElementById('socialApTitle').value || '').trim(),
    meeting_date: (document.getElementById('socialApDate').value || '').trim(),
    channels: (document.getElementById('socialApChannels').value || '').trim(),
    topics: (document.getElementById('socialApTopics').value || '').trim(),
    approved_text: (document.getElementById('socialApText').value || '').trim()
  };
  if (!body.title) { document.getElementById('socialMsg').textContent = 'Type a meeting or campaign name first.'; return; }
  const d = await postSocial('/approvals', body);
  if (d) {
    document.getElementById('socialApTitle').value = '';
    document.getElementById('socialApTopics').value = '';
    document.getElementById('socialApText').value = '';
    document.getElementById('socialMsg').textContent = 'Meeting approval recorded.';
  }
});

document.getElementById('socialPosts').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-social-act]');
  if (!btn) return;
  if (btn.dataset.socialAct === 'approve') {
    if (!confirm('Approve this post and send it through the LSF social publisher?')) return;
    btn.disabled = true;
    const d = await postSocial('/posts/' + encodeURIComponent(btn.dataset.id) + '/approve', {});
    if (d) document.getElementById('socialMsg').textContent = 'Post approved: ' + ((d.post || {}).status || 'updated') + '.';
  }
});

document.getElementById('socialApprovals').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-social-act="revoke"]');
  if (!btn) return;
  if (!confirm('Revoke this meeting approval?')) return;
  const d = await postSocial('/approvals/' + encodeURIComponent(btn.dataset.id) + '/revoke', {});
  if (d) document.getElementById('socialMsg').textContent = 'Meeting approval revoked.';
});

document.getElementById('socialPromotions').addEventListener('change', (e) => {
  const sel = e.target.closest('select[data-promo-channel]');
  if (sel) refreshPromoButton(sel.dataset.promoChannel);
});

document.getElementById('socialPromotions').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-promo-publish]');
  if (!btn) return;
  const id = btn.dataset.promoPublish;
  const item = ((socialState || {}).promotions || []).find(x => x.id === id);
  if (!item) return;
  const sel = document.querySelector('select[data-promo-channel="' + id + '"]');
  const mediaEl = document.querySelector('input[data-promo-media="' + id + '"]');
  const channel = sel ? sel.value : (item.channel === 'multi-channel' ? 'facebook' : item.channel);
  const mediaUrl = mediaEl ? (mediaEl.value || '').trim() : '';
  const ask = item.approved ? 'Publish this approved item to ' + channel + '?' : 'This item needs approval. Approve it and publish to ' + channel + '?';
  if (!confirm(ask)) return;
  btn.disabled = true;
  btn.textContent = 'Publishing...';
  try {
    const r = await api('/social/promotions/' + encodeURIComponent(id) + '/publish', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({channel: channel, media_url: mediaUrl})
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      document.getElementById('socialMsg').textContent = d.detail || ('Publish failed (' + r.status + ')');
      refreshPromoButton(id);
      return;
    }
    document.getElementById('socialMsg').textContent = 'Promotions item ' + ((d.post || {}).status || 'sent') + ' on ' + channel + '.';
    renderSocial(d);
  } catch (err) {
    document.getElementById('socialMsg').textContent = 'Publish failed: ' + err;
    refreshPromoButton(id);
  }
});

let seoGscJson = '';

function seoPayload() {
  return {
    gsc_json: seoGscJson,
    gsc_site_url: (document.getElementById('seoGscSite').value || '').trim(),
    bing_api_key: (document.getElementById('seoBingKey').value || '').trim(),
    bing_site_url: (document.getElementById('seoBingSite').value || '').trim()
  };
}

function seoResultHtml(d) {
  const rows = [['Google Search Console', d.gsc], ['Bing Webmaster', d.bing]];
  return rows.map(([label, p]) => {
    p = p || {};
    let html = '<div><b>' + esc(label) + '</b> ';
    if (p.ok) {
      html += pill('connected', 'ok') + ' <span class="muted small">' + esc(p.site_url || '') +
        ' &middot; ' + esc(p.clicks || 0) + ' clicks &middot; ' + esc(p.impressions || 0) +
        ' impressions (last 7 days)</span>';
    } else if (p.configured) {
      html += pill('failed', 'fail') + '<div class="muted small">' + esc(p.error || 'Connection failed.') + '</div>';
    } else {
      html += pill('not set', 'pending') + '<div class="muted small">' + esc(p.error || 'Add details and test again.') + '</div>';
    }
    return html + '</div>';
  }).join('');
}

async function loadSeo() {
  const r = await api('/seo/settings');
  if (!r.ok) { document.getElementById('seoSection').style.display = 'none'; return; }
  const d = await r.json();
  const g = d.gsc || {}, b = d.bing || {};
  document.getElementById('seoSection').style.display = '';
  document.getElementById('seoGscSite').value = g.site_url || '';
  document.getElementById('seoBingSite').value = b.site_url || 'https://sparkprep.legenddary.com/';
  document.getElementById('seoStatus').innerHTML =
    'Google Search Console: ' + (g.saved ? pill('saved', 'ok') : (g.configured ? pill('configured', 'ok') : pill('not set', 'pending'))) +
    (g.saved ? ' <span class="muted small">in this page</span>' : (g.configured ? ' <span class="muted small">from server env</span>' : '')) +
    '<br>' + (g.client_email ? '<div class="muted small">Service account: ' + esc(g.client_email) + '</div>' : '') +
    'Bing Webmaster: ' + (b.saved ? pill('saved', 'ok') : (b.configured ? pill('configured', 'ok') : pill('not set', 'pending'))) +
    (b.saved ? ' <span class="muted small">in this page</span>' : (b.configured ? ' <span class="muted small">from server env</span>' : ''));
  document.getElementById('seoClearBtn').disabled = !(g.saved || b.saved);
}

async function seoTest() {
  const btn = document.getElementById('seoTestBtn');
  const msg = document.getElementById('seoMsg');
  btn.disabled = true;
  msg.textContent = 'Testing...';
  document.getElementById('seoResult').innerHTML = '';
  try {
    const r = await api('/seo/test', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(seoPayload())});
    const d = await r.json();
    if (!r.ok) { msg.textContent = d.detail || ('Could not test (' + r.status + ')'); return; }
    msg.textContent = d.ok ? 'Test finished.' : 'Test finished. Check the details below.';
    document.getElementById('seoResult').innerHTML = seoResultHtml(d);
  } catch (err) {
    msg.textContent = 'Could not test: ' + err;
  } finally {
    btn.disabled = false;
  }
}

async function seoSave() {
  const btn = document.getElementById('seoSaveBtn');
  const msg = document.getElementById('seoMsg');
  btn.disabled = true;
  msg.textContent = 'Saving...';
  try {
    const r = await api('/seo/settings', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(seoPayload())});
    const d = await r.json();
    if (!r.ok) { msg.textContent = d.detail || ('Could not save (' + r.status + ')'); return; }
    seoGscJson = '';
    document.getElementById('seoGscFile').value = '';
    document.getElementById('seoGscFileNote').textContent = 'Saved. The file is hidden. Upload a new file to replace it.';
    document.getElementById('seoBingKey').value = '';
    document.getElementById('seoResult').innerHTML = '';
    await loadSeo();
    msg.textContent = 'Saved. You can click Test connections to check them now.';
  } catch (err) {
    msg.textContent = 'Could not save: ' + err;
  } finally {
    btn.disabled = false;
  }
}

document.getElementById('seoGscFile').addEventListener('change', async (e) => {
  const file = e.target.files && e.target.files[0];
  const note = document.getElementById('seoGscFileNote');
  const msg = document.getElementById('seoMsg');
  if (!file) return;
  msg.textContent = '';
  try {
    const text = await file.text();
    const parsed = JSON.parse(text);
    if (!parsed.client_email || !parsed.private_key) throw new Error('The file needs client_email and private_key.');
    seoGscJson = text;
    note.textContent = 'Loaded: ' + file.name + ' (' + parsed.client_email + ')';
  } catch (err) {
    seoGscJson = '';
    note.textContent = 'Could not read that file: ' + (err && err.message ? err.message : 'invalid JSON');
  }
});
async function seoClear() {
  if (!confirm('Remove the saved Google JSON, Bing key and site URLs from this page? Server defaults will apply again.')) return;
  const btn = document.getElementById('seoClearBtn');
  const msg = document.getElementById('seoMsg');
  btn.disabled = true;
  msg.textContent = 'Removing saved settings...';
  try {
    const r = await api('/seo/settings', {method:'DELETE'});
    const d = await r.json();
    if (!r.ok) { msg.textContent = d.detail || ('Could not remove saved settings (' + r.status + ')'); btn.disabled = false; return; }
    seoGscJson = '';
    document.getElementById('seoGscFile').value = '';
    document.getElementById('seoGscFileNote').textContent = '';
    document.getElementById('seoBingKey').value = '';
    document.getElementById('seoResult').innerHTML = '';
    await loadSeo();
    msg.textContent = 'Saved settings removed. Server defaults apply again.';
  } catch (err) {
    msg.textContent = 'Could not remove saved settings: ' + err;
    btn.disabled = false;
  }
}
document.getElementById('seoTestBtn').addEventListener('click', seoTest);
document.getElementById('seoSaveBtn').addEventListener('click', seoSave);
document.getElementById('seoClearBtn').addEventListener('click', seoClear);

document.getElementById('runBtn').addEventListener('click', async () => {
  const r = await api('/cycle/run', {method:'POST'});
  const j = await r.json();
  if (!j.ok) document.getElementById('status').textContent = j.reason || 'Could not start';
  else { document.getElementById('status').textContent = 'Loop started...'; setTimeout(load, 2500); }
});
document.getElementById('refreshBtn').addEventListener('click', load);
load();
loadSeo();
setInterval(load, 60000);
</script>
</body>
</html>
"""
