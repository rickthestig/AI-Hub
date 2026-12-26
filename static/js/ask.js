/* In-portal questions (hub 1.211.0; Q-05 and Q-10 of docs/audits/qol-2026-12-21/usability.md): the portal's own pop-ups in place of the
   browser's confirm(), prompt() and alert(). Each returns a promise, so a handler that asks must be async and must await the answer:
     if(!await askYesNo({title,text,yes:'Delete memory',danger:true}))return;      true or false (a plain string is taken as the text)
     const name=await askText({title,label,value,hint,required});if(name===null)return;      the text, or null when cancelled
     const mode=await askChoice({title,options:[{value,label,hint}],value});      the chosen value, or null
     const v=await askForm({title,fields:[{name,label,type,value,hint,options,required,min,max}]});      {name: value, ...}, or null
     if(!await askTyped({title,text,expect:project.name,yes:'Delete project'}))return;      true once the name was typed, else false
     await tell({title,text,lines});      a result to read, with one Close button
   Escape and Cancel give the "no" answer (false or null), Enter sends, a second question waits until the first is answered, and focus goes
   back to where it was. A question opens on top of a pop-up that is already open. Problems with what was typed are shown in the pop-up.
   Never ask for a password or another secret this way: type 'password' is refused.
   This script needs nothing from base.js (it uses openDialog, shut and toastHost when they are there), so the separate pages load it too.
   Every name here starts with ask, except tell. */
