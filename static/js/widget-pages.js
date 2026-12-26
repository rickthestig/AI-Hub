/* Your own pages of widgets, and the widgets on a project's Overview (hub 1.244.0; hubstore/widget_pages.py, docs/widgets.md). widgets.js calls
   AIHubWidgetPages(kit) once and draws, arranges and builds the widgets; this script has everything around them:

   - Tabs over Home (over the widgets of a person's own page): Home, then your pages. They show once there is a page; until then the only sign is
     New page in Home's New menu (beside Customize on a person's own page). A page has an address of its own, #page/<id> (static/js/route.js), and Jump to lists it.
   - New page: a ready-made one (one about a project asks which) or an empty one, with a name and an icon.
   - Page options: rename, copy, order, on a hub for more than one person sharing (owners), and remove with Undo.
   - Only the page that is open is drawn and read. Home keeps still while another page is open (home.js asks wpShowing).
   - A project's Overview has a section with one layout for all projects; its widgets may say "This project". It is one quiet line until used.
   Everything people wrote is set as text. Its globals are window.AIHubWidgetPages, and wpShowing, wpHash and wpGo on the portal. */
(function(){
'use strict';
const PAGE_SVG='http://www.w3.org/2000/svg';
const PAGE_ICONS={page:['A page','M5 4h14v16H5zM9 9h6M9 13h6'],chart:['A chart','M5 20V10M12 20V4M19 20v-7'],coin:['Money','M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM14.5 9.4c-.6-.8-1.5-1.2-2.5-1.2-1.5 0-2.6.8-2.6 1.9 0 2.7 5.2 1.1 5.2 3.8 0 1.1-1.1 1.9-2.6 1.9-1.1 0-2-.4-2.6-1.2M12 6.5v1.7M12 15.8v1.7'],
  board:['A board','M4 5h4v14H4zM10 5h4v9h-4zM16 5h4v6h-4z'],check:['A tick','m5 12.5 4.5 4.5L19 7.5'],alert:['A warning','M12 4 3.5 19h17zM12 10v4M12 16.4v.3'],clock:['A clock','M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 7.5V12l3 2'],
  device:['A computer','M3.5 5h17v11h-17zM2.5 19.5h19'],person:['A person','M12 4.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM5 19.5c1.2-3.6 4-5.5 7-5.5s5.8 1.9 7 5.5'],star:['A star','m12 4 2.4 5 5.4.7-4 3.8 1 5.4-4.8-2.6-4.8 2.6 1-5.4-4-3.8 5.4-.7z'],
  bolt:['A bolt','M13 3 5 13.5h6L10 21l8-10.5h-6z'],folder:['A folder','M3.5 6h6l2 2.5h9V19h-17z']};
window.AIHubWidgetPages=function(kit){
  const {h,btn,say,field,choose,frame,call,ME,NAMES}=kit,OP=ME?{save:'me_widget_page_save',tabs:'me_widget_page_tabs',remove:'me_widget_page_remove'}:{save:'widget_page_save',tabs:'widget_page_tabs',remove:'widget_page_remove'};
  const HOME=ME?'me':'projects',FIRST=ME?'Your page':'Home';
  let now='',coming='',strip=null,host=null,lastProject='';
  const made=page=>/^d_/.test(page||''),boards=()=>(kit.state()&&kit.state().boards)||[],board=id=>boards().find(b=>b.id===id)||null,onTabs=()=>boards().filter(b=>!b.off),can=()=>!!(kit.state()&&kit.state().boards);
  function mark(name){const s=document.createElementNS(PAGE_SVG,'svg'),p=document.createElementNS(PAGE_SVG,'path');s.setAttribute('class','ico');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');p.setAttribute('d',(PAGE_ICONS[name]||PAGE_ICONS.page)[1]);s.append(p);return s}

  /* ---- the tabs, and which page is open ---- */
  function places(){   // where the tabs and an open page go: over Home, or over the widgets of a person's own page
    if(host)return true;
    const view=ME?null:$('home-view'),first=kit.area(HOME);if(!ME&&!view||!first)return false;
    strip=h('nav',undefined,'widget-tabs');strip.id='widget-tabs';strip.setAttribute('aria-label','Pages of widgets');strip.hidden=true;
    host=h('div',undefined,'widget-page');host.id='widget-page';host.hidden=true;
    if(ME)first.box.before(strip,host);else view.prepend(strip,host);
    return true;
  }
  function tabs(){
    const list=onTabs();strip.hidden=!list.length;if(!list.length){strip.replaceChildren();return}
    const had=document.activeElement,at=had&&strip.contains(had)?had.dataset.page:undefined;
    const tab=(id,label,icon,by)=>{const b=h('button',undefined,'chip widget-tab');b.type='button';b.dataset.page=id;if(icon)b.append(mark(icon));b.append(h('span',label));if(by)b.title='Shared by '+by;
      if(id===now)b.setAttribute('aria-current','page');b.onclick=()=>go(id);return b};
    const more=btn('New page','ghost widget-tab-new',()=>fresh());more.dataset.page='+';
    strip.replaceChildren(tab('',FIRST,''),...list.map(b=>tab(b.id,b.name,b.icon,b.mine?'':b.by)),...(can()?[more]:[]));
    if(at!==undefined){const b=[...strip.children].find(x=>x.dataset.page===at);if(b)b.focus({preventScroll:true})}
  }
  function go(id){
    if(kit.arranging())kit.arrangeStop();
    if(ME){now=id;apply();return}
    coming=id;view('home');   // view and the address follow (below, and static/js/route.js)
  }
  /* The page as `now` says: the open one shows, and everything else of Home steps aside. */
  function apply(){
    if(!places())return;
    if(now&&can()&&!board(now))now='';
    host.hidden=!now;
    if(ME)kit.area(HOME).box.hidden=!!now;else $('home-view').classList.toggle('on-page',!!now);
    if(now&&can()){kit.area(now);for(const n of host.children)n.hidden=n.dataset.page!==now;kit.draw(now)}
    if(!ME&&currentView==='home')$('title').textContent=now&&board(now)?board(now).name:FIRST;
    tabs();
  }
  if(!ME&&typeof window.view==='function'){
    const f=window.view;
    window.view=function(name,...rest){
      const was=now;if(name==='home'){now=coming;coming=''}
      const r=f.call(this,name,...rest);
      if(name==='home'){apply();if(was!==now&&typeof scrollTo==='function')scrollTo(0,0)}
      return r;
    };
    window.wpShowing=()=>!!now;
    window.wpHash=()=>now&&currentView==='home'?'#page/'+encodeURIComponent(now):'';
    window.wpNew=Object.assign(()=>{go('');return fresh()},{can});   // Home's New menu (static/js/home-calm.js)
    window.wpGo=async id=>{
      await kit.ready();
      if(!board(id)){view('home');say('That page is not there any more: it was removed, or is no longer shared with you.',true);return}
      go(id);
    };
    window.jumpToExtras=window.jumpToExtras||[];
    window.jumpToExtras.push(()=>[...onTabs().map(b=>({label:'Page: '+b.name,hint:'Home',run:()=>go(b.id)})),...(can()?[{label:'New page of widgets',hint:'Home',run:()=>{go('');return fresh()}}]:[])]);
  }
  function save(args,open){return call(OP.save,args).then(got=>{kit.take(got);if(open)go(got.id);return got})}

  /* ---- a new page ---- */
  function fresh(){
    const st=kit.state(),max=st.page_max||{},mine=boards().filter(b=>b.mine).length,{body}=frame('New page','A page of widgets beside '+FIRST+'. Only you see it'+(st.mode==='multi'?', unless an owner shares it':'')+'. Start from one of these and change what you like.');
    if(mine>=(max.pages||12))body.append(h('p','You have '+mine+' pages, which is the most there can be: remove one first.','muted'));
    else{
      const ul=h('ul',undefined,'widget-ready');
      for(const r of [{id:'',name:'Empty page',icon:'page',text:'Choose every widget yourself'},...(st.ready_pages||[])]){
        const li=h('li'),b=btn(undefined,'widget-ready-one',()=>form(r)),t=h('strong');t.append(mark(r.icon),' ',r.name);b.append(t,h('small',r.text,'muted'));li.append(b);ul.append(li);
      }
      body.append(ul);
    }
    const off=boards().filter(b=>b.off);
    if(off.length){body.append(h('h3','Shared with you, off your tabs'));const row=h('div',undefined,'actions start');row.append(...off.map(b=>btn('Put back: '+b.name,'ghost',async()=>{kit.take(await call(OP.tabs,{off:off.filter(x=>x!==b).map(x=>x.id)}));kit.close();go(b.id)})));body.append(row)}
  }
  function icons(value){   // one of twelve, by its name
    const box=h('div',undefined,'widget-icons');box.setAttribute('role','group');box.setAttribute('aria-label','Icon');let now_=value;
    for(const [k,[name]] of Object.entries(PAGE_ICONS)){const b=h('button',undefined,'chip widget-icon');b.type='button';b.append(mark(k));b.title=name;b.setAttribute('aria-label',name);b.setAttribute('aria-pressed',String(k===value));
      b.onclick=()=>{now_=k;for(const x of box.children)x.setAttribute('aria-pressed',String(x===b))};box.append(b)}
    return {box,get:()=>now_};
  }
  async function form(r){
    const {body,actions}=frame(r.id?r.name:'New page',r.id?r.text+'. You can change every widget afterwards.':'You add its widgets next.'),f=h('form',undefined,'widget-builder'),name=h('input'),icon=icons(r.icon);
    name.maxLength=40;name.required=true;name.value=r.id?r.name:'';name.placeholder='My desk';let project=null;
    if(r.project){const map=await kit.names();project=choose([['','Choose a project'],...[...map].sort((a,b)=>a[1].localeCompare(b[1]))],'');project.required=true;let own=true;name.oninput=()=>{own=false};project.onchange=()=>{if(own)name.value=[...(map.get(project.value)||r.name)].slice(0,40).join('')};f.append(field('Project',project))}
    const go_=btn('Make the page','primary',async()=>{
      if(!f.reportValidity())return;
      const got=await save({name:name.value,icon:icon.get(),ready:r.id||'',...(project?{project:project.value}:{})});kit.close();go(got.id);say('Made "'+name.value.trim()+'".');
    });
    f.onsubmit=e=>{e.preventDefault();go_.click()};f.append(field('Name',name),h('span','Icon','widget-field'),icon.box);body.append(f);actions.prepend(btn('Back','ghost',()=>fresh()));actions.append(go_);name.focus();
  }

  /* ---- a page's options ---- */
  function options(id){
    const b=board(id),st=kit.state();if(!b)return;
    const {d,body,actions}=frame(b.name,b.mine?(b.shared?'Yours, and shared: a change of yours shows to everyone who has not arranged it for themselves.':'Only you see this page.'):'Shared by '+b.by+'. What you arrange here only you see.'),list=onTabs(),at=list.findIndex(x=>x.id===id);
    const again=()=>options(id),row=h('div',undefined,'actions start');
    if(b.mine){
      const f=h('form',undefined,'widget-builder'),name=h('input'),icon=icons(b.icon);name.maxLength=40;name.required=true;name.value=b.name;
      const keep=btn('Save name and icon','',async()=>{if(!f.reportValidity())return;await save({id,name:name.value,icon:icon.get()});apply();say('Saved');again()});
      f.onsubmit=e=>{e.preventDefault();keep.click()};const line=h('div',undefined,'actions start');line.append(keep);f.append(field('Name',name),h('span','Icon','widget-field'),icon.box,line);body.append(f);
    }
    const move=by=>async()=>{const o=list.map(x=>x.id);[o[at],o[at+by]]=[o[at+by],o[at]];kit.take(await call(OP.tabs,{order:o}));again()};
    const left=btn('Move left','ghost',move(-1)),right=btn('Move right','ghost',move(1));left.disabled=at<1;right.disabled=at<0||at===list.length-1;
    row.append(left,right,btn('Duplicate','ghost',async()=>{const got=await save({like:id});kit.close();go(got.id);say('Made a copy: its widgets are yours to change.')}));body.append(h('h3','This page'),row);
    if(st.mode==='multi'&&b.everyone!==undefined&&!ME)shareWith(b,body,again);
    if(b.mine)actions.prepend(btn('Remove page','danger',async()=>{
      if(b.shared&&!await askYesNo({title:'Remove '+b.name+'?',text:"It leaves everyone's tabs. You can undo this for a few seconds.",yes:'Remove page',danger:true}))return;
      const got=await call(OP.remove,{id,undo:true});d.close();const back=now===id;if(back)go('');kit.take(got);
      kit.deleted(b.name,got,()=>{if(back)go(id)},'Removed "'+b.name+'"'+(got.widgets_gone?' and '+got.widgets_gone+(got.widgets_gone===1?' widget':' widgets')+' only it had.':'.'));
    }));
    else actions.prepend(btn('Take it off my tabs','ghost',async()=>{const got=await call(OP.tabs,{off:[...boards().filter(x=>x.off).map(x=>x.id),id]});d.close();if(now===id)go('');kit.take(got);say('"'+b.name+'" is off your tabs. New page has it.')}));
  }
  function shareWith(b,body,again){
    const st=kit.state(),groups=st.page_groups||[],set=async(args,said)=>{kit.take(await call('widget_page_share',{id:b.id,...args}));apply();say(said);again()};
    body.append(h('h3','Shared with'));
    if(!b.mine){const row=h('div',undefined,'actions start');row.append(btn('Stop sharing it','ghost',()=>set({},'No longer shared')));body.append(h('p',(b.everyone?'Everyone.':'Some groups.')+' Only '+b.by+' changes with whom; any owner may stop it.','muted small-note'),row);return}
    const all=h('input'),l=h('label',undefined,'inline'),ticks=[];all.type='checkbox';all.checked=b.everyone;l.append(all,' Everyone on this hub');body.append(l);
    for(const g of groups){const c=h('input'),x=h('label',undefined,'inline');c.type='checkbox';c.value=g.id;c.checked=b.groups.includes(g.id);x.append(c,' Group: '+g.name);ticks.push(c);body.append(x)}
    const dim=()=>{for(const c of ticks)c.disabled=all.checked};all.onchange=dim;dim();
    let also=null;if(b.only_you){also=h('input');also.type='checkbox';also.checked=true;const x=h('label',undefined,'inline');x.append(also,' Share the '+(b.only_you===1?'widget':b.only_you+' widgets')+' on it that only you see, too');body.append(x)}
    const row=h('div',undefined,'actions start');row.append(btn('Save sharing','',()=>{const g=ticks.filter(c=>c.checked).map(c=>c.value),on=all.checked||g.length;return set({everyone:all.checked,groups:all.checked?[]:g,widgets:!!(on&&also&&also.checked)},on?'Shared: it is on their tabs now':'Not shared')}));
    body.append(row,h('p','Each person reads every widget with their own rights: one they may not read says why. A widget only you see stays out of what others see.','muted small-note'));
  }

  /* ---- what widgets.js asks for ---- */
  const NEW=[];
  function bar(page,a){   // the buttons this script adds beside Arrange and Customize
    if(ME&&page===HOME&&!a.pagesNew){const b=a.pagesNew=h('button','New page','chip');b.type='button';b.title='A page of widgets of its own, beside '+FIRST;b.setAttribute('aria-haspopup','dialog');b.onclick=()=>fresh();a.bar.append(b);NEW.push(b)}
    if(made(page)&&!a.pagesMore){const b=a.pagesMore=h('button','Page options','chip');b.type='button';b.setAttribute('aria-haspopup','dialog');b.onclick=()=>options(page);a.bar.append(b)}
  }
  /* A page without widgets says what to do; the section on a project is one line until it has some. */
  function empty(page,a,lay){
    const none=!lay.order.length,project=page==='project';let n=a.pagesEmpty;
    a.box.classList.toggle('is-bare',none&&project);
    for(const b of a.bar.children)if(b!==a.pagesMore&&b!==a.pagesNew)b.classList.toggle('is-out',none&&(project||made(page)));   // nothing to arrange yet
    if(!none){if(n){n.remove();a.pagesEmpty=null}return}
    if(!project&&!made(page))return;
    const st=kit.state(),b=board(page),may=st.may&&st.may.build,key=[page,may,b&&b.mine,(st.widgets||[]).length].join();if(n&&n.dataset.key===key)return;
    const box=h('div',undefined,'widget-empty'+(project?'':' panel')),acts=h('div',undefined,'actions start');box.dataset.key=key;
    if(project)box.append(h('span','Widgets about this project, the same ones on every project: its open tasks, cost, saves and more.','muted small-note'));
    else box.append(h('strong',b&&!b.mine?'Nothing on this page is shared with you yet.':'This page is empty.'),h('p',may?'Build a widget, or add one you have.':'Add a widget that is shared with you.','muted'));
    if(project&&may&&(st.ready_pages||[]).some(r=>r.id==='project'))acts.append(btn('Add the usual ones','',async()=>{await save({id:'project',ready:'project'});say('Added. Arrange moves them, Customize changes them.')}));
    if(may)acts.append(btn('Build a widget',project?'ghost':'primary',()=>kit.build(page)));
    acts.append(btn('Add one you have','ghost',()=>kit.customize(page)));box.append(acts);if(n)n.replaceWith(box);else a.grid.before(box);a.pagesEmpty=box;
  }
  function drawn(){   // after every answer: names for the titles, the tabs, and a page that is gone
    for(const b of boards())NAMES[b.id]=b.name;
    for(const b of NEW)b.hidden=!can()||onTabs().length>0;   // the tabs have a New page of their own
    apply();
  }
  if(!ME)addEventListener('load',()=>{   // a project was drawn: its widgets are read for it, those of the one before go
    const f=window.renderDetail;if(typeof f!=='function')return;
    window.renderDetail=function(...a){const r=f.apply(this,a);const a_=kit.area('project');if(a_)a_.box.hidden=false;if(project()!==lastProject){lastProject=project();if(kit.state())kit.draw('project')}return r};   // hidden while another project opens (detail.js PROJECT_PANELS)
  });
  function project(){return !ME&&typeof current==='object'&&current&&current.id&&typeof currentView!=='undefined'&&currentView==='detail'?current.id:''}
  return {made,bar,empty,drawn,project,host:()=>places()?host:null,open:()=>now,hidden:page=>made(page)&&page!==now,mine:page=>!!(board(page)||{}).mine,by:page=>(board(page)||{}).by||'',project_ready:()=>((kit.state()||{}).ready_pages||[]).some(r=>r.id==='project')};
};
})();
