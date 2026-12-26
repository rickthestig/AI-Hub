/* Help: the Glossary and the hub's own guides, read inside the portal (hub 1.225.0; Q-27 and feature idea 5 of
   docs/audits/qol-2026-12-21/usability.md). Opened from the Settings menu (Help), Settings, General (Help with words), Jump to, a tip's
   "Learn more" (static/js/glossary.js) or an address: #help, #help/term/<id>, #help/guides, #help/guide/<path>[/<heading>].
   Since hub 1.227.0 its foot also has What's new: the release notes of the running version (static/js/whats-new.js).

   The Glossary lists every entry of static/js/glossary-terms.js from A to Z with a box to find a word; each entry has an address of its
   own. Guides lists the Markdown guides this hub ships (help_docs_list, hubweb/help_docs.py: an allow-list on the server, read-only) and
   shows one with the portal's own renderer (static/js/markdown.js: no HTML from the file, links only to http, https and mailto, in a new
   tab without a referrer). A link to another guide opens it here; a link to anything else in the repository is shown as plain text. A long
   guide gets a list of its headings. A packaged hub ships fewer guides than the source: only what the hub lists is offered, and a word's
   "Read the guide" button shows only when its guide is there.

   It is a pop-up, so it opens over whatever you were doing and closes back to it. Every top-level name here starts with help or HELP.
   Nothing here uses innerHTML. Loaded after route.js and markdown.js, before app.js. */
const HELP_GROUPS=[['guide','Guides'],['setup','Setting up and updating'],['release','Release notes']];
const HELP_TOC_MIN=4;   // a guide with fewer headings than this needs no list of them
let helpDlg=null,helpParts=null,helpGuides=null,helpGuidesWait=null,helpGuidesWhy='',helpOpener=null,helpSeq=0;
const helpAt={tab:'glossary',term:'',guide:'',anchor:''};

