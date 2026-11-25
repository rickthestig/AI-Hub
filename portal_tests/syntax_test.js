// Portal syntax highlighter tests: node portal_tests/syntax_test.js static/js/highlight.js (run by test_hub.py when node is installed).
// Also accepts an older single-file static/app.js, where the highlighter ends where codeInto() begins.
const fs=require('fs');
const src=fs.readFileSync(process.argv[2],'utf8');
const s=src.indexOf('/* ---- Syntax highlighting'),e=src.indexOf('function codeInto(pre,name,text){');
if(s<0)throw Error('No syntax highlighter in '+process.argv[2]);
const block=src.slice(s,e<0?undefined:e);
const ctx=`function el(tag,text,cls){return {tag,text,cls,kids:[],append(...x){this.kids.push(...x)}}}
function fileExt(name){const m=/\\.([A-Za-z0-9]+)$/.exec(name);return m?m[1].toLowerCase():''}
${block}
module.exports={SYN,synInto,syntaxFor,el};`;
const m={exports:{}};new Function('module',ctx)(m);const {SYN,synInto,syntaxFor,el}=m.exports;
function toks(lang,text){
  const out=el('root');synInto(out,text,SYN[lang]);const r=[];
  (function walk(n){for(const k of n.kids){if(typeof k==='string')continue;if(k.text!==undefined)r.push([k.cls,k.text]);else walk(k)}})(out);
  const flat=[];(function w(n){for(const k of n.kids){if(typeof k==='string')flat.push(k);else if(k.text!==undefined)flat.push(k.text);else w(k)}})(out);
  if(flat.join('')!==text)throw Error('roundtrip mismatch for '+lang);
  return r;
}
const has=(r,cls,text)=>r.some(([c,t])=>c==='syn-'+cls&&t===text);
const BS=String.fromCharCode(92);
const cases={
 python:[`@dataclass\nclass Foo(Base):\n    """Doc "string"."""\n    def run(self, x=0x1F):  # note\n        return print(f"hi {x}", 3.5e2)\n`,
  [['meta','@dataclass'],['keyword','class'],['def','Foo'],['string','"""Doc "string"."""'],['def','run'],['builtin','self'],['number','0x1F'],['comment','# note'],['builtin','print'],['string','f"hi {x}"'],['number','3.5e2']]],
 js:["// c\nexport async function load(id){ const t=`a${id}`; return await fetch('x/'+id, {n: 42}); }\nclass A extends B {}",
  [['comment','// c'],['keyword','export'],['def','load'],['string','`a${id}`'],['builtin','fetch'],['string',"'x/'"],['number','42'],['def','A'],['keyword','extends']]],
 json:['{"a": 1, "b": [true, null, "x"], "c": -2.5}',[['attr','"a"'],['number','1'],['keyword','true'],['keyword','null'],['string','"x"'],['number','-2.5']]],
 css:['/* c */\n@media (max-width:900px){.files-split{grid-template-columns:1fr;color:#a7e8c3 !important}}\na:hover{margin:0 4px}',
  [['comment','/* c */'],['keyword','@media'],['def','.files-split'],['attr','grid-template-columns'],['number','#a7e8c3'],['keyword','!important'],['attr','margin'],['number','4px']]],
 markup:['<!DOCTYPE html>\n<!-- hi -->\n<div class="a" data-x=\'1\' hidden>&amp; text</div>\n<script>const x = "</div>"; if(x) go();</script>\n<style>.a{color:red}</style>',
  [['meta','<!DOCTYPE html>'],['comment','<!-- hi -->'],['tag','div'],['attr','class'],['string','"a"'],['attr','hidden'],['meta','&amp;'],['tag','script'],['keyword','const'],['string','"</div>"'],['call','go'],['tag','style'],['def','.a'],['attr','color']]],
 powershell:["<# block #>\nfunction Get-Thing {\n  param([string]$Path = \"C:"+BS+"x\")\n  # c\n  Get-ChildItem -Path $Path -Recurse | Where-Object { $_.Length -gt 1MB }\n  $s = @'\nraw $here\n'@\n}",
  [['comment','<# block #>'],['keyword','function'],['def','Get-Thing'],['keyword','param'],['type','[string]'],['var','$Path'],['string','"C:'+BS+'x"'],['comment','# c'],['call','Get-ChildItem'],['attr','-Path'],['attr','-Recurse'],['var','$_'],['keyword','-gt'],['number','1MB'],['string',"@'\nraw $here\n'@"]]],
 bash:['#!/usr/bin/env bash\nset -euo pipefail\nmain() {\n  local dir="${1:-.}"  # default\n  for f in "$dir"/*.sh; do echo "$f" | grep -q x && n=$((n+1)); done\n  cat <<EOF\nhello $USER\nEOF\n  echo ${#arr[@]} done\n}',
  [['comment','#!/usr/bin/env bash'],['keyword','set'],['attr','-euo'],['def','main'],['keyword','local'],['string','"${1:-.}"'],['comment','# default'],['keyword','for'],['call','echo'],['call','grep'],['attr','-q'],['call','cat'],['string','<<EOF\nhello $USER\nEOF'],['var','${#arr[@]}']]],
};
let fails=0;
for(const [lang,[text,want]] of Object.entries(cases)){
  const r=toks(lang,text);
  for(const [c,t] of want)if(!has(r,c,t)){fails++;console.log('MISSING',lang,c,JSON.stringify(t),'\n  got:',JSON.stringify(r).slice(0,900))}
}
if(toks('bash','echo ${#arr[@]}').some(([c])=>c==='syn-comment'))fails++,console.log('bash ${#} misread as comment');
if(has(toks('css','a:hover{margin:0}'),'attr','a'))fails++,console.log('css selector as property');
for(const [n,l,t] of [['x.py','python',''],['a/b.ps1','powershell',''],['.bashrc','bash',''],['run','bash','#!/bin/sh\necho'],['tool','python','#!/usr/bin/env python3\n'],['x.svg','markup',''],['s.tsx','js',''],['m.md','',''],['notes.txt','','plain']]){
  const got=syntaxFor(n,t);if(got!==l)fails++,console.log('syntaxFor',n,JSON.stringify(got),'want',l);
}
for(const [lang,[text]] of Object.entries(cases)){
  const big=text.repeat(Math.ceil(300000/text.length)).slice(0,300000);const t0=Date.now();toks(lang,big);const ms=Date.now()-t0;
  console.log('perf 300k',lang,ms+'ms');if(ms>1500)fails++;
}
for(const lang of Object.keys(SYN)){
  const nasty='"'+('a'+BS).repeat(50000)+'\n/*'+'x'.repeat(50000)+'<!--'+"'".repeat(2000)+'<a '+'b="'.repeat(3000)+'@"'+'$'.repeat(5000);
  const t0=Date.now();toks(lang,nasty);const ms=Date.now()-t0;console.log('pathological',lang,ms+'ms');if(ms>1500)fails++;
}
console.log(fails?'FAILURES '+fails:'ALL OK');process.exit(fails?1:0);
