// node portal_tests/ask_test.js (hub_tests/ask_cases.py runs it)
// Hub 1.211.0, the in-portal questions (static/js/ask.js) against a stand-in page that has what a question needs and the shared stand-in
// lacks (events that bubble, modal pop-ups that stack and hand focus back, focus that a disabled or covered control refuses):
// each helper's answer for its button, Cancel and Escape; problems shown in the pop-up; Enter; focus on the field or, for a risky act, on
// Cancel; focus back where it was; one question at a time; a question over an open pop-up; with base.js's helpers and without them.
// Then two guards over the portal's scripts: no call of the browser's own prompt() or alert() is left (confirm() is allowed until its own
// conversion), and no question is asked without await (a promise is always "yes").
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const top=path.join(__dirname,'..');
const read=f=>fs.readFileSync(path.join(top,f),'utf8');
const {mk,walk}=require('./stand_in_dom.js')();
const askSrc=read('static/js/ask.js');
const tick=(ms=0)=>new Promise(r=>setTimeout(r,ms));
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);   // answers come from another realm: compare what they hold

/* ---- The stand-in page ---- */
function page(base){
  const body=mk('body');let cur=null;
  const doc={body,documentElement:mk('html'),modals:[],get activeElement(){return cur&&cur.isConnected&&!cur.disabled?cur:body},createElement:t=>make(t)};
  function make(tag,txt,cls){
    const n=mk(tag,txt,cls);
    n.tagName=tag.toUpperCase();n.listeners={};n.hidden=false;n.disabled=false;
    Object.defineProperty(n,'isConnected',{get(){for(let c=n;c;c=c.parentNode)if(c===body)return true;return false}});
    n.contains=x=>walk(n).includes(x);
    n.addEventListener=(type,fn)=>{(n.listeners[type]||(n.listeners[type]=[])).push(fn)};
    n.dispatch=(type,props={})=>{
      const e={type,target:n,defaultPrevented:false,preventDefault(){e.defaultPrevented=true},...props};
      for(let c=n;c;c=c.parentNode){if(typeof c['on'+type]==='function')c['on'+type](e);for(const fn of (c.listeners&&c.listeners[type])||[])fn(e)}
      return e;
    };
    n.focus=()=>{const over=doc.modals[doc.modals.length-1];if(n.disabled||!n.isConnected||(over&&!over.contains(n)))return;cur=n};   // a covered or disabled control refuses focus
    n.select=()=>{n.selected=true};
    const find=n.querySelector.bind(n);
    n.querySelector=sel=>sel.startsWith('#')?walk(n).slice(1).find(x=>x.id===sel.slice(1))||null:find(sel);
    if(tag==='dialog'){
      n.open=false;
      n.showModal=()=>{
        if(!n.isConnected)throw new Error('The pop-up is not in the page');if(n.open)throw new Error('The pop-up is already open');
        n.open=true;n._back=doc.activeElement;doc.modals.push(n);cur=null;
        const first=walk(n).find(x=>x.attrs&&x.attrs.autofocus!==undefined&&!x.disabled);if(first)first.focus();
      };
      n.close=()=>{   // like a browser: focus goes back where it was, and "close" is told a moment later
        if(!n.open)return;n.open=false;doc.modals=doc.modals.filter(x=>x!==n);cur=null;
        if(n._back&&n._back!==body)n._back.focus();
        setTimeout(()=>n.dispatch('close'),0);
      };
      n.getBoundingClientRect=()=>({left:100,right:500,top:100,bottom:400});
    }
    return n;
  }
  const used={open:0,shut:0,toast:0};
  const env={document:doc,setTimeout,clearTimeout,console};
  if(base)Object.assign(env,{   // what base.js gives: the animated open and close, and the place messages are shown
    openDialog:d=>{used.open++;if(d.open)return;d._closing=false;env.accOpeners.set(d,{node:doc.activeElement});d.showModal()},
    // what access-keys.js gives: who opened each pop-up, and the same control found again after the page drew it anew
    accOpeners:new Map(),accRemember:n=>({node:n,label:n.textContent}),accBackTarget:saved=>walk(body).find(x=>x.tag==='button'&&x.textContent===saved.label&&!x.disabled)||null,
    shut:d=>{if(!d.open||d._closing)return;used.shut++;d._closing=true;setTimeout(()=>{d._closing=false;d.close()},5)},
    toastHost:box=>{used.toast++;body.append(box)}});
  vm.createContext(env);vm.runInContext(askSrc,env);
  const opener=make('button','Open');body.append(opener);
  const api={env,doc,body,make,used,opener,
    dialogs:()=>body.children.filter(n=>n.tag==='dialog'),
    now:()=>{const d=body.children.filter(n=>n.tag==='dialog'&&n.open&&n.classList.contains('ask-dialog'));return d[d.length-1]||null},
    click:n=>{if(n.disabled)return;const e=n.dispatch('click');if(!e.defaultPrevented&&n.tag==='button'&&n.type==='submit')n.closest('form').dispatch('submit')},
    key:(n,key,more={})=>{const e=n.dispatch('keydown',{key,...more});if(!e.defaultPrevented&&key==='Enter'&&n.tag==='button')api.click(n);return e},
    type:(n,v)=>{n.value=v;n.dispatch('input')},
    pick:(d,i)=>{const rs=api.all(d,'input').filter(x=>x.type==='radio');rs.forEach((r,k)=>{r.checked=k===i});rs[i].dispatch('change')},
    all:(d,tag)=>walk(d).filter(n=>n.tag===tag),
    button:(d,label)=>walk(d).find(n=>n.tag==='button'&&n.textContent===label),
    errors:d=>walk(d).filter(n=>n.classList&&n.classList.contains('ask-error')&&!n.hidden).map(n=>n.textContent),
    words:d=>walk(d).filter(n=>n.tag!=='#text').map(n=>n.textContent).filter(Boolean).join(' | '),
    async shown(){await tick();const d=api.now();assert(d,'a question is open');return d},
    async closed(){await tick(base?12:0);await tick();await tick()}};
  return api;
}
const byId=(d,id)=>walk(d).find(n=>n.id===id);

