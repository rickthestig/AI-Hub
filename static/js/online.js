/* Put it online (hub 1.333.0; hubstore/online_pages.py, hubweb/online_ops.py, hubweb/online_site.py, docs/put-it-online.md): a web page an agent made, at an address of
   its own that anybody can open. In a project's Settings tab under Show progress to someone, in the project's Tools, and in Settings, Security, Pages people outside can
   open, where an owner sets the address and the switch. Off until then. Nothing goes out by itself: an owner looks at what would go, and presses.
   Every top-level name starts with online, ONLINE or renderOnline. Nothing here uses innerHTML. */
const ONLINE_DAYS=[[0,'When I take it down'],[1,'After 1 day'],[7,'After 7 days'],[30,'After 30 days'],[90,'After 90 days'],[365,'After 1 year']];
const ONLINE_WHY={private:'a private file: it stays off',kind:'not a kind of file a page can show',large:'too large',unread:'the hub can\'t read it, so it stays off',secret:'has a password or a key in it: it stays off'};
let onlineN=0;
function onlineMay(op,w){return typeof portalMay!=='function'||portalMay(op,w)}
function onlineButton(text,cls,fn,name){const b=el('button',text,(cls?cls+' ':'')+'sm');b.type='button';if(name)b.setAttribute('aria-label',text+': '+name);b.onclick=busyHandler(b,fn);return b}
function onlineSelect(list,value){const s=el('select');for(const [v,t] of list){const o=el('option',t);o.value=String(v);o.selected=String(v)===String(value);s.append(o)}s.value=String(value);return s}
function onlineField(text,control,hint){
  const l=el('label',text);l.append(control);if(!hint)return l;
  const h=el('small',hint,'muted');h.id='online-hint-'+ ++onlineN;control.setAttribute('aria-describedby',h.id);l.append(h);return l;
}
function onlineTick(text,on,change){const l=el('label',undefined,'inline'),t=document.createElement('input');t.type='checkbox';t.checked=!!on;t.onchange=change;l.append(t,el('span',text));l._tick=t;return l}
function onlineOut(url,text){const a=el('a',text);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
function onlineState(p){
  if(p.state==='off')return 'Taken down'+(p.off?' '+ago(p.off):'')+(p.off_by?' by '+p.off_by:'');
  if(p.state==='ended')return 'Ended '+fmtDate(p.expires);
  if(!p.open)return 'Closed by the switch for the whole hub';
  return 'Online for anyone with the address'+(p.expires?', until '+fmtDate(p.expires):', until you take it down');
}
function onlineFacts(p){
  return [`revision ${p.revision}`,`put there ${fmtDate(p.put)}${p.by?' by '+p.by:''}`,p.first&&fmtDate(p.first)!==fmtDate(p.put)?'online since '+fmtDate(p.first):'',countNoun(p.files,'file')+', '+fmtBytes(p.size),
    p.views?`opened ${countNoun(p.views,'time')}, last ${ago(p.last_view)}`:'not opened yet'].filter(Boolean).join(' · ');
}
function onlineShown(url,note){
  const box=el('div',undefined,'key-hygiene-shown'),pre=el('pre',url,'admins-code');pre.tabIndex=0;pre.setAttribute('aria-label','The address of the page');
  box.append(el('p',note,'small-note'),pre,onlineButton('Copy','',()=>onlineCopy(url,pre)));return box;
}
async function onlineCopy(url,at){if(await copyText(url))notice('Address copied.');else{if(at)at.focus();notice('This browser does not let the portal copy. Mark the address and copy it by hand.',true)}}
/* ---- one page's row. place: in Settings, Security, where every project's pages stand ---- */
function onlineRow(p,g,w,box,again,place){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),wrap=el('div',undefined,'online-row'),shown=el('div'),name=p.address?p.address.replace(/^https?:\/\/|\/$/g,''):p.name;
  const head=el('strong',place&&p.project_name?p.project_name+': ':'');head.append(p.open?onlineOut(p.address,name):name);
  info.append(head,el('small',onlineState(p),p.open?'online-on':'muted'),el('small',onlineFacts(p),'muted'));
  if(p.hosts.length)info.append(el('small','May load from '+p.hosts.join(', '),'muted'));
  if(p.open&&p.day_bytes>=g.limits.day)info.append(el('small','Opened so much today that it answers again tomorrow.','warn-text'));
  if(p.behind&&p.state!=='ended'&&!place)info.append(el('small',`${p.behind===1?'One of its files is':p.behind+' of its files are'} different in the project now. The page stays as it is until you update it.`));
  const act=(op,text,cls,fn)=>{if(onlineMay(op,w))acts.append(onlineButton(text,cls,fn,name))},owner=g.may_make;
  if(p.open)acts.append(onlineButton('Copy address','',()=>onlineCopy(p.address),name));
  if(owner&&!place){
    act('online_update','Update',p.behind?'primary':'',async()=>onlineFormOpen(box,g,p));
    act('online_set','Change','',async()=>{shown.replaceChildren(onlineChange(p,g,again,()=>shown.replaceChildren()));shown.querySelector('input').focus()});
  }
  if(p.state==='on'&&g.may_stop)act('online_down','Take down','',async()=>{await api('online_down',{id:p.id});await again();notice('It is down. Its address shows nothing now.')});
  if(p.state==='off'&&owner)act('online_set','Put back','',async()=>{
    if(!await askYesNo({title:'Put this page back online?',text:`Anyone with the address ${name} can open it again, as it was at revision ${p.revision}.`,yes:'Put it back'}))return;
    await api('online_set',{id:p.id,on:true});await again();notice('The page is back.');
  });
  if(g.may_stop)act('online_remove','Remove','danger-ghost',async()=>{
    if(!await askYesNo({title:`Remove ${name}?`,text:'Its address stops for good and the copy that was online goes. The project keeps its own files.',yes:'Remove page',danger:true}))return;
    await api('online_remove',{id:p.id});await again();notice('Page removed.');
  });
  row.append(info,acts);wrap.append(row,shown);return wrap;
}
function onlineChange(p,g,again,shut){
  const f=el('div',undefined,'peer-form online-form'),name=onlineName(p.name),days=onlineSelect([['','Leave it: '+(p.expires?fmtDate(p.expires):'until I take it down')],...ONLINE_DAYS],''),acts=el('div',undefined,'actions start');
  acts.append(onlineButton('Save','primary',async()=>{
    const a={id:p.id},n=name.value.trim().toLowerCase();if(n!==p.name)a.name=n;if(days.value!=='')a.expires_days=Number(days.value);
    if(!('name' in a)&&!('expires_days' in a))return shut();
    if(a.name&&!await askYesNo({title:'Give the page another address?',text:`${p.name}.${g.host} shows nothing from then on. Whoever should still open the page needs the new address from you.`,yes:'Change the address'}))return;
    await api('online_set',a);await again();notice('Changed.');
  }),onlineButton('Cancel','ghost',async()=>shut()));
  f.append(onlineField('Name in the address',name,`It opens at name.${g.host}.`),onlineField('Goes away',days),acts);return f;
}
function onlineName(value){const i=document.createElement('input');i.type='text';i.autocomplete='off';i.spellcheck=false;i.maxLength=48;i.value=value;i.setAttribute('autocapitalize','off');return i}
/* ---- the form: what would go online, looked through by the hub at each change, and the press ---- */
function onlineForm(box,g,page){
  const s=box._on,f=el('div',undefined,'peer-form online-form'),look=el('div'),said=el('p','','small-note');said.setAttribute('role','status');
  const start=el('select'),name=onlineName(page?page.name:''),days=onlineSelect(ONLINE_DAYS,30);
  let seq=0,now=null,files=null,hosts=null,sure=false,last=Promise.resolve(),failed=null;
  const args=()=>({...(page?{id:page.id}:{project_id:s.project,name:name.value.trim().toLowerCase()}),start:start.value,...(files?{files}:{}),...(hosts?{hosts}:{}),...(now&&now.revision&&files?{revision:now.revision}:{})});
  const read=()=>{
    const at=++seq;said.textContent='Looking through the files…';
    last=api('online_look',args()).then(l=>{
      if(at!==seq||!s.form)return;failed=null;
      const same=now&&JSON.stringify(now.asks)===JSON.stringify(l.asks);now=l;if(!same)sure=false;if(!page&&!name.value.trim()&&l.suggest){name.value=l.suggest;return read()}
      said.textContent='';draw();
    }).catch(e=>{if(at!==seq)return;failed=e;now=null;look.replaceChildren();said.textContent=e.message||'The hub could not look through the files.'});
    return last;
  };
  const paths=()=>files||now.rows.filter(r=>r.on).map(r=>r.path);   // with a file that was ticked and may not go, so that its tick can be taken off
  const rowOf=r=>{
    const l=onlineTick('',paths().includes(r.path),()=>{const t=l._tick;files=t.checked?[...paths().filter(x=>x!==r.path),r.path]:paths().filter(x=>x!==r.path);read()}),words=l.lastChild;
    words.append(r.path,el('small',' '+[fmtBytes(r.size),r.path===now.start?'the page itself':'',r.why?ONLINE_WHY[r.why]:''].filter(Boolean).join(' · '),r.why?'warn-text':'muted'));
    if(r.path===now.start||r.why&&!paths().includes(r.path))l._tick.disabled=true;return l;
  };
  const draw=()=>{
    const out=[],c=now.changed,open=!!look.querySelector('details[open]'),was=document.activeElement&&look.contains(document.activeElement)?document.activeElement.dataset.at:'';
    if(c){const n=c.new.length+c.gone.length+c.other.length;out.push(el('p',n||page.revision!==now.revision?`From revision ${page.revision} to ${now.revision}: ${[c.other.length?countNoun(c.other.length,'file')+' changed':'',c.new.length?c.new.length+' new':'',c.gone.length?c.gone.length+' gone':''].filter(Boolean).join(', ')||'the same files'}.`:'The page online already is as the project is now.','small-note'));if(c.gone.length)out.push(el('p','No longer with it: '+c.gone.join(', ')+'.','small-note'))}
    if(now.stops.length){const b=el('div',undefined,'online-stops');b.append(el('strong','This can\'t go online yet'));const u=el('ul');for(const x of now.stops)u.append(el('li',x));b.append(u);out.push(b)}
    const list=el('div',undefined,'online-files');for(const r of now.rows.filter(r=>r.on||r.named||paths().includes(r.path)))list.append(rowOf(r));
    out.push(el('h4','What goes online'),el('p',`${countNoun(now.count,'file')}, ${fmtBytes(now.size)}: the page and what it names. Everybody with the address can read all of it.`,'muted small-note'),list);
    const rest=now.rows.filter(r=>!r.on&&!r.named&&!paths().includes(r.path));
    if(rest.length){const d=el('details'),l=el('div',undefined,'online-files');d.open=open;for(const r of rest)l.append(rowOf(r));d.append(el('summary',`${countNoun(rest.length,'other file')} beside it`),l);if(now.more)d.append(el('p',`And ${now.more} more that are not listed.`,'muted small-note'));out.push(d)}
    if(now.missing.length)out.push(el('p','The page names these, and they won\'t be there: '+now.missing.join(', ')+'.','small-note'));
    if(now.wants.length||now.hosts.length){
      out.push(el('h4','Other sites it asks for'),el('p','Tick those it may load from, like fonts or a map. Each of them sees who opens the page. Without a tick the page goes without it.','muted small-note'));
      const l=el('div',undefined,'online-files');for(const h of [...new Set([...now.wants,...now.hosts])].sort()){const t=onlineTick(h,now.hosts.includes(h),()=>{hosts=t._tick.checked?[...now.hosts,h]:now.hosts.filter(x=>x!==h);files=paths();read()});l.append(t)}out.push(l);
    }
    if(now.asks.length&&!now.stops.length){
      const b=el('div',undefined,'online-asks'),u=el('ul');b.append(el('strong','Look at this first'));for(const x of now.asks)u.append(el('li',x));
      const t=onlineTick('I looked, and it may go online like this',sure,()=>{sure=t._tick.checked});b.append(u,t);out.push(b);
    }
    look.replaceChildren(...out);let i=0;for(const t of look.querySelectorAll('input'))t.dataset.at=String(i++);
    if(was!==''&&was!==undefined){const t=[...look.querySelectorAll('input')].find(x=>x.dataset.at===was);if(t&&!t.disabled)t.focus({preventScroll:true})}   // a tick draws the list anew: the keyboard stays where it was
  };
  const go=onlineButton(page?'Update the page':'Put it online','primary',async()=>{
    while(true){const x=last;await x;if(x===last)break}   // the newest look, whatever is still under way
    if(failed)throw failed;if(!now)throw Error('Choose a page first.');
    if(now.stops.length)throw Error('This can\'t go online yet: '+now.stops[0]);
    if(now.asks.length&&!sure){look.querySelector('.online-asks input').focus();throw Error('Look at what the hub found, and tick that it may go online.')}
    const l=now,where=page?page.name:name.value.trim().toLowerCase(),url=`${where}.${g.host}`;
    if(!await askYesNo({title:page?'Put this version online?':'Put this page online?',lines:[url,`${countNoun(l.count,'file')} of revision ${l.revision}`],text:'Anyone who has the address can open it, copy it and pass it on, without signing in. Search engines are asked to leave it out. You can take it down with one press, but not what somebody has kept.',yes:page?'Update it':'Put it online'}))return;
    const a={seen:l.seen,start:l.start,revision:l.revision,files:l.rows.filter(r=>r.on).map(r=>r.path),hosts:l.hosts,sure};
    const r=await api(page?'online_update':'online_put',page?{id:page.id,version:page.version,...a}:{project_id:s.project,name:where,expires_days:Number(days.value),...a});
    onlineFormShut(box);if(box._on===s)s.made=onlineShown(r.page.address,page?'The new version is online, at the same address.':'It is online. The hub sends this address to nobody: that is up to you.');
    await onlineAgain(box);notice(page?'The page is updated.':'The page is online.');
  });
  start.onchange=()=>{files=hosts=null;now=null;read()};name.onchange=()=>read();
  const acts=el('div',undefined,'actions start');acts.append(go,onlineButton('Cancel','ghost',async()=>{seq++;onlineFormShut(box);await onlineAgain(box)}));
  f.append(el('h4',page?'Update '+page.name+'.'+g.host:'Put a page online'),onlineField('Page to start with',start));
  if(!page)f.append(onlineField('Name in the address',name,`It opens at name.${g.host}. A name people can guess gets visitors you did not send.`),onlineField('Goes away',days));
  f.append(said,look,acts);
  f._begin=async()=>{   // the pages it could start with, then the look at the first
    const l=await api('online_look',page?{id:page.id}:{project_id:s.project});
    const all=page&&!l.starts.includes(page.start)?[page.start,...l.starts]:l.starts;
    if(!all.length)return false;
    for(const x of all){const o=el('option',x);o.value=x;start.append(o)}start.value=page?page.start:all[0];await read();return true;
  };
  return f;
}
async function onlineFormOpen(box,g,page){
  const s=box._on;if(s.form){notice('Finish or cancel the page you have open first.',true);return}
  const f=s.form=onlineForm(box,g,page);
  try{
    if(!await f._begin()){s.form=null;notice('This project has no web page yet: no file that ends in .html. Ask an agent to make one.',true);return}
  }catch(e){s.form=null;throw e}
  if(box._on!==s||s.form!==f)return;
  s.slot.replaceChildren(f);f.querySelector('select').focus();if(f.scrollIntoView)f.scrollIntoView({block:'nearest'});
}
function onlineFormShut(box){box._on.form=null;box._on.slot.replaceChildren()}
/* ---- the place it is drawn in: the panel of the Settings tab, or the pop-up of the project's Tools ---- */
function onlineDraw(box,g,w){
  const out=[],s=box._on,again=()=>onlineAgain(box);
  if(!g.on){
    const p=el('p',g.host?'Pages online are switched off on this hub, so none opens. An owner switches them on in ':'This hub has no address for pages yet. An owner sets one up and switches it on in ','muted small-note');
    if(typeof openHubSettings==='function'){const go=el('button','Settings, Security','link-button');go.type='button';go.onclick=()=>openHubSettings('security','settings-share-links');p.append(go,'.')}else p.append('Settings, Security.');
    out.push(p);
  }
  if(s.made)out.push(s.made);
  if(g.pages.length){const rows=el('div',undefined,'rows');for(const p of g.pages)rows.append(onlineRow(p,g,w,box,again,false));out.push(rows)}
  else if(g.on)out.push(el('p','Did an agent make you a web page? Put it at an address you can send to anyone.','small-note'));
  if(g.on&&g.may_make&&!s.form&&onlineMay('online_put',w))out.push(onlineButton('Put a page online',g.pages.length?'':'primary',async()=>{await onlineFormOpen(box,g,null);if(s.form)onlineDraw(box,g,w)}));
  s.top.replaceChildren(...out);
}
async function onlineInto(box,project){
  if(!box._on||box._on.project!==project||!box.contains(box._on.top)){box._on={project,seq:0,form:null,made:null,top:el('div'),slot:el('div')};box.replaceChildren(box._on.top,box._on.slot)}
  const s=box._on,seq=++s.seq,w=typeof portalWho==='function'?await portalWho():null;
  if(!onlineMay('online_get',w))return false;
  const g=await api('online_get',{project_id:project});
  if(box._on!==s||seq!==s.seq)return true;   // another project, or a newer answer
  onlineDraw(box,g,w);return true;
}
async function onlineAgain(box){
  const other=$('online-pages');await onlineInto(box,box._on.project);
  if(other&&other!==box&&other._on&&other._on.project===box._on.project)await onlineInto(other,box._on.project).catch(()=>{});
}
async function renderOnlinePages(){
  const box=$('online-pages'),panel=$('online-pages-panel');if(!box||!panel||!current)return;
  const project=current.id,ok=await onlineInto(box,project).catch(()=>false);
  if(!current||current.id!==project)return;
  if(!ok)box.replaceChildren();panel.hidden=!ok;
}
/* ---- Settings, Security (static/js/share-links.js): the address, the switch, and every page of the hub ---- */
async function onlineHubPart(w,again){
  if(!onlineMay('online_get',w))return null;
  const g=await api('online_get',{}).catch(()=>null);if(!g)return null;
  const box=el('div',undefined,'online-hub'),line=el('p','','small-note');box.id='online-hub';
  line.append(el('span','Pages online: ','muted'),el('strong',g.on?'on':'off'));
  box.append(el('h4','Pages online'),el('p','A web page that an agent made, at an address anyone can open. These pages run their own scripts, so they need an address on another domain than this hub, and they have a switch of their own.','muted small-note'),line);
  if(g.may_make&&onlineMay('online_hub_set',w)){
    const host=document.createElement('input'),save=onlineButton('Save address','',async()=>{
      const v=host.value.trim();if(v===g.host)return;
      if(g.on&&!await askYesNo({title:v?'Use another address?':'Take the address away?',text:'Every page that is online stops at once. '+(v?'After you have seen the new address work, switch pages online on again.':'Pages open again once there is an address and you switch them on.')+' Nothing of this hub answers under the old one either.',yes:v?'Use it':'Take it away'}))return;
      await api('online_hub_set',{host:v});await again();notice(v?'Saved. Point the address at this hub, then open the check page.':'Saved. There is no address for pages now.');
    });
    host.type='text';host.value=g.host;host.placeholder='pages.example.net';host.maxLength=200;host.spellcheck=false;host.autocomplete='off';host.setAttribute('autocapitalize','off');host.id='online-host';
    const f=el('div',undefined,'online-host');f.append(onlineField('Address for pages',host,'Each page gets a name in front of it. The guide Put it online has the steps for your domain and proxy.'),save);box.append(f);
    if(g.host){
      const p=el('p','','small-note');p.append('Does it work? Open ',onlineOut(g.check,g.check.replace(/^https?:\/\/|\/$/g,'')),g.reached?`. It was last opened ${ago(g.reached)}.`:'. It shows a short note when the address reaches this hub. Nobody has opened it since the hub started.');box.append(p);
    }
    if(g.host&&!g.on)box.append(onlineButton('Switch pages online on','primary',async()=>{
      const n=g.reopens,text=(n?`${countNoun(n,'page')} ${n===1?'opens':'open'} again for anyone with the address.`:'Nothing is online yet: you put each page there yourself, from its project.')+(g.reached?'':' The check page has not been opened yet, so it is not known whether the address works.');
      if(!await askYesNo({title:'Switch pages online on?',text,yes:'Switch on'}))return;
      await api('online_hub_set',{on:true});await again();notice('On. Put a page online from its project: Tools, Put it online.');
    }));
  }
  if(g.on&&g.may_stop&&onlineMay('online_hub_set',w))box.append(onlineButton('Take every page down','',async()=>{
    if(!await askYesNo({title:'Take every page down?',text:'All pages online stop at once. They are there again when an owner switches pages online on.',yes:'Take them down',danger:true}))return;
    await api('online_hub_set',{on:false});await again();notice('Pages online are off. None opens now.');
  }));
  const rows=el('div',undefined,'rows');for(const p of g.pages)rows.append(onlineRow(p,g,w,rows,again,true));
  if(!g.pages.length)rows.append(el('p','No pages yet.','muted small-note'));
  box.append(rows);if(typeof fold==='function')fold(rows,{keep:8,noun:'pages',key:'online-pages'});return box;
}
