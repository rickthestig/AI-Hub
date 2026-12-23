import { spawn } from 'node:child_process';
// AI Workspace auto-backup for OpenCode. On session.idle it pipes the last exchange to `aihub.py hook opencode`,
// which pushes a checkpoint only if the directory is an enrolled project. It must never throw into OpenCode:
// failures are written to the OpenCode log instead. The two process.env expressions below are replaced with
// absolute paths by `aihub.py install opencode`; keep them literal.
//
// OpenCode 1.x loads the named AIHub export; OpenCode 2.x requires a default definition with an id and
// setup(ctx) and does not run V1 hooks. Both implementations share the same queue, dedupe, timeout and
// error handling below, so the plugin works on either release from this one file.
const HOOK_TIMEOUT_MS = 15 * 60 * 1000;
// aihub-1.96.0: whether OpenCode's questions may also be answered on the hub. `aihub.py answers on` and `off` change this line; keep it one line.
const ASK_HUB = false;

const roleOf = (m) => m?.info?.role || m?.type;
const idOf = (m) => m?.info?.id || m?.id;
const modelOf = (m) => m?.info?.modelID || m?.model?.id || m?.modelID || 'opencode';

function messageText(m) {
  if (!m) return '';
  const parts = Array.isArray(m.parts) ? m.parts : Array.isArray(m.content) ? m.content : null;
  if (parts) {
    return parts
      .filter((p) => p && p.type === 'text' && typeof p.text === 'string')
      .map((p) => p.text)
      .join('\n');
  }
  if (typeof m.text !== 'string') return '';
  try { const v = JSON.parse(m.text); if (typeof v === 'string') return v; } catch {}  // OpenCode 2.x stores user text JSON-encoded
  return m.text;
}

function runHook(payload, mode = 'opencode') {
  return new Promise((resolve, reject) => {
    const proc = spawn(process.env.AIHUB_PYTHON || 'python3', [process.env.AIHUB_CLIENT, 'hook', mode], { stdio: ['pipe', 'ignore', 'pipe'] });
    let error = '';
    const timer = setTimeout(() => { proc.kill(); reject(new Error('hook timed out')); }, HOOK_TIMEOUT_MS);
    proc.stderr.on('data', (b) => { error += b; });
    proc.on('error', (e) => { clearTimeout(timer); reject(e); });
    proc.on('close', (code) => { clearTimeout(timer); code ? reject(new Error(error.trim() || 'hook exited ' + code)) : resolve(); });
    proc.stdin.on('error', () => {});
    proc.stdin.end(JSON.stringify(payload));
  });
}

// One push at a time per project folder, and one push per finished message per idle burst.
function makeOnIdle({ directory, readMessages, log }) {
  const queues = new Map();   // directory -> promise tail: pushes for one project never overlap
  const seen = new Set();     // event ids already handled (OpenCode can emit session.idle repeatedly)
  const handle = async (event) => {
    const sessionID = event.data?.sessionID || event.properties?.sessionID || event.properties?.id || event.properties?.info?.id;
    if (!sessionID) return;
    const messages = await readMessages(sessionID);
    const role = (r) => [...messages].reverse().find((m) => roleOf(m) === r);
    const last = role('assistant'), user = role('user');
    const eventId = sessionID + ':' + (idOf(last) || Date.now());
    if (seen.has(eventId)) return;
    seen.add(eventId); if (seen.size > 500) seen.delete(seen.values().next().value);
    await runHook({ cwd: directory, last_assistant_message: messageText(last), prompt: messageText(user), model: modelOf(last), event_id: eventId });
  };
  return (event) => {
    const tail = (queues.get(directory) || Promise.resolve()).then(() => handle(event)).catch((e) => log('warn', 'auto-backup skipped: ' + (e?.message || e)));
    queues.set(directory, tail);
    return tail;
  };
}

