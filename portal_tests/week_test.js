// node portal_tests/week_test.js (hub_tests/flows_cases.py runs it)
// Hub 1.242.0 (static/js/week.js): seven days with what runs on each, repeats as one line, each line opening what it is; a kind can be hidden; a
// late answer never replaces a newer one; without the right to open something its line is plain text.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const T=Date.UTC(2027,0,13,2)/1000,item=(kind,o={})=>({kind,id:kind+'1',name:'The '+kind,project:'P',project_name:'Paint',at:T,last:T,count:1,times:[T],hosts:[],when:'',reason:'',note:'',zone:'UTC',...o});
const week=items=>({now:T,zone:'UTC',today:'2027-01-13',kinds:{routine:'Routines',flow:'Flows',later:'Sent later'},total:items.length,days:[...Array(7)].map((_,n)=>({date:'2027-01-'+(13+n),items:n?[]:items}))});
const start=(pre='')=>env(['js/send-later.js','js/week.js'],{pre:`var window=globalThis,opened=[];function recipeFlowOpen(r){opened.push(['flow',r.id,r.name])}function boardOpen(id){opened.push(['task',id])}async function openProject(id){opened.push(['project',id])}async function ptOpen(k){opened.push(['tool',k])}function openHubSettings(k){opened.push(['settings',k])}`+pre});
(async()=>{
  const p=start(),all=[item('routine',{count:12,times:[T,T+7200],last:T+22*3600,project_name:''}),item('flow',{reason:'Automation is paused for this project'}),item('test'),item('task'),item('update',{until:T+3600})];
  p.run(`var answers=${JSON.stringify(week(all))};auto=op=>op==='week_runs'?answers:undefined`);p.run('weekOpen()');await settle();
  const d=p.nodes['week-dialog'],t=p.flat(d);assert.equal(p.walk(d).filter(n=>n.classList.contains('week-day')).length,7);assert.match(t,/Today, Wednesday/);assert.match(t,/Tomorrow, Thursday/);assert.match(t,/12 times, /);assert.match(t,/Would not run now: Automation is paused/);assert.match(t,/Nothing planned/);assert.match(t,/Reading this sends nothing/);
  const press=async name=>{if(!d.open)d.open=true;p.walk(d).find(n=>n.classList.contains('week-item')&&p.flat(n).includes(name)).onclick();await settle()};
  await press('The flow');await press('The test');await press('The task');await press('The update');assert.equal(p.run('JSON.stringify(opened)'),JSON.stringify([['flow','flow1','The flow'],['project','P'],['tool','tests'],['task','task1'],['settings','updates']]));assert.equal(d.open,false);
  d.open=true;const chip=p.walk(d).find(n=>n.classList.contains('chip')&&n.textContent==='Flows');chip.onclick();assert.equal(chip.getAttribute('aria-pressed'),'false');assert(!p.flat(d).includes('The flow |'));chip.onclick();
  // a slow answer
  p.run('auto=()=>undefined;weekLoad();weekLoad()');await settle();p.run(`held.week_runs[1].y(${JSON.stringify(week([item('flow',{name:'Newer'})]))})`);await settle();p.run(`held.week_runs[0].y(${JSON.stringify(week([item('flow',{name:'Older'})]))})`);await settle();assert.match(p.flat(d),/Newer/);assert(!p.flat(d).includes('Older'));
  // no right to open; nothing planned; an error
  const q=start('function portalMay(op){return op==="week_runs"}');q.run(`auto=()=>(${JSON.stringify(week([item('flow'),item('routine')]))})`);q.run('weekOpen()');await settle();assert.equal(q.walk(q.nodes['week-dialog']).filter(n=>n.classList.contains('week-item')&&n.tag==='button').length,0);
  q.run(`auto=()=>(${JSON.stringify(week([]))})`);q.run('weekLoad()');await settle();assert.match(q.flat('week-body'),/Nothing is planned for the next seven days\. Give a routine or a flow a schedule/);
  q.run('auto=()=>{throw Error("no answer")}');q.run('weekLoad()');await settle();assert.match(q.flat('week-body'),/Could not load the week: no answer/);
  console.log('week ok');
})().catch(e=>{console.error(e);process.exit(1)});
