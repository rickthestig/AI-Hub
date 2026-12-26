// Regression checks for portal frontend fixes: alerts.js step-up URL safety, base.js non-JSON guard & portalMay,
// command-palette.js role/visibility filtering, and connections.js empty computer members guard.
// Run: node portal_tests/frontend_fixes_test.js /tmp/ai-hub-audit/static
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const staticDir = process.argv[2] || path.join(__dirname, '..', 'static');

let failed = 0;
function ok(cond, what) {
  if (!cond) { failed++; console.log('FAIL ' + what); }
}
function same(got, want, what) {
  if (JSON.stringify(got) !== JSON.stringify(want)) {
    failed++;
    console.log('FAIL ' + what + ': got ' + JSON.stringify(got) + ', want ' + JSON.stringify(want));
  }
}

async function testBase() {
  const src = fs.readFileSync(path.join(staticDir, 'js', 'base.js'), 'utf8');
  let fetchImpl = async () => ({ ok: true, status: 200, json: async () => ({ ok: true }) });
  let assigned = '';
  const ctx = vm.createContext({
    console, setTimeout, clearTimeout, Promise, Symbol, URL, encodeURIComponent,
    matchMedia: () => ({ matches: false }),
    confirm: () => true,
    location: { href: 'https://hub.example/ai/', origin: 'https://hub.example', pathname: '/ai/', hash: '#settings/security', assign(u) { assigned = u; } },
    document: { getElementById: () => null, querySelectorAll: () => [], createElement: () => ({}) },
    fetch: (...a) => fetchImpl(...a),
  });
  vm.runInContext(src, ctx);
  // 1. Non-JSON 502 error produces clean status message instead of SyntaxError
  fetchImpl = async () => ({ ok: false, status: 502, json: async () => { throw new SyntaxError('Unexpected token <'); } });
  let err = '';
  try { await vm.runInContext("api('list_projects')", ctx); } catch (e) { err = e.message; }
  same(err, 'Request failed (502)', 'base.js handles non-JSON 502 error');
  ctx.AbortSignal = AbortSignal;
  let calls=0;
  fetchImpl = async (_,opts) => {
    calls++;
    ok(opts.signal instanceof AbortSignal,'identity reads have a deadline');
    if(calls===1) throw Error('interrupted');
    return {ok:true,status:200,json:async()=>({role:'owner'})};
  };
  same(await vm.runInContext('portalWho()',ctx),null,'failed identity read');
  same(await vm.runInContext('Promise.all([portalWho(),portalWho()])',ctx),
       [{role:'owner'},{role:'owner'}],'identity recovers without reload');
  same(calls,2,'concurrent identity reads share the retry');
  // 2. Non-JSON 200 error produces clean message
  fetchImpl = async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('Unexpected token <'); } });
  err = '';
  try { await vm.runInContext("api('list_projects')", ctx); } catch (e) { err = e.message; }
  same(err, 'The hub sent an unreadable response.', 'base.js handles non-JSON 200 response');
  // 3. step-up must leave the draft and original tab intact.
  const original=ctx.location.href;
  let modal,checkPopup,opened='';
  const item=(tag,text)=>({tag,text,children:[],append(...xs){this.children.push(...xs)},focus(){},setAttribute(){},showModal(){this.open=true},close(){this.open=false;this.onclose()},remove(){}});
  const popup={closed:false,location:{replace(url){opened=url}},close(){this.closed=true}};
  ctx.document.body={append(node){modal=node}};
  ctx.window={open:()=>popup};
  ctx.setInterval=fn=>{checkPopup=fn;return 1};
  ctx.clearInterval=()=>{};
  vm.runInContext(fs.readFileSync(path.join(staticDir,'js','reauth.js'),'utf8'),ctx);
  const dialogTest=vm.createContext({el:item,$:()=>null,document:ctx.document,window:ctx.window,location:ctx.location,URL,encodeURIComponent,setInterval:ctx.setInterval,clearInterval:ctx.clearInterval,notice:()=>{}});
  vm.runInContext(fs.readFileSync(path.join(staticDir,'js','reauth.js'),'utf8')+';stepUp()',dialogTest);
  ok(modal.open,'reauth opens a modal');
  modal.children[2].children[1].onclick();
  ok(opened.startsWith('https://hub.example/ai/oauth/portal?stepup=1'),'sign-in opens on the Hub');
  same(ctx.location.href,original,'parent stays in place');
  Object.assign(popup.location,{origin:ctx.location.origin,pathname:ctx.location.pathname});
  checkPopup();
  ok(!modal.open&&popup.closed,'return closes the foreground window');
  // Allow only same-origin provider redirects.   (reauth.js is loaded above; it holds its own state since hub 1.231.0, so once per page)
  assigned = '';
  assigned=vm.runInContext("stepUpTarget('https://hub.example/ai/oauth/sso-start?p=okta&stepup=1')", ctx);
  same(assigned, '/ai/oauth/sso-start?p=okta&stepup=1&next=%2Fai%2F%23settings%2Fsecurity', 'base.js stepUp accepts same-origin SSO URL');
  assigned = '';
  assigned=vm.runInContext("stepUpTarget('https://evil.example/phish')", ctx);
  same(assigned, 'oauth/portal?stepup=1&next=%2Fai%2F%23settings%2Fsecurity', 'base.js stepUp blocks cross-origin URL');
  assigned = '';
  assigned=vm.runInContext("stepUpTarget('javascript:alert(1)')", ctx);
  same(assigned, 'oauth/portal?stepup=1&next=%2Fai%2F%23settings%2Fsecurity', 'base.js stepUp blocks javascript: URL');
  // 4. portalMay checks hub_account_only for co-owner and ops allowlist for narrower admins
  ok(vm.runInContext("portalMay('hub_mode_set', {hub_account:true, role:'owner', ops:null})", ctx) === true, 'hub account may call hub_mode_set');
  ok(vm.runInContext("portalMay('hub_mode_set', {hub_account:false, role:'owner', ops:null, hub_account_only:['hub_mode_set']})", ctx) === false, 'co-owner blocked from hub_account_only op');
  ok(vm.runInContext("portalMay('gc_blobs', {hub_account:false, role:'owner', ops:null, hub_account_only:['hub_mode_set']})", ctx) === true, 'co-owner allowed owner op');
  ok(vm.runInContext("portalMay('portal_look', {hub_account:false, role:'people', ops:['portal_whoami','portal_look']})", ctx) === true, 'narrower admin allowed op in ops');
  ok(vm.runInContext("portalMay('access_list', {hub_account:false, role:'people', ops:['portal_whoami','portal_look']})", ctx) === false, 'narrower admin blocked from op outside ops');
}

