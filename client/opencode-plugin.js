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
  return {
    event: async ({ event }) => {
      if (process.env.AIHUB_CLIENT) void onStatus(event).catch(() => {});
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
