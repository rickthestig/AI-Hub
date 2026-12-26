// The clash screen (static/clashes.html and clashes.js, hub 1.96.0) run with a tiny stand-in DOM against answers a real hub gave
// (hub_tests/clashes_cases.py writes them): the list, one clash with its parts side by side, a pick, Land it, and the ?me=1 page.
// Usage: node portal_tests/clashes_page_test.js static/clashes.js answers.json
'use strict';
const fs = require('fs'), assert = require('assert');
const src = fs.readFileSync(process.argv[2], 'utf8'), answers = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

class Node {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.kids = []; this.own = ''; this.className = ''; this.hidden = false; this.attrs = {}; this.value = ''; this.disabled = false;
    this.classList = { add: c => { this.className += ' ' + c; } }; }
  append(...xs) { for (const x of xs) this.kids.push(typeof x === 'string' ? { text: x } : x); }
  replaceChildren(...xs) { this.kids = []; this.own = ''; this.append(...xs); }
  set textContent(t) { this.own = String(t); this.kids = []; }
  get textContent() { return this.own + this.kids.map(k => k instanceof Node ? k.textContent : k.text).join(''); }
  get lastChild() { return this.kids[this.kids.length - 1]; }
  setAttribute(k, v) { this.attrs[k] = String(v); } removeAttribute(k) { delete this.attrs[k]; }
  remove() { this.gone = true; } scrollIntoView() {} focus() {}
  all(pred, out = []) { if (pred(this)) out.push(this); for (const k of this.kids) if (k instanceof Node) k.all(pred, out); return out; }
}
const ids = ['note', 'stepup', 'stepup-link', 'cl-back', 'cl-all', 'cl-list', 'cl-list-text', 'cl-rows', 'cl-detail', 'cl-project', 'cl-title', 'cl-facts',
  'cl-why-box', 'cl-why', 'cl-bar', 'cl-left', 'cl-land', 'cl-drop', 'cl-files'];

async function page(search, hash, reply) {
  const byId = {}; for (const id of ids) { byId[id] = new Node(id.startsWith('cl-land') || id.startsWith('cl-drop') ? 'button' : 'div'); byId[id].id = id; }
  const calls = [], listeners = {};
  const location = { search, hash, pathname: '/static/clashes.html', href: 'https://hub.example/static/clashes.html' + search + hash, origin: 'https://hub.example', assign(u) { calls.push(['assign', u]); } };
  const fetch = async (url, init) => {
    const { op, args } = JSON.parse(init.body); calls.push([op, args]);
    assert.strictEqual(url, '../api/rpc'); assert.strictEqual(init.headers['X-AI-Request'], '1');
    const body = reply(op, args); return { status: 200, ok: true, json: async () => body };
  };
  const g = { document: { getElementById: id => byId[id], createElement: tag => new Node(tag) }, location, fetch, askYesNo: async () => true,   // hub 1.226.0: the page's own question (static/js/ask.js)
    addEventListener: (k, f) => { listeners[k] = f; }, URLSearchParams, URL, Date, Math, encodeURIComponent };
  new Function(...Object.keys(g), src)(...Object.values(g));
  const settle = () => new Promise(r => setTimeout(r, 20));
  await settle();
  return { byId, calls, settle, go: async h => { location.hash = h; listeners.hashchange(); await settle(); } };
}
const press = async (p, b) => { await b.onclick({ currentTarget: b }); await p.settle(); };
const buttons = (n, text) => n.all(x => x.tagName === 'BUTTON' && (!text || x.textContent === text));