async function testAlerts() {
  const src = fs.readFileSync(path.join(staticDir, 'alerts.js'), 'utf8');
  const els = {};
  const makeEl = id => {
    const o = { id, hidden: false, disabled: false, textContent: '', className: '', href: '', value: '', placeholder: '',
      scrollIntoView() {}, setAttribute() {}, removeAttribute() {}, replaceChildren() {}, append() {}, querySelectorAll: () => [] };
    if (id) els[id] = o;
    return o;
  };
  for (const id of ['note', 'stepup', 'stepup-link', 'state', 'turn-on', 'turn-off', 'test-all', 'state-help', 'contact',
    'dev-ios', 'dev-stop', 'dev-add', 'dev-name', 'dev-state', 'people', 'people-mode', 'people-help', 'list',
    'contact-form', 'dev-form', 'people-form', 'hook-form', 'hook-kind', 'hook-url', 'hook-name', 'install-btn', 'install-state']) makeEl(id);
  let stepupResp = { status: 403, ok: false, json: async () => ({ stepup: true, url: 'https://hub.example/ai/oauth/sso-start?p=okta&stepup=1' }) };
  const ctx = vm.createContext({
    console, setTimeout, clearTimeout, Promise, URL, encodeURIComponent, Uint8Array, TextEncoder, atob,
    matchMedia: () => ({ matches: false }),
    navigator: { userAgent: 'Chrome', platform: 'Linux' },
    location: { href: 'https://hub.example/ai/static/alerts.html', origin: 'https://hub.example', pathname: '/ai/static/alerts.html', hash: '', assign() {} },
    window: { addEventListener() {}, Notification: { permission: 'default' } },
    document: { title: '', activeElement: null, getElementById: id => els[id] || makeEl(id), createElement: () => makeEl('') },
    fetch: async (_url, opts) => {
      const body = JSON.parse(opts.body);
      if (body.op === 'hub_identity') return { ok: true, status: 200, json: async () => ({ name: 'Hub' }) };
      if (body.op === 'notify_settings') return { ok: true, status: 200, json: async () => ({ enabled: false, targets: [], contact: '', events: [], mode: 'multi', people: 'push' }) };
      if (body.op === 'notify_webhook_add') return stepupResp;
      return { ok: true, status: 200, json: async () => ({}) };
    },
  });
  vm.runInContext(src, ctx);
  await new Promise(r => setTimeout(r, 20));
  els['hook-kind'].value = 'discord';
  els['hook-url'].value = 'https://discord.com/api/webhooks/1/x';
  els['hook-name'].value = 'Ops';
  await els['hook-form'].onsubmit({ preventDefault() {} });
  same(els['stepup'].hidden, false, 'alerts.js shows stepup banner');
  same(els['stepup-link'].href, '/ai/oauth/sso-start?p=okta&stepup=1&next=%2Fai%2Fstatic%2Falerts.html%23chat', 'alerts.js uses same-origin d.url for co-owner step-up');
  // Cross-origin d.url must fall back to ../oauth/portal?stepup=1
  stepupResp = { status: 403, ok: false, json: async () => ({ stepup: true, url: 'https://evil.example/steal' }) };
  await els['hook-form'].onsubmit({ preventDefault() {} });
  same(els['stepup-link'].href, '../oauth/portal?stepup=1&next=%2Fai%2Fstatic%2Falerts.html%23chat', 'alerts.js rejects cross-origin d.url');
  // Missing d.url falls back to ../oauth/portal?stepup=1
  stepupResp = { status: 403, ok: false, json: async () => ({ stepup: true }) };
  await els['hook-form'].onsubmit({ preventDefault() {} });
  same(els['stepup-link'].href, '../oauth/portal?stepup=1&next=%2Fai%2Fstatic%2Falerts.html%23chat', 'alerts.js falls back when d.url is absent');
}

