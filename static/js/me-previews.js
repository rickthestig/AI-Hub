/* Running previews, on a person's own page (hub 1.246.0; static/me.html, hubweb/preview_ops.py me_previews, docs/open-previews.md): the previews of
   tasks in your projects that the hub's owner lets members open. Each leads to static/preview.html. Hidden while there is none. Uses me.js's helpers. */
'use strict';
(()=>{
async function show(){
  let list=[];try{list=await api('me_previews')}catch(x){}   // an older hub, or off
  $('me-preview-panel').hidden=!list.length;
  $('me-previews').replaceChildren(...list.map(p=>{
    const a=el('a','Open on this device','button sm');a.href='static/preview.html#'+p.id;a.target='_blank';a.rel='noopener';a.setAttribute('aria-label','Open on this device: '+(p.title||'a preview'));
    return row(p.title||'A preview',[p.project_name,p.open_until?'open for you until '+when(p.open_until):'runs until '+when(p.expires)].filter(Boolean).join(' · '),a)}));
}
show();setInterval(()=>{if(!document.hidden)show()},60000);
})();
