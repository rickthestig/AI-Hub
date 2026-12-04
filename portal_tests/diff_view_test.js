// Side-by-side diff rows (static/js/history.js, hub 1.35.0) run with a tiny stand-in DOM: line numbers on both sides,
// deletions paired with the additions that replace them, and the changed middle of a paired line marked.
// Usage: node portal_tests/diff_view_test.js static/js/history.js
'use strict';
const fs = require('fs'), assert = require('assert');
const src = fs.readFileSync(process.argv[2], 'utf8');
function grab(name) {
  const at = src.indexOf('function ' + name + '(');
  if (at < 0) throw new Error('missing function ' + name);
  let depth = 0, i = src.indexOf('{', at);
  for (; i < src.length; i++) { if (src[i] === '{') depth++; else if (src[i] === '}' && --depth === 0) break; }
  return src.slice(at, i + 1);
}
class Node {
  constructor(tag, cls) { this.tag = tag; this.className = cls || ''; this.kids = []; this.own = ''; }
  append(...xs) { for (const x of xs) this.kids.push(typeof x === 'string' ? { text: x } : x); }
  set textContent(t) { this.own = t; this.kids = []; }
  get textContent() { return this.own + this.kids.map(k => k instanceof Node ? k.textContent : k.text).join(''); }
}
const el = (tag, text, cls) => { const n = new Node(tag, cls); if (text !== undefined) n.textContent = text; return n; };
const make = new Function('el', grab('diffLines') + grab('diffMarked') + grab('diffSideRows') + 'return {diffLines,diffMarked,diffSideRows};');
const { diffLines, diffMarked, diffSideRows } = make(el);

const diff = ['--- a.txt (revision 1)', '+++ a.txt (revision 2)', '@@ -1,4 +1,4 @@', ' one', '-two apples', '+two pears', ' three', '-gone', '+new line', '+extra', ''].join('\n');
const rows = diffLines(diff);
assert.deepStrictEqual(rows.map(r => r.cls), ['dl-head', 'dl-head', 'dl-hunk', 'dl-ctx', 'dl-del', 'dl-add', 'dl-ctx', 'dl-del', 'dl-add', 'dl-add']);
assert.deepStrictEqual(rows.filter(r => r.cls !== 'dl-head' && r.cls !== 'dl-hunk').map(r => [r.o, r.n]), [[1, 1], [2, ''], ['', 2], [3, 3], [4, ''], ['', 4], ['', 5]]);

const grid = diffSideRows(rows);
assert.strictEqual(grid.className, 'sbs');
const cells = grid.kids;
// The hunk header spans the row; the file names (dl-head) are left out.
assert.strictEqual(cells[0].className, 'sh');
const quads = []; for (let i = 1; i < cells.length; i += 4) quads.push(cells.slice(i, i + 4));
assert.strictEqual(quads.length, 5, 'one row per context line and per pair');
assert.deepStrictEqual(quads.map(q => q.map(c => c.className)), [
  ['sn', 'sc', 'sn', 'sc'], ['sn', 'sd', 'sn', 'sa'], ['sn', 'sc', 'sn', 'sc'], ['sn', 'sd', 'sn', 'sa'], ['sn', 'sx', 'sn', 'sa']]);
assert.deepStrictEqual(quads.map(q => [q[0].textContent, q[2].textContent]), [['1', '1'], ['2', '2'], ['3', '3'], ['4', '4'], ['', '5']]);
// The changed word is marked on both sides; the common start stays plain.
const left = quads[1][1], right = quads[1][3];
assert.strictEqual(left.textContent, 'two apples'); assert.strictEqual(right.textContent, 'two pears');
const mark = n => n.kids.find(k => k instanceof Node && k.tag === 'mark');
assert.ok(mark(left) && mark(right), 'changed part marked');
assert.ok(!mark(left).textContent.startsWith('two'), 'common start not marked');
// A line rewritten almost entirely is shown plain, not as one big mark.
const whole = el('span'); diffMarked(whole, 'abc', 'xyz'); assert.strictEqual(whole.textContent, 'abc'); assert.ok(!mark(whole));
// An empty line keeps its row height.
const blank = diffSideRows(diffLines(['@@ -1 +1 @@', '-', '+x'].join('\n')));
assert.strictEqual(blank.kids[2].textContent || blank.kids[2].own, ' ');
console.log('diff view ok');
