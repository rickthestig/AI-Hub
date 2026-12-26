/* Settings, Plugins: what belongs to a plugin with screens (hub 1.310.0, docs/plugins.md; the page itself is static/js/plugins.js, the screens are plugin-host.js).
   What its screens may do in plain words, where they work and who opens them, the sites an owner allows, the files of others it needs (its parts), how much it
   keeps, an update from a file and a copy of what it kept. Every top-level name starts with pluginApp. */
const pluginAppList=l=>l.length<2?l.join(''):l.slice(0,-1).join(', ')+' and '+l[l.length-1];
function pluginAppHub(p){return p.app.screens.filter(s=>s.where==='hub')}
function pluginAppInProjects(p){return p.app.screens.some(s=>s.where!=='hub')||!!(p.app.opens||[]).length}
/* Before it is installed: its screens and what follows from them (Check). */
function pluginAppWords(a){
  const say=t=>el('p',t,'small-note'),out=[],f=a.files||{},names=l=>pluginAppList(l.map(x=>x.name));
  out.push(say('Screens: '+pluginAppList(a.screens.map(s=>`${s.title} (${s.where==='hub'?'a page of its own':'on a project\'s page'})`))+'. They run in a locked frame: they cannot see your sign-in, other projects or anything of the hub but what you approve.'));
  if((f.read||[]).length||(f.write||[]).length)out.push(say([f.read&&f.read.length?'Reads these project files: '+f.read.join(', '):'',f.write&&f.write.length?'saves these: '+f.write.join(', '):''].filter(Boolean).join('; ')+'.'));
  const data=a.data||[],can=k=>data.filter(d=>d.agents===k);
  if(data.length)out.push(say('Keeps its own data on this hub: '+names(data)+'.'+(can('read').length?' Agents may read '+names(can('read'))+'.':'')+(can('write').length?' Agents may read and change '+names(can('write'))+'.':'')));
  if(a.board)out.push(say('Asks for work on the board. You see each request whole and press Send, or it is not sent.'));
  for(const s of a.sites||[])out.push(say(`${s.optional?'May talk to':'Talks to'} ${s.host}: ${s.why}. The screen can send what it can read here to that site.${s.optional?' It is off until you tick it.':''}`));
  if((a.parts||[]).length)out.push(say('Needs files made by others, which the hub gets when you turn it on: '+pluginAppList(a.parts.map(x=>`${x.name} (${x.license}, from ${x.host||pluginAppHost(x.url)})`))+'.'));
  return out;
}
function pluginAppHost(url){try{return new URL(url).hostname}catch(e){return 'an unnamed site'}}
/* The short facts on its row. */
function pluginAppFacts(p,r){
  const at=p.settings.app_projects,n=p.app.screens.length;
  return [countNoun(n,'screen'),...(p.state==='on'&&pluginAppInProjects(p)?[at==='all'?'in every project':at&&at.length?'in '+countNoun(at.length,'project'):'in no project yet (Settings)']:[]),...(p.app.items_kept?['keeps '+fmtBytes(p.app.bytes_kept)]:[])];
}
function pluginAppOpen(p){
  return p.app.ready?pluginAppHub(p).map(s=>{
    const a=el('a',pluginAppHub(p).length>1?'Open '+s.title:'Open','button sm');a.href='static/plugin.html#'+encodeURIComponent(p.id)+'/'+encodeURIComponent(s.key);a.target='_blank';a.rel='noopener';a.setAttribute('aria-label',`Open ${s.title}, ${p.name}`);return a;
  }):[];
}
/* Where it works, who opens it, the sites and the room for its data: {nodes, read() -> what plugin_settings_set takes}. */
function pluginAppFields(p,r){
  const s=p.settings,c=r.choices,many=r.mode==='multi',first=p.state!=='on'&&!p.approved.length,nodes=[];
  let where=null,who=null;
  if(pluginAppInProjects(p)){
    const now=first?(many?[]:'all'):s.app_projects||[];
    where=pluginsChecks('plugins-app-projects-'+p.id,[['all','Every project, now and later']].concat(c.projects.map(x=>[x.id,x.name])),now==='all'?['all']:now);
    nodes.push(el('p','Where its screens work:','small-note'),where);
  }
  if(many){
    const now=s.app_for||'everyone';
    who=pluginsChecks('plugins-app-for-'+p.id,[['everyone','Everyone']].concat(c.groups.map(g=>[g.id,g.name])),now==='everyone'?['everyone']:now);
    nodes.push(el('p','Who may open them, in the projects they are a member of (owners always may):','small-note'),who);
  }
  const extra=(p.app.sites||[]).filter(x=>x.optional),sites=extra.map(x=>{
    const t=pluginsTick('plugins-app-site-'+p.id+'-'+x.host,`Let it talk to ${x.host}`,(s.sites||[]).includes(x.host));
    nodes.push(t,el('p',`${x.why.replace(/\.$/,'')}. While this is on, the screen can send what it can read here to ${x.host}.`,'muted small-note'));return [x.host,t];
  });
  const mb=document.createElement('input');mb.type='number';mb.min='1';mb.max='500';mb.id='plugins-app-mb-'+p.id;mb.value=String(s.data_mb||50);
  if((p.app.data||[]).length&&!first)nodes.push(settingsField(`The most it may keep, in MB (now ${p.app.items_kept?fmtBytes(p.app.bytes_kept)+' in '+countNoun(p.app.items_kept,'item'):'nothing'})`,mb));
  return {nodes,read(){
    const out={},all=(box,word)=>{const g=pluginsPicked(box);return g.includes(word)?word:g};
    if(where)out.app_projects=all(where,'all');
    if(who)out.app_for=all(who,'everyone');
    if(sites.length)out.sites=sites.filter(([,t])=>t.querySelector('input').checked).map(([h])=>h);
    if((p.app.data||[]).length&&!first)out.data_mb=Math.min(500,Math.max(1,Math.round(Number(mb.value))||50));
    return out;
  }};
}
async function pluginAppGet(p){
  notice(`Getting the files ${p.name} needs. This can take a minute.`);
  try{await pluginsSave('plugin_parts_get',{id:p.id},`${p.name} has all its files.`)}
  catch(e){await pluginsLoad();throw Error(`${String(e.message).replace(/\.$/,'')}. ${p.name} is on, but its screens wait for these files. Try again, or add them by hand in its Settings.`)}
}
/* Under its settings: its parts, an update from a file, a copy of what it kept. */
function pluginAppMore(p,r){
  const out=[],a=p.app,button=(t,f,cls)=>{const b=el('button',t,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=busyHandler(b,f);return b};
  if(a&&(a.parts||[]).length){
    const box=el('div',undefined,'plugin-parts');
    for(const x of a.parts){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
      head.append(el('strong',x.name),' ',x.ready?pill('There','success'):pill('Missing','warn'));
      info.append(head,el('small',['License: '+x.license,x.bytes?fmtBytes(x.bytes):'','from '+x.host].filter(Boolean).join(' · '),'muted'));
      if(!x.ready){
        const d=el('details'),file=document.createElement('input'),field=settingsField('The file as '+x.host+' has it',file);file.type='file';file.id=`plugins-part-${p.id}-${x.key}`;
        d.append(el('summary','Add the file by hand'),el('p','For a hub without internet: download it on another computer first. The hub takes it only when it is exactly the file the plugin names.','muted small-note'),field,
          button('Add this file',async()=>{
            const f=file.files&&file.files[0];if(!f){notice('Pick the file first.');return}
            await pluginsSave('plugin_part_put',{id:p.id,key:x.key,data_b64:pluginHost64(new Uint8Array(await f.arrayBuffer()))},x.name+' is there.');
          }));info.append(d);
      }
      row.append(info);box.append(row);
    }
    out.push(el('p','Files made by others that it needs:','small-note'),box);
    if(!a.ready)out.push(button('Get these files',()=>pluginAppGet(p),'primary'));
  }
  if(p.removable&&r.hub.upload){
    const d=el('details'),file=document.createElement('input');file.type='file';file.accept='.json,.zip,application/json,application/zip';file.id='plugins-update-file-'+p.id;
    d.append(el('summary','Update from a file'),settingsField('A newer plugin.json or ZIP of the same plugin',file),button('Check this version',async()=>{
      const f=file.files&&file.files[0];if(!f){notice('Pick the file first.');return}
      const args=await pluginsFile(f);if(args)await pluginsSave('plugin_update_put',{id:p.id,...args},`That version of ${p.name} waits on its row. Nothing has changed yet.`);
    }));out.push(d);
  }
  if(a&&a.items_kept)out.push(button('Download what it kept',async()=>{
    const got=await api('plugin_data_export',{id:p.id});pluginHostDownload(pluginHostName(got.name)||p.id+'.json',typeof got.json==='string'?got.json:JSON.stringify(got.json,null,1));notice('The copy is saved.');
  }));
  return out;
}
/* What Remove says beside the rest. */
function pluginAppGone(p){
  return (p.app.items_kept?` What it kept on this hub is deleted for good: ${countNoun(p.app.items_kept,'item')}, ${fmtBytes(p.app.bytes_kept)}. Download it first in its Settings if you need it.`:' It has kept nothing on this hub.')
    +' Files it saved in projects stay.';
}