(async () => {
  const c = answers.clash, id = c.id.slice(6);
  // The list: one row per waiting clash, linking to its own page.
  let p = await page('', '', op => { assert.strictEqual(op, 'clashes_list'); return answers.list; });
  assert.strictEqual(p.byId['cl-list'].hidden, false); assert.strictEqual(p.byId['cl-detail'].hidden, true);
  const links = p.byId['cl-rows'].all(x => x.tagName === 'A');
  assert.ok(links.some(a => a.href === '#' + id), 'the list links the clash');
  assert.ok(p.byId['cl-rows'].textContent.includes(c.summary));

  // One clash: the clashing parts side by side, Land it off until every choice is made.
  let picked = null;
  p = await page('', '#' + id, (op, args) => {
    if (op === 'clash_get') return c;
    if (op === 'clash_pick') { picked = args; return answers.picked; }
    if (op === 'approval_approve') return { revision: 99 };
    throw new Error('unexpected ' + op);
  });
  const files = p.byId['cl-files'];
  const clashing = c.files.filter(f => f.status === 'clash');
  assert.ok(clashing.length, 'the answer has a clashing file');
  const regions = files.all(x => x.className === 'cl-region');
  assert.strictEqual(regions.length, clashing.reduce((n, f) => n + f.regions.length, 0));
  const first = clashing[0].regions[0], sides = regions[0].all(x => x.className === 'cl-code' || x.className.startsWith('cl-code '));
  assert.strictEqual(sides[0].textContent, first.project || '(nothing: these lines are removed on this side)');
  assert.strictEqual(sides[1].textContent, first.incoming || '(nothing: these lines are removed on this side)');
  assert.strictEqual(p.byId['cl-land'].disabled, true); assert.ok(p.byId['cl-left'].textContent.includes('still to make'));
  assert.ok(!src.includes('innerHTML'));
  // Keep the incoming side for the first part: the pick names the file and the part, and the page repaints from the answer.
  await press(p, buttons(regions[0], 'The incoming side')[0]);
  assert.deepStrictEqual(picked, { id: c.id, path: clashing[0].path, keep: 'incoming', region: first.region });
  assert.strictEqual(p.byId['cl-land'].disabled, !answers.picked.ready);
  if (answers.picked.ready) {
    await press(p, p.byId['cl-land']);
    assert.ok(p.calls.some(([op, a]) => op === 'approval_approve' && a.id === c.id));
    assert.strictEqual(p.byId['note'].textContent, 'Landed as revision 99.');
  }

  // Hub 1.231.0: text typed under Write my own survives a pick elsewhere, and Land it waits until it is kept or thrown away.
  {
    const two = JSON.parse(JSON.stringify(c)), f = two.files.find(x => x.status === 'clash'), r1 = f.regions[0];
    f.regions = [{ ...r1, region: 1, lines: [1, 1], pick: '' }, { ...r1, region: 2, lines: [9, 11], pick: 'incoming' }]; two.files = [f]; two.open = 1; two.ready = false;
    const after = JSON.parse(JSON.stringify(two)); after.files[0].regions[0].pick = 'incoming'; after.open = 0; after.ready = true;
    const mine = JSON.parse(JSON.stringify(after)); mine.files[0].regions[1].pick = { text: 'my line' };
    let changed = null; const sent = [];
    p = await page('', '#' + id, (op, args) => { sent.push([op, args]); return op === 'clash_get' ? two : changed || (args.keep === 'text' ? mine : after); });
    const part = n => p.byId['cl-files'].all(x => x.className === 'cl-region')[n], area = n => part(n).all(x => x.tagName === 'TEXTAREA')[0], own = n => part(n).all(x => x.className === 'cl-own')[0];
    const left = () => p.byId['cl-left'].textContent, land = p.byId['cl-land'];
    buttons(part(1), 'Write my own')[0].onclick(); area(1).value = 'my line'; area(1).oninput();
    part(1).all(x => x.tagName === 'DETAILS')[0].open = true; part(1).all(x => x.tagName === 'DETAILS')[0].ontoggle();
    await press(p, buttons(part(0), 'The incoming side')[0]);
    assert.strictEqual(area(1).value, 'my line'); assert.strictEqual(own(1).hidden, false); assert.strictEqual(part(1).all(x => x.tagName === 'DETAILS')[0].open, true); assert.strictEqual(own(0).hidden, true);
    assert.strictEqual(land.disabled, true); assert.ok(left().includes('Your own text for 1 part is not kept yet'), left());
    // Going to the list and back keeps it too.
    p.byId['cl-list'].hidden = true; await p.go('#' + 'ab12ab12'); await p.go('#' + id); assert.strictEqual(area(1).value, 'my line');
    // Kept: nothing is open any more, and Land it is ready.
    await press(p, buttons(part(1), 'Keep my text')[0]);
    assert.deepStrictEqual(sent[sent.length - 1][1], { id: c.id, path: f.path, region: 2, keep: 'text', text: 'my line' });
    assert.strictEqual(land.disabled, false); assert.ok(left().startsWith('Every choice is made'));
    // Changed again and thrown away: back to what is kept.
    area(1).value = 'other'; area(1).oninput(); assert.strictEqual(land.disabled, true); buttons(part(1), 'Throw it away')[0].onclick(); assert.strictEqual(area(1).value, 'my line'); assert.strictEqual(land.disabled, false);
    // Every part of this file asks first (the stand-in answers yes), then the text is gone.
    area(1).value = 'other'; area(1).oninput(); await press(p, buttons(p.byId['cl-files'], 'The incoming side')[0]);
    assert.strictEqual(land.disabled, false); assert.strictEqual(own(1).hidden, false, 'Write my own was opened here and stays open'); assert.notStrictEqual(area(1).value, 'other');
    // The project changed the file again: the part has other lines, and the text is shown to copy instead of lost.
    area(1).value = 'keep me'; area(1).oninput(); changed = JSON.parse(JSON.stringify(two)); changed.files[0].regions[1].lines = [20, 22]; changed.files[0].picks_dropped = true;
    await press(p, buttons(part(0), 'The incoming side')[0]);
    const stray = p.byId['cl-files'].all(x => x.className === 'panel cl-stray');
    assert.strictEqual(stray.length, 1); assert.strictEqual(stray[0].all(x => x.tagName === 'TEXTAREA')[0].value, 'keep me'); assert.ok(stray[0].textContent.includes('lines 9 to 11')); assert.strictEqual(land.disabled, true);
    assert.notStrictEqual(area(1).value, 'keep me');
  }

  // Hub 1.307.0: Write my own starts from what is picked; the sign-in is asked for before the question; the rest of the save is named.
  {
    const one = JSON.parse(JSON.stringify(c)), f = one.files.find(x => x.status === 'clash'), asked = [];
    f.regions = [{ ...f.regions[0], region: 1, project: 'mine\n', incoming: 'theirs', pick: 'both' }]; one.files = [f, { path: 'b.txt', status: 'merges' }, { path: 'c.txt', status: 'clean' }]; one.open = 0; one.ready = true;
    p = await page('', '#' + id, op => op === 'clash_get' ? one : op === 'portal_whoami' ? { step_up: { url: '' } } : (asked.push(op), { revision: 5 }));
    assert.strictEqual(p.byId['cl-files'].all(x => x.tagName === 'TEXTAREA')[0].value, 'mine\ntheirs');
    assert.ok(p.byId['cl-left'].textContent.includes('The other 2 files of this save go in by themselves'));
    await press(p, p.byId['cl-land']);
    assert.deepStrictEqual(asked, []); assert.ok(p.byId['note'].textContent.startsWith('Confirm it is you first')); assert.strictEqual(p.byId['stepup'].hidden, false);
  }

  // A maintainer's page (?me=1): the me_ operations, and the way back to /me.
  const seen = [];
  p = await page('?me=1', '', op => { seen.push(op); return { allowed: true, waiting: [{ id: c.id, kind: 'clash', title: c.summary, files: 2, project_name: 'P', asked_by: 'k', at: 1 }, { id: 'deploy:x', kind: 'deploy' }] }; });
  assert.deepStrictEqual(seen, ['me_approvals']); assert.strictEqual(p.byId['cl-back'].href, '../me');
  assert.strictEqual(p.byId['cl-rows'].kids.length, 1, 'only clashes are listed');
  await p.go('#' + id);
  p = await page('?me=1', '#' + id, (op, args) => { seen.push(op); return op === 'me_clash_get' ? c : op === 'me_clash_pick' ? answers.picked : { revision: 7 }; });
  assert.ok(seen.includes('me_clash_get'));
  await press(p, buttons(p.byId['cl-files'], 'The incoming side')[0]);
  assert.ok(seen.includes('me_clash_pick'));
  if (answers.picked.ready) {
    await press(p, p.byId['cl-land']);
    assert.ok(p.calls.some(([op, a]) => op === 'me_approval_decide' && a.id === c.id && a.decision === 'approve'));
  }
  console.log('clash page ok');
})().catch(e => { console.error(e); process.exit(1); });