async function testCommandPalette() {
  const src = fs.readFileSync(path.join(staticDir, 'js', 'word-match.js'), 'utf8') + fs.readFileSync(path.join(staticDir, 'ui', 'command-palette.js'), 'utf8');
  const els = {};
  const setVis = (id, vis) => { els[id] = { id, hidden: !vis, click() {} }; };
  // Simulate people admin visibility
  setVis('projects-tab', true);
  setVis('connections-tab', false);
  setVis('skills-tab', false);
  setVis('memories-tab', false);
  setVis('status-tab', false);
  setVis('settings-tabs-general', true);
  setVis('settings-tabs-security', false);
  setVis('settings-tabs-approvals', false);
  setVis('settings-tabs-projects', false);
  setVis('settings-tabs-data', false);
  setVis('signin-link', false);
  setVis('new-project', true);

  let builtList = null, builtInput = null, builtDialog = null;
  function makeNode(tag, cls, text) {
    const n = {
      tagName: tag.toUpperCase(), className: cls || '', textContent: text || '', children: [], open: false, value: '',
      get lastChild() { return this.children[this.children.length - 1]; },
      append(...kids) { for (const k of kids) if (k && typeof k === 'object') this.children.push(k); },
      replaceChildren(...kids) { this.children = []; this.append(...kids); },
      setAttribute() {}, removeAttribute() {}, addEventListener() {},
      querySelectorAll(sel) {
        const out = [];
        const walk = x => {
          if (!x || typeof x !== 'object') return;
          if (sel === '.cmdk-item' && x.className === 'cmdk-item') out.push(x);
          for (const c of (x.children || [])) walk(c);
        };
        walk(this);
        return out;
      },
      showModal() { this.open = true; },
      close() { this.open = false; },
      focus() {}, scrollIntoView() {},
    };
    if (cls === 'cmdk-list') builtList = n;
    if (cls === 'cmdk-input') builtInput = n;
    if (cls === 'cmdk') builtDialog = n;
    return n;
  }

  const ctx = vm.createContext({
    console, setTimeout, clearTimeout, Promise,
    navigator: { platform: 'Linux', userAgent: 'Chrome' },
    location: { assign() {} },
    document: {
      body: { append() {} },
      querySelector: () => null,
      addEventListener() {},
    },
    window: {
      portalMay: op => !['search_everything', 'restore_sources'].includes(op),
      AIHubUI: {
        $: id => els[id] || null,
        el: makeNode,
        cachedRead: async () => { throw new Error('should not fetch skills when skills tab hidden'); },
        getProjects: () => [{ id: 'p1', name: 'Shared Project', revision: 2, updated: 10 }],
      },
    },
  });
  vm.runInContext(src, ctx);
  ctx.window.AIHubUI.openCommandPalette();
  const labels = builtList.children.filter(c => c.className === 'cmdk-item').map(li => li.children[0].textContent);
  for (const forbidden of ['Connect devices', 'Skills', 'Memories', 'Status', 'Sign-in and passkeys', 'Add a passkey',
    'Set up or change the password', 'Approvals: deploys and removals waiting for your yes',
    'Security settings: access, guardrails, who may send work', 'Project state defaults',
    'Restore a project or person from a backup', 'Approve a computer\'s code', 'Add a memory',
    'Import skills from a git repository']) {
    ok(!labels.includes(forbidden), 'command-palette hides "' + forbidden + '" for people admin');
  }
  for (const allowed of ['Projects', 'Settings', 'Change the colour theme', 'Shared Project']) {
    ok(labels.includes(allowed), 'command-palette keeps "' + allowed + '" for people admin');
  }
  // Hub 1.227.0: typing ranks the lines another way; what is hidden stays hidden whatever is typed, and a line another script adds for
  // a Settings place (jumpToExtras, static/js/settings-page.js) is listed once, found by its words.
  const typed = q => { builtInput.value = q; builtInput.oninput(); return builtList.children.filter(c => c.className === 'cmdk-item').map(li => li.children[0].textContent); };
  for (const q of ['s', 'se', 'security', 'approv', 'data', 'state', 'pass', 'restore', 'audit', 'skill', 'mem', 'connect']) {
    const got = typed(q);
    for (const forbidden of ['Connect devices', 'Skills', 'Memories', 'Status', 'Sign-in and passkeys', 'Add a passkey',
      'Set up or change the password', 'Approvals: deploys and removals waiting for your yes', 'Audit trail',
      'Security settings: access, guardrails, who may send work', 'Project state defaults',
      'Data: retention times, legal holds, export or delete', 'Restore a project or person from a backup',
      'Approve a computer\'s code', 'Add a memory', 'Import skills from a git repository']) {
      ok(!got.includes(forbidden), 'command-palette hides "' + forbidden + '" for people admin when "' + q + '" is typed');
    }
  }
  same(typed('set')[0], 'Settings', 'command-palette puts the Settings page first for "set"');
  same(typed('shared')[0], 'Shared Project', 'command-palette still finds a project by its name');
  ctx.window.jumpToExtras = [() => [
    { label: 'General settings', hint: 'Settings', words: 'General', at: 'general', run() {} },
    { label: 'Hub name and logo', hint: 'Settings, General', words: 'Hub name and logo identity branding', at: 'general/settings-identity', run() {} },
  ]];
  builtDialog.close();
  ctx.window.AIHubUI.openCommandPalette();   // the list is read each time Jump to opens
  same(typed('branding'), ['Hub name and logo'], 'command-palette finds an added line by its words');
  same(typed('general')[0], 'General settings', 'command-palette lists an added Settings tab');
  same(typed('').filter(l => l === 'Hub name and logo').length, 0, 'command-palette keeps lines found by their words out of the list until something is typed');
}