async function helpers(base){
  const p=page(base),{env,doc,opener}=p;
  const focusOn=(n,m)=>assert(doc.activeElement===n,(m||'focus is where it belongs')+' (it is on '+(doc.activeElement.tag||'nothing')+' '+JSON.stringify(doc.activeElement.textContent||'')+')');   // not assert.equal: that would print the whole page
  opener.focus();focusOn(opener);

  /* askYesNo: its button, Cancel, Escape; names; where focus goes */
  let got=env.askYesNo({title:'Delete this memory?',text:'It cannot be brought back.',yes:'Delete memory',danger:true});
  let d=await p.shown();
  assert.equal(p.dialogs().length,1);
  const title=byId(d,d.attrs['aria-labelledby']),desc=byId(d,d.attrs['aria-describedby']);
  assert.equal(title.textContent,'Delete this memory?');assert.equal(title.tag,'h2');
  assert(p.words(desc).includes('It cannot be brought back.'),'the text describes the pop-up');
  const yes=p.button(d,'Delete memory'),no=p.button(d,'Cancel');
  assert(yes&&no,'the yes button is named for the act');
  assert(yes.classList.contains('danger')&&!yes.classList.contains('primary'),'a risky act has the danger look');
  focusOn(no,'a risky question opens with focus on Cancel');
  assert.equal(base?p.used.open:1,1,'opened with openDialog when base.js is there');
  p.click(yes);await p.closed();
  assert.equal(await got,true);
  assert.equal(p.dialogs().length,0,'the pop-up is taken out of the page');
  focusOn(opener,'focus is back on the button that asked');
  if(base)assert.equal(p.used.shut,1,'closed with the animation when base.js is there');

  got=env.askYesNo({text:'Archive it?',yes:'Archive'});d=await p.shown();
  assert.equal(byId(d,d.attrs['aria-labelledby']).classList.contains('ask-text'),true,'with no title the question itself names the pop-up');
  focusOn(p.button(d,'Archive'),'an ordinary question opens on its yes button');
  assert(p.button(d,'Archive').classList.contains('primary'));
  p.click(p.button(d,'Cancel'));await p.closed();assert.equal(await got,false,'Cancel is no');

  got=env.askYesNo('Go ahead?');d=await p.shown();
  assert(p.words(d).includes('Go ahead?')&&p.button(d,'Yes'),'a plain string is the question');
  d.dispatch('cancel');await p.closed();assert.equal(await got,false,'Escape is no');
  focusOn(opener);

  got=env.askYesNo({text:'Enter on the yes button?',yes:'Do it'});d=await p.shown();
  p.key(doc.activeElement,'Enter',{repeat:true});await tick(30);assert(p.now()===d,'Enter still held down from the press that asked does not answer');
  p.key(doc.activeElement,'Enter');await p.closed();assert.equal(await got,true,'Enter on the focused yes button sends');
  got=env.askYesNo({text:'Enter on Cancel?',yes:'Remove',danger:true});d=await p.shown();
  p.key(doc.activeElement,'Enter');await p.closed();assert.equal(await got,false,'Enter on the safe button of a risky question is no');

  // closed some other way (a browser closes a pop-up on a second Escape whatever the page says): still an answer, and it is "no"
  got=env.askYesNo({text:'Closed from outside?'});d=await p.shown();d.close();await p.closed();assert.equal(await got,false);
  assert.equal(p.dialogs().length,0);

  /* askText */
  got=env.askText({title:'Rename the group',label:'New name',value:'Design',hint:'People see this name.',required:true,yes:'Rename'});d=await p.shown();
  let box=p.all(d,'input')[0];
  focusOn(box,'focus goes to the field');assert.equal(box.selected,true,'the text there is selected, ready to type over');
  assert.equal(box.value,'Design');assert.equal(box.type,'text');
  assert(p.words(d).includes('New name')&&p.words(d).includes('People see this name.'));
  assert.equal(byId(d,box.attrs['aria-describedby']).textContent,'People see this name.','the hint describes the field');
  p.type(box,'   ');p.key(box,'Enter');await tick();
  assert(p.now()===d,'an empty required field keeps the pop-up open');
  same(p.errors(d),['Fill this in to go on.']);
  assert.equal(box.attrs['aria-invalid'],'true');assert(box.attrs['aria-describedby'].split(' ').some(id=>byId(d,id).attrs.role==='alert'),'the problem is tied to the field');
  focusOn(box,'focus stays on the field with the problem');
  p.type(box,'Platform');same(p.errors(d),[],'typing clears the problem');assert.equal(box.attrs['aria-invalid'],undefined);
  p.key(box,'Enter');await p.closed();
  assert.equal(await got,'Platform','Enter sends what was typed');focusOn(opener);

  got=env.askText({label:'Reason (optional)'});d=await p.shown();
  assert.equal(d.attrs['aria-label'],'Reason (optional)','with no title or text the field label names the pop-up');
  p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'','an empty optional answer is an empty text, not a cancel');
  got=env.askText({label:'Reason (optional)'});d=await p.shown();p.type(p.all(d,'input')[0],'typed, then cancelled');
  p.click(p.button(d,'Cancel'));await p.closed();assert.equal(await got,null,'Cancel is null');
  got=env.askText({label:'Reason (optional)'});d=await p.shown();d.dispatch('cancel');await p.closed();assert.equal(await got,null,'Escape is null');

  got=env.askText({title:'Notes',label:'What happened',multiline:true,value:'line one'});d=await p.shown();
  box=p.all(d,'textarea')[0];assert(box,'multiline is a text box of several lines');assert.notEqual(box.selected,true,'long text is not selected, so a key does not wipe it');
  assert.equal(p.key(box,'Enter').defaultPrevented,false,'Enter in a text box makes a new line');await tick();assert(p.now()===d,'the question is still open');
  p.type(box,'line one\nline two');p.key(box,'Enter',{ctrlKey:true});await p.closed();assert.equal(await got,'line one\nline two','Ctrl+Enter sends');

  got=env.askText({label:'Share (1 to 99 %)',type:'number',value:'80',min:1,max:99,required:true});d=await p.shown();box=p.all(d,'input')[0];
  assert.equal(box.type,'number');assert.equal(box.min,'1');assert.equal(box.max,'99');
  p.type(box,'120');p.click(p.button(d,'OK'));same(p.errors(d),['Enter a number from 1 to 99.']);
  p.type(box,'abc');p.click(p.button(d,'OK'));same(p.errors(d),['Enter a number.']);
  p.type(box,'');p.click(p.button(d,'OK'));same(p.errors(d),['Enter a number.']);
  p.type(box,'');box.validity={badInput:true};p.click(p.button(d,'OK'));same(p.errors(d),['Enter a number.'],'letters a number box swallowed still count as a problem');box.validity=undefined;
  p.type(box,'55');p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'55','a number comes back as the text typed');

  got=env.askText({label:'Days',type:'number',whole:true,min:1});d=await p.shown();box=p.all(d,'input')[0];
  p.type(box,'1.5');p.click(p.button(d,'OK'));same(p.errors(d),['Enter a whole number.']);
  p.type(box,'0');p.click(p.button(d,'OK'));same(p.errors(d),['Enter 1 or more.']);
  p.type(box,'');p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'','a number that is not required may be left empty');

  got=env.askText({label:'Expiry',type:'date',value:'2027-03-31',min:'2027-01-01',none:'No expiry'});d=await p.shown();box=p.all(d,'input')[0];
  assert.equal(box.type,'date');assert.equal(box.value,'2027-03-31');assert.notEqual(box.selected,true);
  p.type(box,'2027-02-30');p.click(p.button(d,'OK'));assert.match(p.errors(d)[0],/not a date/);
  p.type(box,'2026-12-01');p.click(p.button(d,'OK'));same(p.errors(d),['Choose 2027-01-01 or later.']);
  p.click(p.button(d,'No expiry'));assert.equal(box.value,'','the way out of a date empties it');same(p.errors(d),[]);focusOn(box);
  p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'','no date is an empty text');

  got=env.askText({label:'Name',maxlength:5,check:v=>v==='taken'?'That name is in use.':''});d=await p.shown();box=p.all(d,'input')[0];
  assert.equal(box.maxLength,5);
  p.type(box,'much too long');p.click(p.button(d,'OK'));same(p.errors(d),['Use 5 characters or fewer.']);
  p.type(box,'taken');p.click(p.button(d,'OK'));same(p.errors(d),['That name is in use.'],'the caller\'s own check is shown in the pop-up');
  p.type(box,'free');p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'free');

  // never for secrets; and a question that could not be shown does not block the next one
  await assert.rejects(env.askText({label:'Password',type:'password'}),/never asked for this way/);
  await assert.rejects(env.askForm({fields:[{name:'x',type:'colour'}]}),/Unknown kind of field/);
  assert.equal(p.dialogs().length,0);
  got=env.askYesNo('Still working?');d=await p.shown();p.click(p.button(d,'Yes'));await p.closed();assert.equal(await got,true);

  /* askChoice: a list for a few, a drop-down for many; the answer is the option's own value */
  const modes=[{value:'read-only',label:'Read only',hint:'It reads and changes nothing.'},{value:'write',label:'Write'},{value:'publish',label:'Publish'}];
  got=env.askChoice({title:'Key permissions',options:modes,value:'write',yes:'Save'});d=await p.shown();
  let radios=p.all(d,'input').filter(x=>x.type==='radio');
  assert.equal(radios.length,3);same(radios.map(r=>r.checked),[false,true,false],'the present choice is picked');
  focusOn(radios[1],'focus is on the picked option');
  const group=p.all(d,'fieldset')[0];assert.equal(group.attrs.role,'radiogroup');assert.equal(group.attrs['aria-labelledby'],d.attrs['aria-labelledby'],'the list is named by the question');
  assert.equal(byId(d,radios[0].attrs['aria-describedby']).textContent,'It reads and changes nothing.');
  p.pick(d,2);p.key(radios[2],'Enter');await p.closed();assert.equal(await got,'publish');
  got=env.askChoice({title:'Pick one',options:[{value:1,label:'One'},{value:2,label:'Two'}]});d=await p.shown();
  p.click(p.button(d,'OK'));same(p.errors(d),['Choose one.'],'nothing picked is a problem, not an answer');
  p.pick(d,1);same(p.errors(d),[]);p.click(p.button(d,'OK'));await p.closed();assert.strictEqual(await got,2,'the value keeps its kind');
  got=env.askChoice({title:'Pick one',options:['a','b']});d=await p.shown();p.click(p.button(d,'Cancel'));await p.closed();assert.equal(await got,null);
  const many=Array.from({length:9},(_,i)=>({value:'p'+i,label:'Project '+i}));
  got=env.askChoice({title:'Which project?',options:many,value:'p4'});d=await p.shown();
  let sel=p.all(d,'select')[0];assert(sel&&!p.all(d,'input').length,'many options are a drop-down');
  assert.equal(sel.children.length,9);assert.equal(sel.value,'4');focusOn(sel);
  sel.value='7';sel.dispatch('change');p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'p7');
  got=env.askChoice({title:'Which project?',options:many});d=await p.shown();sel=p.all(d,'select')[0];
  assert.equal(sel.children.length,10,'with nothing chosen yet the list starts on "Choose…"');assert.equal(sel.value,'');
  p.click(p.button(d,'OK'));same(p.errors(d),['Choose one.']);d.dispatch('cancel');await p.closed();assert.equal(await got,null);

  /* askForm: two things asked at once */
  got=env.askForm({title:'Change the budget',yes:'Change budget',fields:[
    {name:'amount',label:'Monthly budget in dollars',type:'number',value:'50',required:true},
    {name:'warn',label:'Alert first at this share (1 to 99 %)',type:'number',value:'80',required:true,min:1,max:99},
    {name:'mode',label:'When it is reached',type:'choice',value:'warn',options:[{value:'warn',label:'Warn'},{value:'block',label:'Block'}]},
    {name:'tell',label:'Tell everyone',type:'checkbox',value:true},
    {name:'note',label:'Note',multiline:true}],check:v=>Number(v.amount)>1000?'That is more than this hub allows.':''});d=await p.shown();
  let ins=p.all(d,'input');focusOn(ins[0],'focus on the first field');
  p.type(ins[0],'');p.type(ins[1],'150');p.click(p.button(d,'Change budget'));
  same(p.errors(d),['Enter a number.','Enter a number from 1 to 99.'],'every problem is shown at once');focusOn(ins[0],'focus on the first field with a problem');
  p.type(ins[0],'5000');p.type(ins[1],'90');p.click(p.button(d,'Change budget'));same(p.errors(d),['That is more than this hub allows.'],'a problem with the whole answer is shown too');
  p.type(ins[0],'75');p.pick(d,1);ins.find(x=>x.type==='checkbox').checked=false;p.type(p.all(d,'textarea')[0],'for Q1');
  p.click(p.button(d,'Change budget'));await p.closed();
  same(await got,{amount:'75',warn:'90',mode:'block',tell:false,note:'for Q1'});
  got=env.askForm({title:'Change the budget',fields:[{name:'a',label:'A'}]});d=await p.shown();d.dispatch('cancel');await p.closed();assert.equal(await got,null);
  got=env.askForm({title:'Risky',danger:true,yes:'Break the lock',fields:[{name:'why',label:'Reason (optional)'}]});d=await p.shown();
  assert(p.button(d,'Break the lock').classList.contains('danger'));focusOn(p.all(d,'input')[0],'with something to type, focus is on the field');
  p.click(p.button(d,'Cancel'));await p.closed();assert.equal(await got,null);

  /* tell: a result to read */
  got=env.tell({title:'What was done',text:'Three steps ran.',lines:['Image: updated','Allow list: kept','Client: failed (offline)']});d=await p.shown();
  same(p.all(d,'li').map(n=>n.textContent),['Image: updated','Allow list: kept','Client: failed (offline)']);
  assert.equal(p.all(d,'button').length,1,'one button');focusOn(p.button(d,'Close'));
  assert.equal(d.attrs['aria-describedby'].split(' ').length,2,'the sentence and the list are both read out');
  p.click(p.button(d,'Close'));await p.closed();assert.equal(await got,undefined);focusOn(opener);
  got=env.tell('Saved elsewhere.');d=await p.shown();d.dispatch('cancel');await p.closed();await got;
  got=env.tell({title:'Read me',text:'x'});d=await p.shown();d.dispatch('click',{clientX:300,clientY:200});await tick(20);assert(p.now()===d,'a click inside keeps it open');
  d.dispatch('click',{clientX:20,clientY:20});await p.closed();await got;assert.equal(p.dialogs().length,0,'a click outside closes a result');
  got=env.askText({label:'Typed'});d=await p.shown();p.type(p.all(d,'input')[0],'half a sentence');d.dispatch('click',{clientX:20,clientY:20});await tick(20);
  assert(p.now()===d,'a click outside never closes a question, so what was typed is not lost');assert.equal(d._typed,true);
  p.click(p.button(d,'OK'));await p.closed();assert.equal(await got,'half a sentence');

  /* askTyped: type the name to confirm */
  got=env.askTyped({title:'Delete "Shop site"?',text:'This cannot be undone.',expect:'Shop site',accept:['p_81c2'],yes:'Delete project'});d=await p.shown();
  const del=p.button(d,'Delete project');box=p.all(d,'input')[0];
  assert(p.words(d).includes('Shop site'),'the name to type is shown as text that can be copied');
  assert(del.classList.contains('danger'));assert.equal(del.disabled,true,'the button waits for the name');focusOn(box);
  p.type(box,'shop site');assert.equal(del.disabled,true);
  p.key(box,'Enter');await tick();assert(p.now()===d,'the question is still open');assert.match(p.errors(d)[0],/does not match/);
  p.type(box,' Shop site ');assert.equal(del.disabled,false,'spaces around the name do not matter');
  p.click(del);await p.closed();assert.equal(await got,true);
  got=env.askTyped({title:'Delete?',expect:'Shop site',accept:['p_81c2'],yes:'Delete project'});d=await p.shown();
  p.type(p.all(d,'input')[0],'p_81c2');p.key(p.all(d,'input')[0],'Enter');await p.closed();assert.equal(await got,true,'another accepted text (the id) works too');
  got=env.askTyped({title:'Delete?',expect:'Shop site'});d=await p.shown();p.type(p.all(d,'input')[0],'Shop site');
  p.click(p.button(d,'Cancel'));await p.closed();assert.equal(await got,false,'Cancel is no even with the name typed');
  got=env.askTyped({title:'Delete?',expect:'Shop site'});d=await p.shown();d.dispatch('cancel');await p.closed();assert.equal(await got,false);

  /* one question at a time, in the order asked */
  const order=[];
  const a=env.askYesNo({text:'First?',yes:'One'}).then(v=>order.push(['first',v]));
  const b=env.askText({label:'Second'}).then(v=>order.push(['second',v]));
  const c=env.tell('Third.').then(()=>order.push(['third']));
  d=await p.shown();assert.equal(p.dialogs().length,1,'the second waits for the first');assert(p.words(d).includes('First?'));
  p.click(p.button(d,'One'));await p.closed();
  d=await p.shown();assert.equal(p.dialogs().length,1);assert(p.words(d).includes('Second'));
  p.type(p.all(d,'input')[0],'two');p.key(p.all(d,'input')[0],'Enter');await p.closed();
  d=await p.shown();assert(p.words(d).includes('Third.'));p.click(p.button(d,'Close'));await p.closed();
  await Promise.all([a,b,c]);same(order,[['first',true],['second','two'],['third']]);
  focusOn(opener,'after a run of questions focus is back where the first one took it from');

  /* over a pop-up that is already open: on top of it, and focus back inside it */
  const under=p.make('dialog'),inside=p.make('button','Break lock');under.append(inside);p.body.append(under);
  under.showModal();inside.focus();focusOn(inside);
  got=env.askText({title:'Break this lock?',label:'Reason (optional)',yes:'Break the lock',danger:true});d=await p.shown();
  assert.equal(under.open,true,'the pop-up underneath stays open');same(doc.modals.map(x=>x===under?'under':'ask'),['under','ask'],'the question is on top');
  focusOn(p.all(d,'input')[0]);
  p.type(p.all(d,'input')[0],'stale');p.click(p.button(d,'Break the lock'));await p.closed();
  assert.equal(await got,'stale');assert.equal(under.open,true);focusOn(inside,'focus is back inside the pop-up underneath');
  under.close();await tick();under.remove();

  /* focus back when the asking button is disabled while its work runs (withBusy), and never taken from where the person moved it */
  opener.focus();
  got=env.askYesNo({text:'Busy button?'});d=await p.shown();opener.disabled=true;
  p.click(p.button(d,'Yes'));await p.closed();await got;
  focusOn(p.body,'a disabled button cannot take focus yet');
  opener.disabled=false;await tick(150);focusOn(opener,'it gets focus once it works again');
  // two steps of one act behind a busy button: the second question opens with focus nowhere, and focus still ends on the button
  got=env.askYesNo({text:'Step one?'});d=await p.shown();opener.disabled=true;p.click(p.button(d,'Yes'));await p.closed();await got;
  got=env.askYesNo({text:'Step two?'});d=await p.shown();p.click(p.button(d,'Yes'));await p.closed();await got;
  opener.disabled=false;await tick(150);focusOn(opener);
  if(base){   // ...also when the second step is read for a while (longer than the first question keeps trying)
    got=env.askYesNo({text:'Step one?'});d=await p.shown();opener.disabled=true;p.click(p.button(d,'Yes'));await p.closed();await got;
    got=env.askYesNo({text:'Step two, read slowly?'});d=await p.shown();await tick(1000);p.click(p.button(d,'Yes'));await p.closed();await got;
    focusOn(p.body);opener.disabled=false;await tick(150);focusOn(opener,'the second step hands focus back to where the first took it from');
  }
  const other=p.make('input');p.body.append(other);
  got=env.askYesNo({text:'Moved on?'});d=await p.shown();opener.disabled=true;p.click(p.button(d,'Yes'));await p.closed();await got;
  other.focus();opener.disabled=false;await tick(150);focusOn(other,'focus the person moved is left alone');
  other.remove();opener.focus();
  // the button that asked is gone when the answer comes (the list was drawn again): nothing breaks
  const gone=p.make('button','Row action');p.body.append(gone);gone.focus();
  got=env.askYesNo({text:'Row gone?'});d=await p.shown();
  if(base)assert.equal(env.accOpeners.size,0,'access-keys.js is told to leave focus to the question (it would act before the busy button works again)');
  gone.remove();p.click(p.button(d,'Yes'));await p.closed();assert.equal(await got,true);
  if(base){   // ...and when the page has drawn the same button again, focus goes to that one
    const again=p.make('button','Row action');again.accGone=true;p.body.append(again);await tick(700);
    assert(doc.activeElement===again,'focus goes to the same control, drawn again');assert.equal(again.accGone,undefined,'with no "it is gone" message');
    again.remove();
  }
  opener.focus();

  /* a message shown while the question was open goes back to the page with base.js's toastHost */
  got=env.askYesNo({text:'Toast inside?'});d=await p.shown();
  const toasts=p.make('div');toasts.id='notice';d.append(toasts);
  p.click(p.button(d,'Yes'));await p.closed();await got;
  if(base){assert.equal(p.used.toast,1);assert(toasts.parentNode===p.body,'the messages are back in the page')}
  toasts.remove();
  assert.equal(p.dialogs().length,0);
  return p;
}

