/* Prompts with blanks (hub 1.244.0; hubstore/prompt_blanks.py, docs/prompt-blanks.md): a text may hold {{goal}} or {{file}}. Three parts, used by the
   saved prompts and routines (static/js/routines.js) and the task templates (static/js/task-templates.js):

   - pbEditor: under the box the text is written in, the blanks it holds with a tick "ask for these", and for each what kind it is, what it starts
     as and a hint. A new text ticks it by itself; one that was there before stays as it is until someone ticks it.
   - pbForm: one field a blank, with projects and computers to pick from.
   - pbAsk: a pop-up with that form and the finished text under it, changing as you type. Resolves the answers, or null when closed.
   What people wrote is only ever set as text. The rule for what counts as a blank is the server's (PB_RE there); a test compares the two. */
const PB_KINDS=[['text','A line of text'],['long','Several lines'],['list','Pick from a list'],['project','A project'],['computer','A computer']];
let pbPicksAt=null;
function pbKey(name){return String(name).trim().split(/\s+/).join(' ').toLowerCase()}
function pbParts(text){   // the text in pieces: a string, or {name, raw} for a blank
  const out=[],re=/(\$?)\{\{[ \t]*(\p{L}[\p{L}\p{N}_ -]{0,39}?)[ \t]*\}\}/gu;let at=0,m;
  while((m=re.exec(text||''))){if(m[1])continue;if(m.index>at)out.push(text.slice(at,m.index));out.push({name:m[2].trim().split(/\s+/).join(' '),raw:m[0]});at=m.index+m[0].length}
  if(at<(text||'').length)out.push(text.slice(at));
  return out;
}
function pbNames(text){const seen=new Map();for(const p of pbParts(text))if(typeof p!=='string'&&!seen.has(pbKey(p.name)))seen.set(pbKey(p.name),p.name);return [...seen.values()]}
/* The finished text. words: a blank's key and what it says; one that is not there stays as it was written. */
function pbFill(text,words){return pbParts(text).map(p=>typeof p==='string'?p:words.has(pbKey(p.name))?words.get(pbKey(p.name)):p.raw).join('')}
/* The projects and computers to pick from: read once for a pop-up or an editor, only when one of its blanks asks for them. */
function pbPicks(){
  if(!pbPicksAt||Date.now()-pbPicksAt.at>60000)pbPicksAt={at:Date.now(),got:Promise.all([api('list_projects').catch(()=>[]),api('computers_list').catch(()=>[])])
    .then(([p,c])=>({project:p.filter(x=>!x.archived).map(x=>[x.id,x.name]),computer:c.filter(x=>x.id).map(x=>[x.id,x.name])}))};
  return pbPicksAt.got;
}
function pbInput(f,value){
  if(f.kind==='long'){const t=document.createElement('textarea');t.rows=3;t.maxLength=4000;t.value=value||'';return t}
  if(f.kind==='list'||f.kind==='project'||f.kind==='computer'){
    const s=document.createElement('select'),fill=list=>{const had=s.value||value||'';s.replaceChildren(new Option(f.kind==='list'?'Pick one':f.kind==='project'?'Pick a project':'Pick a computer',''),...list.map(([v,t])=>new Option(t,v)));
      s.value=list.some(x=>x[0]===had)?had:''};
    if(f.kind==='list')fill((f.choices||[]).map(x=>[x,x]));
    else{fill([]);s.ready=pbPicks().then(p=>{fill(p[f.kind]);s.dispatchEvent(new Event('change',{bubbles:true}))})}
    return s;
  }
  const i=document.createElement('input');i.value=value||'';i.maxLength=500;i.autocomplete='off';return i;
}
function pbField(label,input,hint){const l=el('label',label);if(hint)l.append(el('small',hint,'muted pb-hint'));l.append(input);return l}
/* {box, values(), words(), missing(), focus(), set(answers)}: the questions for these blanks, starting as answers, else as each one's default. */
function pbForm(fields,answers,changed){
  const box=el('div',undefined,'pb-form'),rows=fields.map(f=>{
    const value=(answers||{})[f.name]||f.default||'',input=pbInput(f,value);input.dataset.blank=pbKey(f.name);
    input.addEventListener('input',()=>{input._touched=true;changed&&changed()});input.addEventListener('change',e=>{if(!input.ready||e.isTrusted!==false)input._touched=true;changed&&changed()});
    box.append(pbField(f.name,input,f.help));return {f,input};
  });
  const said=r=>r.f.kind==='long'?r.input.value.replace(/^\n+|\n+$/g,''):r.input.value.trim().split(/\s+/).join(' ');
  const word=r=>{const v=said(r);if(!v)return '';if(r.f.kind!=='project'&&r.f.kind!=='computer')return v;
    const o=[...r.input.options].find(o=>o.value===v);return r.f.kind==='project'?`${o?o.textContent:v} (${v})`:o?o.textContent:v};
  return {box,values:()=>Object.fromEntries(rows.map(r=>[r.f.name,said(r)]).filter(x=>x[1].trim())),
    words:()=>new Map(rows.map(r=>[pbKey(r.f.name),word(r)]).filter(x=>x[1].trim())),
    missing:()=>rows.filter(r=>!said(r).trim()).map(r=>r.f.name),
    ready:()=>Promise.all(rows.map(r=>r.input.ready)),
    set:a=>{for(const r of rows)if(!r.input._touched&&a[r.f.name]&&(r.input.tagName!=='SELECT'||[...r.input.options].some(o=>o.value===a[r.f.name])))r.input.value=a[r.f.name]},
    put:(kind,v)=>{for(const r of rows)if(r.f.kind===kind&&!r.input.value&&[...r.input.options].some(o=>o.value===v))r.input.value=v},
    focus:name=>{const r=rows.find(r=>name?r.f.name===name:!said(r).trim())||rows[0];if(r)r.input.focus()}};
}
/* The finished text to read: what is still open is marked. */
function pbShow(node,text,words){node.replaceChildren(...pbParts(text).map(p=>typeof p==='string'?document.createTextNode(p):words.has(pbKey(p.name))?document.createTextNode(words.get(pbKey(p.name))):el('mark',p.raw,'pb-open')))}
let pbDialogs=0;
/* Ask for the blanks and show the finished text. answers: a function that reads what you answered last time. texts: [[heading, text], ...] */
function pbAsk({title,fields,answers,texts,yes,words}){   // words (1.305.0): answers {values, words} instead of the values alone
  return new Promise(resolve=>{
    const d=el('dialog',undefined,'pb-dialog'),form=el('form'),head=el('div',undefined,'dialog-head'),h=el('h2',title),body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions');
    h.id='pb-title-'+(++pbDialogs);d.setAttribute('aria-labelledby',h.id);head.append(h,el('p','What you fill in is remembered for next time, except what looks like a password or key.','muted small-note'));
    const views=texts.map(([label,text])=>({label,text,node:el('pre',undefined,'pb-preview')})),draw=()=>{const w=f.words();for(const v of views)pbShow(v.node,v.text,w)};
    const f=pbForm(fields,{},draw),err=el('p',undefined,'ask-error');err.setAttribute('role','alert');err.hidden=true;
    body.append(f.box,err,...views.flatMap(v=>[el('h3',v.label),v.node]));
    let got=null;const no=el('button','Cancel');no.type='button';no.onclick=()=>shut(d);const go=el('button',yes,'primary');go.type='submit';acts.append(no,go);
    form.append(head,body,acts);d.append(form);
    form.onsubmit=e=>{e.preventDefault();const open=f.missing();if(open.length){err.textContent='Fill in '+open.join(', ')+' first.';err.hidden=false;f.focus(open[0]);return}got=words?{values:f.values(),words:f.words()}:f.values();shut(d)};
    d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});d.addEventListener('close',()=>{d.remove();resolve(got)});
    document.body.append(d);draw();openDialog(d);f.focus();
    if(answers)Promise.all([answers(),f.ready()]).then(([a])=>{f.set(a.answers||{});draw()}).catch(()=>{});   // without them each starts as its default
  });
}
/* Later... on a saved prompt (static/js/send-later.js): its answers now, for nobody is there to ask at that time. undefined: it has no blanks. */
async function pbLater(r){return r.blanks?pbAsk({title:`Send "${r.name}" later`,fields:r.blanks,answers:()=>api('routine_blanks_last',{id:r.id}),texts:[['What goes out',r.prompt]],yes:'Choose when'}):undefined}
/* The blanks of a text its owner is writing. text(): the words now. fields: as kept (undefined for a text that has none, or whose {{...}} is ordinary
   text). fresh: a new text. alone(): it will run by itself, so each blank needs what it runs with. */