async function testDynamicScriptAsyncFalse() {
  for (const rel of ['js/files.js', 'js/people.js', 'js/prompt-handoffs.js', 'js/status.js', 'js/handoffs.js', 'js/look.js']) {
    const src = fs.readFileSync(path.join(staticDir, rel), 'utf8');
    const lines = src.split('\n').filter(l => l.includes("createElement('script')"));
    ok(lines.length > 0, rel + ' has script loader');
    for (const l of lines) ok(l.includes('.async=false') || l.includes('.async = false'), rel + ' sets async=false on dynamic script: ' + l.trim());
    if (rel !== 'js/look.js') ok(src.includes('window.__AIHUB_BUNDLED'), rel + ' skips dynamic script injection when bundled');
  }
  const appSrc = fs.readFileSync(path.join(staticDir, 'app.js'), 'utf8');
  ok(appSrc.includes('!window.__AIHUB_BUNDLED'), 'app.js skips palettes.css fallback when bundled');
  const adminsSrc = fs.readFileSync(path.join(staticDir, 'js', 'admins.js'), 'utf8');
  ok(adminsSrc.includes('var adminsWho='), 'admins.js declares adminsWho with var to avoid TDZ when bundled after settings-page.js');
  const conn = fs.readFileSync(path.join(staticDir, 'js', 'connections.js'), 'utf8');
  ok(conn.includes('if(pc.id&&members.length)'), 'connections.js guards empty members[0]');
}

