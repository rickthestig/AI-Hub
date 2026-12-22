/* Allow from the alert on a person's own page (hub 1.72.0, hubstore/allow_links.py): a removal alert sent to a maintainer's own phone or chat
   opens me#allow/<token>. This shows that one removal at the top of the page with Allow, Dismiss and Not now. Opening it changes nothing.
   Allow asks you to confirm, and to confirm your sign-in, like Approve under Waiting for your yes; only a maintainer of that project answers,
   never on their own ask, and the link works once and for a day. Loaded after me.js, whose helpers it uses. */
(()=>{
  const RE=/^#allow\/([A-Za-z0-9_-]{16,64})$/,TITLE='From your alert';
  let token='';
  const panel=()=>$('me-allow-panel');
  const span=m=>m<60?m+' minutes':m===60?'an hour':m%60?m+' minutes':m/60+' hours';
  const what=v=>v.what?v.what.charAt(0).toUpperCase()+v.what.slice(1):'A removal';
  const decided=v=>(v.decided_by?' by '+v.decided_by:'')+(v.decision==='approved'?' (allowed)':v.decision==='declined'?' (dismissed)':'');
  function head(text){
    const p=panel(),h=el('h2',TITLE);h.id='me-allow-h';p.replaceChildren(h);
    if(text)p.append(el('p',text,'muted small-note'));
    p.hidden=false;return p;
  }
  function forget(){if(RE.test(location.hash))try{history.replaceState(history.state,'',location.pathname+location.search)}catch(e){}}
  function close(){token='';const p=panel();p.hidden=true;p.replaceChildren();forget()}
  function closeButton(p){const bar=el('p');bar.append(button('Close','ghost',async()=>close()));p.append(bar)}
  function finished(said){
    token='';forget();head(said);closeButton(panel());notice(said);
    if(typeof approvals==='function')approvals().catch(x=>notice(x.message,true));
  }
  function show(v){
    if(v.state!=='waiting'){
      token='';forget();
      const said={allowed:'Removals are already allowed there, so the agent can simply try again.',
        answered:'This removal was already answered'+decided(v)+'. Nothing waits for your yes here now.',
        used:'This Allow link was already used'+decided(v)+'. Each link works once.',
        expired:'This Allow link ran out: it works for a day after the alert. If the agent still needs to remove files, it asks again.',
        not_yours:(v.why||'This alert is not yours to answer')+'.'}[v.state]||'Nothing waits for your yes here now.';
      const p=head(said.replace(/\.\.$/,'.'));
      if(v.project_name)p.append(el('p',(v.what?what(v)+' in ':'In ')+v.project_name+'.','small-note'));
      closeButton(p);return;
    }
    const p=head('Nothing changes until you press Allow. Allow asks you to confirm your sign-in, like Approve below.');
    const m=v.allow_minutes||60,list=el('div',undefined,'rows');
    list.append(row(`${v.project_name}: ${what(v)}`,[v.asked_by?'asked by '+v.asked_by:'',when(v.at),v.for_everyone?'a yes allows removals here for everyone for '+span(m):'a yes lets this key remove files and restore revisions here for '+span(m)].filter(Boolean).join(' · '),
      button('Allow','primary',async()=>{
        const asked=token;   // hub 1.226.0: the question no longer blocks the page, so another link may open meanwhile; a yes is only for the one it asked about
        if(!await askYesNo({title:'Allow removals?',text:v.for_everyone?`Allow removals in ${v.project_name} for everyone for ${span(m)}?`:`Let ${v.asked_by} remove files and restore revisions in ${v.project_name} for ${span(m)}?`,yes:'Allow removals'}))return;
        if(asked!==token)throw Error('This Allow link is no longer the one on the page, so nothing was allowed. Open it again and press Allow.');
        const r=await api('me_approval_link_decide',{token:asked,decision:'approve'});
        finished(`Allowed: ${r.asked_by||v.asked_by} may remove files and restore revisions in ${v.project_name}`+(r.allowed_until?' until '+new Date(r.allowed_until*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}):'')+'. The agent can try again now.');
      }),
      button('Dismiss','danger-ghost',async()=>{
        await api('me_approval_link_decide',{token,decision:'decline'});
        finished('Dismissed. The agent stays refused; if it asks again, a new alert comes.');
      }),
      button('Not now','ghost',async()=>close())));
    p.append(list);
  }
  async function open(t){
    token=t;head('Looking up what it asks...');
    let v;
    try{v=await api('me_approval_link',{token})}
    catch(x){token='';forget();const p=head(x.message.replace(/\.?$/,'.'));closeButton(p);return}
    show(v);
    try{const p=panel();p.focus({preventScroll:true});p.scrollIntoView({block:'start'})}catch(e){}
  }
  function fromHash(){const m=RE.exec(location.hash);if(m&&m[1]!==token)open(m[1]).catch(x=>notice(x.message,true))}
  if(!panel())return;
  addEventListener('hashchange',fromHash);
  // An alert tapped while this page is open: static/sw.js sends the place to open here.
  if('serviceWorker' in navigator)navigator.serviceWorker.addEventListener('message',e=>{
    const a=e.data&&e.data.allow;
    if(typeof a!=='string'||!/^me#allow\/[A-Za-z0-9_-]{16,64}$/.test(a))return;
    if(location.hash===a.slice(2)){token='';fromHash()}else location.hash=a.slice(2);
  });
  fromHash();
})();
