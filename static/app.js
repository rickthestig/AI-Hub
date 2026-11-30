/* Portal entry point, loaded last (see index.html for the script order): theme switch, colours, then start. */
/* ---- Theme: follows the system unless the viewer picks one (kept in this browser only) ---- */
{
  const modes=['auto','dark','light'],names={auto:'Auto',dark:'Dark',light:'Light'},root=document.documentElement,system=matchMedia('(prefers-color-scheme: light)');
  let mode='auto';
  try{mode=localStorage.getItem('aihub-theme')||'auto'}catch(e){}
  if(!modes.includes(mode))mode='auto';
  // data-scheme says which scheme the page shows now (dark or light), for the colour themes in static/palettes.css.
  const scheme=()=>{root.dataset.scheme=mode==='auto'?(system.matches?'light':'dark'):mode};
  const apply=()=>{
    if(mode==='auto')delete root.dataset.theme;else root.dataset.theme=mode;
    scheme();
    $('theme-toggle').textContent='Theme · '+names[mode];
    $('theme-toggle').setAttribute('aria-label','Colour theme: '+(mode==='auto'?'follow system':names[mode])+'. Activate to change.');
  };
  $('theme-toggle').onclick=()=>{mode=modes[(modes.indexOf(mode)+1)%modes.length];try{localStorage.setItem('aihub-theme',mode)}catch(e){}apply()};
  system.addEventListener('change',scheme);
  apply();
}
/* ---- Colours: the accent and a light tint of the surfaces, from static/palettes.css (kept in this browser only; works with every theme) ---- */
{
  const PALETTES=[['default','Default'],['violet','Violet Daybreak'],['peach','Peach Sunrise'],['sakura','Sakura Pond'],['lagoon','Lagoon Morning'],['sunflower','Sunflower Noon'],['bamboo','Bamboo Light'],['camellia','Camellia Dusk'],['orchid','Orchid Twilight'],['star','Star River']];
  const root=document.documentElement,css=document.createElement('link');
  css.rel='stylesheet';css.href='static/palettes.css';document.head.append(css);
  let pick='default';
  try{pick=localStorage.getItem('aihub-palette')||'default'}catch(e){}
  if(!PALETTES.some(([k])=>k===pick))pick='default';
  const btn=document.createElement('button');btn.id='palette-toggle';btn.type='button';btn.className='ghost sm';
  let dlg=null;
  const label=()=>PALETTES.find(([k])=>k===pick)[1];
  const apply=()=>{
    if(pick==='default')delete root.dataset.palette;else root.dataset.palette=pick;
    btn.textContent='Colours · '+label();
    btn.setAttribute('aria-label','Colours: '+label()+'. Activate to choose another.');
    if(dlg)for(const b of dlg.querySelectorAll('.palette-pick'))b.setAttribute('aria-pressed',String(b.dataset.palette===pick));
  };
  const open=()=>{
    if(!dlg){
      dlg=document.createElement('dialog');dlg.id='palette-dialog';dlg.setAttribute('aria-labelledby','palette-title');
      const h=el('h2','Colours');h.id='palette-title';
      const grid=el('div',undefined,'palette-grid');grid.setAttribute('role','group');grid.setAttribute('aria-label','Colour themes');
      for(const [k,name] of PALETTES){
        const b=el('button',undefined,'palette-pick');b.type='button';b.dataset.palette=k;
        b.append(el('span',undefined,'pal-swatch pal-'+k),el('span',name));
        b.onclick=()=>{pick=k;try{localStorage.setItem('aihub-palette',k)}catch(e){}apply()};
        grid.append(b);
      }
      const actions=el('div',undefined,'actions'),close=el('button','Done','primary');close.type='button';close.onclick=()=>dlg.close();
      actions.append(close);
      dlg.append(h,el('p','Kept in this browser only. Each one works with the Auto, Dark and Light themes.','muted small-note'),grid,actions);
      dlg.addEventListener('click',e=>{if(e.target===dlg)dlg.close()});
      document.body.append(dlg);
    }
    apply();
    if(!dlg.open)dlg.showModal();
    (dlg.querySelector('.palette-pick[aria-pressed=true]')||dlg.querySelector('.palette-pick')).focus();
  };
  btn.onclick=open;
  $('theme-toggle').after(btn);
  apply();
  window.aihubColours={open};
}
moveNavIndicator();
run(refresh)();