/* ---- The converted places, each cut out of its script and run with stand-in answers ---- */
async function converted(){
  const cut=(file,from,to)=>{const s=read(file),a=s.indexOf(from);assert(a>=0,file+' has '+from);const b=s.indexOf(to,a+from.length);return s.slice(a,b<0?undefined:b)};
  // Key permissions: a list to pick from and a date box with "No expiry", in one pop-up
  let asked=null,answer=null;const calls=[];
  const env={el:mk,run:f=>async()=>f(),api:async(op,args)=>{calls.push([op,args]);return {}},connectionsAgain:async()=>{},askForm:async o=>{asked=o;return answer}};
  vm.createContext(env);vm.runInContext(cut('static/js/connections.js','function policyButton(','\nasync function'),env);
  const key={id:'k1',label:'Laptop',read_only:false,can_publish:true,expires:Date.parse('2027-03-31T00:00:00Z')/1000};
  answer={mode:'read-only',date:'2027-06-01'};await env.policyButton(key).onclick();
  same(asked.fields.map(f=>[f.name,f.type]),[['mode','choice'],['date','date']]);
  same(asked.fields[0].options.map(o=>o.value),['read-only','write','publish']);assert.equal(asked.fields[0].value,'publish');
  assert.equal(asked.fields[1].value,'2027-03-31');assert.equal(asked.fields[1].none,'No expiry');assert(asked.title.includes('Laptop'));
  same(calls.pop(),['key_policy',{id:'k1',read_only:true,can_publish:false,expires:Date.parse('2027-06-01T00:00:00Z')/1000}]);
  answer={mode:'write',date:''};await env.policyButton(key).onclick();same(calls.pop(),['key_policy',{id:'k1',read_only:false,can_publish:false,expires:null}],'no date is no expiry');
  answer=null;await env.policyButton(key).onclick();assert.equal(calls.length,0,'Cancel changes nothing');
  answer={mode:'publish'};await env.policyButton({id:'a1',name:'An app',read_only:true},false).onclick();
  same(asked.fields.map(f=>f.name),['mode'],'an approved app has no expiry to set');assert.equal(asked.fields[0].value,'read-only');
  same(calls.pop(),['key_policy',{id:'a1',read_only:false,can_publish:true,expires:null}]);
  // Deleting a project from Settings, Data: the project's name is asked for in the same pop-up as the question
  let typedAsk=null,typedYes=false;const sent=[];
  const dr={api:async(op,args)=>{sent.push([op,args]);return args.confirm?{name:'Shop site'}:{id:'p_1',name:'Shop site',held:false,counts:{},audit_kept:3,warnings:[],blocked:[]}},
    dataRulesCounts:()=>'4 revisions',askTyped:async o=>{typedAsk=o;return typedYes},notice(){},dataRulesLoad:async()=>{}};
  vm.createContext(dr);vm.runInContext(cut('static/js/data-rules.js','async function dataRulesDeleteProject(','async function dataRulesLoad('),dr);
  await dr.dataRulesDeleteProject('p_1');
  assert.equal(typedAsk.expect,'Shop site');same(typedAsk.accept,['p_1']);assert.equal(typedAsk.yes,'Delete project');assert(typedAsk.text.includes('4 revisions')&&typedAsk.text.includes('cannot be undone'));
  same(sent.map(c=>c[1].confirm),[undefined],'without the name nothing is deleted');
  typedYes=true;sent.length=0;await dr.dataRulesDeleteProject('p_1');same(sent[1],['project_data_delete',{project_id:'p_1',confirm:'Shop site'}]);
  sent.length=0;await dr.dataRulesDeletePerson('u_1');assert.equal(typedAsk.expect,'Shop site');assert.equal(typedAsk.yes,'Delete person');
  same(sent[1],['person_data_delete',{user:'u_1',confirm:'Shop site'}]);
  // Networks of a key: the list is one text, and the hub's warning is a question of its own
  const kh={api:async(op,args)=>{sent.push([op,args]);return args.confirm?{saved:true,networks:args.networks}:{saved:false,warning:'You would lock yourself out.'}},
    askText:async o=>{kh.q=o;return kh.text},askYesNo:async o=>{kh.warned=o;return kh.go},notice:t=>{kh.said=t}};
  vm.createContext(kh);vm.runInContext(cut('static/js/key-hygiene.js','async function keyHygieneNets(','async function keyHygieneRevokeAll('),kh);
  sent.length=0;kh.text=null;await kh.keyHygieneNets({id:'k1',label:'Laptop',networks:['local']},async()=>{});assert.equal(sent.length,0);assert.equal(kh.q.value,'local');
  kh.text='10.0.0.0/8, local';kh.go=false;await kh.keyHygieneNets({id:'k1',label:'Laptop'},async()=>{});
  assert.equal(kh.warned.text,'You would lock yourself out.');assert.equal(sent.length,1,'declining the warning saves nothing more');
  sent.length=0;kh.go=true;await kh.keyHygieneNets({id:'k1',label:'Laptop'},async()=>{});
  same(sent[1],['key_nets_set',{id:'k1',networks:['10.0.0.0/8','local'],confirm:true}]);assert.equal(kh.said,'Laptop works only from 10.0.0.0/8, local.');
}