async function testLookBundledAndParallel() {
  const src = fs.readFileSync(path.join(staticDir, 'js', 'look.js'), 'utf8');
  // 1. Bundled mode: portal_look starts before portalWho resolves, and injects only 2 bundle assets
  let resolveWho;
  const calls = [], head = [], body = [];
  const btn = { textContent: '', hidden: true, disabled: false, setAttribute() {} };
  const ctx = vm.createContext({
    console, Promise, encodeURIComponent,
    $: id => (id === 'look-toggle' ? btn : null),
    run: fn => fn,
    portalWho: () => new Promise(r => { resolveWho = r; }),
    portalMay: () => true,
    api: async op => { calls.push(op); return { look: 'animated', looks: ['animated', 'classic'] }; },
    window: { __AIHUB_ASSET_V: 'v42hash' },
    document: {
      createElement: tag => ({ tag }),
      head: { append(x) { head.push(x); } },
      body: { append(x) { body.push(x); } },
    },
  });
  vm.runInContext(src, ctx);
  same(calls, ['portal_look'], 'look.js kicks off portal_look in parallel before portalWho resolves');
  resolveWho({ hub_account: true, role: 'owner', ops: null });
  await new Promise(r => setTimeout(r, 10));
  same(head.map(x => x.href), ['static/bundle-ui.css?v=v42hash'], 'look.js loads bundled UI CSS when __AIHUB_ASSET_V is set');
  same(body.map(x => x.src), ['static/bundle-ui.js?v=v42hash'], 'look.js loads bundled UI JS when __AIHUB_ASSET_V is set');
  ok(body[0].async === false, 'look.js sets async=false on bundle-ui.js');
  ok(btn.hidden === false, 'look.js shows look-toggle when permitted');

  // 2. Standalone fallback (no __AIHUB_ASSET_V): loads individual CSS/JS files
  const head2 = [], body2 = [];
  const ctx2 = vm.createContext({
    console, Promise, encodeURIComponent,
    $: () => null,
    run: fn => fn,
    portalWho: async () => ({ hub_account: true, role: 'owner', ops: null }),
    portalMay: () => true,
    api: async () => ({ look: 'animated', looks: ['animated', 'classic'] }),
    window: {},
    document: {
      createElement: tag => ({ tag }),
      head: { append(x) { head2.push(x); } },
      body: { append(x) { body2.push(x); } },
    },
  });
  vm.runInContext(src, ctx2);
  await new Promise(r => setTimeout(r, 10));
  same(head2.length, 2, 'look.js fallback loads 2 individual UI CSS files');
  same(body2.length, 19, 'look.js fallback loads 19 individual UI JS files');
}

