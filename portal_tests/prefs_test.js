// node portal_tests/prefs_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.205.0 (UX-16; static/js/prefs.js): a choice is kept per account in this browser; two accounts on one computer keep their own; a
// choice from before 1.205.0 moves under the first account that reads it; when the browser will not keep it, it lasts for the visit and the
// person is told once.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const store={'aihub.board.view':'list'};
const local={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v)},removeItem:k=>{delete store[k]}};
const notes=[];
const env={localStorage:local,JSON,notice:t=>notes.push(t),portalWhoData:{hub_account:false,user:'ana'}};
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/prefs.js','utf8'),env);
assert.equal(env.prefGet('aihub.board.view','board'),'list','an old plain-word choice is read');
assert(!('aihub.board.view' in store)&&store['aihub.board.view|ana']==='list','and moved under the account');
assert.equal(env.prefSet('aihub.project.pins',['tests']),'browser');
assert.equal(JSON.stringify(env.prefGet('aihub.project.pins',[])),'["tests"]');
env.portalWhoData={hub_account:false,user:'ben'};
assert.equal(JSON.stringify(env.prefGet('aihub.project.pins',[])),'[]','another account keeps its own');
assert.equal(env.prefGet('aihub.board.view','board'),'board');
assert.equal(env.prefLasts(),'Kept in this browser for your account.');
// Storage refused: the choice still works for this visit, said once.
local.setItem=()=>{throw Error('quota')};
assert.equal(env.prefSet('aihub.home.layout','simple'),'visit');
assert.equal(env.prefGet('aihub.home.layout','classic'),'simple');
env.prefSet('aihub.board.view','list');
assert.equal(notes.length,1);assert.match(notes[0],/this visit only/);
assert.match(env.prefLasts(),/this visit only/);
console.log('Preferences: per account, old choices moved, visit-only when the browser will not keep them');