function helpTerms(){return typeof GLOSSARY==='undefined'?[]:GLOSSARY.slice().sort((a,b)=>a.term.localeCompare(b.term,undefined,{sensitivity:'base'}))}
function helpTerm(id){return typeof GLOSSARY==='undefined'?null:GLOSSARY.find(t=>t.id===id)||null}
/* ---- Addresses ---- */
/* The address part for what Help shows, '' when it is closed. */
function helpHash(){
  if(!helpDlg||!helpDlg.open||helpDlg._closing)return '';
  if(helpAt.tab==='reader'&&helpAt.guide)return '#help/guide/'+helpAt.guide.split('/').map(encodeURIComponent).join('/')+(helpAt.anchor?'/'+encodeURIComponent(helpAt.anchor):'');
  if(helpAt.tab==='guides')return '#help/guides';
  return '#help'+(helpAt.term?'/term/'+encodeURIComponent(helpAt.term):'');
}
/* What an address after #help names: {tab, term, guide, anchor}, or null when it is not a Help address. */
function helpParse(hash){
  const parts=String(hash||'').replace(/^#/,'').split('/').map(s=>{try{return decodeURIComponent(s)}catch(e){return ''}});
  if(parts[0]!=='help')return null;
  if(parts[1]==='term'&&parts[2])return {tab:'glossary',term:parts[2],guide:'',anchor:''};
  if(parts[1]==='guides')return {tab:'guides',term:'',guide:'',anchor:''};
  if(parts[1]==='guide'){
    const end=parts.findIndex((p,i)=>i>1&&/\.md$/i.test(p));
    if(end<0)return {tab:'guides',term:'',guide:'',anchor:''};
    return {tab:'reader',term:'',guide:parts.slice(2,end+1).join('/'),anchor:parts.slice(end+1).join('/')};
  }
  return {tab:'glossary',term:'',guide:'',anchor:''};
}
function helpLink(hash){return location.origin+location.pathname+location.search+hash}
function helpWrite(){if(typeof routeWrite==='function')routeWrite()}
async function helpCopy(hash,what){
  const url=helpLink(hash);
  try{await navigator.clipboard.writeText(url);notice('Link to '+what+' copied.')}
  catch(e){notice('Copy this link: '+url)}
}
/* ---- The pop-up ---- */
function helpButton(text,cls,fn){const b=el('button',text,cls);b.type='button';if(fn)b.onclick=run(fn);return b}
function helpBuild(){
  if(helpDlg)return helpDlg;
  const d=document.createElement('dialog');d.id='help-dialog';d.className='wide help-dialog';d.setAttribute('aria-labelledby','help-title');d.setAttribute('data-gloss','off');
  const head=el('div',undefined,'dialog-head'),title=el('h2','Help');title.id='help-title';
  head.append(title,el('p','What the hub\'s own words mean, and its guides to read without leaving this page.','muted'));
  const tabs=el('div',undefined,'help-tabs');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','Help sections');
  const tGloss=helpButton('Glossary','chip sm',()=>helpShow({tab:'glossary'})),tGuides=helpButton('Guides','chip sm',()=>helpShow({tab:'guides'}));
  tabs.append(tGloss,tGuides);
  const body=el('div',undefined,'dialog-body help-body');
  /* Glossary */
  const gloss=el('section',undefined,'help-pane');gloss.id='help-pane-glossary';gloss.setAttribute('aria-label','Glossary');
  const find=document.createElement('input');find.type='search';find.id='help-find';find.placeholder='For example: checkpoint';find.autocomplete='off';
  const findLabel=el('label','Find a word');findLabel.append(find);
  const letters=el('div',undefined,'help-letters');letters.setAttribute('role','group');letters.setAttribute('aria-label','Jump to a letter');
  const count=el('p','','muted small-note');count.setAttribute('role','status');
  const terms=el('div',undefined,'help-terms');
  gloss.append(findLabel,letters,count,terms);
  /* Guides */
  const guides=el('section',undefined,'help-pane');guides.id='help-pane-guides';guides.setAttribute('aria-label','Guides');guides.hidden=true;
  const gfind=document.createElement('input');gfind.type='search';gfind.id='help-guide-find';gfind.placeholder='For example: backups';gfind.autocomplete='off';
  const gLabel=el('label','Find a guide');gLabel.append(gfind);
  const gState=el('p','','muted small-note');gState.setAttribute('role','status');
  const gList=el('div',undefined,'help-guide-list');
  guides.append(gLabel,gState,gList);
  /* One guide */
  const reader=el('section',undefined,'help-pane help-reader');reader.id='help-pane-reader';reader.setAttribute('aria-labelledby','help-doc-title');reader.hidden=true;
  const bar=el('div',undefined,'help-reader-bar'),docTitle=el('strong','');docTitle.id='help-doc-title';docTitle.tabIndex=-1;
  bar.append(helpButton('Back to glossary','sm',()=>helpShow({tab:'glossary',term:helpAt.term})),helpButton('All guides','sm ghost',()=>helpShow({tab:'guides'})),docTitle);
  const toc=el('details',undefined,'help-toc');toc.hidden=true;toc.append(el('summary','On this page'),el('ul'));
  const doc=el('div',undefined,'help-doc');
  reader.append(bar,toc,doc);
  body.append(gloss,guides,reader);
  const actions=el('div',undefined,'actions'),close=helpButton('Close','',()=>shut(d));
  const news=helpButton('What\'s new','ghost',()=>helpWhatsNew());news.id='help-whats-new';news.setAttribute('aria-haspopup','dialog');news.hidden=true;   // hub 1.227.0
  actions.append(news,el('span',undefined,'spacer'),close);
  d.append(head,tabs,body,actions);
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
  d.addEventListener('click',e=>{   // a click on the dimmed page behind closes it, as the other read-only pop-ups do
    if(e.target!==d)return;
    const r=d.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)shut(d);
  });
  d.addEventListener('close',()=>{
    helpWrite();
    const back=helpOpener;helpOpener=null;
    const at=document.activeElement;
    if(at&&at!==document.body&&at.offsetParent)return;   // the browser already put focus back somewhere that shows
    if(back&&back.isConnected&&back.offsetParent)back.focus();
    else{const t=$('settings-toggle');if(t&&t.offsetParent)t.focus();else $('main')?.focus()}
  });
  find.addEventListener('input',()=>helpFilter());
  find.addEventListener('keydown',e=>{if(e.key==='Escape'&&find.value){e.preventDefault();e.stopPropagation();find.value='';helpFilter()}});
  gfind.addEventListener('input',()=>helpGuideFilter());
  gfind.addEventListener('keydown',e=>{if(e.key==='Escape'&&gfind.value){e.preventDefault();e.stopPropagation();gfind.value='';helpGuideFilter()}});
  document.body.append(d);
  helpDlg=d;helpParts={tGloss,tGuides,body,gloss,find,letters,count,terms,guides,gfind,gState,gList,reader,docTitle,toc,doc,news};
  helpTermsBuild();
  return d;
}
/* ---- The Glossary ---- */
function helpTermsBuild(){
  const p=helpParts,list=helpTerms();
  p.terms.replaceChildren();p.letters.replaceChildren();
  let letter='';
  for(const t of list){
    const l=(t.term[0]||'#').toUpperCase();
    if(l!==letter){
      letter=l;
      const h=el('h3',l,'help-letter');h.id='help-letter-'+l;h.tabIndex=-1;p.terms.append(h);
      const jump=helpButton(l,'chip sm',()=>{const to=$('help-letter-'+l);if(to&&!to.hidden){to.scrollIntoView({block:'start',behavior:motionOK()?'smooth':'auto'});to.focus({preventScroll:true})}});
      jump.dataset.letter=l;jump.setAttribute('aria-label','Words that start with '+l);p.letters.append(jump);
    }
    const a=el('article',undefined,'help-term');a.id='help-term-'+t.id;a.tabIndex=-1;a.dataset.letter=l;a.dataset.term=t.id;
    a.dataset.find=[t.term,...(t.also||[]),...(t.match||[]),t.short,t.long].join(' ').toLowerCase();
    const name=el('h4',t.term);name.id='help-term-name-'+t.id;a.setAttribute('aria-labelledby',name.id);
    a.append(name,el('p',t.short,'help-short'),el('p',t.long,'help-long'));
    if(t.also&&t.also.length)a.append(el('p','Also called: '+t.also.join(', ')+'.','muted small-note help-also'));
    const acts=el('div',undefined,'actions start help-term-acts');
    if(t.doc){const g=helpButton('Read the guide','sm',()=>helpShow({tab:'reader',guide:t.doc,anchor:t.anchor||'',term:t.id}));g.dataset.guide=t.doc;g.hidden=true;acts.append(g)}
    acts.append(helpButton('Copy link','sm ghost',()=>helpCopy('#help/term/'+encodeURIComponent(t.id),'"'+t.term+'"')));
    a.append(acts);p.terms.append(a);
  }
  helpFilter();helpGuideButtons();
}
/* Which words the Find box leaves: every word of the box must be somewhere in the entry. Returns the ids shown. */
function helpMatches(list,q){
  const words=String(q||'').toLowerCase().split(/\s+/).filter(Boolean);
  return list.filter(t=>{const hay=[t.term,...(t.also||[]),...(t.match||[]),t.short,t.long].join(' ').toLowerCase();return words.every(w=>hay.includes(w))}).map(t=>t.id);
}
function helpFilter(){
  const p=helpParts;if(!p)return;
  const all=helpTerms(),shown=new Set(helpMatches(all,p.find.value)),letters=new Set();
  for(const a of p.terms.querySelectorAll('.help-term')){a.hidden=!shown.has(a.dataset.term);if(!a.hidden)letters.add(a.dataset.letter)}
  for(const h of p.terms.querySelectorAll('.help-letter'))h.hidden=!letters.has(h.textContent);
  for(const b of p.letters.children)b.disabled=!letters.has(b.dataset.letter);
  p.count.textContent=shown.size===all.length?countNoun(all.length,'word'):shown.size?`${shown.size} of ${countNoun(all.length,'word')}`:'No word matches. Try a shorter word, or look in Guides.';
}
function helpGuideButtons(){   // "Read the guide" shows only for a guide this hub has
  if(!helpParts)return;
  const have=new Map((helpGuides||[]).map(g=>[g.path,g]));
  for(const b of helpParts.terms.querySelectorAll('button[data-guide]')){
    const g=have.get(b.dataset.guide);b.hidden=!g;
    if(g)b.textContent='Read the guide: '+g.title;
  }
}
/* ---- The list of guides ---- */
function helpLoadGuides(){
  if(helpGuides)return Promise.resolve(helpGuides);
  if(helpGuidesWait)return helpGuidesWait;
  if(typeof portalMay==='function'&&!portalMay('help_docs_list')){helpGuidesWhy='The guides are not offered to your role on this hub.';return Promise.resolve([])}
  helpGuidesWait=api('help_docs_list').then(r=>{helpGuides=Array.isArray(r.guides)?r.guides.filter(g=>g&&typeof g.path==='string'&&typeof g.title==='string'):[];helpGuidesWhy='';return helpGuides},
    e=>{helpGuidesWhy='The guides could not be read: '+e.message;return []}).finally(()=>{helpGuidesWait=null;helpGuideButtons();helpGuideList()});
  return helpGuidesWait;
}
function helpGuideFilter(){
  const p=helpParts;if(!p)return;
  const words=p.gfind.value.toLowerCase().split(/\s+/).filter(Boolean);let n=0;
  for(const li of p.gList.querySelectorAll('li')){li.hidden=!words.every(w=>li.dataset.find.includes(w));if(!li.hidden)n++}
  for(const box of p.gList.children){const any=[...box.querySelectorAll('li')].some(li=>!li.hidden);box.hidden=!any;if(words.length&&any&&box.tagName==='DETAILS')box.open=true}
  const all=(helpGuides||[]).length;
  p.gState.textContent=helpGuidesWhy||(!all?'This hub ships no guides. The Glossary still explains its words.':n===all?countNoun(all,'guide')+'. They are the files in this hub\'s docs folder.':n?`${n} of ${countNoun(all,'guide')}`:'No guide matches. Try a shorter word.');
}
function helpGuideList(){
  const p=helpParts;if(!p)return;
  p.gList.replaceChildren();
  for(const [key,label] of HELP_GROUPS){
    const mine=(helpGuides||[]).filter(g=>g.group===key);
    if(!mine.length)continue;
    const fold=key==='release',box=fold?el('details',undefined,'help-guide-group'):el('section',undefined,'help-guide-group'),ul=el('ul');
    if(fold)box.append(el('summary',`${label} (${mine.length})`));else box.append(el('h3',label));
    for(const g of mine){
      const li=el('li');li.dataset.find=(g.title+' '+g.path).toLowerCase();
      const b=helpButton(g.title,'link-button',()=>helpShow({tab:'reader',guide:g.path}));
      li.append(b);ul.append(li);
    }
    box.append(ul);p.gList.append(box);
  }
  helpGuideFilter();
}
/* ---- One guide ---- */
async function helpRead(path,anchor){
  const p=helpParts,seq=++helpSeq;
  p.docTitle.textContent='Opening…';p.toc.hidden=true;
  p.doc.replaceChildren(el('p','Reading the guide…','muted'));
  const guides=await helpLoadGuides();
  if(seq!==helpSeq)return;
  const g=guides.find(x=>x.path===path);
  if(!g){
    p.docTitle.textContent='This guide is not here';
    p.doc.replaceChildren(el('p',helpGuidesWhy||'This hub does not ship that guide. A packaged hub carries fewer guides than the source; the Glossary and the guides listed under All guides are what it has.','muted'));
    return;
  }
  let r;
  try{r=await api('help_doc_read',{path})}
  catch(e){if(seq!==helpSeq)return;p.docTitle.textContent=g.title;p.doc.replaceChildren(el('p','This guide could not be read: '+e.message,'muted'));return}
  if(seq!==helpSeq)return;
  p.docTitle.textContent=r.title||g.title;
  const have=new Set(guides.map(x=>x.path));
  const ctx={path,has:x=>have.has(x),open:(x,a)=>helpShow({tab:'reader',guide:x,anchor:a||''})};
  let node;
  try{node=typeof mdBuild==='function'?mdBuild(mdParse(String(r.text||'')),ctx):el('pre',String(r.text||''),'preview-text')}
  catch(e){node=el('pre',String(r.text||''),'preview-text')}
  helpDress(node,path);
  p.doc.replaceChildren(node);
  helpToc(node);
  if(anchor)helpJump(anchor,false);else{p.body.scrollTop=0;p.docTitle.focus({preventScroll:true})}
}
/* After the renderer: say what a link that is not opened here is, and give each heading a way to copy its address. */
function helpDress(node,path){
  for(const dead of node.querySelectorAll('.md-deadlink'))dead.title=/^Not in this revision/.test(dead.title)?'Not one of the guides shown here: '+dead.title.replace(/^[^:]*:\s*/,''):dead.title;
  for(const h of node.querySelectorAll('[data-anchor]')){
    const slug=h.dataset.anchor,b=el('button','#','help-anchor');b.type='button';
    b.setAttribute('aria-label','Copy a link to this heading: '+h.textContent);b.title='Copy a link to this heading';
    b.onclick=run(()=>{helpAt.anchor=slug;helpWrite();return helpCopy('#help/guide/'+path.split('/').map(encodeURIComponent).join('/')+'/'+encodeURIComponent(slug),'this heading')});
    h.tabIndex=-1;h.append(' ',b);
  }
}
/* The headings of a guide as [{level, text, anchor}], first three levels. */
function helpHeadings(node){
  const out=[];
  for(const h of node.querySelectorAll('[data-anchor]')){
    const level=+((/md-h(\d)/.exec(h.className)||[])[1]||0);
    if(level<1||level>3)continue;
    let text='';for(const c of h.childNodes)if(!(c.nodeType===1&&c.classList.contains('help-anchor')))text+=c.textContent;
    out.push({level,text:text.trim(),anchor:h.dataset.anchor});
  }
  return out;
}
function helpToc(node){
  const p=helpParts,list=helpHeadings(node).filter(h=>h.level>1),ul=p.toc.querySelector('ul');
  ul.replaceChildren();
  p.toc.hidden=list.length<HELP_TOC_MIN;
  if(p.toc.hidden)return;
  for(const h of list){const li=el('li',undefined,'help-toc-'+h.level);li.append(helpButton(h.text,'link-button',()=>helpJump(h.anchor,true)));ul.append(li)}
  p.toc.open=typeof matchMedia==='function'&&matchMedia('(min-width: 900px)').matches;
}
function helpJump(anchor,write){
  const p=helpParts,want=String(anchor).toLowerCase(),plain=want.replace(/[^\p{L}\p{N}_-]/gu,'');
  const h=[...p.doc.querySelectorAll('[data-anchor]')].find(n=>n.dataset.anchor===want||n.dataset.anchor===plain);
  if(!h){p.body.scrollTop=0;p.docTitle.focus({preventScroll:true});return false}
  helpAt.anchor=h.dataset.anchor;if(write)helpWrite();
  h.scrollIntoView({block:'start',behavior:write&&motionOK()?'smooth':'auto'});h.focus({preventScroll:true});
  return true;
}
/* ---- Showing one of the three ---- */
function helpShow(to){
  const p=helpParts,tab=to.tab||'glossary';
  helpAt.tab=tab;helpAt.term=to.term||(tab==='reader'?helpAt.term:'');helpAt.guide=tab==='reader'?to.guide||'':'';helpAt.anchor=tab==='reader'?to.anchor||'':'';
  p.gloss.hidden=tab!=='glossary';p.guides.hidden=tab!=='guides';p.reader.hidden=tab!=='reader';
  p.tGloss.setAttribute('aria-pressed',String(tab==='glossary'));p.tGuides.setAttribute('aria-pressed',String(tab!=='glossary'));
  for(const a of p.terms.querySelectorAll('.help-term.is-target'))a.classList.remove('is-target');
  if(tab==='glossary'){
    const a=helpAt.term?$('help-term-'+helpAt.term):null;
    if(a){
      if(a.hidden){p.find.value='';helpFilter()}
      a.classList.add('is-target');a.scrollIntoView({block:'center'});a.focus({preventScroll:true});
    }else{helpAt.term='';p.body.scrollTop=0;if(helpDlg.open&&!(typeof matchMedia==='function'&&matchMedia('(pointer: coarse)').matches))p.find.focus({preventScroll:true})}
  }else if(tab==='guides'){
    p.body.scrollTop=0;
    if(!helpGuides){p.gState.textContent='Reading the list of guides…';helpLoadGuides()}else helpGuideList();
  }else helpRead(helpAt.guide,helpAt.anchor);
  helpWrite();
}
/* What's new, from inside Help (hub 1.227.0): the release notes of the running version (static/js/whats-new.js), for someone who may read
   them. One pop-up never opens over another, so Help closes first, once it is known that there are notes to show; the notes then give focus
   back to where Help was opened from. */