async function testActivitySummaryAndGlance() {
  const coreSrc = fs.readFileSync(path.join(staticDir, 'ui', 'core.js'), 'utf8');
  const now = Math.floor(Date.now() / 1000);
  const rpcCalls = [];
  const makeCtx = apiImpl => {
    const win = {
      api: apiImpl,
      matchMedia: () => ({ matches: false }),
      addEventListener() {},
      dispatchEvent() {},
    };
    const ctx = vm.createContext({
      console, Date, Math, Promise, Map, Set, Array, Object, Number, String, JSON,
      setTimeout, clearTimeout,
      window: win,
      document: { documentElement: { dataset: {} }, body: { dataset: {} }, getElementById: () => null },
      projects: [
        { id: 'p1', name: 'One', revision: 5, updated: now - 60 },
        { id: 'p2', name: 'Two', revision: 3, updated: now - 120 },
      ],
    });
    vm.runInContext(coreSrc, ctx);
    return ctx;
  };

  // 1. Modern hub: ONE project_activity_summary call shared across glance + spark cards, ZERO get_project calls
  const ctx = makeCtx(async (op, args) => {
    rpcCalls.push([op, args]);
    if (op === 'project_activity_summary') return { p1: [now - 100, now - 50], p2: [now - 200] };
    if (op === 'list_projects') return [];
    throw new Error('unexpected op ' + op);
  });
  const U = ctx.window.AIHubUI;
  const [all, s1, s2] = await Promise.all([
    U.activitySavesSince(now - 86400, ctx.projects),
    U.activitySaves(ctx.projects[0], 30),
    U.activitySaves(ctx.projects[1], 30),
  ]);
  same(all.length, 3, 'activitySavesSince aggregates all project timestamps');
  same(s1.length, 2, 'activitySaves returns p1 timestamps');
  same(s2.length, 1, 'activitySaves returns p2 timestamps');
  same(rpcCalls.filter(([op]) => op === 'project_activity_summary').length, 1, 'only 1 project_activity_summary RPC fired');
  same(rpcCalls.filter(([op]) => op === 'get_project').length, 0, '0 N+1 get_project RPCs fired');

  // Cache invalidates on list_projects
  await ctx.window.api('list_projects', {});
  await U.activitySaves(ctx.projects[0], 30);
  same(rpcCalls.filter(([op]) => op === 'project_activity_summary').length, 2, 'activitySummary refreshes after list_projects');

  // 2. Older hub fallback: Unknown operation falls back to get_project once and remembers unsupported
  const oldCalls = [];
  const oldCtx = makeCtx(async (op, args) => {
    oldCalls.push([op, args]);
    if (op === 'project_activity_summary') throw new Error('Unknown operation');
    if (op === 'get_project') return { name: args.project_id, history: [{ revision: 1, created: now - 10, metadata: {} }] };
    return {};
  });
  const U2 = oldCtx.window.AIHubUI;
  const fb1 = await U2.activitySaves(oldCtx.projects[0], 30);
  const fb2 = await U2.activitySaves(oldCtx.projects[1], 30);
  same(fb1.length, 1, 'older hub fallback returns p1 history');
  same(fb2.length, 1, 'older hub fallback returns p2 history');
  same(oldCalls.filter(([op]) => op === 'project_activity_summary').length, 1, 'older hub does not repeat Unknown operation');
  same(oldCalls.filter(([op]) => op === 'get_project').length, 2, 'older hub falls back to get_project');

  // 3. glance.js requests hub_status with include_storage:false, storage-chart.js ignores it
  const glanceSrc = fs.readFileSync(path.join(staticDir, 'ui', 'glance.js'), 'utf8');
  ok(glanceSrc.includes("cachedRead('hub_status', {include_storage: false})"), 'glance.js passes include_storage:false to hub_status');
  const storageSrc = fs.readFileSync(path.join(staticDir, 'ui', 'storage-chart.js'), 'utf8');
  ok(storageSrc.includes('args.include_storage === false'), 'storage-chart.js ignores include_storage:false hub_status');
}

