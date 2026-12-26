// node portal_tests/look_five_test.js (hub_tests/look_five_cases.py runs it)
// Faults seen on the live hub 1.268.0: a computer's Details open on their title and not on a choice that saves at once, choices under Thinking that are not saved
// yet outlive "Look again" and "Show", and the grouping of How work went stays where it is when it is changed. So do the rules for where work goes and Board settings;
// Add keeps "Look at the plan first", and a computer's Details keep the focus when "This computer is" is saved.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),between=(s,a,b)=>{const i=s.indexOf(a);assert(i>=0,a);return s.slice(i,s.indexOf(b,i))};
/* How often an element left the page: a browser takes the focus from it each time. */
function leaves(n){let up=n.parentNode,count=0;Object.defineProperty(n,'parentNode',{configurable:true,get:()=>up,set:v=>{up=v;if(!v)count++}});return ()=>count}
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
(async()=>{
  { // Details of a computer: the title has the focus, also when they are opened from an alert, and the focus goes back to the button
    const p=env([],{ids:{gear:'button'},pre:`function openDialog(d){d.open=true;document.activeElement=d.querySelector('select')}`});
    p.run(between(read('js/settings-page.js'),'const popups={};','function popupClose(')+between(read('js/connections.js'),'const connDetails=','function connRedraw('));
    p.run(`connDetails.set('k1',{title:'laptop',node:el('select')})`);const gear=p.nodes.gear;gear.isConnected=true;gear.focus=()=>{p.document.activeElement=gear};
    for(const from of ['document.getElementById("gear")','undefined']){
      p.run(`connShow('k1',${from})`);const at=p.document.activeElement;assert(at===p.nodes['popup-computer-title'],'the title');assert.equal(at.textContent,'laptop');assert.equal(at.tabIndex,-1);
      if(from!=='undefined'){p.nodes['popup-computer'].close();assert(p.document.activeElement===gear)}
    }
    // "This computer is" is saved: the Details are drawn anew and the focus stays on that choice; from anything else in them it goes to the title, from outside nowhere
    p.run('window=globalThis');p.load('js/computer-use.js');p.run(between(read('js/connections.js'),'function connRedraw(','function olderVersion('));
    p.run(`var uses='on',draw=()=>{const n=el('div'),b=el('button','Unbind');b.id='unbind';n.append(b,computerUse.field({id:'pc',name:'laptop',uses},async()=>{draw();connRedraw()}));connDetails.set('k1',{title:'laptop',node:n})};auto=(op,a)=>{uses=a.uses;return {}};draw();connShow('k1')`);
    const body=p.nodes['popup-computer-body'],use=()=>p.walk(body).find(n=>n.tag==='select'),was=use();was.focus();was.value='sleeps';was.onchange();await settle();
    assert(use()!==was,'drawn anew');assert.equal(use().value,'sleeps');assert(p.document.activeElement===use(),'the focus is on the choice');
    p.nodes.unbind.focus();p.run('draw();connRedraw()');assert(p.document.activeElement===p.nodes['popup-computer-title']);p.document.activeElement=p.document.body;p.run('draw();connRedraw()');assert(p.document.activeElement===p.document.body);
  }
  { // Thinking, a panel of its own since 1.269.0: what is not saved yet stays, what is saved or untouched is read anew
    const p=env(['js/thinking.js','js/setup-discovery.js'],{ids:{'settings-pane-general':'div'},pre:`function portalMay(op){return ['setup_discovery','thinking_get','thinking_rules_set'].includes(op)}
      function settingsPanel(tab,id,title,about){const n=el('article');n.id=id;n.append(el('h3',title),el('p',about));document.getElementById('settings-pane-'+tab).append(n);return n}
      var level='',V={checklist:[],roles:[],machines:[],complete:true,note:'',took_ms:1,look:true,fixture:null,fixtures:[{id:'no_ai',title:'No AI',about:''}]};
      auto=(op,a)=>{if(op==='setup_discovery')return {...V,fixture:a.fixture?V.fixtures[0]:null};if(op==='thinking_rules_set')level=a.levels.small;
        if(/^thinking/.test(op))return {kinds:[{id:'small',title:'Small tasks',level},{id:'fix',title:'Fixes',level:''}],step_up:false,steps:[],agents:[],where:[],can:true,needs:'x'}}`});
    p.run('setupDiscoveryBuild();thinkBuild()');const pane=p.nodes['settings-pane-general'];assert.deepEqual(pane.children.map(n=>n.id),['settings-setup-discovery','settings-thinking'],'right after Setup and routing');
    const panel=p.nodes['settings-thinking'],box=()=>p.nodes['thinking-rules'],small=()=>p.walk(box()).find(n=>n.tag==='select'),up=()=>p.walk(box()).find(n=>n.type==='checkbox');assert.equal(panel.children[0].textContent,'Thinking');assert.equal(panel.hidden,true,'nobody sees it before it is known who you are');
    // the tab General is opened again (settings-page.js), and Look again and Show of the panel above, which now have nothing to do with it
    const again=async()=>{p.run('setupDiscoveryLoad();thinkLoad()');await settle();p.button('settings-setup-discovery','Look again').onclick();await settle()};
    await again();assert.equal(panel.hidden,false);const pick=p.nodes['setup-discovery-source'];assert.doesNotMatch(p.flat('settings-setup-discovery'),/[Tt]hink/,'Setup and routing no longer holds it');
    let was=small();await again();assert(small()!==was,'nothing chosen: read anew');
    small().value='low';was=small();await again();assert(small()===was);assert.equal(small().value,'low');
    pick.value='no_ai';pick.onchange();await settle();assert(small()===was,'a sample setup above changes nothing here');pick.value='';pick.onchange();await settle();assert.equal(small().value,'low');
    p.button(box(),'Save').onclick();await settle();assert.equal(p.run('level'),'low');p.run(`level='high'`);await again();assert.equal(small().value,'high','saved: read anew');
    up().checked=true;await again();assert.equal(up().checked,true);small().value='medium';small().value='high';up().checked=false;was=small();await again();assert(small()!==was,'put back as it was: read anew');
    // An answer that was on its way when something was picked, or when a Save went through, comes too late.
    p.run(`var real=auto,late=1;auto=(op,a)=>op==='thinking_get'&&late?undefined:real(op,a)`);p.run('thinkLoad()');await settle();small().value='low';was=small();p.run(`held.thinking_get[0].y(real('thinking_get'))`);await settle();assert(small()===was);assert.equal(small().value,'low');
    small().value='high';p.run('thinkLoad()');await settle();const old=p.run(`real('thinking_get')`);small().value='medium';p.button(box(),'Save').onclick();await settle();assert.equal(p.run('level'),'medium');p.run('held.thinking_get[1]').y(old);await settle();assert.equal(small().value,'medium');
    // It cannot be read now: said there. Somebody who may not read it has no such panel at all, whenever that becomes known.
    p.run(`auto=(op,a)=>{if(op==='thinking_get')throw Error('no connection');return real(op,a)}`);p.run('thinkLoad()');await settle();assert.match(p.flat(panel),/Could not read how hard agents think: no connection/);p.run('auto=real;thinkLoad()');await settle();assert.equal(small().value,'medium');
    p.run('var may=portalMay;portalMay=op=>op!=="thinking_get"&&may(op)');p.run('thinkLoad()');await settle();assert.equal(panel.hidden,true);panel.remove();delete p.nodes['settings-thinking'];p.run('thinkBuild();thinkLoad()');await settle();assert.deepEqual(pane.children.map(n=>n.id),['settings-setup-discovery']);
    // Setup and routing says what it is: looking is free of consequences, and one thing can be set there.
    const about=p.flat('settings-setup-discovery');assert.match(about,/Looking here sends and tests nothing\. The rules for where work goes are set here too\./);assert.doesNotMatch(about,/Read-only|changed here|think/);
  }
  { // Rules for where work goes: the same
    const p=env(['js/setup-discovery.js'],{ids:{'settings-pane-general':'div'},pre:`function portalMay(op){return ['setup_discovery','setup_route_rules','setup_route_rules_set'].includes(op)}var fmtMoney=n=>'$'+n;setTimeout=f=>{Promise.resolve().then(f)};
      function settingsPanel(tab,id,title,about){const n=el('article');n.id=id;document.getElementById('settings-pane-'+tab).append(n);return n}
      var hub={data:'anywhere',computers:[],roles:{},caps:{}},V={checklist:[],roles:[{id:'simple',title:'Small tasks',winner:{id:'a',label:'Codex',destination:'cloud'},fallbacks:[{id:'b',label:'Ollama',destination:'local'}]}],machines:[{id:'pc',label:'laptop'}],complete:true,note:'',took_ms:1,look:true,fixture:null,fixtures:[{id:'no_ai',title:'No AI',about:''}]};
      auto=(op,a)=>{if(op==='setup_discovery')return {...V,fixture:a.fixture?V.fixtures[0]:null};if(op==='setup_route_rules_set'){hub=a.reset?{data:'',computers:[],roles:{},caps:{}}:{data:a.data,computers:a.computers,roles:a.roles,caps:a.caps};return {}}
        if(op==='setup_route_rules')return {hub,effective:{data_text:'may go anywhere',computers:[],caps:{}},roles:[{id:'simple',title:'Small tasks'}],caps:[{id:'requests_day',title:'requests a day'}],today:{}};return {}}`});
    const box=()=>p.nodes['setup-discovery-body'].children.find(n=>n.id==='setup-discovery-rules'),named=x=>p.walk(box()).find(n=>n.attrs['aria-label']===x),again=async()=>{p.button('settings-setup-discovery','Look again').onclick();await settle()};
    await p.run('setupDiscoveryLoad()');await settle();const pick=p.nodes['setup-discovery-source'];let was=box();
    p.button(box(),'Change the rules').onclick();await again();assert(box()!==was,'nothing changed: read anew');
    const ways={data:()=>{named('Where data may go').value='no_cloud'},computer:()=>{p.walk(box()).find(n=>n.type==='checkbox').checked=true},cap:()=>{named('requests a day').value='5'},preferred:()=>{named('Small tasks: preferred routes, in order picked').children[1].selected=true}};
    for(const [k,change] of Object.entries(ways)){p.button(box(),'Change the rules').onclick();change();was=box();await again();assert(box()===was,k+' stays');p.run('setupDiscoveryRules._unsaved=null');await again();assert(box()!==was)}
    p.button(box(),'Change the rules').onclick();ways.data();ways.cap();await again();const form=named('Where data may go').parentNode.parentNode;assert.equal(form.hidden,false,'and it stays open');assert.equal(named('requests a day').value,'5');
    pick.value='no_ai';pick.onchange();await settle();assert(!box(),'a sample setup has none');pick.value='';pick.onchange();await settle();assert.equal(named('Where data may go').value,'no_cloud');
    was=box();p.walk(box()).filter(n=>n.type==='number').forEach(n=>{n.checkValidity=()=>true});p.button(box(),'Save the rules').onclick();await settle();assert.equal(p.run('hub.data'),'no_cloud');assert.equal(p.run('hub.caps.requests_day'),5);assert(box()!==was,'saved: read anew');
    named('requests a day').value='9';p.button(box(),"Remove the hub's rules").onclick();await settle();assert.equal(p.run('hub.data'),'');assert.equal(+named('requests a day').value,0,'removed: read anew');
  }
  const board=async(files=[])=>{   // the real board.js on a stand-in page
    const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});p.env.URLSearchParams=URLSearchParams;p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}};function portalMay(){return true}');
    p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;for(const f of ['board','prefs',...files])p.load('js/'+f+'.js');
    p.run(`{const f=bSelect;bSelect=(o,v,m)=>{const s=f(o,v,m);if(!m)s.value=String(v??'');Object.defineProperty(s,'options',{get(){return s.children}});return s}}projects=[{id:'p1',name:'Jobsite'},{id:'p2',name:'Shop'}]`);return p};
  { // Add to the board: "Look at the plan first" comes back with the rest, is kept alone too, and Start fresh takes it away
    const p=await board(['board-plan']);p.run('boardSettingsState={};boardAgentsState={}');const add=()=>p.nodes['board-add-dialog'],label=()=>p.walk(add()).find(n=>n.tag==='label'&&/Look at the plan first/.test(p.flat(n))),tick=()=>p.walk(label()).find(n=>n.type==='checkbox');
    const press=on=>{tick().checked=on;p.fire(label(),'input')},close=()=>p.button(add(),'Cancel').onclick();
    p.run('boardAdd()');assert.equal(tick().checked,false);press(true);close();p.run('boardAdd()');assert.equal(tick().checked,true);assert.match(p.flat(add()),/What you typed before is back\./);
    close();p.run('boardAdd()');assert.equal(tick().checked,true,'and once more');p.button(add(),'Start fresh').onclick();assert.equal(tick().checked,false);close();p.run('boardAdd()');assert.equal(tick().checked,false);
    press(true);press(false);close();p.run('boardAdd()');assert.doesNotMatch(p.flat(add()),/is back/,'taken off again: nothing to bring back');
  }
  { // Board settings: a choice not saved yet outlives "Skip review there" and a second look; what is saved or untouched is read anew
    const p=await board(['circles']),root=p.document.createElement('div');root.id='board-settings';root.append(p.document.createElement('div'));p.main.append(root);
    p.run(`{const f=circleSetting;circleSetting=v=>{const s=f(v);s.value=v;return s}}var state={running:true,choices:{review:['always','never'],circles:['ask','tell','off'],backend:['none']},review:'always',circles:'ask',ranges:{parallel:[1,9]},parallel:2,presets:[]},skip=[];
      auto=(op,a)=>{if(op==='board_settings')return JSON.parse(JSON.stringify(state));if(op==='board_settings_set'){Object.assign(state,a);return {}}if(op==='board_skip_projects')return {projects:skip.map(project=>({project}))};
        if(op==='board_skip_project_set'){skip=skip.filter(x=>x!==a.project_id).concat(a.skip?[a.project_id]:[]);return {}}return {}}`);
    const look=async()=>{await p.run('boardSettings()');await settle()},field=w=>{const l=p.walk(root).find(n=>n.tag==='label'&&p.flat(n).startsWith(w));return p.walk(l).find(n=>['select','input'].includes(n.tag))},circles=()=>field('When an agent goes in circles'),skipped=()=>p.flat(p.walk(root).find(n=>n.className==='board-skip-projects'));
    await look();let was=circles();assert.equal(was.value,'ask');await look();assert(circles()!==was,'nothing changed: read anew');
    circles().value='tell';was=circles();field('Add a project').value='p2';p.button(root,'Skip review there').onclick();await settle();assert.match(skipped(),/Shop.*Review it again/);assert(circles()===was);assert.equal(was.value,'tell');
    p.button(root,'Review it again').onclick();await settle();assert.match(skipped(),/None: every project follows/);assert(circles()===was);await look();assert(circles()===was,'a second look, as when the tab is opened again');
    p.button(root,'Save settings').onclick();await settle();assert.equal(p.run('state.circles'),'tell');assert(circles()!==was,'saved: read anew');assert.equal(circles().value,'tell');
    was=circles();field('Add a project').value='p1';await look();assert(circles()!==was,'a project only picked there is no setting');
  }
  { // How work went: the grouping has a name, keeps its place, and the last choice counts
    const src=read('js/board.js'),p=env([],{ids:{out:'div'},pre:between(src,'function bSelect(','function bCheck(')+between(src,'function wlRetry(','\n}\n')+'\n}\n'});
    const by=/by=(bSelect\(\[\['model'.*?\],'model'\))/s.exec(src)[1];
    p.run(`var f={days:{value:'7'}},perf=document.getElementById('out'),by=${by},shown=el('div');${between(src,"by.setAttribute('aria-label'",'\n')}\n${between(src,'async function drawPerf(){','by.onchange=run(drawPerf);')}\nby.onchange=run(drawPerf);`);
    const sel=p.run('by'),out=p.nodes.out,answer=(key,n)=>({by:sel.value,groups:[{key,tasks:n,first_pass_rate:null}],note:'A note.'}),held=()=>p.run('held.work_log_performance');
    assert.equal(sel.getAttribute('aria-label'),'Group by');p.run('drawPerf()');held()[0].y(answer('opus',3));await settle();assert.match(p.flat(out),/How work went.*opus/);
    const left=leaves(sel);sel.value='agent';sel.onchange();sel.value='computer';sel.onchange();held()[2].y(answer('desk',1));await settle();held()[1].y(answer('codex',2));await settle();
    assert.match(p.flat(out),/desk/);assert.doesNotMatch(p.flat(out),/codex|opus/);assert.equal(left(),0,'it stays in its place');
    sel.value='type';sel.onchange();held()[3].n(Error('no connection'));await settle();assert.match(p.flat(out),/could not load: no connection/);assert.equal(left(),0);
    p.button(out,'Retry').onclick();held()[4].y(answer('fix',4));await settle();assert.match(p.flat(out),/fix/);assert.doesNotMatch(p.flat(out),/could not load/);assert.equal(left(),0);
  }
  done=true;console.log('look five: ok');
})().catch(e=>{console.error(e);process.exit(1)});