// Live status for the hub's "Agents now" panel: working / asking / stopped per session. Fire and forget, outside the push queue,
// only when a session's state changes; the client reports only for enrolled folders. A working report carries the latest prompt.
const STATUS_OF = {
  'session.execution.started': 'working', 'permission.asked': 'asking', 'permission.updated': 'asking', 'permission.replied': 'working',
  'session.idle': 'stopped', 'session.execution.succeeded': 'stopped', 'session.execution.failed': 'stopped', 'session.execution.interrupted': 'stopped',
};
function statusOf(event) {
  if (event?.type === 'session.status') { const s = event.properties?.status?.type; return s === 'busy' ? 'working' : s === 'idle' ? 'stopped' : ''; }
  return STATUS_OF[event?.type] || '';
}
function makeOnStatus({ directory, readMessages, log }) {
  const last = new Map();   // sessionID -> last reported state
  return async (event) => {
    const state = statusOf(event);
    const session = event?.data?.sessionID || event?.properties?.sessionID || event?.properties?.id || event?.properties?.info?.sessionID || event?.properties?.info?.id || '';
    if (!state || !session || last.get(session) === state) return;
    last.set(session, state); if (last.size > 200) last.delete(last.keys().next().value);
    let prompt = '';
    if (state === 'working' && event.type !== 'permission.replied') {
      try { const m = await readMessages(session); prompt = messageText([...m].reverse().find((x) => roleOf(x) === 'user')); } catch {}
    }
    runHook({ cwd: directory, session, state, prompt: prompt.slice(0, 400) }, 'opencode-status').catch((e) => log('warn', 'status report skipped: ' + (e?.message || e)));
  };
}

// Questions answered on the hub (aihub-1.96.0, off unless ASK_HUB): OpenCode asks on its own screen as always, and `aihub.py hook opencode-ask` waits
// for the same person's answer from the hub meanwhile. Whoever answers first counts. NOT tried with a real OpenCode: every way to reply is looked for
// first (its SDK's own call, else its server's addresses through the SDK's client), and where none is there nothing is sent and OpenCode asks as before.
// Only once or reject, never always. A command goes along whole only when the very call it belongs to was found; else it can be refused, not allowed.
const first = (...fns) => fns.find((f) => typeof f === 'function');
function repliers(client) {
  const http = typeof client?._client?.post === 'function' ? client._client : null;
  const send = (url, body) => http.post({ url, body, headers: { 'Content-Type': 'application/json' } });
  const id = encodeURIComponent;
  return {
    permission: first(typeof client?.permission?.reply === 'function' ? (ask, r) => client.permission.reply({ requestID: ask.id, reply: r.reply, ...(r.message ? { message: r.message } : {}) }) : null,
      http ? (ask, r) => send('/permission/' + id(ask.id) + '/reply', { reply: r.reply, ...(r.message ? { message: r.message } : {}) }) : null),
    choice: first(typeof client?.question?.reply === 'function' ? (ask, r) => client.question.reply({ requestID: ask.id, answers: r.answers }) : null,
      http ? (ask, r) => send('/question/' + id(ask.id) + '/reply', { answers: r.answers }) : null),
  };
}
const ASKED = { 'permission.asked': 'permission', 'question.asked': 'choice' };
const ASK_OVER = new Set(['permission.replied', 'question.replied', 'question.rejected']);
function makeOnAsk({ directory, readMessages, replies, log, run = runAsk }) {
  const open = new Map();   // OpenCode's id of a question -> the waiter
  return async (event) => {
    const p = event?.properties || event?.data || {};
    if (ASK_OVER.has(event?.type)) {
      const ref = p.requestID || p.permissionID || p.id;
      if (ref && open.has(ref)) { open.delete(ref); await run({ cwd: directory, session: p.sessionID, done: ref }); }
      return;
    }
    const kind = ASKED[event?.type], reply = kind && replies[kind];
    if (!kind || !reply || !p.id || !p.sessionID || open.has(p.id)) return;
    let what = null, whole = false, tool = '';
    if (kind === 'choice') {
      if (!Array.isArray(p.questions) || !p.questions.length) return;
      what = { questions: p.questions }; whole = true; tool = 'question';
    } else {
      tool = String(p.permission || p.type || 'tool');
      const call = p.tool?.callID || p.callID;
      let input = null;
      if (call) {
        try {
          const parts = (await readMessages(p.sessionID)).flatMap((m) => (Array.isArray(m?.parts) ? m.parts : []));
          const found = parts.filter((x) => x?.type === 'tool' && x.callID === call);
          if (found.length === 1 && found[0].state?.input && typeof found[0].state.input === 'object') input = found[0].state.input;
        } catch {}
      }
      // The two keys below are ours: a tool that has one of its own would have it hidden behind them, so what it asks can only be refused then.
      whole = !!input && Object.keys(input).length > 0 && !('permission' in input) && !('patterns' in input);
      what = { ...(input || {}), permission: tool, patterns: p.patterns || p.pattern || [] };
    }
    open.set(p.id, true);
    let answer = null;
    const lost = (why) => (answer?.id ? run({ cwd: directory, session: p.sessionID, lost: answer.id, why }) : null);   // the hub says that it arrived: take that back
    try {
      answer = await run({ cwd: directory, session: p.sessionID, ref: p.id, kind, tool, what, whole, pid: process.pid });
      if (!answer) return;
      if (!open.has(p.id)) { await lost('here'); return; }
      if (kind === 'permission' ? answer.reply !== 'once' && answer.reply !== 'reject' : !Array.isArray(answer.answers)) { await lost('left'); return; }
      const res = await reply(p, answer);
      if (res && res.error) throw new Error(typeof res.error === 'string' ? res.error : JSON.stringify(res.error));
    } catch (e) { log('warn', 'the answer from the hub did not reach OpenCode, answer it here: ' + (e?.message || e)); await lost('left'); }
    finally { open.delete(p.id); }
  };
}
function runAsk(payload) {   // resolves with the hub's answer, or null; it may wait for hours
  return new Promise((resolve) => {
    const proc = spawn(process.env.AIHUB_PYTHON || 'python3', [process.env.AIHUB_CLIENT, 'hook', 'opencode-ask'], { stdio: ['pipe', 'pipe', 'ignore'] });
    let out = '';
    proc.stdout.on('data', (b) => { out += b; });
    proc.on('error', () => resolve(null));
    proc.on('close', () => { try { resolve(JSON.parse(out)); } catch { resolve(null); } });
    proc.stdin.on('error', () => {});
    proc.stdin.end(JSON.stringify(payload));
  });
}

