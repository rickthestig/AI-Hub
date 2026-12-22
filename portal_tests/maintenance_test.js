const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const src=fs.readFileSync(__dirname+'/../static/js/routines.js','utf8');
let confirmed=false;
const sent=[],p={kind:'maintenance',snapshot:'fresh',source:2,project:'p',goals:['Review regression'],text:'private log'};
const env={askYesNo:async()=>confirmed,notice(){},api:async(op,args)=>{if(op==='recipe_preview')return p;assert.equal(op,'board_task_add');sent.push(args);return {id:'test'}}};
vm.runInNewContext(src.slice(src.indexOf('async function recipeMaintenancePlan'),src.indexOf('function recipeRun(')),env);
(async()=>{
const send=(x={})=>env.recipeMaintenancePlan({id:'r',recipe:{project:'p'}},{source:2,snapshot:'fresh',...x});
await send();assert.equal(sent.length,0);confirmed=true;
await assert.rejects(send({snapshot:'old'}));await assert.rejects(send({source:1}));
p.project='other';await assert.rejects(send());p.project='p';
await send();assert.equal(sent.length,1);assert.equal(sent[0].plan_only,true);assert.equal(sent[0].use_tools,false);
assert(!sent[0].detail.includes('private log'));console.log('Confirmation, stale evidence, project isolation and plan-only routing passed');
})();
