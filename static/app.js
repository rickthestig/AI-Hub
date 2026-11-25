/* Portal entry point, loaded last (see index.html for the script order): theme switch, then start. */
/* ---- Theme: follows the system unless the viewer picks one (kept in this browser only) ---- */
{
  const modes=['auto','dark','light'],names={auto:'Auto',dark:'Dark',light:'Light'};
  let mode='auto';
  try{mode=localStorage.getItem('aihub-theme')||'auto'}catch(e){}
  if(!modes.includes(mode))mode='auto';
  const apply=()=>{
    if(mode==='auto')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=mode;
    $('theme-toggle').textContent='Theme · '+names[mode];
    $('theme-toggle').setAttribute('aria-label','Colour theme: '+(mode==='auto'?'follow system':names[mode])+'. Activate to change.');
  };
  $('theme-toggle').onclick=()=>{mode=modes[(modes.indexOf(mode)+1)%modes.length];try{localStorage.setItem('aihub-theme',mode)}catch(e){}apply()};
  apply();
}
moveNavIndicator();
run(refresh)();
