/* My words (hub 1.305.0; hubstore/my_words.py, hubweb/words_ops.py, docs/my-words.md): short texts you write often. In a box where you write to an agent or a
   person, type / at the start of a line or after a space: a small list opens, narrows as you go on typing, and Enter or a tap puts the text in. Saved prompts
   stand in it too. Settings, General, My words keeps them in order; on a person's own page (static/me.html, every call is me_…) the list's last line does.
   What must hold here:
   - The / is yours until you choose: the list opens only when you typed it (never on a paste), only in the boxes of WD_BOXES, and goes away by itself at a
     space, a second / or when no name fits. While the word is a usual folder (WD_FOLDERS) nothing is chosen for you, so Enter stays what it was: /home,
     /etc and 12/25 are never touched. Escape closes the list, leaves the / and closes nothing else.
   - A text goes in through the browser's own editing, so Undo takes it out again, and never when the box could not hold all of it.
   - An answer that comes late never draws over a newer one (wdMine.seq), and a list that could not be read says so and stops nothing.
   Every text is set as text. Top-level names start with wd or WD, as in drafts.js. */
const WD_ME=!!(document.body&&document.body.classList.contains('me-page')),WD_TEXT=8000,WD_NAME=60,WD_BLANKS=12;
const WD_BOXES=['#board-add-dialog','#board-task-dialog','.talk-box','#prompt-form','#later-dialog','#task-templates','#checkpoint-form','#memory-form','#memory-edit','.qn-form','.rv-request','.gv-edit','.ask-words','.askhub-form','#ppl-give-dialog'].map(s=>s+' textarea').join(',')+',.routine-text,#handoff-note';
const WD_FOLDERS=new Set('applications bin boot data dev etc home lib library media mnt opt private proc root run sbin srv sys system tmp usr users var volumes workspace'.split(' '));
const wdMine={words:null,prompts:[],at:0,seq:0,going:null,failed:''};
let wdOpen=null;    // the list: {box, at: where the / stands, q, node, items, i, cut: the text the / took the place of}
let wdPicked=null,wdBusy=false,wdEsc=0,wdIds=0;
function wdMay(op){return WD_ME||typeof portalMay!=='function'||portalMay(op)}
function wdCall(op,args={}){return api((WD_ME?'me_':'')+op,args)}
function wdCut(text,most){const c=Array.from(String(text));return c.length>most?c.slice(0,most-1).join('').trimEnd()+'…':c.join('')}
function wdLine(text){return String(text).split('\n').map(x=>x.trim()).find(Boolean)||''}
/* ---- reading them ---- */
function wdLoad(){
  if(wdMine.going)return wdMine.going;
  const mine=++wdMine.seq,prompts=!WD_ME&&typeof portalMay==='function'&&portalMay('routines_list')?api('routines_list').then(r=>(r.routines||[]).filter(x=>x.prompt&&!x.recipe),()=>[]):Promise.resolve([]);
  return wdMine.going=Promise.all([wdCall('my_words_list'),prompts]).then(([w,p])=>{if(mine!==wdMine.seq)return;wdMine.words=w.words;wdMine.prompts=p;wdMine.at=Date.now();wdMine.failed=''},
    e=>{if(mine===wdMine.seq)wdMine.failed=e.message||'no answer'}).finally(()=>{if(mine===wdMine.seq)wdMine.going=null});
}
/* After a change: what is on its way was asked for before it. */
function wdAgain(){wdMine.seq++;wdMine.going=null;return wdLoad()}
function wdStale(){return Date.now()-wdMine.at>(wdMine.words&&(wdMine.words.length||wdMine.prompts.length)?60000:600000)}
/* ---- what fits ---- */
/* The / that is being typed: {at, q}, or null. Letters, digits, _ and - only: a space or a second / ends it. */
function wdToken(text,caret){
  const m=/(?:^|\s)\/([\p{L}\p{N}_-]{0,30})$/u.exec(text.slice(0,caret));
  return m&&(caret===text.length||/\s/.test(text[caret]))?{at:caret-m[1].length-1,q:m[1]}:null;
}
function wdFits(q,words,prompts){
  const low=q.toLowerCase(),rank=n=>{const s=n.toLowerCase();return !low||s.startsWith(low)?0:s.split(/[^\p{L}\p{N}]+/u).some(w=>w.startsWith(low))||s.replace(/\s+/g,'-').startsWith(low)?1:2};
  return [...words.map(w=>({kind:'words',w})),...prompts.map(w=>({kind:'prompt',w}))].map(x=>({...x,r:rank(x.w.name)})).filter(x=>x.r<2).sort((a,b)=>a.r-b.r).slice(0,40);
}
/* ---- the list ---- */
function wdClose(){const s=wdOpen;wdOpen=null;if(!s)return;if(s.node)s.node.remove();for(const a of ['aria-controls','aria-activedescendant'])s.box.removeAttribute(a)}
function wdHide(s){if(s.node)s.node.remove();s.node=null;s.items=[];s.i=-1;s.box.removeAttribute('aria-activedescendant');s.box.removeAttribute('aria-controls')}
function wdDraw(){
  const s=wdOpen;if(!s)return;
  const had=s.items&&s.items[s.i],fits=wdFits(s.q,wdMine.words||[],wdMine.prompts),rest=(s.box.value.slice(0,s.at)+s.box.value.slice(s.at+1+s.q.length)).trim(),acts=[];
  if(!s.q&&wdMay('my_words_save')){
    if(s.cut&&s.cut.trim())acts.push({kind:'cut',label:'Keep the text you had selected'});
    else if(rest)acts.push({kind:'box',label:'Keep what is in this box'});
    acts.push({kind:'all',label:'Look after your words'});
  }
  s.items=[...fits,...acts];
  if(!s.items.length||(s.q&&!fits.length))return wdHide(s);
  const key=x=>x&&(x.kind+(x.w?x.w.id:'')),kept=had?s.items.findIndex(x=>key(x)===key(had)):-1;
  s.i=s.moved&&kept>=0?kept:fits.length&&!WD_FOLDERS.has(s.q.toLowerCase())?0:-1;
  const fresh=!s.node;
  if(fresh){
    s.node=el('div',undefined,'wd-list');s.node.id='wd-list';s.node.setAttribute('role','listbox');s.node.setAttribute('aria-label','Your words');
    s.node.addEventListener('pointerdown',e=>e.preventDefault());s.node.addEventListener('mousedown',e=>e.preventDefault());   // the box keeps the keyboard
  }
  const say=!fits.length?el('p',wdMine.failed?'Your words could not be read just now.':wdMine.words?'Nothing kept yet. Keep a text once, then type / to put it in.':'Reading your words…','muted small-note wd-say'):null;if(say)say.setAttribute('role','presentation');
  s.node.replaceChildren(...(say?[say]:[]),...s.items.map((x,i)=>{
    const o=el('div',undefined,'wd-item'+(x.w?'':' wd-act'));o.id='wd-item-'+i;o.setAttribute('role','option');
    if(x.w)o.append(el('strong',x.w.name),el('span',(x.kind==='prompt'?'Saved prompt · ':'')+wdCut(wdLine(x.kind==='prompt'?x.w.prompt:x.w.text),90),'muted'));else o.append(el('span',x.label));
    o.addEventListener('click',()=>wdChoose(i));return o;
  }));
  if(fresh){
    (s.box.closest('dialog')||document.body).append(s.node);
    if(typeof s.node.showPopover==='function')try{s.node.setAttribute('popover','manual');s.node.showPopover()}catch(e){s.node.removeAttribute('popover')}
    s.box.setAttribute('aria-controls','wd-list');
  }
  wdMark();wdPlace();
}
function wdMark(){
  const s=wdOpen;if(!s||!s.node)return;
  [...s.node.querySelectorAll('[role=option]')].forEach((o,i)=>{o.setAttribute('aria-selected',String(i===s.i));if(i===s.i&&o.scrollIntoView)o.scrollIntoView({block:'nearest'})});
  if(s.i>=0)s.box.setAttribute('aria-activedescendant','wd-item-'+s.i);else s.box.removeAttribute('aria-activedescendant');
}
/* Under the box, or over it where there is more room; within what the phone's keyboard leaves. */
function wdPlace(){
  const s=wdOpen;if(!s||!s.node||!s.node.getBoundingClientRect)return;
  const v=typeof visualViewport==='object'&&visualViewport?visualViewport:null,top=v?v.offsetTop:0,left=v?v.offsetLeft:0,high=v?v.height:innerHeight,wide=v?v.width:innerWidth,b=s.box.getBoundingClientRect(),n=s.node.style;
  const under=top+high-b.bottom-12,over=b.top-top-12,most=Math.min(320,Math.max(under,over,140)),w=Math.min(440,Math.max(Math.min(b.width,wide-16),Math.min(260,wide-16)));
  n.width=w+'px';n.maxHeight=most+'px';const h=Math.min(s.node.offsetHeight,most),y=h<=under||under>=over?b.bottom+4:b.top-h-4;
  n.left=Math.max(left+8,Math.min(b.left,left+wide-w-8))+'px';n.top=Math.max(top+8,Math.min(y,top+high-h-8))+'px';
}
function wdHear(e){
  const t=e.target;if(wdBusy||!t||t.tagName!=='TEXTAREA')return;
  const mine=wdOpen&&wdOpen.box===t;if(!mine&&!t.matches(WD_BOXES))return;
  const k=t.selectionStart===t.selectionEnd&&!t.readOnly?wdToken(t.value,t.selectionStart):null;
  if(mine&&k&&k.at===wdOpen.at&&!/^(insertFrom|insertReplacement|history)/.test(e.inputType||'')){wdOpen.q=k.q;wdDraw();return}
  if(mine)wdClose();
  if(!k||k.q||(e.inputType!==undefined&&!/^insert(Text|CompositionText)$/.test(e.inputType))||!wdMay('my_words_list'))return;
  const cut=wdPicked&&wdPicked.box===t&&wdPicked.at===k.at?wdPicked.text:'';
  wdOpen={box:t,at:k.at,q:'',node:null,items:[],i:-1,moved:false,cut};
  if(!wdMine.words||wdStale())wdLoad().then(()=>{if(wdOpen&&wdOpen.box===t)wdDraw()});
  wdDraw();
}
function wdKey(e){
  const s=wdOpen;if(!s||!s.node||e.target!==s.box||e.isComposing)return;
  const take=()=>{e.preventDefault();e.stopImmediatePropagation()};
  if(e.key==='Escape'){take();wdEsc=Date.now();wdClose();return}
  if(e.ctrlKey||e.metaKey||e.altKey||e.shiftKey)return;
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){take();const n=s.items.length;s.i=e.key==='ArrowDown'?(s.i+1)%n:(s.i<=0?n:s.i)-1;s.moved=true;wdMark();return}
  if(e.key==='Enter'){if(s.i<0)return wdClose();take();wdChoose(s.i)}
}
/* ---- choosing ---- */
/* len characters at "at" make room for the text. false: the box could not take all of it, and nothing changed. */
function wdInsert(box,at,len,text){
  const room=box.maxLength>0?box.maxLength-(box.value.length-len):Infinity;
  if(text.length>room){notice(`That text is ${text.length-room} characters longer than this box takes. Nothing was put in.`,true);box.focus();return false}
  wdBusy=true;
  try{
    box.focus();box.setSelectionRange(at,at+len);let done=false;const want=box.value.slice(0,at)+text+box.value.slice(at+len);
    try{done=text?document.execCommand('insertText',false,text):document.execCommand('delete')}catch(e){}
    if(!done||box.value!==want){box.value=want;box.dispatchEvent(new Event('input',{bubbles:true}))}
    box.setSelectionRange(at+text.length,at+text.length);
  }finally{wdBusy=false}
  return true;
}
async function wdChoose(i){
  const s=wdOpen,x=s&&s.items[i];if(!x)return;
  const box=s.box,at=s.at,len=1+s.q.length,token=box.value.slice(at,at+len);wdClose();
  try{
    if(x.kind==='all')return await wdLookAfter();
    if(!x.w){   // keep: the box is as it was before the /
      const text=x.kind==='cut'?s.cut:box.value.slice(0,at)+box.value.slice(at+len);
      if(!wdInsert(box,at,len,x.kind==='cut'?s.cut:''))return;
      await wdKeep({text:text.trim()});if(box.isConnected)box.focus();return;
    }
    const own=x.kind==='words',text=own?x.w.text:x.w.prompt;let out=text,values=null;
    const names=typeof pbNames==='function'?pbNames(text):[],ask=own?names.length&&names.length<=WD_BLANKS:x.w.blanks;
    if(ask){
      const got=await wdAsk(own?names.map(n=>({name:n,kind:'text'})):x.w.blanks,x.w,text,own);
      if(!got){if(box.isConnected)box.focus();return}   // the / stays
      out=got.text;values=got.values;
    }
    if(!box.isConnected||box.value.slice(at,at+len)!==token)throw Error('The box changed meanwhile, so nothing was put in. Type / again.');
    if(!wdInsert(box,at,len,out)||!own)return;
    x.w.used=Date.now()/1000;if(values)x.w.last=values;wdMine.words=[x.w,...(wdMine.words||[]).filter(w=>w.id!==x.w.id)];
    wdCall('my_words_used',{id:x.w.id,...(values&&Object.keys(values).length?{values_text:values}:{})}).catch(()=>{});   // only the order of the list
  }catch(e){notice(e.message,true)}
}
async function wdAsk(fields,w,text,own){
  if(typeof openDialog==='function'&&typeof pbAsk==='function'){
    const got=await pbAsk({title:w.name,fields,answers:own?async()=>({answers:w.last||{}}):()=>api('routine_blanks_last',{id:w.id}),texts:[['What goes in the box',text]],yes:'Put it in',words:true});
    return got&&{text:pbFill(text,got.words),values:got.values};
  }
  const v=await askForm({title:w.name,fields:fields.map((f,i)=>({name:'b'+i,label:f.name,value:(w.last||{})[f.name]||'',required:true,maxlength:500})),yes:'Put it in'});   // a person's own page
  if(!v)return null;
  const values=Object.fromEntries(fields.map((f,i)=>[f.name,v['b'+i].trim()]));
  return {values,text:pbFill(text,new Map(fields.map(f=>[pbKey(f.name),values[f.name]])))};
}
/* ---- keeping and changing ---- */
async function wdKeep(old){   // {text} for new ones, or words to change; true once kept
  let v={name:old.name||wdCut(wdLine(old.text||''),40),text:old.text||''},problem='';
  for(;;){
    v=await askForm({title:old.id?'Change these words':'Keep a text',text:problem||undefined,fields:[{name:'name',label:'Name',value:v.name,required:true,maxlength:WD_NAME,hint:'What you type after the / to find it.'},
      {name:'text',label:'Text',type:'textarea',rows:6,value:v.text,required:true,maxlength:WD_TEXT,hint:'Write {{goal}} where something differs each time: you are asked for it.'}],yes:old.id?'Save':'Keep'});
    if(!v)return false;
    try{
      const got=await wdCall('my_words_save',{name_text:v.name,words_text:v.text,...(old.id?{id:old.id}:{})});
      notice(`Kept "${got.name}". Type / in a box to put it in.`+(got.warnings&&got.warnings.length?' '+got.warnings.join(' '):''));
      await wdAgain();wdPaint();return true;
    }catch(e){problem=e.message}   // the pop-up comes back with what was typed
  }
}
async function wdRemove(w){
  const got=await wdCall('my_words_remove',{id:w.id}),again=async()=>{await wdAgain();wdPaint()};
  if(typeof undoOffer==='function')undoOffer(typeof undoText==='function'?undoText(w.name):'Deleted.',got,again);else notice(`Deleted "${w.name}".`);
  if(WD_ME)wdMine.gone={id:got.undo,name:w.name};
  await again();
}
/* The list to look after them, in every place that shows it. */
function wdPaint(){for(const n of document.querySelectorAll('.wd-all'))wdFill(n)}
function wdPress(text,cls,fn){const b=el('button',text,cls);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await fn(b)}catch(e){notice(e.message,true)}finally{b.disabled=false}};return b}
function wdFill(box){
  const rows=el('div',undefined,'rows'),list=wdMine.words||[];
  for(const w of list){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
    info.append(el('strong',w.name),el('small',wdCut(w.text.replace(/\s+/g,' '),160),'muted'));
    const change=wdPress('Edit','sm',()=>wdKeep(w)),del=wdPress('Delete','sm',()=>wdRemove(w));change.setAttribute('aria-label','Edit '+w.name);del.setAttribute('aria-label','Delete '+w.name);
    acts.append(change,del);row.append(info,acts);rows.append(row);
  }
  if(!list.length)rows.append(el('p',wdMine.words?'Nothing kept yet. Keep a text here, or type / in a box you have written in.':wdMine.failed?'Your words could not be read: '+wdMine.failed:'Reading your words…','muted'));
  const line=el('div',undefined,'actions start');line.append(wdPress('Keep a text','sm',()=>wdKeep({})));
  if(!wdMine.words&&wdMine.failed)line.append(wdPress('Retry','sm',async()=>{await wdAgain();wdPaint()}));
  const g=WD_ME&&wdMine.gone;if(g)line.append(wdPress(`Undo: bring back "${wdCut(g.name,30)}"`,'sm ghost',async()=>{await api('me_undo_restore',{id:g.id});wdMine.gone=null;await wdAgain();wdPaint()}));
  box.replaceChildren(rows,line);
}
async function wdLookAfter(){
  let d=document.getElementById('wd-dialog');
  if(!d){
    d=el('dialog');d.id='wd-dialog';d.setAttribute('aria-labelledby','wd-title');const head=el('div',undefined,'dialog-head'),h=el('h2','My words'),body=el('div',undefined,'dialog-body'),all=el('div',undefined,'wd-all'),acts=el('div',undefined,'actions'),no=el('button','Close');
    h.id='wd-title';head.append(h,el('p','Short texts you write often. Type / in a box where you write to an agent or a person, and pick one.','muted small-note'));no.type='button';
    const close=()=>typeof shut==='function'?shut(d):d.close();no.onclick=close;d.addEventListener('cancel',e=>{e.preventDefault();close()});body.append(all);acts.append(no);d.append(head,body,acts);document.body.append(d);
  }
  if(typeof openDialog==='function')openDialog(d);else if(!d.open)d.showModal();
  wdPaint();await wdLoad();wdPaint();
}
/* Settings, General: a fold like its neighbours (static/js/settings-page.js calls both). */
function wdPanelBuild(){
  if($('settings-my-words')||!$('settings-pane-general'))return null;
  const p=settingsPanel('general','settings-my-words','My words','Short texts you write often. Type / in a box where you write to an agent or a person, and pick one. Only you see them, on every device you sign in on.');
  p.append(el('div',undefined,'wd-all'));wdPaint();return p;
}
async function wdPanelLoad(){const p=$('settings-my-words');if(!p)return;p.hidden=!wdMay('my_words_list');if(!p.hidden){await wdAgain();wdPaint()}}
if(document.addEventListener){
  document.addEventListener('beforeinput',e=>{   // typing / over a selection: remember what it takes the place of
    const t=e.target;wdPicked=t&&t.tagName==='TEXTAREA'&&e.data==='/'&&t.selectionEnd>t.selectionStart?{box:t,at:t.selectionStart,text:t.value.slice(t.selectionStart,t.selectionEnd)}:null;
  },true);
  document.addEventListener('input',wdHear);
  document.addEventListener('keydown',wdKey,true);
  document.addEventListener('cancel',e=>{if(Date.now()-wdEsc<300){e.preventDefault();e.stopImmediatePropagation()}},true);   // that Escape closed the list, not the pop-up
  document.addEventListener('focusin',e=>{const t=e.target;if(t&&t.tagName==='TEXTAREA'&&t.matches(WD_BOXES)&&wdStale()&&!wdMine.failed&&wdMay('my_words_list'))wdLoad()});   // there before the first /
  document.addEventListener('focusout',e=>{const s=wdOpen;if(s&&e.target===s.box)setTimeout(()=>{if(wdOpen===s&&document.activeElement!==s.box)wdClose()},120)});
  document.addEventListener('selectionchange',()=>{const s=wdOpen;if(!s||wdBusy||document.activeElement!==s.box)return;const k=wdToken(s.box.value,s.box.selectionStart);if(!k||k.at!==s.at)wdClose()});   // the caret went somewhere else
  addEventListener('scroll',()=>wdPlace(),{capture:true,passive:true});addEventListener('resize',()=>wdPlace());
  if(typeof visualViewport==='object'&&visualViewport)for(const k of ['resize','scroll'])visualViewport.addEventListener(k,()=>wdPlace());
}