const askState={chain:Promise.resolve(),n:0,last:null,lastAt:0};
const ASK_TYPES=['text','number','date','email','url','time','textarea','select','radio','choice','checkbox'];
const ASK_RADIO_MAX=6;   // askChoice: up to this many options are a list to pick from, more are a drop-down
function askNode(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n}
function askOpts(o){return typeof o==='string'?{text:o}:(o&&typeof o==='object'?o:{})}
function askOptions(list){return (Array.isArray(list)?list:[]).map(o=>o&&typeof o==='object'?{value:o.value,label:o.label===undefined?String(o.value):String(o.label),hint:o.hint||''}:{value:o,label:String(o),hint:''})}
/* What is wrong with a field's value, in plain words, or '' when it is fine. */
function askProblem(f,type,v,input){
  const bad=!!(input&&input.validity&&input.validity.badInput);
  if(type==='checkbox')return f.required&&!v?'Tick this to go on.':'';
  if(type==='radio'||type==='select')return f.required&&(v===null||v===undefined)?'Choose one.':'';
  const s=String(v);
  if(type==='number'){
    if(bad||(s.trim()!==''&&!Number.isFinite(Number(s))))return 'Enter a number.';
    if(s.trim()===''){return f.required?'Enter a number.':''}
    const n=Number(s);
    if(f.whole&&!Number.isInteger(n))return 'Enter a whole number.';
    if(f.min!==undefined&&f.min!==null&&n<Number(f.min))return f.max!==undefined&&f.max!==null?`Enter a number from ${f.min} to ${f.max}.`:`Enter ${f.min} or more.`;
    if(f.max!==undefined&&f.max!==null&&n>Number(f.max))return f.min!==undefined&&f.min!==null?`Enter a number from ${f.min} to ${f.max}.`:`Enter ${f.max} or less.`;
    return '';
  }
  if(type==='date'){
    if(bad)return 'Enter a full date.';
    if(s===''){return f.required?'Choose a date.':''}
    const t=/^\d{4}-\d{2}-\d{2}$/.test(s)?Date.parse(s+'T00:00:00Z'):NaN;
    if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==s)return 'That is not a date. Write it as year-month-day, like 2027-03-31.';
    if(f.min&&s<String(f.min))return `Choose ${f.min} or later.`;
    if(f.max&&s>String(f.max))return `Choose ${f.max} or earlier.`;
    return '';
  }
  if(f.required&&!s.trim())return 'Fill this in to go on.';
  if(f.maxlength&&s.length>Number(f.maxlength))return `Use ${f.maxlength} characters or fewer.`;
  return '';
}
/* One field of a question: its box, its control, how to read it and where its problem is shown. */
function askField(f,id){
  let type=f.multiline?'textarea':(f.type||(f.options?'choice':'text'));
  if(type==='password')throw new TypeError('A password or another secret is never asked for this way.');
  if(!ASK_TYPES.includes(type))throw new TypeError('Unknown kind of field: '+type);
  const options=askOptions(f.options);
  if(type==='choice')type=options.length>ASK_RADIO_MAX?'select':'radio';
  const box=askNode('div',undefined,'ask-field ask-field-'+type),err=askNode('p',undefined,'ask-error');
  err.id=id+'-err';err.hidden=true;err.setAttribute('role','alert');
  const hint=f.hint?askNode('p',f.hint,'ask-hint muted'):null;if(hint)hint.id=id+'-hint';
  const described=on=>[hint?hint.id:'',on?err.id:''].filter(Boolean).join(' ');
  let input=null,inputs=[],get;
  if(type==='radio'){
    const group=askNode('fieldset',undefined,'ask-choices');group.setAttribute('role','radiogroup');
    if(f.label){const lg=askNode('legend',f.label);lg.id=id+'-label';group.append(lg);group.setAttribute('aria-labelledby',lg.id)}
    else if(f.labelledby)group.setAttribute('aria-labelledby',f.labelledby);
    options.forEach((o,i)=>{
      const row=askNode('label',undefined,'ask-option'),r=askNode('input'),words=askNode('span',undefined,'ask-option-text');
      r.type='radio';r.name=id;r.value=String(i);r.checked=o.value===f.value;
      words.append(askNode('span',o.label));
      if(o.hint){const h=askNode('small',o.hint,'muted');h.id=id+'-o'+i;words.append(h);r.setAttribute('aria-describedby',h.id)}
      row.append(r,words);group.append(row);inputs.push(r);
    });
    input=inputs.find(r=>r.checked)||inputs[0]||null;
    get=()=>{const i=inputs.findIndex(r=>r.checked);return i<0?null:options[i].value};
    box.append(group);
  }else if(type==='checkbox'){
    const row=askNode('label',undefined,'ask-check');input=askNode('input');input.type='checkbox';input.id=id;input.checked=!!f.value;
    row.append(input,askNode('span',f.label||''));box.append(row);get=()=>!!input.checked;
  }else{
    const lab=askNode('label',undefined,'ask-label');
    if(f.label)lab.append(askNode('span',f.label));
    if(type==='select'){
      input=askNode('select');
      const at=options.findIndex(o=>o.value===f.value);
      if(at<0){const none=askNode('option',f.placeholder||'Choose…');none.value='';input.append(none)}
      options.forEach((o,i)=>{const x=askNode('option',o.hint?`${o.label} (${o.hint})`:o.label);x.value=String(i);if(i===at)x.selected=true;input.append(x)});
      input.value=at<0?'':String(at);
      get=()=>input.value===''?null:options[+input.value].value;
    }else{
      input=askNode(type==='textarea'?'textarea':'input');
      if(type==='textarea')input.rows=f.rows||4;else input.type=type;
      if(type==='number'){input.step=f.step===undefined?(f.whole?'1':'any'):String(f.step);input.setAttribute('inputmode',f.whole?'numeric':'decimal')}
      for(const k of ['min','max'])if(f[k]!==undefined&&f[k]!==null&&(type==='number'||type==='date'))input[k]=String(f[k]);
      if(f.maxlength)input.maxLength=Number(f.maxlength);
      if(f.placeholder)input.placeholder=f.placeholder;
      input.value=f.value===undefined||f.value===null?'':String(f.value);
      input.autocomplete='off';
      get=()=>String(input.value);
    }
    input.id=id;
    if(!f.label){if(f.labelledby)input.setAttribute('aria-labelledby',f.labelledby);else input.setAttribute('aria-label','Answer')}
    if(f.required)input.setAttribute('aria-required','true');
    lab.append(input);box.append(lab);
    if(type==='date'&&f.none){   // a way out of a date: "No expiry" empties it
      const b=askNode('button',f.none,'ghost sm ask-none');b.type='button';
      b.onclick=()=>{input.value='';setError('');input.focus()};
      box.append(b);
    }
  }
  const targets=()=>type==='radio'?[box.firstChild]:[input];
  function setError(msg){
    err.textContent=msg||'';err.hidden=!msg;
    for(const t of targets()){if(!t)continue;if(msg)t.setAttribute('aria-invalid','true');else t.removeAttribute('aria-invalid');
      const d=described(!!msg);if(d)t.setAttribute('aria-describedby',d);else t.removeAttribute('aria-describedby')}
  }
  if(hint)box.append(hint);
  box.append(err);setError('');
  box.addEventListener('input',()=>{if(!err.hidden)setError('')});box.addEventListener('change',()=>{if(!err.hidden)setError('')});
  return {f,type,box,input,get,setError,check:(all)=>askProblem(f,type,get(),input)||(typeof f.check==='function'?(f.check(get(),all)||''):'')};
}
/* Put focus back where it was when the question opened. The button that asked is often disabled while its work runs (withBusy), so try
   again for a few seconds, and only while focus is nowhere: never take it from where the person has moved it. When the page drew that
   button again meanwhile, static/js/access-keys.js (when it is loaded) finds the same control in the same place. */