/* ---- Guards over the portal's scripts ---- */
// The code of a script with its comments, quoted text and patterns emptied; code inside `${...}` is kept.
function codeOnly(s){
  let i=0,out='';
  const patternHere=()=>{const t=out.replace(/\s+$/,'');if(!t)return true;if('(,=:[!&|?{};+-*%<>~^'.includes(t[t.length-1]))return true;return /(?:^|[^\w$.])(?:return|typeof|case|in|of|delete|void|throw|new|do|else)$/.test(t)};
  function code(inner){
    let depth=0;
    while(i<s.length){
      const c=s[i],n=s[i+1];
      if(c==='/'&&n==='/'){while(i<s.length&&s[i]!=='\n')i++;continue}
      if(c==='/'&&n==='*'){const e=s.indexOf('*/',i+2);i=e<0?s.length:e+2;out+=' ';continue}
      if(c==="'"||c==='"'){let j=i+1;while(j<s.length&&s[j]!==c){if(s[j]==='\\')j++;j++}out+="''";i=j+1;continue}
      if(c==='`'){i++;out+='`';text();continue}
      if(c==='/'&&patternHere()){
        let j=i+1,set=false;
        while(j<s.length&&s[j]!=='\n'){const x=s[j];if(x==='\\'){j+=2;continue}if(x==='[')set=true;else if(x===']')set=false;else if(x==='/'&&!set)break;j++}
        if(s[j]==='/'){j++;while(/[a-z]/i.test(s[j]||''))j++;out+='/x/';i=j;continue}
      }
      if(c==='{')depth++;
      if(c==='}'){if(inner&&depth===0){i++;out+='}';return}depth--}
      out+=c;i++;
    }
  }
  function text(){
    while(i<s.length){
      const c=s[i];
      if(c==='\\'){i+=2;continue}
      if(c==='`'){i++;out+='`';return}
      if(c==='$'&&s[i+1]==='{'){i+=2;out+='${';code(true);continue}
      i++;
    }
  }
  code(false);return out;
}
const NATIVE=/(?<![\w$.])(prompt|alert|confirm)\s*\(|\b(?:window|globalThis|self|top|parent)\s*\??\.\s*(prompt|alert|confirm)\s*\(/g;
const nativeCalls=src=>[...codeOnly(src).matchAll(NATIVE)].map(m=>m[1]||m[2]);
const ASKED=/(?<![\w$.])(askYesNo|askText|askChoice|askForm|askTyped)\s*\(/g;
function notAwaited(src){   // a question whose answer is used as it stands: `if(!askYesNo(...))` is always "yes"
  const code=codeOnly(src),bad=[];
  for(const m of code.matchAll(ASKED)){
    const before=code.slice(Math.max(0,m.index-40),m.index);
    if(/(?:\bawait|\breturn|=>)[\s(!]*$/.test(before)||/\bfunction\s+$/.test(before))continue;
    bad.push(m[1]+'( after "'+before.slice(-24).replace(/\s+/g,' ')+'"');
  }
  return bad;
}
function guards(){
  // the guard itself, on small pieces
  same(nativeCalls("alert('x');const a=prompt('y','z')"),['alert','prompt']);
  same(nativeCalls("const s='alert(1)';const t=\"prompt(2)\"; // alert(3)\n/* prompt(4) */ const u=`alert(5)`;"),[],'quoted text and comments are not calls');
  same(nativeCalls("installer.prompt();this.alert();handoff_prompt(x);myalert(1);icon('alert')"),[],'another thing\'s own prompt() is not the browser\'s');
  same(nativeCalls("window.alert(x);globalThis.prompt(y);window?.alert(z)"),['alert','prompt','alert']);
  same(nativeCalls("const t=`total ${alert(n)} of ${`${prompt(1)}`}`"),['alert','prompt'],'code inside a template is still code');
  same(nativeCalls("if(/'/.test(x))alert(1);const r=a/b/c;prompt(2)"),['alert','prompt'],'a quote inside a pattern does not hide what follows');
  same(nativeCalls("if(!window.confirm('Sure?'))return;if(!confirm(x))return;o.confirm(1);const c={confirm:true}"),['confirm','confirm'],'confirm() is refused too since hub 1.226.0, when the last of them was converted');
  same(notAwaited("async function f(){if(!askYesNo({text:'x'}))return}"),['askYesNo( after "async function f(){if(!"']);
  same(notAwaited("async function f(){if(!await askYesNo('x'))return;const n=((await askText({}))||'').trim();return askForm({})}const g=()=>askChoice({});function askTyped(o){}"),[]);
  // every script of the portal: the pages' own, static/js and the Animated look's; highlight.js (a code colourer) is left out
  const files=[];
  for(const dir of ['static','static/js','static/ui'])for(const f of fs.readdirSync(path.join(top,dir)).sort())if(f.endsWith('.js')&&f!=='highlight.js')files.push(dir+'/'+f);
  assert(files.length>100&&files.includes('static/alerts.js')&&files.includes('static/js/board.js')&&files.includes('static/ui/core.js'),'the scripts were found');
  const left=[],loose=[];
  for(const f of files){
    const src=read(f);
    assert.doesNotThrow(()=>new vm.Script(src,{filename:f}),f+' is a script that parses (an await outside an async function would not)');
    assert.doesNotThrow(()=>new vm.Script(codeOnly(src),{filename:f}),f+': the guard reads this script correctly');
    for(const name of nativeCalls(src))left.push(`${f} calls the browser's ${name}()`);
    if(f!=='static/js/ask.js')for(const x of notAwaited(src))loose.push(`${f}: ${x}`);
  }
  same(left,[],'use askText, askChoice, askForm, tell or notice instead:\n'+left.join('\n'));
  same(loose,[],'a question must be awaited:\n'+loose.join('\n'));
  // every page that may ask loads ask.js, the portal right after base.js
  const index=read('static/index.html');
  assert(index.includes('<script src="static/js/base.js" defer></script><script src="static/js/ask.js" defer></script>'),'index.html loads ask.js right after base.js');
  assert.equal(index.split('static/js/ask.js').length,2,'once');
  for(const [pageFile,src,main] of [['alerts.html','js/ask.js','alerts.js'],['clashes.html','js/ask.js','clashes.js'],['setup-guide.html','js/ask.js','setup-guide.js'],
      ['login-setup.html','js/ask.js','login-setup.js'],['me.html','static/js/ask.js','static/js/me.js']]){
    const own=[...read('static/'+pageFile).matchAll(/<script src="([^"]+)" defer><\/script>/g)].map(m=>m[1]);
    assert.equal(own.filter(x=>x===src).length,1,pageFile+' loads ask.js once');
    assert(own.includes(main)&&own.indexOf(src)<own.indexOf(main),pageFile+' loads it before its own script');
  }
  // each page's scripts, put together in the order it loads them, still make one program: a name declared twice would stop the page
  for(const pageFile of ['index.html','alerts.html','clashes.html','setup-guide.html','login-setup.html','me.html']){
    const srcs=[...read('static/'+pageFile).matchAll(/<script src="([^"]+)"/g)].map(m=>m[1].startsWith('static/')?m[1]:'static/'+m[1]);
    assert(srcs.some(x=>x.endsWith('js/ask.js')),pageFile);
    assert.doesNotThrow(()=>new vm.Script(srcs.map(f=>read(f)).join('\n;\n'),{filename:pageFile}),pageFile+': its scripts fit together');
  }
  // ask.js declares nothing another script of the portal declares (they share one set of names), and asks base.js for nothing at load
  const mine=[...askSrc.matchAll(/^(?:async\s+)?function\s+([\w$]+)|^(?:const|let|var)\s+([\w$]+)/gm)].map(m=>m[1]||m[2]);
  assert(mine.includes('askYesNo')&&mine.includes('tell')&&mine.length>=15);
  for(const n of mine)assert(n==='tell'||/^ask|^ASK_/.test(n),n+' keeps to the ask names');
  for(const f of files){
    if(f==='static/js/ask.js')continue;
    const code=codeOnly(read(f));
    for(const n of mine)assert(!new RegExp('(?:^|[;{}\\s])(?:function|const|let|var|class)\\s+'+n.replace(/\$/g,'\\$')+'\\b').test(code),f+' also declares '+n);
  }
  return files.length;
}

// A question that is never answered leaves nothing to wait for, and node would then end quietly: say so, and fail.
let finished=false;
process.on('exit',()=>{if(!finished&&!process.exitCode){console.error('The test stopped before its end: a question was never answered');process.exitCode=1}});
(async()=>{
  await helpers(true);    // as in the portal, after base.js
  await helpers(false);   // as on the separate pages, with nothing from base.js
  await converted();
  const n=guards();
  finished=true;
  console.log(`In-portal questions: yes/no, text, choice, form, typed name and result; Cancel, Escape, Enter, problems in the pop-up, stacking, focus back, one at a time, with and without base.js; ${n} scripts call no browser prompt() or alert() and await every question`);
})().catch(e=>{console.error(e);process.exitCode=1});
