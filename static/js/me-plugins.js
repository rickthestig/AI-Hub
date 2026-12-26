/* The screens of plugins on a person's own page (hub 1.310.0; static/me.html, docs/plugins.md): those they may open, by project. Each leads to static/plugin.html.
   Hidden while there is none. Uses me.js's helpers and pluginHostLine of static/js/plugin-host.js. */
'use strict';
(()=>{
const ID=/^[a-z0-9][a-z0-9-]{0,31}$/,MOST=40;
async function show(){
  const groups=[],ask=async(project,name)=>{
    const r=await api('me_plugin_screens',project?{project_id:project}:{}),rows=(r.screens||[]).filter(s=>ID.test(s.plugin)&&ID.test(s.key)&&(s.where==='project')===!!project);
    if(rows.length)groups.push([name,project,rows]);
    return r.any!==false;   // any, when the hub says it: whether a plugin has screens for projects at all
  };
  try{
    const more=await ask('','For the whole hub');   // an older hub, or plugins off: nothing more is asked
    const list=(more?await api('list_projects'):[]).filter(p=>!p.archived).slice(0,MOST);
    for(const p of list)await ask(p.id,p.name);
  }catch(e){}
  $('me-plugins-panel').hidden=!groups.length;
  $('me-plugins').replaceChildren(...groups.flatMap(([name,project,rows])=>[el('h3',name),...rows.map(s=>{
    const title=pluginHostLine(s.title,60)||s.key,by='From the plugin '+(pluginHostLine(s.name,60)||s.plugin);
    if(s.ready===false)return row(title,by+' · an owner still has to get its files');
    const a=el('a','Open','button sm');a.href='static/plugin.html#'+s.plugin+'/'+s.key+(project?'/'+encodeURIComponent(project):'');a.target='_blank';a.rel='noopener';a.setAttribute('aria-label',`Open ${title}, ${name}`);
    return row(title,by,a);
  })]));
}
show();
})();