function askRefocus(prev,d,saved){
  if(!prev||typeof prev.focus!=='function')return;
  const lost=()=>{const a=document.activeElement;return !a||a===document.body||a===document.documentElement||!!(d&&d.contains&&d.contains(a))};
  const put=n=>{try{n.focus({preventScroll:true})}catch(e){}return document.activeElement===n};
  let n=0,goneAt=0;
  const go=()=>{
    if(!lost())return true;
    if(prev.isConnected!==false)return put(prev);   // not yet while it is disabled
    if(!saved||typeof accBackTarget!=='function')return true;
    if(!goneAt)goneAt=Date.now();
    if(Date.now()-goneAt<250)return false;   // give the page a moment to draw its rows again
    let back=null;try{back=accBackTarget(saved,document)}catch(e){}
    if(!back)return false;
    delete back.accGone;put(back);return true;
  };
  if(go())return;
  const again=()=>{if(go()||++n>=20)return;setTimeout(again,n<3?60:250)};
  setTimeout(again,0);
}
/* Build and show one question; resolves with its answer when the pop-up has closed. spec: {title,text,lines,fields,yes,no,danger,
   single (one Close button), answer(values) -> what to resolve, cancelled (the "no" answer), check(values) -> a problem or '',
   expect, accept, expectLabel, mismatch (askTyped)}. 1.310.0, for what a plugin's screen asks (static/js/plugin-host.js): from (a line of the hub's own above the
   title that says who asks), node (an element under the text) and arm (milliseconds before yes works; focus starts on no, so a key or a click meant for
   what was there before answers nothing) */
