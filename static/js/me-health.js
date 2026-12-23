/* What is wrong with your own computers and keys, on a person's own page (hub 1.248.0; static/me.html, hubweb/health_ops.py me_health,
   docs/hub-health.md): an older client, work that waits for one that is off, a save that failed, a key that runs out, each with what to do. Hidden while
   there is nothing. Uses me.js's helpers; every text of the hub is shown as text. */
'use strict';
(()=>{
async function show(){
  let v={problems:[]};try{v=await api('me_health')}catch(x){return}   // an older hub, or signed out: leave it as it is
  $('me-health-panel').hidden=!v.problems.length;
  $('me-health').replaceChildren(...v.problems.map(p=>{
    const li=el('li',undefined,'hh-line hh-'+p.level),dot=el('i',undefined,'hh-dot'),words=el('div',undefined,'hh-words'),head=el('span',undefined,'hh-title');dot.setAttribute('aria-hidden','true');
    head.append(el('span',p.level==='error'?'Can lose work: ':'Worth a look: ','sr-only'),el('strong',p.title));
    words.append(head,el('p',p.means));if(p.detail)words.append(el('small',p.detail,'muted hh-detail'));if(p.steps)words.append(el('p',p.steps,'hh-steps'));
    li.append(dot,words);return li}));
}
show();setInterval(()=>{if(!document.hidden)show()},300000);
})();