function pbEditor({text,fields,fresh,alone}){
  const box=el('div',undefined,'pb-editor'),on=document.createElement('input'),line=el('label',undefined,'pb-on'),say=el('span'),note=el('p','','muted small-note'),rows=el('div',undefined,'pb-rows');
  on.type='checkbox';on.checked=!!fields||!!fresh;line.append(on,' ',say);box.append(line,note,rows);
  const kept=new Map((fields||[]).map(f=>[pbKey(f.name),f])),made=new Map();
  const row=name=>{   // one blank: made once, so what was typed for it stays while the text changes
    const f=kept.get(pbKey(name))||{},node=el('fieldset',undefined,'pb-row'),kind=document.createElement('select'),list=document.createElement('textarea'),hint=document.createElement('input'),start=el('div');
    kind.append(...PB_KINDS.map(([v,t])=>new Option(t,v)));kind.value=f.kind||'text';list.rows=3;list.value=(f.choices||[]).join('\n');list.placeholder='One choice a line';
    hint.value=f.help||'';hint.maxLength=200;hint.placeholder='Shown under its name (optional)';
    const listL=pbField('What to pick from',list),startL=el('label');let input=null;const words=el('span');startL.append(words,start);
    const lines=()=>[...new Set(list.value.split('\n').map(x=>x.trim()).filter(Boolean))];
    const redo=()=>{const had=input?input.value:f.default||'';input=pbInput({kind:kind.value,choices:lines()},had);start.replaceChildren(input);listL.hidden=kind.value!=='list'};
    kind.onchange=redo;list.onchange=redo;redo();
    node.append(el('legend',name),pbField('Kind',kind),listL,startL,pbField('Hint',hint));
    return {name,node,say:()=>{words.textContent=alone&&alone()?'Runs with':'Starts as (optional)'},get:()=>{const v=(input.value||'').trim();
      return {name,kind:kind.value,...(kind.value==='list'?{choices:lines()}:{}),...(v?{default:input.value}:f.default&&f.kind===kind.value&&input.ready&&!input._read?{default:f.default}:{}),...(hint.value.trim()?{help:hint.value.trim()}:{})}},
      settle:()=>{if(input.ready)input.ready.then(()=>{input._read=true})}};
  };
  const names=()=>pbNames(text());
  const sync=()=>{
    const list=names();box.hidden=!list.length;if(!list.length)return;
    say.textContent=`Ask for ${list.map(n=>'{{'+n+'}}').join(', ')}`;
    note.textContent=on.checked?(alone&&alone()?'It runs by itself, so nobody is there to ask: say what it runs with. Send now still asks.':'You are asked for '+(list.length===1?'this':'these')+' each time you use it.'):'As it is, the text goes out with the brackets in it.';
    const want=on.checked?list.map(n=>{const k=pbKey(n);if(!made.has(k))made.set(k,row(n));return made.get(k)}):[];
    if(want.length!==rows.children.length||want.some((r,i)=>rows.children[i]!==r.node))rows.replaceChildren(...want.map(r=>r.node));
    for(const r of want){r.say();r.settle()}
  };
  on.addEventListener('change',sync);sync();
  return {box,sync,any:()=>names().length>0,on:()=>on.checked,fields:()=>on.checked?names().map(n=>(made.get(pbKey(n))||row(n)).get()):null};
}
