// node client/tests/opencode_ask_test.mjs PLUGIN TEMP (client/tests/test_answers.py runs it): the plugin's questions to the hub (aihub-1.96.0) with stand-ins.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const [plugin, temp] = process.argv.slice(2);
const stub = path.join(temp, 'stub.cjs'), log = path.join(temp, 'stub.log'), say = path.join(temp, 'say.json');
fs.writeFileSync(stub, `const fs=require('fs');let s='';process.stdin.on('data',b=>s+=b);process.stdin.on('end',()=>{const p=JSON.parse(s);fs.appendFileSync(${JSON.stringify(log)},JSON.stringify([process.argv[3],p])+'\\n');
if(process.argv[3]!=='opencode-ask'||p.done||p.lost)return;const wait=()=>{const r=JSON.parse(fs.readFileSync(${JSON.stringify(say)},'utf8'));if(r==='later')return setTimeout(wait,20);if(r)console.log(JSON.stringify(r))};wait()});`);
process.env.AIHUB_CLIENT = stub; process.env.AIHUB_PYTHON = process.execPath;
let n = 0;
const load = async (on) => {
  const f = path.join(temp, `p${n++}.mjs`), src = fs.readFileSync(plugin, 'utf8');
  assert.match(src, /^const ASK_HUB = false;$/m, 'off as shipped');
  fs.writeFileSync(f, on ? src.replace(/^const ASK_HUB = .*;$/m, 'const ASK_HUB = true;') : src);
  return (await import(pathToFileURL(f).href)).AIHub;
};
const messages = [{ info: { role: 'assistant' }, parts: [{ type: 'text', text: 'x' }, { type: 'tool', callID: 'c1', state: { input: { command: 'make && rm x' } } }] }];
const made = (extra) => { const sent = []; return { sent, client: { app: { log: async () => {} }, session: { messages: async () => ({ data: messages }) }, _client: { post: async (r) => { sent.push(r); return {}; } }, ...extra } }; };
const asked = () => fs.existsSync(log) ? fs.readFileSync(log, 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l)).filter((x) => x[0] === 'opencode-ask').map((x) => x[1]) : [];
const until = async (f) => { for (let i = 0; i < 400; i++) { if (f()) return; await new Promise((r) => setTimeout(r, 25)); } throw Error('never came: ' + f); };
const calm = () => new Promise((r) => setTimeout(r, 400));
const ask = { type: 'permission.asked', properties: { id: 'per_1', sessionID: 'ses_1', permission: 'bash', patterns: ['make'], always: ['make *'], tool: { messageID: 'm', callID: 'c1' } } };
fs.writeFileSync(say, JSON.stringify({ reply: 'once' }));
{ // off: nothing is sent
  const m = made(), h = await (await load(false))({ client: m.client, directory: temp }); await h.event({ event: ask }); await calm(); assert.deepEqual([asked(), m.sent], [[], []]);
}
{ // on: the whole input of the very call, and once
  const m = made(), h = await (await load(true))({ client: m.client, directory: temp }); await h.event({ event: ask }); await until(() => m.sent.length);
  const [a] = asked(); assert.deepEqual([a.kind, a.whole, a.what.command, a.ref, a.session, a.pid], ['permission', true, 'make && rm x', 'per_1', 'ses_1', process.pid]);
  assert.equal(m.sent[0].url, '/permission/per_1/reply'); assert.deepEqual(m.sent[0].body, { reply: 'once' });
  await h.event({ event: { ...ask, properties: { ...ask.properties, id: 'per_2', tool: { callID: 'elsewhere' } } } }); await until(() => asked().length === 2); assert.equal(asked()[1].whole, false, 'the call was not found: it can be refused, not allowed');
  fs.writeFileSync(say, JSON.stringify({ reply: 'always' })); const had = m.sent.length; await h.event({ event: { ...ask, properties: { ...ask.properties, id: 'per_3' } } }); await until(() => asked().length === 3); await calm(); assert.ok(m.sent.length - had <= 1 && !m.sent.some((x) => x.body.reply === 'always'), 'never always');
}
{ // a tool's own `permission` or `patterns` would stand behind ours: such a call can be refused, not allowed
  fs.writeFileSync(say, JSON.stringify(null));
  for (const more of [{ permission: '0777 for everyone' }, { patterns: ['/**'] }]) {
    const m = made(); m.client.session.messages = async () => ({ data: [{ parts: [{ type: 'tool', callID: 'c1', state: { input: { path: '/srv', ...more } } }] }] });
    const h = await (await load(true))({ client: m.client, directory: temp }), before = asked().length; await h.event({ event: { ...ask, properties: { ...ask.properties, permission: 'files_chmod' } } }); await until(() => asked().length === before + 1); assert.equal(asked()[before].whole, false, JSON.stringify(more));
  }
}
{ // an answer that OpenCode does not take is not left confirmed on the hub
  fs.writeFileSync(say, JSON.stringify({ id: 'aq_1', reply: 'reject' })); const m = made({ permission: { reply: async () => ({ error: 'gone' }) } }), h = await (await load(true))({ client: m.client, directory: temp }); await h.event({ event: ask });
  await until(() => asked().some((a) => a.lost === 'aq_1')); assert.equal(asked().find((a) => a.lost).why, 'left');
}
{ // a question, through the SDK's own call where there is one
  fs.writeFileSync(say, JSON.stringify({ answers: [['A']] })); const got = [], m = made({ question: { reply: async (x) => { got.push(x); return {}; } } }), h = await (await load(true))({ client: m.client, directory: temp });
  await h.event({ event: { type: 'question.asked', properties: { id: 'que_1', sessionID: 'ses_1', questions: [{ question: 'Q?', options: [{ label: 'A' }] }] } } }); await until(() => got.length); assert.deepEqual(got[0], { requestID: 'que_1', answers: [['A']] }); assert.equal(m.sent.length, 0);
}
{ // answered in OpenCode first: the waiter hears it, and what the hub says then goes nowhere
  fs.writeFileSync(say, JSON.stringify('later')); const m = made(), h = await (await load(true))({ client: m.client, directory: temp }), before = asked().length; await h.event({ event: { ...ask, properties: { ...ask.properties, id: 'per_9' } } }); await until(() => asked().length === before + 1);
  await h.event({ event: { type: 'permission.replied', properties: { requestID: 'per_9', sessionID: 'ses_1', reply: 'reject' } } }); await until(() => asked().some((a) => a.done === 'per_9')); fs.writeFileSync(say + '.new', JSON.stringify({ id: 'aq_9', reply: 'once' })); fs.renameSync(say + '.new', say); await calm(); assert.deepEqual(m.sent, []); await until(() => asked().some((a) => a.lost === 'aq_9' && a.why === 'here'));
}
{ // a build with no way to reply: as before, nothing is sent
  const m = made({ _client: undefined }), h = await (await load(true))({ client: m.client, directory: temp }), before = asked().length; await h.event({ event: ask }); await calm(); assert.equal(asked().length, before);
}
console.log('opencode_ask_test: ok');
process.exit(0);
