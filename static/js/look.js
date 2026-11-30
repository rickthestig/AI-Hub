/* Portal look (hubweb/portal_look.py): adds the vector animations and live panels from static/ui/ unless this hub is set to Classic, and runs the
   Look switch in the sidebar. Loaded after app.js; the layer starts on its own when added after the page has loaded. The look is one setting for the
   whole hub. The layer is plain SVG, CSS and script, with no libraries, videos or build step (static/ui/README.md). */
{
  const names={animated:'Animated',classic:'Classic'},btn=$('look-toggle');
  const addLayers=()=>{
    for(const sheet of ['ui','extras']){const css=document.createElement('link');css.rel='stylesheet';css.href='static/ui/'+sheet+'.css';document.head.append(css)}
    // In this order (async=false keeps it): core first, the pieces next, start last.
    for(const name of ['core','spark-cards','file-map','change-bars','computer-strip','storage-chart','glance','checks','newest-skills','handoff-target','save-facts','memory-scopes','prune-preview','bursts','command-palette','project-order','skill-groups','client-versions','start']){const s=document.createElement('script');s.src='static/ui/'+name+'.js';s.async=false;document.body.append(s)}
  };
  const start=look=>{
    if(look==='animated')addLayers();
    btn.textContent='Look · '+names[look];
    btn.setAttribute('aria-label','Portal look: '+names[look]+'. Activate to switch it for everyone who uses this hub; the page reloads.');
    btn.onclick=run(async()=>{btn.disabled=true;try{await api('portal_look_set',{look:look==='animated'?'classic':'animated'});location.reload()}finally{btn.disabled=false}});
    btn.hidden=false;
  };
  api('portal_look').then(r=>start(r.look),()=>addLayers());   // a hub that cannot say: the default look
}
