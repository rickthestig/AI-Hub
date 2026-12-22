// node portal_tests/project_rename_test.js (hub_tests/project_rename_cases.py runs it)
// Hub 1.218.0 (audit Q-33; static/js/project-rename.js) against the small stand-in page: the rules the pop-up shows before anything is sent
// (the same ones the hub has), who sees the button on each kind of hub, the pop-up's fields, focus, Escape and Cancel, the hub's refusal shown
// in the pop-up with the text kept, and everything on screen that changes after Save.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const standIn=require('./stand_in_dom.js');
const src=fs.readFileSync(__dirname+'/../static/js/project-rename.js','utf8');

function page(over={}){
  const {nodes,mk,text}=standIn();
  const body=mk('body'),heading=mk('div',undefined,'project-heading'),main=mk('div',undefined,'ph-main'),meta=mk('div',undefined,'ph-meta');
  const h=mk('h2','Quartz');h.id='project-name';const d=mk('p','About rocks');d.id='project-description';
  const resume=mk('pre','');resume.id='resume';
  const pane=mk('div');pane.id='pane-settings';const danger=mk('article',undefined,'panel');danger.id='project-danger';
  main.append(h,d,meta);heading.append(main);pane.append(danger);body.append(heading,resume,pane);
  const calls=[],said=[],log=[];
  const env={document:{body,createElement:t=>mk(t),getElementById:id=>nodes[id]||null,querySelector:s=>body.querySelector(s)},
    $:id=>nodes[id]||null,el:(t,x,c)=>mk(t,x,c),
    current:{id:'quartz-1a2b3c',name:'Quartz',description:'About rocks',revision:3,selected_revision:3},
    projects:[{id:'quartz-1a2b3c',name:'Quartz',description:'About rocks'},{id:'basalt-9f8e7d',name:'Basalt',description:''},{id:'old-000000',name:'Shale',archived:true}],
    who:{hub_account:true,mode:'single',ops:null},members:[],
    portalWho:async()=>env.who,
    portalMay:(op,w)=>{if(!w||w.hub_account)return true;if(w.role==='owner'||w.ops==null)return true;return w.ops.includes(op)},
    api:async(op,args)=>{calls.push([op,args]);if(op==='project_members')return {members:env.members};if(env.fail)throw env.fail;
      const p={...env.current,...args,id:args.project_id,changed:Object.keys(args).filter(k=>k!=='project_id')};delete p.project_id;return p},
    notice:(t,bad)=>said.push([t,!!bad]),openDialog:x=>{x.open=true;log.push('open')},shut:x=>{x.open=false;log.push('shut')},
    withBusy:async(b,fn)=>{b.disabled=true;try{return await fn()}finally{b.disabled=false}},
    resumeText:()=>'Continue project "'+env.current.name+'"',polishTitle:()=>{log.push('title:'+env.current.name)},
    renderProjects:()=>{log.push('list:'+env.projects.map(p=>p.name).join(','))},refresh:async()=>{log.push('refresh')},
    renderDetail:()=>{log.push('detail')},fxp:{render:()=>log.push('crumb')},Promise,setTimeout,...over};
  env.window=env;
  vm.createContext(env);vm.runInContext(src,env);
  return {env,nodes,text,calls,said,log,body,run:code=>vm.runInContext(code,env)};
}
const tick=()=>new Promise(r=>setTimeout(r,0));
// values made inside the page's own context have its Array and Object, so compare what they hold
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);

