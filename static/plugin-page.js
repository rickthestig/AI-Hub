/* One screen of a plugin on a page of its own (hub 1.310.0; static/plugin.html, docs/plugins.md). The same page serves the portal (plugin_…) and a person of a team
   hub (me_plugin_…): whichever the hub lets this browser call, as static/preview-page.js does. The screen itself is static/js/plugin-host.js, which uses
   api(), el() and notice() from here. */
'use strict';
const $=id=>document.getElementById(id);
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function notice(text,bad){const n=el('div',text,'toast'+(bad?' error':''));$('notice').append(n);setTimeout(()=>n.remove(),bad?9000:5000)}
async function api(op,args={}){
  let r;
  try{r=await fetch('../api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})})}
  catch(e){throw Object.assign(Error('The hub cannot be reached. Check your connection, then try again.'),{unreachable:true})}
  const d=await r.json().catch(()=>({}));
  if(r.status===401){location.assign('../oauth/portal?next='+encodeURIComponent(location.pathname+location.hash));throw Object.assign(Error('Sign in to go on.'),{signedOut:true})}
  if(!r.ok)throw Object.assign(Error(d.error||'The hub did not answer. Try again in a moment.'),{status:r.status});
  return d;
}
(()=>{
const read=()=>{const m=/^#([a-z0-9-]{1,32})\/([a-z0-9-]{1,32})(?:\/([\w-]{1,64}))?(?:\/(~.*))?$/.exec(location.hash);return m&&{plugin:m[1],screen:m[2],project:m[3]||'',params:pluginParamsRead(m[4])}};
let at=read(),host=null,later=0;
const same=(a,b)=>['plugin','screen','project'].every(k=>a[k]===b[k]);
function write(params){
  at.params=params;const t=pluginParamsText(params);clearTimeout(later);
  later=setTimeout(()=>{try{history.replaceState(null,'','#'+[at.plugin,at.screen,at.project,t].filter(Boolean).join('/'))}catch(e){}},250);
}
async function start(){
  if(!at){$('pp-title').textContent='No screen named';$('pp-screen').append(el('p','Open this page from a plugin in the hub.','ph-word muted'));return}
  $('pp-screen').append(el('p','Opening…','ph-word muted'));
  let mine=false;
  try{await api('plugin_screens',at.project?{project_id:at.project}:{})}
  catch(e){mine=e.status===403||/^Unknown operation/.test(e.message)}   // not the portal's: a person of a team hub; anything else the screen says itself
  if(at.project&&!mine)$('pv-back').href='../#project/'+encodeURIComponent(at.project);else if(mine)$('pv-back').href='../me';
  const away=hash=>async v=>{window.open('../'+hash(v),'_blank','noopener')};
  host=pluginMount($('pp-screen'),{...at,mine,base:'../',onParams:write,
    onTitle:(title,got)=>{$('pp-title').textContent=title;$('pp-from').textContent=(got.project?got.project.name+' · ':'')+'From the plugin '+got.name;document.title=title+' · '+got.name+' · AI Hub'},
    ...(mine?{}:{openFile:at.project?away(p=>'#file/'+encodeURIComponent(at.project)+'/'+encodeURIComponent(p)):undefined,openTask:away(t=>'#board/task/'+encodeURIComponent(t))})});
}
addEventListener('hashchange',()=>{const to=read();if(to&&at&&same(to,at)){at=to;if(host)host.send('params',to.params)}else location.reload()});
start();
})();