function helpNewsShown(){
  if(!helpParts)return false;
  const on=typeof whatsNewAgain==='function'&&(typeof portalMay!=='function'||portalMay('release_notes'));
  helpParts.news.hidden=!on;
  return on;
}
function helpWhatsNew(){
  if(!helpNewsShown())return false;
  const d=helpDlg,from=helpOpener;
  let under=false;try{under=[...document.querySelectorAll('dialog[open]')].some(x=>x!==d)}catch(e){}
  if(under){notice('Close the pop-up under Help first, then open What\'s new again.');return false}   // Help opened over another pop-up (a tip's Learn more there)
  const closed=()=>new Promise(done=>{
    if(!d.open){done();return}
    d.addEventListener('close',()=>done(),{once:true});
    shut(d);
  });
  return whatsNewAgain({from,before:closed});
}
/* Open Help. to: nothing (the Glossary), {term} (one word), {term, guide:true} (that word's guide at its heading when this hub has it, else
   the word), {tab:'guides'}, {guide: path, anchor}. from: the element to give focus back to. */
function helpOpen(to){
  to=to||{};
  const d=helpBuild();
  if(d.open&&d._closing)d._closing=false;   // asked for again while it was closing: it stays
  if(!d.open){helpParts.find.value=helpParts.gfind.value='';helpFilter();helpGuideFilter();helpOpener=to.from||document.activeElement;if(typeof openDialog==='function')openDialog(d);else d.showModal()}
  helpNewsShown();
  const t=to.term?helpTerm(to.term):null;
  if(to.guide===true&&t&&t.doc){
    helpShow({tab:'glossary',term:t.id});   // shown at once; the guide replaces it when this hub has it
    helpLoadGuides().then(list=>{if(d.open&&helpAt.tab==='glossary'&&helpAt.term===t.id&&list.some(g=>g.path===t.doc))helpShow({tab:'reader',guide:t.doc,anchor:t.anchor||'',term:t.id})});
  }else if(typeof to.guide==='string'&&to.guide)helpShow({tab:'reader',guide:to.guide,anchor:to.anchor||'',term:to.term||''});
  else helpShow({tab:to.tab==='guides'?'guides':'glossary',term:t?t.id:''});
  if(!helpGuides)helpLoadGuides();
  return d;
}
/* ---- Where Help is offered: the Settings menu, and a panel on Settings, General with the switch for the underlines ---- */
function helpPrefShown(){const c=$('help-underline');if(c)c.checked=typeof glossReadOn==='function'?glossReadOn():true}
function helpPlaces(){
  const menu=$('settings-menu'),toggle=$('settings-toggle');
  if(menu&&!$('help-open')){
    const b=helpButton('Help','ghost sm',()=>{menu.hidden=true;if(toggle)toggle.setAttribute('aria-expanded','false');helpOpen({from:toggle})});
    b.id='help-open';b.setAttribute('aria-haspopup','dialog');menu.append(b);
    if(toggle)toggle.addEventListener('click',()=>{if(b.parentNode===menu&&menu.lastElementChild!==b)menu.append(b)});   // the menu puts its own entries in order each time it opens: Help stays last
  }
  const pane=$('settings-pane-general');
  if(pane&&!$('settings-help-words')){
    const panel=el('article',undefined,'panel');panel.id='settings-help-words';
    const box=document.createElement('input');box.type='checkbox';box.id='help-underline';
    const label=el('label',undefined,'inline');label.append(box,'Underline the hub\'s own words and explain them');
    box.onchange=()=>{if(typeof glossSet==='function')glossSet(box.checked);notice(box.checked?'The hub\'s words are underlined again.':'Underlines are off. The Glossary is still in Help.')};
    const acts=el('div',undefined,'actions start');acts.append(helpButton('Open Help','',()=>helpOpen()));
    panel.append(el('h3','Help with words'),el('p','The hub underlines its own words, such as checkpoint or handoff, where a page uses them. Point at one, move to it with Tab or tap it to read what it means; Learn more opens its guide. This choice follows your account to your other devices while syncing is on. Help also holds the whole Glossary and the hub\'s guides.','muted small-note'),label,acts);
    pane.append(panel);
    helpPrefShown();
  }
}
/* Help addresses go through the portal's own address handling (static/js/route.js) without changing it: Help answers for #help..., and
   says where it is while it is open. */
