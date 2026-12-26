/* Search by meaning (hub 1.132.0, hubstore/meaning.py, docs/meaning-search.md). Settings, Skills and memories, Search by meaning:
   - Where the model is (a small local model, minishlab/potion-base-8M by default, about 30 MB), whether it loads, its SHA-256 per file.
   - Get the model from huggingface.co (an owner's press, the only time the hub reaches out for this), or use files put in the folder by hand.
   - Turn it on or off, the similarity a meaning hit needs, how many memories, skills and file parts have vectors, clear the vectors.
   - Try a search to see what meaning finds and how close each hit is.
   Every top-level name starts with meaning or MEANING. */
const MEANING_KINDS=[['memory','Memories'],['skill','Skills'],['file','Project files']];
function meaningButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function meaningWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function meaningSize(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':n>=1024?Math.round(n/1024)+' KB':(n||0)+' bytes'}
function meaningBuild(){
  if($('settings-meaning')||!$('settings-pane-skills'))return null;
  const p=settingsPanel('skills','settings-meaning','Search by meaning','Finds memories, skills and project files that are about the same thing even when the words differ. A small model runs on the hub itself; nothing is sent to an outside AI service. Word search stays as it is, and meaning hits are added to it.');
  const body=el('div');body.id='meaning-body';p.append(body);
  return p;
}
function meaningStatusLine(s){
  const box=el('div',undefined,'rows'),r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
  i.append(el('strong',s.on?(s.ready?'On ':'On, but the model does not load '):'Off '));
  if(s.on&&s.ready)i.append(pill('ready','success'));
  if(s.error)i.append(el('p',s.error,'error small-note'));
  const m=s.model;
  if(m&&m.id){
    i.append(el('p',`Model ${m.id}${m.revision&&m.revision!=='main'?' ('+m.revision+')':''}, ${m.source==='folder'?'files put in the folder':'downloaded'} ${meaningWhen(m.at)}${m.dims?`, ${m.dims} numbers per text`:''}${m.vocab?`, ${m.vocab} words known`:''}.`,'small-note'));
    const sums=Object.entries(m.files||{}).map(([n,h])=>n+' '+String(h).slice(0,12)).join(' · ');
    if(sums)i.append(el('p','SHA-256: '+sums,'muted small-note'));
  }else i.append(el('p',`No model yet. The default is ${s.default_model}.`,'small-note'));
  const d=s.download||{};
  if(d.state==='running')i.append(el('p',`Downloading ${d.model}${d.file?': '+d.file:''}, ${meaningSize(d.bytes)} so far.`,'small-note'));
  else if(d.state==='failed')i.append(el('p','The last download failed: '+d.error,'error small-note'));
  else if(d.state==='done')i.append(el('p','Downloaded '+meaningWhen(d.at)+'.','muted small-note'));
  r.append(i);box.append(r);
  return box;
}
function meaningCounts(s){
  const t=s.totals||{},c=s.counts||{};
  const line=MEANING_KINDS.map(([k,label])=>`${label}: ${c[k]||0} of ${t[k]||0}`).join(' · ');
  const out=el('div');
  out.append(el('p',`With vectors: ${line} (${s.file_parts||0} file parts).`,'small-note'));
  const l=s.last;
  if(l)out.append(el('p',`Last round ${meaningWhen(l.at)} took ${l.seconds} s: ${l.memories} memories, ${l.skills} skills, ${l.files} files.${l.more?' More to do; it carries on in the background.':''}${l.waiting_files?` ${l.waiting_files} files wait.`:''}`,'muted small-note'));
  return out;
}
function meaningTryResult(t){
  const box=$('meaning-try-result');box.replaceChildren();
  let any=false;
  for(const [k,label] of MEANING_KINDS){
    const hits=(t.hits||{})[k]||[];if(!hits.length)continue;any=true;
    box.append(el('h4',label));
    const l=el('div',undefined,'rows');
    for(const h of hits){
      const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
      const where=k==='memory'?(h.scope==='*'?'hub-wide':h.scope):k==='file'?h.scope:'';
      i.append(el('strong',h.key+(k==='file'&&h.part?` (part ${h.part+1})`:'')+' '),el('small',[where,'similarity '+h.similarity.toFixed(3)].filter(Boolean).join(' · ')));
      if(!h.over)i.append(pill('under the threshold','neutral'));
      r.append(i);l.append(r);
    }
    box.append(l);
  }
  if(!any)box.append(el('p','Nothing came close (every hit was under 0.05).','muted small-note'));
}
async function meaningLoad(){
  if(!meaningBuild()&&!$('settings-meaning'))return;
  const p=$('settings-meaning'),body=$('meaning-body');
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('meaning_status',w)){p.hidden=true;return}
  p.hidden=false;
  const s=await api('meaning_status');
  const owner=portalMay('meaning_settings_set',w);
  const parts=[meaningStatusLine(s),meaningCounts(s)];
  if(!s.allowed){body.replaceChildren(...parts);return}
  if(owner){
    const get=el('div',undefined,'row-actions');
    get.append(meaningButton(s.model&&s.model.id?'Get the model again':'Get the model','',async()=>{
      if(!await askYesNo({title:'Download the model?',text:`Download ${s.default_model} (about 30 MB) from huggingface.co into ${s.folder}? Only its three files are fetched, and their SHA-256 is kept and checked each time the model loads.`,yes:'Download model'}))return;
      await api('meaning_model_get',{source:'download'});notice('Download started.');
      setTimeout(()=>meaningLoad().catch(()=>{}),4000);
    }));
    const present=Object.values(s.folder_files||{}).every(Boolean);
    get.append(meaningButton('Use the files in the folder','',async()=>{
      const out=await api('meaning_model_get',{source:'folder'});notice(`Using ${out.model.id||'the model'} from the folder.`);await meaningLoad();
    }));
    if(!present)get.lastChild.title='Put config.json, tokenizer.json and model.safetensors in '+s.folder;
    parts.push(el('p',`Folder: ${s.folder}`,'muted small-note'),get);
    const sets=el('div',undefined,'row-actions meaning-sets');
    const floor=el('input');floor.type='number';floor.min='0.05';floor.max='0.95';floor.step='0.05';floor.value=String(s.min_similarity);floor.id='meaning-min';
    sets.append(meaningButton(s.on?'Turn off':'Turn on',s.on?'':'primary',async()=>{
      await api('meaning_settings_set',{on:!s.on});notice(s.on?'Search by meaning is off. The vectors are kept.':'Search by meaning is on. Vectors are worked out in the background.');await meaningLoad();
    }),settingsField('Similarity a hit needs ',floor),meaningButton('Save','',async()=>{
      const v=Number(floor.value);
      await api('meaning_settings_set',{min_similarity:v});notice('Saved: a meaning hit needs '+v+'.');await meaningLoad();
    }),meaningButton('Clear the vectors','danger',async()=>{
      if(!await askYesNo({title:'Drop every vector?',text:'They are worked out again in the background while search by meaning is on.',yes:'Clear the vectors',danger:true}))return;
      const out=await api('meaning_reindex');notice(`Cleared ${out.removed} vectors.`);await meaningLoad();
    }));
    parts.push(sets);
  }
  if(s.on&&s.ready&&portalMay('meaning_try',w)){
    const q=el('input');q.type='text';q.maxLength=2000;q.placeholder='Try a search, like "how do we ship a release"';q.id='meaning-try-q';
    const acts=el('div',undefined,'row-actions');
    acts.append(q,meaningButton('Try','',async()=>{meaningTryResult(await api('meaning_try',{query:q.value,limit:8}))}));
    const res=el('div');res.id='meaning-try-result';
    parts.push(el('h4','Try it'),acts,res);
  }
  body.replaceChildren(...parts);
  if((s.download||{}).state==='running')setTimeout(()=>{if($('settings-meaning')&&!$('settings-meaning').hidden)meaningLoad().catch(()=>{})},5000);
}
