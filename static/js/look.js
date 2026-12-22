/* Portal look (hubweb/portal_look.py): adds the vector animations and live panels from static/ui/ unless this hub is set to Classic, and runs the
   Look switch in the sidebar. Loaded after app.js; the layer starts on its own when added after the page has loaded. The look is one setting for the
   whole hub. The layer is plain SVG, CSS and script, with no libraries, videos or build step (static/ui/README.md). */
{
  const names={animated:'Animated',classic:'Classic'},btn=$('look-toggle');
  const addLayers=()=>{
    const v=window.__AIHUB_ASSET_V;
    if(v){
      const q='?v='+encodeURIComponent(v);
      const css=document.createElement('link');css.rel='stylesheet';css.href='static/bundle-ui.css'+q;document.head.append(css);
      const s=document.createElement('script');s.src='static/bundle-ui.js'+q;s.async=false;document.body.append(s);
      return;
    }
    for(const sheet of ['ui','extras']){const css=document.createElement('link');css.rel='stylesheet';css.href='static/ui/'+sheet+'.css';document.head.append(css)}
    // In this order (async=false keeps it): core first, the pieces next, start last.
    for(const name of ['core','spark-cards','file-map','change-bars','computer-strip','storage-chart','glance','checks','newest-skills','handoff-target','save-facts','memory-scopes','prune-preview','bursts','command-palette','project-order','skill-groups','client-versions','start']){const s=document.createElement('script');s.src='static/ui/'+name+'.js';s.async=false;document.body.append(s)}
  };
  const jump=()=>{if(typeof shortcutsJumpClassic==='function')shortcutsJumpClassic()};   // hub 1.220.0: Jump to without the layers (static/js/shortcuts.js)
  const start=(look,canSet)=>{
    if(look==='animated')addLayers();else jump();
    if(!btn)return;
    btn.textContent='Look · '+names[look];
    btn.setAttribute('aria-label','Portal look: '+names[look]+'. Activate to switch it for everyone who uses this hub; the page reloads.');
    btn.onclick=run(async()=>{btn.disabled=true;try{await api('portal_look_set',{look:look==='animated'?'classic':'animated'});location.reload()}finally{btn.disabled=false}});
    btn.hidden=!canSet;
  };
  // Kick off portal_look in parallel with portal_whoami so animated UI layers start without a sequential round-trip.
  const whoP=typeof portalWho==='function'?portalWho():Promise.resolve(null);
  const lookP=api('portal_look').then(r=>({ok:true,r}),()=>({ok:false}));
  Promise.all([whoP,lookP]).then(([w,lr])=>{
    const canRead=typeof portalMay!=='function'||portalMay('portal_look',w);
    const canSet=typeof portalMay!=='function'||portalMay('portal_look_set',w);
    if(!canRead){jump();return}   // narrower admin on a hub where portal_look is owners-only: keep Classic cleanly without 403
    if(lr.ok)start(lr.r.look,canSet);
    else if(!w||w.hub_account||w.role==='owner')addLayers();   // a hub that cannot say: the default look
    else jump();
  });
}
