/* Read-only share links (hub 1.116.0, hubstore/share_links.py, hubweb/share_web.py, docs/share-links.md): a view-only page of one project for
   someone with no hub access. Two places: the project Settings tab's Share links panel (this project's links, a new link, Preview) and
   Settings, Security, Pages people outside can open (the hub-wide switch, which since 1.260.0 holds for progress pages too, and every link and page). Owners turn links on, make, change and copy them; owners and security
   admins turn a link off or remove it; auditors read. Every top-level name starts with shareLinks or SHARE_LINKS. */
const SHARE_LINKS_DAYS=[[1,'1 day'],[7,'7 days'],[30,'30 days'],[90,'90 days'],[365,'1 year'],[0,'Never']];
let shareLinksSeq=0,shareLinksHubSeq=0;
function shareLinksUrl(path){return location.origin+location.pathname.replace(/\/[^/]*$/,'')+'/'+path}
function shareLinksWhen(t){return t&&typeof ago==='function'?ago(t):''}
function shareLinksDate(t){return t?fmtDate(t):''}   // hub 1.217.0: static/js/display.js
function shareLinksState(l){
  if(l.state==='off')return 'turned off'+(l.off_by?' by '+l.off_by:'');
  if(l.state==='ended')return 'ended '+shareLinksDate(l.expires);
  return l.expires?'on until '+shareLinksDate(l.expires):'on, no end date';
}
function shareLinksShows(l){
  const o=l.options||{},bits=[];
  bits.push(o.include&&o.include.length?'folders: '+o.include.join(', '):'whole project');
  if(o.exclude&&o.exclude.length)bits.push('leaves out '+o.exclude.join(', '));
  bits.push(l.revision?'revision '+l.revision:'latest revision');
  if(o.history)bits.push('with saves');
  return bits.join(' · ');
}
function shareLinksButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function shareLinksShown(path,note){
  const url=shareLinksUrl(path),box=el('div',undefined,'key-hygiene-shown'),pre=el('pre',url,'admins-code');pre.setAttribute('aria-label','Share link');
  const copy=el('button','Copy link','sm');copy.type='button';copy.onclick=run(async()=>{await navigator.clipboard.writeText(url);notice('Link copied.')});
  box.append(el('p',note||'Anyone who has this link can read what it shows until it ends or you turn it off.','small-note'),pre,copy);
  return box;
}
/* One link's row, in either place. reload redraws the place it is in. */
function shareLinksRow(l,w,reload,withProject){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
  const name=(withProject&&l.project_name?l.project_name+': ':'')+(l.label||'Share link');
  info.append(el('strong',name),el('small',' '+[shareLinksState(l),shareLinksShows(l),l.views?`opened ${l.views} time${l.views===1?'':'s'}, last ${shareLinksWhen(l.last_view)}`:'not opened yet','made '+shareLinksWhen(l.made)+(l.by?' by '+l.by:'')].join(' · '),'muted'));
  const shown=el('div');
  if(l.can_copy&&portalMay('share_link_copy',w)&&l.state!=='ended')acts.append(shareLinksButton('Copy link','',async()=>{const r=await api('share_link_copy',{id:l.id});shown.replaceChildren(shareLinksShown(r.path,r.state==='on'?'':'This link is turned off: it shows nothing until it is turned back on.'))}));
  if(l.state==='on'&&portalMay('share_link_off',w))acts.append(shareLinksButton('Turn off','',async()=>{await api('share_link_off',{id:l.id});await reload();notice('Link turned off. It shows nothing now.')}));
  if(l.state==='off'&&portalMay('share_link_set',w))acts.append(shareLinksButton('Turn on','',async()=>{await api('share_link_set',{id:l.id,on:true});await reload();notice('Link turned back on.')}));
  if(l.state==='ended'&&portalMay('share_link_set',w)){
    const days=el('select',undefined,'sm');days.setAttribute('aria-label','New end');for(const [v,t] of SHARE_LINKS_DAYS){if(v===0)continue;const o=el('option','For '+t);o.value=v;o.selected=v===30;days.append(o)}
    acts.append(days,shareLinksButton('Start again','',async()=>{await api('share_link_set',{id:l.id,expires_days:Number(days.value),on:true});await reload();notice('The link works again.')}));
  }
  if(portalMay('share_link_visits',w))acts.append(shareLinksButton('Views','',async()=>{
    const v=await api('share_link_visits',{id:l.id});
    const list=el('div',undefined,'rows');
    for(const x of v.visits)list.append(el('p',[new Date(x.at*1000).toLocaleString(),x.kind==='folder'?(x.path?'folder '+x.path:'top folder'):x.kind==='history'?'list of saves':(x.kind+' '+x.path)].join(' · '),'small-note'));
    if(!v.visits.length)list.append(el('p','Nobody has opened it yet.','muted small-note'));
    shown.replaceChildren(el('p','When the link was opened and which page. No address or browser is kept.','muted small-note'),list);
    if(typeof fold==='function')fold(list,{keep:8,noun:'views',key:'share-visits-'+l.id});
  }));
  if(portalMay('share_link_remove',w))acts.append(shareLinksButton('Remove','danger-ghost',async()=>{
    if(!await askYesNo({title:`Remove the link${l.label?' for '+l.label:''}?`,text:'It stops working for good, and its record of views goes too.',yes:'Remove link',danger:true}))return;
    await api('share_link_remove',{id:l.id});await reload();notice('Link removed.');
  }));
  row.append(info,acts);
  const wrap=el('div');wrap.append(row,shown);return wrap;
}
/* The project Settings tab's panel. */
async function renderShareLinks(){
  const box=$('share-links'),panel=$('share-links-panel');
  if(!box||!current)return;
  const project=current.id,seq=++shareLinksSeq;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('share_links_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('share_links_get',{project_id:project}).catch(()=>null);
  if(seq!==shareLinksSeq||!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const out=[];
  if(!g.on){
    const p=el('p','Pages people outside can open are off on this hub, so no link works. '+(typeof openHubSettings==='function'?'They are turned on in':'They are turned on in Settings, Security.'),'muted small-note');
    if(typeof openHubSettings==='function'){const go=el('button','Settings, Security','link-button');go.type='button';go.onclick=()=>openHubSettings('security');p.append(' ',go,'.')}
    out.push(p);
  }
  const rows=el('div',undefined,'rows');rows.id='share-links-rows';
  for(const l of g.links)rows.append(shareLinksRow(l,w,renderShareLinks,false));
  if(!g.links.length)rows.append(el('p','No links for this project yet.','muted small-note'));
  out.push(rows);
  if(g.on&&portalMay('share_link_create',w))out.push(shareLinksForm(project));
  box.replaceChildren(...out);
}
function shareLinksForm(project){
  const f=el('div',undefined,'peer-form');f.id='share-links-form';
  const field=(text,control)=>{const l=el('label',text);l.append(control);return l};
  const input=(id,placeholder,max)=>{const i=document.createElement('input');i.id=id;i.autocomplete='off';i.spellcheck=false;i.placeholder=placeholder;i.maxLength=max;return i};
  const label=input('share-links-label','Like Reviewer at Acme',80);
  const days=el('select',undefined,'sm');days.id='share-links-days';for(const [v,t] of SHARE_LINKS_DAYS){const o=el('option',t);o.value=v;o.selected=v===30;days.append(o)}
  const rev=el('select',undefined,'sm');rev.id='share-links-revision';
  const latest=el('option','The latest revision (follows new saves)');latest.value='';rev.append(latest);
  if(current&&current.revision){const o=el('option','Only revision '+current.revision+' (as it is now)');o.value=current.revision;rev.append(o)}
  const inc=input('share-links-include','Empty: the whole project. Or like src, docs',400);
  const exc=input('share-links-exclude','Like drafts/, *.csv, notes',400);
  const hist=document.createElement('input');hist.type='checkbox';hist.id='share-links-history';const hl=el('label');hl.append(hist,' Show the list of saves and their summaries');
  const args=()=>{const a={project_id:project,label:label.value.trim(),expires_days:Number(days.value),include:inc.value,exclude:exc.value,history:hist.checked};if(rev.value)a.revision=Number(rev.value);return a};
  const shown=el('div');shown.id='share-links-shown';
  const preview=shareLinksButton('Preview','',async()=>{
    const a=args(),r=await api('share_link_preview',{project_id:a.project_id,include:a.include,exclude:a.exclude,revision:a.revision});
    const b=el('div',undefined,'rows');
    b.append(el('p',`Shows ${r.shown_count} of ${r.total} files`+(r.listed_only?` (${r.listed_only} not text, listed by name only)`:'')+'. Kept off: '+[
      r.private+' private (keys, .env, databases and the like)',r.outside+' outside the folders picked',r.left_out+' left out by a pattern',r.held_count+' held back because the secret checks found something or could not check them'].join(', ')+'.','small-note'));
    if(r.held.length){const h=el('p','Held back: ','small-note');h.append(el('span',r.held.join(', '),'muted'));b.append(h)}
    shown.replaceChildren(b);
  });
  const make=shareLinksButton('Make link','primary',async()=>{
    const r=await api('share_link_create',args());
    shown.replaceChildren(shareLinksShown(r.path,r.note));
    label.value='';inc.value='';exc.value='';hist.checked=false;
    await renderShareLinksRowsOnly();
  });make.id='share-links-make';
  f.append(el('h4','New link'),field('Who it is for',label),field('Ends',days),field('Shows',rev),field('Only these folders',inc),field('Leave out',exc),hl,
    el('p','Private files (keys, .env, certificates, databases, the hub\'s own settings files) and any file in which the secret checks find something are never shown. Making a link asks you to sign in again.','muted small-note'),preview,make,shown);
  return f;
}
/* After a new link: redraw the list and keep the form (and the link shown once). */
async function renderShareLinksRowsOnly(){
  const rows=$('share-links-rows');if(!rows||!current)return;
  const w=typeof portalWho==='function'?await portalWho():null;
  const g=await api('share_links_get',{project_id:current.id}).catch(()=>null);if(!g)return;
  rows.replaceChildren(...g.links.map(l=>shareLinksRow(l,w,renderShareLinks,false)));
}
/* Settings, Security, Pages people outside can open: the switch, and every share link and progress page of the hub (static/js/progress-page.js). */
function shareLinksBuild(){
  if($('settings-share-links')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-share-links','Pages people outside can open','Pages for someone with no access to this hub, like a client, a reviewer or a recruiter: a share link shows a project\'s files, a progress page shows how it goes, and a page online is a web page an agent made. Off by default: while off, none opens. Make one in a project\'s Settings tab.');
  const body=el('div');body.id='share-links-hub';p.append(body);
  return p;
}
async function shareLinksLoad(){
  if(!shareLinksBuild()&&!$('settings-share-links'))return;
  const p=$('settings-share-links'),body=$('share-links-hub'),seq=++shareLinksHubSeq;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('share_links_get',w)){p.hidden=true;return}
  const g=await api('share_links_get',{}).catch(()=>null);
  if(seq!==shareLinksHubSeq)return;
  p.hidden=!g;if(!g)return;
  const line=el('p','','small-note');line.append(el('span','Pages people outside can open: ','muted'),el('strong',g.on?'on':'off'));
  const out=[line];
  if(!g.on&&portalMay('share_links_hub_set',w)&&(!w||w.hub_account||w.role==='owner'))out.push(shareLinksButton('Turn them on','primary',async()=>{
    const {links=0,pages=0}=(await api('share_links_get',{})).reopens||{},open=[links?countNoun(links,'share link'):'',pages?countNoun(pages,'progress page'):''].filter(Boolean).join(' and ');   // hub 1.260.0: nothing opens again by surprise
    if(open&&!await askYesNo({title:'Turn these pages on?',text:`${open} ${links+pages===1?'opens':'open'} again. Anyone who has the address can read ${links+pages===1?'it':'them'}.`,yes:'Turn them on'}))return;
    await api('share_links_hub_set',{on:true});await shareLinksLoad();notice('They are on. Make a share link or a progress page in a project\'s Settings tab.')}));
  if(g.on&&portalMay('share_links_hub_set',w))out.push(shareLinksButton('Turn all of them off','',async()=>{
    if(!await askYesNo({title:'Turn these pages off?',text:'Every share link, every progress page and every page online stops at once. Each keeps its settings. Share links and progress pages work again when they are turned back on; pages online have a switch of their own.',yes:'Turn them off'}))return;
    await api('share_links_hub_set',{on:false});await shareLinksLoad();notice('They are off. No share link, no progress page and no page online opens now.');
  }));
  const rows=el('div',undefined,'rows');
  for(const l of g.links)rows.append(shareLinksRow(l,w,shareLinksLoad,true));
  if(!g.links.length)rows.append(el('p','No share links yet.','muted small-note'));
  out.push(el('h4','Share links'),rows);
  const pages=typeof progressHubRows==='function'?await progressHubRows(w,shareLinksLoad):null;if(seq!==shareLinksHubSeq)return;
  if(pages)out.push(el('h4','Progress pages'),pages);
  const online=typeof onlineHubPart==='function'?await onlineHubPart(w,shareLinksLoad):null;if(seq!==shareLinksHubSeq)return;   // hub 1.333.0: static/js/online.js
  if(online)out.push(online);
  body.replaceChildren(...out);
}