async function testUsageCostBackfill() {
  const src = fs.readFileSync(path.join(staticDir, 'js', 'usage-cost.js'), 'utf8');
  const els = {};
  const makeNode = (tag, text, cls) => {
    const n = {
      tagName: tag.toUpperCase(), textContent: text || '', className: cls || '', children: [],
      hidden: false, disabled: false, value: '', title: '', type: '', options: [], selectedOptions: [],
      set id(v) { this._id = v; if (v) els[v] = this; },
      get id() { return this._id || ''; },
      setAttribute() {}, removeAttribute() {}, addEventListener() {},
      append(...kids) { for (const k of kids) if (k && typeof k === 'object') { k.parentNode = this; this.children.push(k); } },
      prepend(...kids) { this.children.unshift(...kids); },
      replaceChildren(...kids) { this.children = []; this.append(...kids); },
      after() {}, closest() { return { hidden: false }; },
    };
    return n;
  };
  els['status-grid'] = makeNode('div');
  const notices = [], calls = [];
  let mayBackfill = true;
  const ctx = vm.createContext({
    console, Date, Math, Number, String, Object, Array, Promise, parseInt, URL, Blob, setTimeout,
    $: id => els[id] || null,
    el: (tag, text, cls) => makeNode(tag, text, cls),
    pill: t => makeNode('span', t, 'pill'),
    icon: () => makeNode('svg'),
    skelRows: () => [],
    emptyState: () => makeNode('div'),
    fold: () => {},
    run: fn => fn,
    busyHandler: (_btn, fn) => fn,
    notice: (msg, err) => notices.push([msg, !!err]),
    portalWho: async () => ({ hub_account: mayBackfill, role: mayBackfill ? 'owner' : 'people' }),
    portalMay: op => (op === 'usage_backfill_request' ? mayBackfill : true),
    api: async (op, args) => {
      calls.push([op, args]);
      if (op === 'usage_cost') return {
        month: '2026-12', months: ['2026-12'], by: 'project', groups: ['project'],
        days: ['2026-12-01'], rows: [], totals: { cost: 0, tokens: 0, reports: 0 }, unpriced: [],
        budgets: { items: [], current: true }, quotas: [],
      };
      if (op === 'usage_cost_settings') return {
        mode: 'single', prices: [], budget_scopes: ['hub'], quota_scopes: ['hub'],
        settings: { keep_days: 400, people_see_own: 'on', tz_minutes: 0 },
      };
      if (op === 'usage_backfill_request') return { queued: 2, days: 400, devices: ['d1', 'd2'] };
      return {};
    },
    document: { createElement: tag => makeNode(tag), body: { append() {} } },
  });
  vm.runInContext(src, ctx);
  await ctx.usageCostRefresh();
  const btn = els['usage-cost-backfill'];
  ok(!!btn, 'usage-cost.js creates #usage-cost-backfill button');
  same(btn.hidden, false, 'usage-cost.js shows backfill button when portalMay allows it');
  await btn.onclick();
  same(calls.find(([op]) => op === 'usage_backfill_request'), ['usage_backfill_request', { days: 400 }], 'backfill button calls usage_backfill_request({days: 400})');
  ok(notices.some(([m]) => m.includes('2 computers')), 'backfill toast reports queued computer count');

  mayBackfill = false;
  await ctx.usageCostRefresh();
  same(btn.hidden, true, 'usage-cost.js hides backfill button when portalMay denies it');
}

(async () => {
  await testBase();
  await testAlerts();
  await testCommandPalette();
  await testDynamicScriptAsyncFalse();
  await testLookBundledAndParallel();
  await testActivitySummaryAndGlance();
  await testUsageCostBackfill();
  if (failed) { console.log(failed + ' failed'); process.exit(1); }
  console.log('frontend_fixes_test.js: ok');
})().catch(e => { console.error(e.stack); process.exit(1); });