// OpenCode 1.x loads the named AIHub export (function returning hooks) and emits session.idle.
// OpenCode 2.x loads the default export, which must be a plain object with an id and setup(ctx) (a function
// default is rejected: 'Expected object'), and never emits session.idle: it emits session.execution.succeeded /
// failed / interrupted with the id in event.data.sessionID. Verified against opencode 2.2.5; 1.x path untested here.
const V1_IDLE = new Set(['session.idle']);
const V2_DONE = new Set(['session.execution.succeeded', 'session.execution.failed', 'session.execution.interrupted']);

export async function AIHub({ client, directory }) {
  const log = async (level, message) => {
    try { await client.app.log({ body: { service: 'ai-workspace', level, message: String(message).slice(0, 2000) } }); } catch {}
  };
  // SDK v1 takes { path: { id } }; some builds take flat { sessionID }. Try one, fall back to the other.
  const readMessages = async (id) => {
    const attempts = [() => client.session.messages({ path: { id } }), () => client.session.messages({ sessionID: id })];
    let last;
    for (const attempt of attempts) {
      try {
        const res = await attempt();
        if (res && res.error) { last = res.error; continue; }
        const data = Array.isArray(res) ? res : res?.data;
        if (Array.isArray(data)) return data;
      } catch (e) { last = e; }
    }
    throw new Error('could not read session messages: ' + (last?.message || JSON.stringify(last) || 'unknown'));
  };
  const onIdle = makeOnIdle({ directory, readMessages, log });
  const onStatus = makeOnStatus({ directory, readMessages, log });
  const onAsk = ASK_HUB ? makeOnAsk({ directory, readMessages, replies: repliers(client), log }) : null;
  return {
    event: async ({ event }) => {
      if (process.env.AIHUB_CLIENT) void onStatus(event).catch(() => {});
      if (process.env.AIHUB_CLIENT && onAsk) void onAsk(event).catch(() => {});   // never awaited: it may wait for hours
      if (!V1_IDLE.has(event?.type)) return;
      if (!process.env.AIHUB_CLIENT) { await log('error', 'AIHUB_CLIENT is not set; run "aihub.py install opencode"'); return; }
      await onIdle(event);
    },
  };
}

function v2Setup(ctx) {
  const controller = new AbortController();
  const log = (level, message) => console.error('[ai-workspace] ' + level + ': ' + (message?.message || message));
  const directory = ctx.location?.directory || process.cwd();
  const readMessages = async (sessionID) => {
    if (typeof ctx.session?.context !== 'function') throw new Error('session message API unavailable');
    return await ctx.session.context({ sessionID });   // [{type:'user'|'assistant'|'idle', id, text|content, model}, ...]
  };
  const onIdle = makeOnIdle({ directory, readMessages, log });
  const onStatus = makeOnStatus({ directory, readMessages, log });
  void (async () => {
    for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
      if (process.env.AIHUB_CLIENT) void onStatus(event).catch(() => {});
      if (!V2_DONE.has(event?.type) && !V1_IDLE.has(event?.type)) continue;
      if (!process.env.AIHUB_CLIENT) { log('error', 'AIHUB_CLIENT is not set; run "aihub.py install opencode"'); continue; }
      await onIdle(event);
    }
  })().catch((e) => {
    if (!controller.signal.aborted) log('warn', 'event stream failed: ' + (e?.message || e));
  });
  return () => controller.abort();
}

export default { id: 'ai-workspace', setup: v2Setup };
