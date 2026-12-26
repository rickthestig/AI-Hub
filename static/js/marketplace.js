/* Settings, Plugins, Marketplace (hub 1.138.0; hubstore/marketplace.py, docs/marketplace.md). Off by default. Four panels:
   - Marketplace: the switches. Publish (serve a signed feed to hubs holding a feed key), Anyone may read (no key needed), Take reviews,
     Browse (add other hubs' marketplaces), how updates go in, how often sources are read. Security admins may only turn things off.
   - What this hub publishes: the skills and plugins it lists (each at its latest version or pinned to one), the reviews other hubs sent
     (Hide or Show) and its feed keys (Make a key is shown once; Remove).
   - Other hubs' marketplaces: add one by its address and a feed key; Browse lists what it offers with reviews; Read shows everything an item
     brings before Install; Trust new key when the other hub's signing key changed; Remove.
   - Installed from marketplaces: what came from where, an update waiting (Put in, Skip) and your own review (stars and a line).
   settings-page.js calls marketBuild and marketLoad. Every top-level name here starts with market or MARKET. */
const MARKET_UPDATES=[['ask','Ask me before any update'],['safe','Put in plugin updates that ask for nothing new']];
const MARKET_KINDS=[['skill','Skill'],['plugin','Plugin']];
let marketSeq=0,marketLast=null,marketOpen='';
function marketWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
function marketTick(id,text,on,disabled){const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!on;i.disabled=!!disabled;const l=el('label',undefined,'inline');l.append(i,' '+text);return l}
function marketInput(id,ph,max,type){const i=document.createElement('input');i.type=type||'text';i.id=id;i.placeholder=ph||'';if(max)i.maxLength=max;i.spellcheck=false;i.autocomplete='off';return i}
function marketSelect(id,choices,value,disabled){const s=document.createElement('select');s.id=id;s.disabled=!!disabled;s.style.maxWidth='100%';for(const [v,t] of choices)s.append(new Option(t,v));if(value!==undefined)s.value=value;return s}
function marketStars(n){n=Math.max(0,Math.min(5,Math.round(n||0)));return '★'.repeat(n)+'☆'.repeat(5-n)}
function marketReviews(rv){
  if(!rv||!rv.count)return el('small','No reviews yet','muted');
  const box=el('span');box.append(el('small',`${marketStars(rv.average)} ${rv.average} from ${rv.count} review${rv.count>1?'s':''}`,'muted'));
  for(const x of rv.newest||[])box.append(el('small',`${marketStars(x.rating)} ${x.by||'a hub'} on version ${x.version}${x.text?': '+x.text:''}`,'muted'));
  return box;
}
function marketBuild(){
  if($('market-hub')||!$('settings-pane-plugins'))return;
  const h=settingsPanel('plugins','market-hub','Marketplace','Share skills and plugins with other hubs, and install theirs. Everything is signed with this hub\'s signing key, so the other side can tell it came from you unchanged. It is all off until you turn it on, and nothing is public unless you tick Anyone may read.');
  const hb=el('div');hb.id='market-hub-body';h.append(hb);
  const p=settingsPanel('plugins','market-publish','What this hub publishes','Hubs that hold one of your feed keys see these skills and plugins, read every file before they install, and may send a signed review.');
  const pb=el('div');pb.id='market-publish-body';p.append(pb);
  const s=settingsPanel('plugins','market-sources','Other hubs\' marketplaces','Add another hub by its address and the feed key its owner gave you. The hub remembers the other hub\'s signing key and stops reading it if that key changes, until you say the new one is right.');
  const sb=el('div');sb.id='market-sources-body';s.append(sb);
  const i=settingsPanel('plugins','market-installs','Installed from marketplaces');
  const ib=el('div',undefined,'rows');ib.id='market-installs-body';i.append(ib);
  for(const b of [hb,pb,sb,ib]){b.style.minWidth='0';b.style.overflowWrap='anywhere'}   // long addresses and key fingerprints wrap on a phone (1.138.0 layout check)
}
async function marketLoad(){
  marketBuild();
  if(!$('market-hub'))return;
  const seq=++marketSeq;
  const r=await api('market_get').catch(e=>({error:e.message||String(e)}));
  if(seq!==marketSeq)return;
  if(r.error){$('market-hub-body').replaceChildren(el('p','This hub cannot show the marketplace: '+r.error,'muted small-note'));for(const id of ['market-publish','market-sources','market-installs'])$(id).hidden=true;return}
  marketShow(r);
}
function marketShow(r){
  marketLast=r;
  marketHub(r);marketPublish(r);marketSources(r);marketInstalls(r);
}
async function marketSave(op,args,said){const r=await api(op,args);if(said)notice(said);if(r&&r.settings)marketShow(r);return r}
/* ---- the switches ---- */
function marketHub(r){
  const s=r.settings,owner=r.may.manage,off=r.may.turn_off,box=$('market-hub-body');
  const lock=(on)=>!owner&&!(off&&on);
  const pub=marketTick('market-publish-on','Publish: hubs holding a feed key may read what this hub lists',s.publish,lock(s.publish));
  const open=marketTick('market-public','Anyone may read it, with no key (makes every listed item public)',s.public,lock(s.public));
  const rin=marketTick('market-reviews-in','Take signed reviews from hubs holding a feed key',s.reviews_in,lock(s.reviews_in));
  const brw=marketTick('market-browse','Browse: owners may add other hubs\' marketplaces and install from them',s.browse,lock(s.browse));
  const name=marketInput('market-name','This hub\'s name in its feed',80);name.value=s.name||'';name.disabled=!owner;
  const upd=marketSelect('market-updates',MARKET_UPDATES,r.mode==='multi'?'ask':s.updates,!owner||r.mode==='multi');
  const hours=marketInput('market-check-hours','',4,'number');hours.min='0';hours.max='720';hours.value=String(s.check_hours);hours.disabled=!owner;
  const save=el('button','Save');save.type='button';save.id='market-hub-save';save.hidden=!owner&&!off;
  save.onclick=busyHandler(save,async()=>{
    const args={publish:$('market-publish-on').checked,public:$('market-public').checked,reviews_in:$('market-reviews-in').checked,browse:$('market-browse').checked};
    if(owner)Object.assign(args,{name:name.value.trim(),check_hours:Number(hours.value)||0,...(r.mode==='multi'?{}:{updates:upd.value})});
    if(args.public&&!s.public&&!await askYesNo({title:'Make the listing public?',text:'Let anyone who knows this hub\'s address read every listed skill and plugin, with no key? Only do this for things you mean to share publicly.',yes:'Make it public'}))return;
    await marketSave('market_hub_set',args,'Marketplace settings saved.');
  });
  const row=el('div',undefined,'actions start');row.append(save);
  const ticks=el('div',undefined,'market-ticks');ticks.append(pub,open,rin,brw);   // 1.312.6: each on a line of its own
  const parts=[ticks,settingsField('Name shown to other hubs',name),settingsField('Updates',upd)];
  if(r.mode==='multi')parts.push(el('p','A hub for more than one person asks an owner before any update.','muted small-note'));
  parts.push(settingsField('Read other hubs for updates every (hours, 0: by hand)',hours),row);
  if(r.key)parts.push(el('p','Signed with this hub\'s key '+r.key.fingerprint+'. Other hubs see this fingerprint when they add you: tell them it in a message so they can compare.','muted small-note'));
  else parts.push(el('p','This hub has no signing key yet: it makes one the first time it publishes (Settings, Security, Signed provenance shows it).','muted small-note'));
  box.replaceChildren(...parts);
}
/* ---- what this hub publishes ---- */
function marketPublish(r){
  const box=$('market-publish-body'),owner=r.may.manage,s=r.settings;
  const parts=[];
  if(!s.publish)parts.push(el('p','Publishing is off: nobody reads this list until you tick Publish above.','muted small-note'));
  else parts.push(el('p',`Other hubs add this hub with the address ${location.origin+location.pathname.replace(/\/[^/]*$/,'')} and a feed key${s.public?' (or none: anyone may read)':''}.`,'small-note'));
  if(owner){
    const kind=marketSelect('market-list-kind',MARKET_KINDS,'skill');
    const name=document.createElement('select');name.id='market-list-name';name.style.maxWidth='100%';
    const fill=()=>{name.replaceChildren(...(kind.value==='skill'?r.choices.skills.map(x=>new Option(`${x.name} (version ${x.latest})`,x.name)):r.choices.plugins.map(x=>new Option(x.id,x.id))))};
    kind.onchange=fill;fill();
    const pin=marketInput('market-list-pin','latest',6,'number');pin.min='0';
    const note=marketInput('market-list-note','A line for other hubs (optional)',300);
    const add=el('button','List it','primary');add.type='button';add.id='market-list-add';
    add.onclick=busyHandler(add,async()=>{
      if(!name.value){notice('Pick a skill or plugin to list.');return}
      await marketSave('market_list_add',{kind:kind.value,name:name.value,pin:Number(pin.value)||0,note:note.value.trim()},`${name.value} is listed.`);
    });
    const row=el('div',undefined,'actions start');row.append(add);
    parts.push(settingsField('Kind',kind),settingsField('Skill or plugin',name),settingsField('Skill version to list (empty: always the latest)',pin),settingsField('Note',note),row);
  }
  const rows=el('div',undefined,'rows');rows.id='market-listings';
  if(!r.listings.length)rows.append(el('p','Nothing listed yet.','muted small-note'));
  for(const l of r.listings){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',l.name),' ',el('span',l.kind+(l.version?' · version '+l.version:''),'muted'),' ',l.gone?pill('Gone from this hub','warn'):l.pin?pill('Pinned'):pill('Latest'));
    info.append(head);if(l.note)info.append(el('small',l.note,'muted'));info.append(marketReviews(l.reviews));
    const acts=el('span',undefined,'row-actions');
    if(owner){const b=el('button','Remove','sm');b.type='button';b.onclick=busyHandler(b,async()=>{await marketSave('market_list_remove',{kind:l.kind,name:l.name},`${l.name} is no longer listed.`)});acts.append(b)}
    row.append(info,acts);rows.append(row);
  }
  parts.push(rows);
  if(r.reviews.length){
    const d=el('details');d.append(el('summary',`Reviews from other hubs (${r.reviews.length})`));
    for(const v of r.reviews){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      info.append(el('span',`${marketStars(v.rating)} ${v.kind} ${v.name} ${v.version} · ${v.by||'a hub'} · ${marketWhen(v.at)}${v.hidden?' · hidden':''}`,'row-title'));
      if(v.text)info.append(el('small',v.text,'muted'));
      const acts=el('span',undefined,'row-actions');
      if(owner){const b=el('button',v.hidden?'Show':'Hide','sm');b.type='button';b.onclick=busyHandler(b,async()=>{await marketSave('market_review_hide',{kind:v.kind,name:v.name,reviewer:v.reviewer,hidden:!v.hidden},v.hidden?'The review shows again.':'The review is hidden from the feed.')});acts.append(b)}
      row.append(info,acts);d.append(row);
    }
    parts.push(d);
  }
  parts.push(el('h4','Feed keys'));
  const keys=el('div',undefined,'rows');keys.id='market-keys';
  if(!r.keys.length)keys.append(el('p','No feed keys yet.','muted small-note'));
  for(const k of r.keys){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    info.append(el('span',k.label,'row-title'),el('small',`Made ${marketWhen(k.made)}${k.by?' by '+k.by:''} · last read ${marketWhen(k.last_read)}${k.reads?' ('+k.reads+' reads)':''}`,'muted'));
    const acts=el('span',undefined,'row-actions');
    if(owner||r.may.turn_off){const b=el('button','Remove','sm danger');b.type='button';b.onclick=busyHandler(b,async()=>{if(!await askYesNo({title:`Remove the feed key "${k.label}"?`,text:'The hub holding it reads nothing more from here.',yes:'Remove key',danger:true}))return;await marketSave('market_key_remove',{id:k.id},'The feed key is removed.')});acts.append(b)}
    row.append(info,acts);keys.append(row);
  }
  parts.push(keys);
  if(owner){
    const label=marketInput('market-key-label','Who it is for, for example the other hub\'s name',80);
    const out=el('div');out.id='market-key-made';
    const make=el('button','Make a feed key');make.type='button';make.id='market-key-new';
    make.onclick=busyHandler(make,async()=>{
      if(!label.value.trim()){notice('Say who the key is for.');return}
      const got=await api('market_key_new',{label:label.value.trim()});
      marketShow(got);
      const k=marketInput('market-key-value');k.readOnly=true;k.value=got.made.key;k.style.width='100%';k.style.fontFamily='monospace';
      const copy=el('button','Copy','sm');copy.type='button';copy.onclick=async()=>{try{await navigator.clipboard.writeText(k.value);notice('Copied.')}catch(e){k.select()}};
      const row=el('div',undefined,'actions start');row.append(copy);
      $('market-key-made')?.replaceChildren(el('p','Copy this key now: it is shown once. Send it to the other hub\'s owner in a private message, with this hub\'s address. It reads this hub\'s marketplace and sends reviews, nothing else.','banner banner-warn'),k,row);
    });
    const row=el('div',undefined,'actions start');row.append(make);
    parts.push(settingsField('New feed key for',label),row,out);
  }
  box.replaceChildren(...parts);
}
/* ---- other hubs' marketplaces ---- */
function marketSources(r){
  const box=$('market-sources-body'),owner=r.may.manage;
  if(!r.settings.browse){box.replaceChildren(el('p','Browsing is off: tick Browse above to add other hubs\' marketplaces.','muted small-note'),...r.sources.map(x=>el('p',`${x.name||x.url} (${x.url}) stays added but is not read while browsing is off.`,'muted small-note')));return}
  const parts=[];
  if(owner){
    const url=marketInput('market-source-url','https://other-hub.example/ai',300);
    const key=marketInput('market-source-key','mkt_... (empty if that hub lets anyone read)',100,'password');
    const name=marketInput('market-source-name','A name for it (optional)',80);
    const local=marketTick('market-source-local','It is on my own network (a local address)',false);
    const add=el('button','Add','primary');add.type='button';add.id='market-source-add';
    add.onclick=busyHandler(add,async()=>{
      const got=await marketSave('market_source_add',{url:url.value.trim(),key:key.value.trim(),name:name.value.trim(),allow_local:$('market-source-local').checked});
      const s=got.sources[got.sources.length-1];
      notice(s?`Added. Its signing key is ${s.fingerprint}: check that with the other hub's owner.`:'Added.');
    });
    const row=el('div',undefined,'actions start');row.append(add);
    parts.push(settingsField('Hub address',url),settingsField('Feed key',key),settingsField('Name',name),local,row);
  }
  const rows=el('div',undefined,'rows');
  if(!r.sources.length)rows.append(el('p','No other hubs added yet.','muted small-note'));
  for(const s of r.sources)rows.append(marketSourceRow(s,r));
  parts.push(rows);
  box.replaceChildren(...parts);
}
function marketSourceRow(s,r){
  const owner=r.may.manage,wrap=el('div'),row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',s.name||s.url),' ',el('span',s.count+' item'+(s.count===1?'':'s'),'muted'));
  if(s.new_key)head.append(' ',pill('Signing key changed','danger'));else if(s.error)head.append(' ',pill('Could not read','warn'));
  info.append(head,el('small',`${s.url} · key ${s.fingerprint} · read ${marketWhen(s.checked)}${s.accepts_reviews?' · takes reviews':''}`,'muted'));
  if(s.error)info.append(el('small',s.error,'muted'));
  if(s.new_key)info.append(el('small',`It is now signed by ${s.new_key}. Nothing is read or installed from it until you say this new key is right. Ask its owner first: a changed key can mean someone else is answering at that address.`,'muted'));
  const acts=el('span',undefined,'row-actions'),extra=el('div');extra.id='market-source-extra-'+s.id;
  const btn=(t,f,cls)=>{const b=el('button',t,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=busyHandler(b,f);acts.append(b);return b};
  if(!s.new_key)btn('Browse',async()=>{const got=await api('market_browse',{id:s.id});marketOpen=s.id;marketItems(got,extra,r)});
  if(owner&&!s.new_key)btn('Look for updates',async()=>{const got=await api('market_check',{id:s.id});marketShow(got);notice('Checked.')});
  if(owner&&s.new_key)btn('Trust new key',async()=>{if(!await askYesNo({title:'Trust the new key?',text:`Trust ${s.new_key} for ${s.name||s.url}? Only say yes once its owner told you the key changed.`,yes:'Trust new key'}))return;await marketSave('market_source_trust',{id:s.id,fingerprint:s.new_key},'The new key is trusted.')},'primary');
  if(owner)btn('Remove',async()=>{if(!await askYesNo({title:`Remove ${s.name||s.url}?`,text:'What you installed from it stays, but gets no more updates from it.',yes:'Remove source',danger:true}))return;await marketSave('market_source_remove',{id:s.id},'Removed.')},'danger');
  row.append(info,acts);wrap.append(row,extra);
  if(marketOpen===s.id&&s.items)marketItems(s,extra,r);
  return wrap;
}
function marketItems(s,box,r){
  const owner=r.may.manage;
  if(!s.items||!s.items.length){box.replaceChildren(el('p','It lists nothing now.','muted small-note'));return}
  box.replaceChildren(...s.items.map(it=>{
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',it.title||it.name),' ',el('span',`${it.kind} · version ${it.version}`,'muted'));
    if(it.installed)head.append(' ',it.installed.from_here?pill(it.newer?'Update waits':'Installed','success'):pill('A '+it.kind+' with this name is already here','warn'));
    info.append(head);
    if(it.description)info.append(el('small',it.description,'muted'));
    if(it.note)info.append(el('small',it.note,'muted'));
    info.append(marketReviews(it.reviews));
    const acts=el('span',undefined,'row-actions'),out=el('div');
    if(owner&&(!it.installed||it.installed.from_here)){
      const b=el('button',it.installed?'Read':'Read before installing','sm');b.type='button';
      b.onclick=busyHandler(b,async()=>{const p=await api('market_preview',{id:s.id,kind:it.kind,name:it.name});marketPreview(out,p,s,it,r)});acts.append(b);
    }
    row.append(info,acts);const wrap=el('div');wrap.append(row,out);return wrap;
  }));
}
function marketPreview(out,p,s,it,r){
  const v=p.preview,body=[el('p',`Signed by ${p.publisher}; its contents match what was signed (digest ${String(p.digest).slice(0,16)}…).`,'small-note')];
  if(v.planted&&v.planted.length&&typeof plantedNote==='function')body.push(plantedNote(v.planted,p.kind==='skill'?'This skill':'This plugin'));   // 1.234.0 (static/js/planted.js)
  if(p.kind==='skill'){
    if(v.changelog)body.push(el('p','What changed: '+v.changelog,'small-note'));
    for(const f of v.files){const d=el('details');d.append(el('summary',f.path),el('pre',f.text,'plugins-text'));body.push(d)}
  }else{
    if(v.description)body.push(el('p',v.description));
    body.push(el('p','It needs: '+(v.needs.length?v.needs.map(k=>v.perm_text[k]).join('; '):'nothing'),'small-note'));
    for(const w of v.widgets||[])body.push(el('p',`Widget: ${w.title} (${w.kind})`,'small-note'));
    if(v.collect)body.push(el('p',`It reads: ${v.collect.reads.join(', ')}. What it does with them, in its own words: ${v.collect.why}`,'small-note'));
    for(const a of v.agents||[]){const d=el('details');d.append(el('summary',`Agent: ${a.name}`+(a.description?' · '+a.description:'')),el('pre',a.instructions||'(no instructions)','plugins-text'));body.push(d)}
    for(const j of v.jobs||[]){const d=el('details');d.append(el('summary',`Board job: ${j.title} · ${j.schedule}`),el('pre',j.detail||'(no detail)','plugins-text'));body.push(d)}
    if(v.too_old)body.push(el('p',v.too_old,'banner banner-warn'));
  }
  if(!it.installed){
    const inst=el('button',p.kind==='plugin'?'Install (off until you turn it on)':'Install','primary');inst.type='button';inst.disabled=!!v.too_old;
    inst.onclick=busyHandler(inst,async()=>{await marketSave('market_install',{id:s.id,kind:p.kind,name:p.name},p.kind==='plugin'?`${p.name} is installed and off. Turn it on in Installed plugins when you are ready.`:`${p.name} is in the skill store.`);if(typeof pluginsLoad==='function')pluginsLoad()});
    const row=el('div',undefined,'actions start');row.append(inst);body.push(row);
  }
  out.replaceChildren(...body);
}
/* ---- installed from marketplaces ---- */
function marketInstalls(r){
  const box=$('market-installs-body'),owner=r.may.manage;
  if(!r.installs.length){box.replaceChildren(el('p','Nothing installed from another hub yet.','muted small-note'));return}
  const names=Object.fromEntries(r.sources.map(s=>[s.id,s.name||s.url]));
  box.replaceChildren(...r.installs.map(x=>{
    const wrap=el('div'),row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),extra=el('div');
    head.append(el('strong',x.name),' ',el('span',`${x.kind} · version ${x.version}`,'muted'));
    if(!x.here)head.append(' ',pill('Removed here','warn'));
    if(x.pending)head.append(' ',pill('Version '+x.pending.version+' waits','warn'));
    info.append(head,el('small',`From ${names[x.source]||'a hub no longer added'} · installed ${marketWhen(x.installed)}${x.updated?' · updated '+marketWhen(x.updated):''}`,'muted'));
    if(x.my_review)info.append(el('small',`Your review: ${marketStars(x.my_review.rating)}${x.my_review.text?' '+x.my_review.text:''} · ${x.my_review.sent?'sent '+marketWhen(x.my_review.sent):'not sent'+(x.my_review.error?': '+x.my_review.error:'')}`,'muted'));
    const acts=el('span',undefined,'row-actions');
    const btn=(t,f,cls)=>{const b=el('button',t,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=busyHandler(b,f);acts.append(b);return b};
    if(owner&&x.pending&&x.here)btn('Put in '+x.pending.version,async()=>marketUpdate(x,extra,r),'primary');
    if(owner&&x.pending)btn('Skip this version',async()=>marketSave('market_update_skip',{kind:x.kind,name:x.name},'Skipped: the next newer version will be offered.'));
    if(owner&&x.here)btn(x.my_review?'Change review':'Review',async()=>marketReview(x,extra));
    row.append(info,acts);wrap.append(row,extra);return wrap;
  }));
}
function marketUpdate(x,box,r){
  const pd=x.pending,nw=x.kind==='plugin'&&pd.on?pd.new_perms:[];
  const ticks=nw.length?el('span'):null;
  if(ticks)for(const k of nw){const i=document.createElement('input');i.type='checkbox';i.value=k;const l=el('label',undefined,'inline');l.append(i,' '+((typeof pluginsLast!=='undefined'&&pluginsLast&&pluginsLast.perms&&pluginsLast.perms[k])||k));ticks.append(l,' ')}
  const go=el('button','Put in version '+pd.version,'primary');go.type='button';
  go.onclick=busyHandler(go,async()=>{
    const picked=ticks?[...ticks.querySelectorAll('input')].filter(i=>i.checked).map(i=>i.value):[];
    if(ticks&&picked.length<nw.length){notice('Tick each new permission to approve it.');return}
    await marketSave('market_update_apply',{kind:x.kind,name:x.name,approve:picked},`${x.name} is now version ${pd.version}.`);
    if(x.kind==='plugin'&&typeof pluginsLoad==='function')pluginsLoad();
  });
  const row=el('div',undefined,'actions start');row.append(go);
  const say=x.kind==='skill'?'Read the new version first with Browse, then Read, on the hub it came from.':pd.text_changed?'Its agent or job text changed: read it first with Browse, then Read, on the hub it came from.':'Only the version changed what it brings.';
  box.replaceChildren(el('p',say,'small-note'),...(ticks?[el('p','It needs these new permissions:','small-note'),ticks]:[]),row);
}
function marketReview(x,box){
  const stars=marketSelect('market-review-stars-'+x.kind+'-'+x.name,[5,4,3,2,1].map(n=>[String(n),marketStars(n)]),String(x.my_review?x.my_review.rating:5));
  const text=document.createElement('textarea');text.maxLength=1000;text.rows=3;text.placeholder='A line about it (optional, up to 1000 characters)';text.value=x.my_review?x.my_review.text:'';
  const go=el('button','Send review','primary');go.type='button';
  go.onclick=busyHandler(go,async()=>{
    const got=await marketSave('market_review_send',{kind:x.kind,name:x.name,rating:Number(stars.value),text:text.value.trim()});
    notice(got.sent?'Your review is signed and sent.':'Kept, but not sent: '+(got.error||'the other hub did not take it'));
  });
  const row=el('div',undefined,'actions start');row.append(go);
  box.replaceChildren(el('p','Your review is signed with this hub\'s key and sent to the hub it came from, which shows it with your hub\'s name. One review per hub: a new one replaces the old.','small-note'),settingsField('Stars',stars),settingsField('Review',text),row);
}