function helpRoutes(){
  if(typeof routeHash==='function'&&!routeHash.help){
    const f=routeHash;window.routeHash=function(){return helpHash()||f.apply(this,arguments)};window.routeHash.help=true;
  }
  if(typeof routeGo==='function'&&!routeGo.help){
    const f=routeGo;
    window.routeGo=async function(hash){
      const to=helpParse(hash);
      if(!to){if(helpDlg&&helpDlg.open)shut(helpDlg);return f.apply(this,arguments)}   // an address for another place: Help steps aside
      if(typeof routeReady!=='undefined'&&!routeReady&&typeof view==='function'&&typeof currentView!=='undefined'&&currentView==='home')view('home');   // an address opened cold: Home draws behind the pop-up
      helpOpen(to.tab==='reader'?{guide:to.guide,anchor:to.anchor}:to.tab==='guides'?{tab:'guides'}:{term:to.term});
      return true;
    };
    window.routeGo.help=true;
  }
}
let helpStarted=false;
function helpStart(){
  if(helpStarted)return;helpStarted=true;
  helpRoutes();helpPlaces();
}
helpRoutes();   // before app.js starts the address handling
if(typeof document!=='undefined'){
  const go=()=>{try{helpStart()}catch(e){}};
  if(document.readyState==='complete')setTimeout(go,0);
  else{document.addEventListener('DOMContentLoaded',go);addEventListener('load',go)}
}