function askShow(spec){
  const id='ask-'+(++askState.n);
  const d=askNode('dialog',undefined,'ask-dialog'+(spec.danger?' ask-danger':'')+(spec.single?' ask-tell':'')),form=askNode('form',undefined,'ask-form'),body=askNode('div',undefined,'ask-body');
  form.noValidate=true;form.setAttribute('novalidate','');form.method='dialog';
  let labelled='',describedby=[];
  if(spec.from){const f=askNode('p',spec.from,'ask-from muted');f.id=id+'-from';form.append(f);describedby.push(f.id)}
  if(spec.title){const h=askNode('h2',spec.title);h.id=id+'-title';form.append(h);labelled=h.id}
  if(spec.text){
    const t=askNode('div',undefined,'ask-text');t.id=id+'-text';
    for(const part of String(spec.text).split(/\n{2,}/))if(part.trim())t.append(askNode('p',part));
    body.append(t);
    if(labelled)describedby.push(t.id);else labelled=t.id;
  }
  if(spec.node){const n=askNode('div',undefined,'ask-node');n.id=id+'-node';n.append(spec.node);body.append(n);describedby.push(n.id)}
  if(spec.expect!==undefined){   // askTyped: the name to type, as text that can be selected and copied
    const p=askNode('p',undefined,'ask-expect-line');p.append(askNode('span',spec.expectLabel||'Type this to go on: '),askNode('strong',spec.expect,'ask-expect'));
    p.id=id+'-expect';body.append(p);describedby.push(p.id);
  }
  if(Array.isArray(spec.lines)&&spec.lines.length){
    const ul=askNode('ul',undefined,'ask-lines');ul.id=id+'-lines';
    for(const line of spec.lines)ul.append(askNode('li',line));
    body.append(ul);describedby.push(ul.id);
  }
  const fields=(spec.fields||[]).map((f,i)=>askField(!f.label&&labelled?{...f,labelledby:labelled}:f,id+'-f'+i));
  for(const x of fields)body.append(x.box);
  if(labelled)d.setAttribute('aria-labelledby',labelled);else d.setAttribute('aria-label',(fields[0]&&fields[0].f.label)||'Question');
  if(describedby.length)d.setAttribute('aria-describedby',describedby.join(' '));
  const formErr=askNode('p',undefined,'ask-error');formErr.hidden=true;formErr.setAttribute('role','alert');body.append(formErr);
  const actions=askNode('div',undefined,'actions'),yes=askNode('button',spec.yes||(spec.single?'Close':'OK'),(spec.danger?'danger':'primary')+' ask-yes');
  const no=spec.single?null:askNode('button',spec.no||'Cancel','ghost ask-no');
  yes.type='submit';if(no){no.type='button';actions.append(no)}
  actions.append(yes);
  if(body.firstChild)form.append(body);
  form.append(actions);d.append(form);
  let armed=!spec.arm;if(!armed){let t=0;const wait=()=>{clearTimeout(t);t=setTimeout(()=>{armed=true;yes.disabled=false},spec.arm)};yes.disabled=true;wait();yes.parentNode?.addEventListener?.('pointerdown',()=>{if(!armed)wait()})}
  const values=()=>{const out={};fields.forEach((x,i)=>{out[x.f.name||'f'+i]=x.get()});return out};
  const matches=()=>{const typed=String(fields[0].get()).trim();return typed!==''&&[spec.expect,...(spec.accept||[])].some(e=>typed===String(e).trim())};
  if(spec.expect!==undefined){const sync=()=>{yes.disabled=!matches()};sync();d.addEventListener('input',sync)}
  return new Promise((resolve,reject)=>{
    let done=false,settled=false,answer=spec.cancelled,prev=null,saved=null;
    const finish=value=>{
      if(done)return;done=true;answer=value;
      if(typeof shut==='function'&&d.open){try{shut(d);return}catch(e){}}
      if(d.open)d.close();else settle();
    };
    const settle=()=>{
      if(settled)return;settled=true;done=true;
      try{const box=d.querySelector&&d.querySelector('#notice');if(box&&typeof toastHost==='function')toastHost(box)}catch(e){}   // messages shown in this pop-up go back to the page
      d.remove();
      askState.last=prev;askState.lastAt=Date.now();
      askRefocus(prev,d,saved);
      resolve(answer);
    };
    const submit=()=>{
      if(done||!armed)return;
      const all=values();let first=null;
      for(const x of fields){const msg=x.check(all);x.setError(msg);if(msg&&!first)first=x}
      let whole='';
      if(!first&&spec.expect!==undefined&&!matches()){first=fields[0];first.setError(spec.mismatch||'That does not match yet. Type it exactly as shown above.')}
      if(!first&&typeof spec.check==='function')whole=spec.check(all)||'';
      formErr.textContent=whole;formErr.hidden=!whole;
      if(first){if(first.input&&first.input.focus)first.input.focus();return}
      if(whole)return;
      finish(spec.answer?spec.answer(all):true);
    };
    form.addEventListener('submit',e=>{e.preventDefault();submit()});
    if(no)no.onclick=()=>finish(spec.cancelled);
    // The same wiring base.js gives the page's own pop-ups: Escape closes with the animation, and what was typed is not lost to a stray
    // click outside (only a result with nothing to type closes on a click outside it).
    d.addEventListener('cancel',e=>{e.preventDefault();finish(spec.cancelled)});
    d.addEventListener('close',settle);
    d.addEventListener('input',()=>{d._typed=true});
    d.addEventListener('keydown',e=>{
      if(e.key!=='Enter'||e.isComposing||e.defaultPrevented)return;
      if(e.repeat){e.preventDefault();return}   // Enter still held from the press that asked: it must not answer the question too
      const tag=String(e.target&&e.target.tagName||'').toUpperCase();
      if(tag==='BUTTON'||tag==='A'||tag==='SELECT'||tag==='SUMMARY')return;
      if(tag==='TEXTAREA'&&!(e.ctrlKey||e.metaKey))return;
      e.preventDefault();submit();
    });
    if(spec.single&&!fields.length)d.addEventListener('click',e=>{
      if(e.target!==d||d._typed||!d.getBoundingClientRect)return;
      const r=d.getBoundingClientRect();
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)finish(spec.cancelled);
    });
    try{
      prev=document.activeElement&&document.activeElement!==document.body?document.activeElement:null;
      // a second question straight after the first (two steps of one act): focus goes back to where the first one took it from
      if(!prev&&askState.last&&Date.now()-askState.lastAt<1500&&askState.last.isConnected!==false)prev=askState.last;
      (document.body||document.documentElement).append(d);
      const first=fields.find(x=>x.input);
      const target=(spec.danger||spec.arm)&&!fields.length&&no?no:(first?first.input:yes);
      target.setAttribute('autofocus','');
      try{if(prev&&typeof accRemember==='function')saved=accRemember(prev)}catch(e){}
      if(typeof openDialog==='function')openDialog(d);else d.showModal();
      // focus is put back here (a disabled button is waited for); access-keys.js would try at once, land on the next row and say the item is gone
      try{if(typeof accOpeners!=='undefined'&&accOpeners.delete)accOpeners.delete(d)}catch(e){}
      if((spec.single||spec.node)&&!fields.length&&body.scrollHeight>body.clientHeight)body.tabIndex=0;   // a long result can be scrolled with the keyboard
      if(target.focus)target.focus();
      if(first&&target===first.input&&typeof target.select==='function'&&['text','number','email','url'].includes(first.type))try{target.select()}catch(e){}
    }catch(e){settled=true;done=true;try{d.remove()}catch(x){}reject(e)}
  });
}
/* One question at a time: a second call waits for the first answer. A question that could not be shown never blocks the next one. */
function askOpen(spec){
  const p=askState.chain.then(()=>askShow(spec));
  askState.chain=p.then(()=>{},()=>{});
  return p;
}
/* Yes or no. The yes button is named for the act ("Delete memory"); danger:true colours it as a risk and puts focus on Cancel. */
function askYesNo(opts){
  const o=askOpts(opts);
  return askOpen({title:o.title,text:o.text,lines:o.lines,from:o.from,node:o.node,arm:o.arm,yes:o.yes||'Yes',no:o.no,danger:!!o.danger,cancelled:false,answer:()=>true});
}
/* One line of text (or several with multiline:true; a number or a date with type). Resolves the text, or null when cancelled. */
function askText(opts){
  const o=askOpts(opts);
  const f={name:'value',label:o.label,value:o.value,hint:o.hint,placeholder:o.placeholder,required:o.required,multiline:o.multiline,type:o.type,maxlength:o.maxlength,
    min:o.min,max:o.max,step:o.step,whole:o.whole,none:o.none,rows:o.rows,check:o.check};
  return askOpen({title:o.title,text:o.text,from:o.from,fields:[f],yes:o.yes,no:o.no,danger:!!o.danger,cancelled:null,answer:v=>v.value});
}
/* Pick one of a few things: a list for a few options, a drop-down for many. Resolves the option's value, or null when cancelled. */
function askChoice(opts){
  const o=askOpts(opts);
  const f={name:'value',label:o.label,type:'choice',options:o.options,value:o.value,hint:o.hint,required:true};
  return askOpen({title:o.title,text:o.text,fields:[f],yes:o.yes,no:o.no,danger:!!o.danger,cancelled:null,answer:v=>v.value});
}
/* Several things at once. Field types: text (the default), number, date, textarea, choice (or select, radio) with options, checkbox.
   Resolves {name: value}: text, numbers and dates as the text typed, a choice as its option's value, a tick box as true or false. */
function askForm(opts){
  const o=askOpts(opts);
  return askOpen({title:o.title,text:o.text,fields:o.fields||[],yes:o.yes,no:o.no,danger:!!o.danger,check:o.check,cancelled:null,answer:v=>v});
}
/* "Type the name to confirm": the yes button works once the text matches expect (or one of accept). Resolves true, or false when cancelled. */
function askTyped(opts){
  const o=askOpts(opts);
  const f={name:'typed',label:o.label||'Type it here',hint:o.hint,required:true,type:'text'};
  return askOpen({title:o.title,text:o.text,expect:String(o.expect),accept:o.accept,expectLabel:o.expectLabel,mismatch:o.mismatch,fields:[f],yes:o.yes||'Confirm',no:o.no,
    danger:o.danger!==false,cancelled:false,answer:()=>true});
}
/* A result to read, where the code used to alert(): a title, a sentence, a list of lines, and one Close button. Resolves when closed. */
function tell(opts){
  const o=askOpts(opts);
  return askOpen({title:o.title,text:o.text,lines:o.lines,yes:o.close||'Close',single:true,cancelled:undefined,answer:()=>undefined});
}