(async()=>{
/* ---- 1. The rules, before anything is sent ---- */
{
  const {env,run}=page();const cur={id:'p1',name:'Quartz',description:'About rocks'};env.cur=cur;env.others=env.projects;
  const check=(n,d)=>{env.n=n;env.d=d;return run('prCheck(n,d,cur,others)')};
  let got=check('Quartz','About rocks');assert.equal(got.ok,true);same(got.changed,[],'the same text changes nothing');
  got=check('  Granite ','About rocks');same({...got.args},{name:'Granite'},'only what changed is sent, spaces at the ends dropped');
  got=check('Quartz','New words');same({...got.args},{description:'New words'});
  got=check('Granite','');same(got.changed,['name','description'],'an emptied description is a change');
  for(const empty of ['','   ',null,undefined]){got=check(empty,'x');assert.equal(got.ok,false);assert.equal(got.errors.name,'Give the project a name.')}
  assert.equal(check('x'.repeat(120),'').ok,true,'120 characters is the limit, as on the hub');
  got=check('x'.repeat(121),'');assert.equal(got.ok,false);assert.match(got.errors.name,/at most 120 characters\. This one has 121\./);
  assert.equal(check('😀'.repeat(120),'').ok,true,'characters are counted as the hub counts them, not as UTF-16 units');
  assert.equal(check('Quartz','d'.repeat(10000)).ok,true);
  got=check('Quartz','d'.repeat(10001));assert.equal(got.ok,false);assert.match(got.errors.description,/at most 10,000 characters/);
  // Another project's name is allowed, and said; the project's own name, an archived project's and a name in other letters' case of its own are not flagged.
  assert.match(check('basalt','').hint,/Another project already has this name\. That is allowed/);
  assert.equal(check('  BASALT  ','').ok,true);
  assert.equal(check('Shale','').hint,'');assert.equal(check('QUARTZ','').hint,'');assert.equal(check('Granite','').hint,'');
}
/* ---- 2. Who sees the button ---- */
{
  const {env,run}=page();
  const may=(w,m)=>{env.w=w;env.m=m;return run('prMay(w,m)')};
  assert.equal(may({hub_account:true}),true,'the hub\'s own account, on either kind of hub');
  assert.equal(may({role:'owner',user:'u1',ops:null}),true,'a co-owner');
  const sec={role:'security',user:'u2',ops:['people_list']};
  assert.equal(may(sec),false);assert.equal(may(sec,[{user:'u2',effective:'member'}]),false,'a member of the project is not enough');
  assert.equal(may(sec,[{user:'u9',effective:'maintainer'}]),false);
  assert.equal(may(sec,[{user:'u2',effective:'maintainer'}]),true,'a maintainer of the project');
  assert.equal(may(sec,[{user:'u2',effective:'maintainer',disabled:true}]),false);
  assert.equal(may({role:'auditor',user:'u3',ops:['project_rename']}),true,'a role the hub lists it for');
}
/* ---- 3. The buttons: by the heading and in the Settings tab, hidden until the hub says who this is ---- */
{
  const {env,nodes,log}=page();
  const edit=nodes['project-edit'],again=nodes['settings-project-edit'],panel=nodes['project-rename-panel'];
  assert.ok(edit&&again&&panel,'both buttons and the Settings panel are placed at load');
  assert.equal(edit.textContent,'Edit name and description');assert.equal(edit.type,'button');
  assert.equal(edit.parentNode.className,'ph-meta','by the heading, not among Archive and Delete');
  assert.equal(panel.nextSibling.id,'project-danger','above Archive or delete in the Settings tab');
  same([edit.hidden,again.hidden,panel.hidden],[true,true,true]);
  env.renderDetail();await tick();await tick();
  assert.ok(log.includes('detail'),'the page is still drawn by its own code');
  same([edit.hidden,again.hidden,panel.hidden],[false,false,false]);
  // A narrower admin who is not in the project: hidden. Once they are its maintainer: shown.
  env.who={hub_account:false,role:'security',user:'u2',mode:'multi',ops:['people_list']};
  env.renderDetail();await tick();await tick();await tick();
  same([edit.hidden,panel.hidden],[true,true]);
  env.members=[{user:'u2',effective:'maintainer'}];
  env.renderDetail();await tick();await tick();await tick();
  same([edit.hidden,panel.hidden],[false,false]);
  env.current=null;env.renderDetail();await tick();
  assert.equal(edit.hidden,true,'no project open, no button');
}
/* ---- 4. The pop-up: fields, focus, what is wrong said under the field, Save, Cancel and Escape ---- */
{
  const {env,nodes,calls,said,log,run,text}=page();
  nodes['project-edit'].onclick();
  const b=run('prBox');
  assert.equal(b.d.tag,'dialog');assert.equal(b.d.open,true);assert.equal(b.d.attrs['aria-labelledby'],'pr-title');
  assert.equal(nodes['pr-title'].textContent,'Edit name and description');
  assert.equal(b.name.input.value,'Quartz');assert.equal(b.desc.input.value,'About rocks');
  assert.equal(b.name.input.maxLength,120);assert.equal(b.desc.input.maxLength,10000);
  assert.equal(b.name.input.focused,true,'the name has focus when the pop-up opens');
  assert.equal(b.name.wrap.tag,'label');assert.equal(b.name.wrap.textContent,'Name');assert.ok(b.name.wrap.children.includes(b.name.input),'each field sits in its label');
  assert.equal(b.name.input.attrs['aria-describedby'],'pr-name-msg');
  assert.equal(b.idText.textContent,'quartz-1a2b3c');assert.match(text(b.d),/keeps its id.*Folders on your computers.*keep the old name/s);
  same([b.cancel.textContent,b.save.textContent,b.cancel.type,b.save.type],['Cancel','Save','button','submit']);
  assert.equal(b.problem.attrs.role,'alert');assert.equal(b.name.msg.hidden,true);
  // An emptied name is not scolded while it is typed in; Save says it, under the field, and sends nothing.
  b.name.input.value='';b.name.input.oninput();
  assert.equal(b.name.msg.hidden,true);
  let ev={prevented:0,preventDefault(){this.prevented++}};
  assert.equal(await b.form.onsubmit(ev),false);
  assert.equal(ev.prevented,1);assert.equal(calls.length,0,'nothing is sent while a rule is broken');
  assert.equal(b.name.msg.textContent,'Give the project a name.');assert.equal(b.name.msg.hidden,false);assert.equal(b.name.input.attrs['aria-invalid'],'true');
  assert.equal(b.d.open,true);assert.equal(b.save.disabled,false);
  // Typing clears the message; a name another project has is said, and allowed.
  b.name.input.value='Basalt';b.name.input.oninput();
  assert.equal(b.name.msg.hidden,true);assert.equal(b.name.input.attrs['aria-invalid'],undefined);
  assert.equal(b.hint.hidden,false);assert.match(b.hint.textContent,/Another project already has this name/);
  // The hub says no: shown in the pop-up, which stays open with the text as typed.
  env.fail=new Error('Basalt already exists: pick another name');
  assert.equal(await b.form.onsubmit(ev),false);
  same(calls[0],['project_rename',{project_id:'quartz-1a2b3c',name:'Basalt'}]);
  assert.equal(b.problem.hidden,false);assert.equal(b.problem.textContent,'Not saved. Basalt already exists: pick another name');
  assert.equal(b.d.open,true);assert.equal(b.name.input.value,'Basalt');assert.equal(env.current.name,'Quartz');assert.equal(said.length,0);
  // The hub could not be reached: said so, and Save again is offered.
  env.fail=Object.assign(new TypeError('Could not reach the hub. Check your connection, then try again.'),{unreachable:true});
  await b.form.onsubmit(ev);
  assert.match(b.problem.textContent,/^Not saved yet\. Could not reach the hub\..*What you typed is kept: press Save again\.$/);
  // Typing again takes the refusal away; then it saves.
  env.fail=null;b.name.input.value='Granite';b.name.input.oninput();assert.equal(b.problem.hidden,true);
  b.desc.input.value='Hard rocks';b.desc.input.oninput();
  log.length=0;
  assert.equal(await b.form.onsubmit(ev),true);await tick();
  same(calls[calls.length-1],['project_rename',{project_id:'quartz-1a2b3c',name:'Granite',description:'Hard rocks'}]);
  assert.equal(b.d.open,false);
  assert.equal(nodes['project-name'].textContent,'Granite');assert.equal(nodes['project-description'].textContent,'Hard rocks');
  assert.equal(nodes['resume'].textContent,'Continue project "Granite"','the resume prompt names the project');
  assert.equal(env.current.name,'Granite');assert.equal(env.projects[0].name,'Granite');assert.equal(env.projects[1].name,'Basalt');
  assert.ok(log.includes('title:Granite'),'the tab title');assert.ok(log.includes('list:Granite,Basalt,Shale'),'the list of projects');
  assert.ok(log.includes('crumb'),'the file explorer\'s first crumb');assert.ok(log.includes('refresh'));
  same(said[said.length-1],['Renamed Quartz to Granite. The description changed too.',false]);
  // Open again: the fields hold what is saved now; only the description changes this time.
  nodes['settings-project-edit'].onclick();
  assert.equal(b.name.input.value,'Granite');assert.equal(b.problem.hidden,true);assert.equal(b.name.msg.hidden,true);
  b.desc.input.value='';
  await b.form.onsubmit(ev);
  same(calls[calls.length-1],['project_rename',{project_id:'quartz-1a2b3c',description:''}]);
  same(said[said.length-1],['Description saved.',false]);
  // Nothing changed: no call, the pop-up closes.
  nodes['project-edit'].onclick();const n=calls.length;
  await b.form.onsubmit(ev);
  assert.equal(calls.length,n);assert.equal(b.d.open,false);same(said[said.length-1],['Nothing changed.',false]);
  // Cancel and Escape close it and send nothing; Escape is ours to handle so the pop-up closes the way the others do.
  nodes['project-edit'].onclick();b.name.input.value='Thrown away';b.cancel.onclick();
  assert.equal(b.d.open,false);assert.equal(calls.length,n);
  nodes['project-edit'].onclick();assert.equal(b.name.input.value,'Granite','what was typed and cancelled is gone');
  ev={prevented:0,preventDefault(){this.prevented++}};b.d.oncancel(ev);
  assert.equal(ev.prevented,1);assert.equal(b.d.open,false);assert.equal(calls.length,n);
}
/* ---- 5. A page without the heading (another page that loads the script) does nothing and throws nothing ---- */
{
  const {nodes,mk}=standIn();const body=mk('body');
  const env={document:{body,createElement:t=>mk(t),getElementById:id=>nodes[id]||null,querySelector:()=>null},$:id=>nodes[id]||null,el:(t,x,c)=>mk(t,x,c),Promise,setTimeout};
  env.window=env;vm.createContext(env);vm.runInContext(src,env);
  assert.equal(body.children.length,0);
}
console.log('project_rename_test: ok');
})().catch(e=>{console.error(e);process.exit(1)});
