/* Canvas, seeing it (hub 1.294.0, docs/canvas.md): a .canvas file drawn in the file preview, as a list, large, in a project's Tools and on Home.
   canvas-core.js knows what is in the file; canvas-edit.js changes it on the same board (cvBoard).
   - One transform moves and scales everything (.cv-world). Only the cards and arrows in view are in the page, so 500 cards stay smooth; from far away a
     card shows its name alone, and its Markdown, file or picture is read once it is near enough to be seen.
   - Files are untrusted: words are text nodes (Markdown through static/js/markdown.js), a link opens for http and https in a new tab, nothing is put in
     a frame, pictures come only from the same project, and sizes and counts have limits (canvas-core.js).
   - In a page the canvas leaves the page's scrolling alone: drag pans, Ctrl with the wheel or two fingers zoom. Opened large, every gesture is its own. */
const CV_NEAR=.3,CV_Z=[.05,4],CV_PEEK_TEXT=200000,CV_PEEK_PICTURE=3*1024*1024,CV_HOME='aihub.canvas.home',CV_VIEW='aihub.canvas.view',CV_SVG='http://www.w3.org/2000/svg';
function cvIs(path){return /\.canvas$/i.test(String(path))}
function cvSvg(tag,at){const n=document.createElementNS(CV_SVG,tag);for(const [k,v] of Object.entries(at||{}))n.setAttribute(k,v);return n}
function cvIcon(d){const s=cvSvg('svg',{class:'ico',viewBox:'0 0 24 24','aria-hidden':'true'});s.append(cvSvg('path',{d}));return s}
const CV_ICONS={add:'M12 5v14M5 12h14',less:'M5 12h14',undo:'M9 7 4 12l5 5M4 12h10a6 6 0 0 1 0 12',redo:'m15 7 5 5-5 5M20 12H10a6 6 0 0 0 0 12',fit:'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',link:'M10 14a4 4 0 0 0 6 .4l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-6-.4l-3 3a4 4 0 0 0 5.7 5.7l1-1',task:'m5 12.5 4.5 4.5L19 7.5'};
function cvButton(name,label,fn,cls='sm ghost'){const b=el('button',undefined,cls+' cv-ico');b.type='button';b.title=label;b.setAttribute('aria-label',label);b.append(cvIcon(CV_ICONS[name]));if(fn)b.onclick=fn;return b}
/* ---- the project a canvas belongs to ---- */
/** project: {id, name, revision, manifest, sizes, parts} (fxLoadProject). open(path) opens one of its files. */
function cvCtx(project,path,open){
  const at=p=>({project_id:project.id,revision:project.revision,path:p,hash:project.manifest[p],size:project.sizes?project.sizes[p]:undefined,parts:!!(project.parts&&project.parts.has(p))});
  const has=p=>Object.hasOwn(project.manifest||{},p)&&!!project.manifest[p];
  return {project,path,has,at,open:p=>open?open(p):openFileDialog(at(p)),image:async p=>{const g=await cvPeek({has,at},p);return g.src||null}};
}
function cvInfo(file){   // the same from what the page already holds, for a preview
  const info=mdManifest(file);return {id:file.project_id,name:typeof current!=='undefined'&&current&&current.id===file.project_id?current.name:'',revision:file.revision,manifest:info?info.manifest:{},sizes:info?info.sizes:{},parts:info?info.parts:new Set()};
}
/* ---- a look at a file: read when its card is seen, three at a time, kept while the page is open ---- */
const cvPeeks=new Map(),cvQueue={busy:0,wait:[]};
function cvPeek(ctx,path){
  if(!ctx.has(path))return Promise.resolve({why:'Not in this project now.'});
  const f=ctx.at(path),type=IMAGE_TYPES[fileExt(path)],key=[f.project_id,f.hash,fileExt(path)].join(' ');
  if(f.parts||f.size!=null&&f.size>(type?CV_PEEK_PICTURE:CV_PEEK_TEXT))return Promise.resolve({why:f.size==null?'Too large to show here.':fmtBytes(f.size)});
  if(!type&&/^(pdf|zip|gz|tar|7z|docx?|xlsx?|pptx?|mp[34]|mov|wav|woff2?|ttf|exe|bin|sqlite|db|parquet|pkl|npy)$/.test(fileExt(path)))return Promise.resolve({why:f.size==null?'':fmtBytes(f.size)});
  if(!cvPeeks.has(key)){
    if(cvPeeks.size>120)cvPeeks.delete(cvPeeks.keys().next().value);
    const go=async()=>{
      if(cvQueue.busy>=3)await new Promise(r=>cvQueue.wait.push(r));
      cvQueue.busy++;
      try{
        const r=await api('read_file',{project_id:f.project_id,path,revision:f.revision,...(type?{include_text:false}:{include_base64:false})});
        if(type)return r.content_base64?{src:`data:${type};base64,${r.content_base64}`}:{why:'This picture could not be read.'};
        return typeof r.text==='string'?{text:r.text.slice(0,CV_PEEK_TEXT)}:{why:'Not a text file.'};
      }catch(e){cvPeeks.delete(key);return {why:'Could not be read just now.'}}
      finally{cvQueue.busy--;const n=cvQueue.wait.shift();if(n)n()}
    };
    cvPeeks.set(key,go());
  }
  return cvPeeks.get(key);
}
/** The part of a Markdown text under a heading (#Heading, as Obsidian writes it), or the whole text. */
function cvSection(text,sub){
  const want=cvStr(sub,300).replace(/^#+/,'').split('#').pop().trim().toLowerCase();if(!want||want[0]==='^')return text;
  const lines=text.split('\n'),name=l=>{const m=/^(#{1,6})\s+(.*?)\s*#*$/.exec(l);return m?[m[1].length,m[2].toLowerCase()]:null},i=lines.findIndex(l=>{const h=name(l);return h&&(h[1]===want||mdSlug(h[1])===want)});
  if(i<0)return text;const deep=name(lines[i])[0];let j=i+1;while(j<lines.length&&!(name(lines[j])&&name(lines[j])[0]<=deep))j++;
  return lines.slice(i,j).join('\n');
}
/* ---- links to this hub: a task or a project, with its name and how it stands ---- */
function cvHubLink(url){
  let hash=cvStr(url,2000).trim();
  if(!hash.startsWith('#')){try{const u=new URL(hash);if(u.origin!==location.origin)return null;hash=u.hash}catch(e){return null}}
  const m=/^#(board\/task|project)\/([^/]+)/.exec(hash);if(!m)return null;
  try{return {kind:m[1]==='project'?'project':'task',id:decodeURIComponent(m[2]),hash:m[0]}}catch(e){return null}
}
function cvHubUrl(kind,id){return location.origin+location.pathname+(kind==='project'?'#project/':'#board/task/')+encodeURIComponent(id)}
const cvLives={task:new Map(),project:new Map(),at:new Map(),busy:null};   // id -> what the hub said ({title, status, kind} or null: not there or not yours)
const CV_FRESH=25000;
function cvLiveOf(link){return cvLives[link.kind].get(link.id)}
/** Read how the linked tasks and projects of a document stand; true when something is new. One read for a project's board, then one for each task from elsewhere. */
async function cvLiveRead(doc,projectId){
  while(cvLives.busy)await cvLives.busy.catch(()=>{});
  const links=cvLook(doc).boxes.filter(b=>b.type==='link').map(b=>cvHubLink(b.raw.url)).filter(Boolean),now=Date.now(),due=l=>now-(cvLives.at.get(l.kind+l.id)||0)>CV_FRESH;
  const tasks=[...new Set(links.filter(l=>l.kind==='task'&&due(l)).map(l=>l.id))].slice(0,200),projectsDue=links.filter(l=>l.kind==='project'&&due(l)).map(l=>l.id);
  if(!tasks.length&&!projectsDue.length)return false;
  const put=(kind,id,v)=>{const was=cvLives[kind].get(id);cvLives[kind].set(id,v);cvLives.at.set(kind+id,Date.now());return !cvSame(was,v)};
  cvLives.busy=(async()=>{
    let news=false;
    if(tasks.length){
      const say=t=>{const s=typeof bvStatus==='function'?bvStatus(t):{text:cvStr(t.status),kind:'neutral'};return {title:cvStr(t.title,300),status:cvCut(s.text,60),kind:s.kind}},left=new Set(tasks);
      try{const b=await api('board_list',{project_id:projectId,done:200});for(const t of [...Object.values(b.columns||{}).flat(),...(b.items||[])])if(left.delete(t.id))news=put('task',t.id,say(t))||news}catch(e){}
      const rest=[...left].slice(0,40);
      for(let i=0;i<rest.length;i+=4)await Promise.all(rest.slice(i,i+4).map(async id=>{try{const t=await api('board_task_get',{id});news=put('task',id,say(t))||news}catch(e){if(!e.unreachable)news=put('task',id,null)||news}}));
    }
    if(projectsDue.length){
      try{const all=typeof projects!=='undefined'&&projects.length?projects:await api('list_projects',{});for(const id of projectsDue){const p=all.find(x=>x.id===id);news=put('project',id,p?{title:cvStr(p.name,200),status:p.archived?'Archived':'Revision '+p.revision,kind:'neutral'}:null)||news}}catch(e){}
    }
    return news;
  })();
  try{return await cvLives.busy}finally{cvLives.busy=null}
}
async function cvHubGo(link){
  if(link.kind==='project')return openProject(link.id);
  await boardOpen(link.id);
}
/* ---- one card ---- */
function cvKindWord(type){return {text:'Card',file:'File',link:'Link',group:'Group'}[type]||'Card'}
function cvBoxTitle(b){const l=b.type==='link'&&cvHubLink(b.raw.url),live=l&&cvLiveOf(l);return live?live.title:l?(l.kind==='task'?'A task':'A project'):cvTitle(b.raw)}
/** A card's inside. how: {ctx, edit, near: draw it whole}. */
function cvInside(b,how){
  const box=el('div',undefined,'cv-in'),{ctx,edit}=how,title=cvBoxTitle(b);
  if(!how.near){box.append(el('span',title,'cv-name'));return box}
  const press=(label,fn,cls)=>{const n=el(edit?'span':'button',label,cls);if(!edit){n.type='button';n.onclick=run(fn)}return n};
  if(b.type==='text'){
    const text=cvStr(b.raw.text,MD_MAX);
    if(!text.trim()){box.append(el('span',edit?'Empty card':'','muted'));return box}
    try{box.append(mdBuild(mdParse(text.slice(0,20000)),ctx))}catch(e){box.append(el('pre',text.slice(0,20000)))}
    if(edit)for(const a of box.querySelectorAll('a,button'))a.tabIndex=-1;
  }else if(b.type==='file'){
    const path=cvStr(b.raw.file,2000),sub=cvStr(b.raw.subpath,200),head=press(path.split('/').pop()+(sub?' '+sub:''),()=>ctx.open(path),'cv-path'+(edit?'':' link-button')),look=el('div',undefined,'cv-peek');
    head.prepend(icon('file'));head.title=path;box.append(head,look);
    if(!ctx.has(path)){look.append(el('span','Not in this project now.','muted'));if(!edit)head.disabled=true;return box}
    if(b.h>=90)cvPeek(ctx,path).then(g=>{
      if(g.src){const i=el('img');i.alt='';i.decoding='async';i.draggable=false;i.src=g.src;look.className='cv-peek cv-picture';look.replaceChildren(i)}
      else if(g.why!==undefined)look.replaceChildren(el('span',g.why,'muted'));
      else if(cvIs(path))look.replaceChildren(el('span','A canvas of its own.','muted'));
      else if(mdIs(path)){let n;try{n=mdBuild(mdParse(cvSection(g.text,sub).slice(0,6000)),{...ctx,path})}catch(e){n=el('pre',g.text.slice(0,2000))}look.replaceChildren(n);for(const a of n.querySelectorAll?.('a,button')||[])a.tabIndex=-1}
      else{const pre=el('pre',undefined,'cv-code');codeInto(pre,path,g.text.split('\n',60).map(l=>l.slice(0,200)).join('\n'));look.replaceChildren(pre)}
    });
  }else if(b.type==='link'){
    const hub=cvHubLink(b.raw.url),live=hub&&cvLiveOf(hub);
    if(hub){
      box.append(el('span',hub.kind==='task'?'Task':'Project','cv-kind'),press(title,()=>cvHubGo(hub),'cv-linked'+(edit?'':' link-button')));
      box.append(live?pill(live.status,live.kind):el('span',live===null?'Not on this hub now, or not yours to see.':'Looking it up…','muted small-note'));
    }else{
      const web=cvWeb(b.raw.url);
      if(web&&!edit){const a=el('a',title,'cv-linked');a.href=web;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';box.append(a)}else box.append(el('span',title,'cv-linked'));
      box.append(el('span',web||'Not an address this hub opens: '+cvCut(cvStr(b.raw.url,300),80),'muted small-note cv-address'));
    }
  }else box.append(el('span',title),el('span','Kept as it is.','muted small-note'));
  return box;
}
function cvSay(look,b){   // what a card is, for a screen reader
  const to=(cvLinesOf(look).get(b.id)||[]).map(l=>[l,l.from===b?l.to:l.from]),goes=to.filter(([l,o])=>l.flow==='both'||l.flow===(o===l.to?'to':'from')).slice(0,5).map(([,o])=>cvBoxTitle(o));
  return `${cvKindWord(b.type)}: ${cvBoxTitle(b)}`+(goes.length?`. Leads to ${goes.join(', ')}`:'');
}
/* ---- the board both views draw on ---- */
function cvBoard(how){   // how: {ctx, edit, label}
  const stage=el('div',undefined,'cv'+(how.edit?' cv-edits':'')),world=el('div',undefined,'cv-world'),groups=el('div',undefined,'cv-layer cv-groups'),lines=cvSvg('svg',{class:'cv-lines',width:1,height:1,'aria-hidden':'true'}),labels=el('div',undefined,'cv-layer cv-labels'),cards=el('div',undefined,'cv-layer cv-cards');
  world.append(groups,lines,labels,cards);stage.append(world);stage.tabIndex=0;stage.setAttribute('role','group');stage.setAttribute('aria-label',how.label||'Canvas');stage.addEventListener('dragstart',e=>e.preventDefault());stage.addEventListener('scroll',()=>{stage.scrollTop=stage.scrollLeft=0});   // a caret near the edge must not shift it: only the camera moves
  const els=new Map(),arrows=new Map(),bd={node:stage,world,how,doc:cvEmpty(),cam:{x:0,y:0,z:1},chosen:new Set(),line:'',hot:'',hold:null,own:false,after:null,news:0};
  let frame=0,wide=0,high=0;
  bd.look=()=>cvLook(bd.doc);
  bd.size=()=>({w:stage.clientWidth||wide||600,h:stage.clientHeight||high||400});
  bd.at=(x,y)=>({x:(x-bd.cam.x)/bd.cam.z,y:(y-bd.cam.y)/bd.cam.z});   // from the stage's pixels to the canvas
  bd.to=(x,y)=>({x:x*bd.cam.z+bd.cam.x,y:y*bd.cam.z+bd.cam.y});
  bd.point=e=>{const r=stage.getBoundingClientRect();return {x:e.clientX-r.left,y:e.clientY-r.top}};
  bd.soon=()=>{if(!frame)frame=requestAnimationFrame(()=>{frame=0;bd.draw()})};
  bd.set=doc=>{bd.doc=doc;bd.soon()};
  bd.move=(x,y,z=bd.cam.z)=>{bd.own=true;bd.cam={x,y,z:Math.min(CV_Z[1],Math.max(CV_Z[0],z))};bd.soon()};
  bd.zoom=(by,x,y)=>{const s=bd.size();x??=s.w/2;y??=s.h/2;const p=bd.at(x,y),z=Math.min(CV_Z[1],Math.max(CV_Z[0],bd.cam.z*by));bd.move(x-p.x*z,y-p.y*z,z)};
  bd.fit=(boxes,most=1)=>{
    const all=cvBounds(boxes||bd.look().boxes),s=bd.size(),edge=how.edge??(how.edit&&s.w>=600?56:18);
    if(!all){bd.move(s.w/2-130,s.h/2-60,1);bd.own=!!boxes;return}
    const z=Math.min(most,Math.max(CV_Z[0],Math.min((s.w-2*edge)/Math.max(1,all.w),(s.h-2*edge)/Math.max(1,all.h))));
    bd.move(s.w/2-(all.x+all.w/2)*z,s.h/2-(all.y+all.h/2)*z,z);bd.own=!!boxes;   // fitted whole: it stays fitted when the window changes
  };
  bd.reveal=(b,room=40)=>{   // move the view only as far as it takes to have this card in it
    const s=bd.size(),z=bd.cam.z,p=bd.to(b.x,b.y),w=b.w*z,h=b.h*z,by=(a,len,all)=>len+2*room>all?room-a:a<room?room-a:a+len>all-room?all-room-a-len:0,dx=by(p.x,w,s.w),dy=by(p.y,h,s.h-(how.edit?60:0));
    if(dx||dy)bd.move(bd.cam.x+dx,bd.cam.y+dy);
  };
  bd.card=id=>(els.get(id)||{}).node||null;
  bd.forget=id=>{const e=els.get(id);if(e){e.key='';bd.soon()}};
  bd.draw=()=>{
    if(frame){cancelAnimationFrame(frame);frame=0}
    const {x,y,z}=bd.cam,s=bd.size(),look=bd.look(),pad=120/z,seen={x:-x/z-pad,y:-y/z-pad,w:s.w/z+2*pad,h:s.h/z+2*pad},near=z>=CV_NEAR;
    wide=s.w;high=s.h;
    world.style.transform=`translate(${x}px,${y}px) scale(${z})`;stage.style.setProperty('--cv-k',String(1/z));
    stage.style.backgroundPosition=`${x}px ${y}px`;const dot=20*z*(z<.35?5:z<.8?2:1);stage.style.backgroundSize=`${dot}px ${dot}px`;stage.classList.toggle('cv-far',!near);
    const here=new Set();
    for(const b of look.boxes){
      if(!cvMeets(b,seen)&&b.id!==bd.hold)continue;
      here.add(b.id);let e=els.get(b.id);const group=b.type==='group';
      if(e&&e.group!==group){e.node.remove();els.delete(b.id);e=null}
      if(!e){const node=el('div',undefined,group?'cv-group':'cv-card');node.dataset.id=b.id;node.tabIndex=-1;node.setAttribute('role','group');(group?groups:cards).append(node);e={node,group,raw:null,key:'',place:''};els.set(b.id,e)}
      const place=[b.x,b.y,b.w,b.h,b.i].join();
      if(e.place!==place){e.place=place;const t=e.node.style;t.left=b.x+'px';t.top=b.y+'px';t.width=b.w+'px';t.height=b.h+'px';t.zIndex=String(b.i+1)}
      const c=cvColour(b.raw.color),cls=(group?'cv-group':'cv-card cv-'+(['file','link'].includes(b.type)?b.type:'text'))+(c?c[0]==='#'?' cv-c cv-own':' cv-c cv-c'+c:'')+(bd.chosen.has(b.id)?' cv-on':'')+(bd.hot===b.id?' cv-hot':'');
      if(e.node.className!==cls)e.node.className=cls;
      if(e.own!==c){e.own=c;if(c[0]==='#')e.node.style.setProperty('--c',c);else e.node.style.removeProperty('--c')}
      if(bd.hold===b.id)continue;   // its words are being written in it
      const hub=b.type==='link'&&cvHubLink(b.raw.url),key=JSON.stringify([near,b.type,b.raw.text,b.raw.file,b.raw.subpath,b.raw.url,b.raw.label,b.type==='file'&&(b.h>=90)+' '+((how.ctx.project.manifest||{})[b.raw.file]||''),hub?cvLiveOf(hub)||0:0]);
      if(e.key!==key){e.key=key;if(group)e.node.replaceChildren(el('span',cvTitle(b.raw),'cv-label-group'));else e.node.replaceChildren(cvInside(b,{...how,near}))}
      const words=cvSay(look,b);if(e.words!==words){e.words=words;e.node.setAttribute('aria-label',words)}
    }
    for(const [id,e] of els)if(!here.has(id)){if(e.node.contains(document.activeElement))stage.focus({preventScroll:true});e.node.remove();els.delete(id)}
    const drawn=new Set();
    for(const l of look.lines){
      const p=cvPath(l);if(!cvMeets(p.box,seen))continue;drawn.add(l.id);
      let a=arrows.get(l.id);const text=near?cvStr(l.raw.label,400).trim():'';
      if(!a){const g=cvSvg('g'),line=cvSvg('path',{class:'cv-line'}),head=cvSvg('path',{class:'cv-head'}),hit=cvSvg('path',{class:'cv-hit'});g.dataset.line=l.id;g.append(line,head,hit);lines.append(g);a={g,line,head,hit,key:'',label:null};arrows.set(l.id,a)}
      const c=cvColour(l.raw.color),cls='cv-arrow'+(c?c[0]==='#'?' cv-c cv-own':' cv-c cv-c'+c:'')+(bd.line===l.id?' cv-on':''),key=p.d+p.heads+cls+c;
      if(a.key!==key){a.key=key;a.line.setAttribute('d',p.d);a.hit.setAttribute('d',p.d);a.head.setAttribute('d',p.heads||'M0 0');a.g.setAttribute('class',cls);if(c[0]==='#')a.g.style.setProperty('--c',c);else a.g.style.removeProperty('--c')}
      if(text&&bd.hold!==l.id){if(!a.label){a.label=el('span',undefined,'cv-label');a.label.dataset.line=l.id;labels.append(a.label)}if(a.label.textContent!==text)a.label.textContent=text;a.label.style.left=p.mid[0]+'px';a.label.style.top=p.mid[1]+'px';a.label.classList.toggle('cv-on',bd.line===l.id)}
      else if(a.label){a.label.remove();a.label=null}
    }
    for(const [id,a] of arrows)if(!drawn.has(id)){a.g.remove();if(a.label)a.label.remove();arrows.delete(id)}
    if(bd.after)bd.after();
  };
  bd.focus=id=>{const b=bd.look().by.get(id);if(!b)return;bd.reveal(b);bd.draw();const n=bd.card(id);if(n)n.focus({preventScroll:true})};
  if(typeof ResizeObserver==='function')new ResizeObserver(()=>{if(!stage.isConnected||!stage.clientWidth||stage.clientWidth===wide&&stage.clientHeight===high)return;if(bd.own)bd.soon();else{bd.fit();bd.draw()}}).observe(stage);
  return bd;
}
/* ---- hands: pointers, pinch and wheel, the same for looking and for changing ----
   start(e, point) gives what a press begins: {tap(e), pull(), move(point, e), end(e), cancel(), leave()}; nothing means that the view moves. */
function cvHands(bd,{page=false,start}={}){
  const on=new Map(),stage=bd.node;let op=null,two=null;
  const pan=p=>{const c={...bd.cam};return {tap(){},move(q){bd.move(c.x+q.x-p.x,c.y+q.y-p.y)},pull(){stage.classList.add('cv-moving')},end(){stage.classList.remove('cv-moving')},cancel(){stage.classList.remove('cv-moving')}}};
  const drop=()=>{const o=op;op=null;if(!o)return;if(!o.on){if(o.do.leave)o.do.leave()}else if(o.do.cancel)o.do.cancel()};   // leave: given up before it moved
  const pinch=()=>{const [a,b]=[...on.values()];return {far:Math.max(10,Math.hypot(a.x-b.x,a.y-b.y)),x:(a.x+b.x)/2,y:(a.y+b.y)/2}};
  stage.addEventListener('pointerdown',e=>{
    if(e.target.closest&&e.target.closest('.cv-ui,.cv-write'))return;
    if(e.pointerType==='mouse'&&e.button>1)return;
    const p=bd.point(e);
    if(e.pointerType==='touch'&&e.isPrimary){on.clear();two=null}   // a finger whose end was never told
    on.set(e.pointerId,p);
    if(on.size===2){drop();two={...pinch(),cam:{...bd.cam}};for(const id of on.keys())try{stage.setPointerCapture(id)}catch(x){}return}
    if(on.size>2)return;
    if(page&&e.pointerType!=='mouse')return;   // one finger scrolls the page
    const mine=e.button!==1&&!bd.space&&start?start(e,p):null;
    if(e.button===1)e.preventDefault();
    op={id:e.pointerId,p,on:false,far:e.pointerType==='mouse'?4:9,do:mine||pan(p)};
  });
  stage.addEventListener('pointermove',e=>{
    if(!on.has(e.pointerId))return;
    const p=bd.point(e);on.set(e.pointerId,p);
    if(two){if(on.size<2)return;const n=pinch(),z=Math.min(CV_Z[1],Math.max(CV_Z[0],two.cam.z*n.far/two.far)),wx=(two.x-two.cam.x)/two.cam.z,wy=(two.y-two.cam.y)/two.cam.z;bd.move(n.x-wx*z,n.y-wy*z,z);return}
    if(!op||op.id!==e.pointerId)return;
    if(!op.on){if(Math.hypot(p.x-op.p.x,p.y-op.p.y)<op.far)return;op.on=true;try{stage.setPointerCapture(e.pointerId)}catch(x){}if(op.do.pull)op.do.pull(e)}
    if(op.do.move)op.do.move(p,e);
  });
  const up=e=>{
    if(!on.delete(e.pointerId))return;
    if(two){if(!on.size)two=null;return}   // the finger that is left does nothing until it is lifted too
    if(!op||op.id!==e.pointerId)return;
    const o=op;op=null;if(o.on){if(o.do.end)o.do.end(e)}else if(o.do.tap)o.do.tap(e);
  };
  stage.addEventListener('pointerup',up);
  stage.addEventListener('pointercancel',e=>{if(!on.delete(e.pointerId))return;if(two){if(!on.size)two=null;return}if(op&&op.id===e.pointerId)drop()});
  stage.addEventListener('wheel',e=>{
    if(e.target.closest&&e.target.closest('.cv-ui,.cv-write'))return;
    const what=cvWheel(e);if(page&&!(e.ctrlKey||e.metaKey))return;
    e.preventDefault();const k=e.deltaMode===1?16:e.deltaMode===2?400:1,p=bd.point(e);
    if(what==='zoom')bd.zoom(Math.exp(-Math.max(-240,Math.min(240,e.deltaY*k))*((e.ctrlKey||e.metaKey)&&Math.abs(e.deltaY)<50&&!e.deltaMode?.01:.0016)),p.x,p.y);
    else bd.move(bd.cam.x-(e.shiftKey&&!e.deltaX?e.deltaY:e.deltaX)*k,bd.cam.y-(e.shiftKey&&!e.deltaX?0:e.deltaY)*k);
  },{passive:false});
  return {stop:drop,busy:()=>!!(op&&op.on||two)};
}
function cvZoomBar(bd,cls=''){
  const bar=el('div',undefined,'cv-ui cv-zoom '+cls);bar.setAttribute('role','group');bar.setAttribute('aria-label','Zoom');
  bar.append(cvButton('less','Zoom out',()=>bd.zoom(1/1.25)),cvButton('add','Zoom in',()=>bd.zoom(1.25)),cvButton('fit','Show all of it',()=>bd.fit()));return bar;
}
function cvLookKeys(bd,e){   // the keys both views have; true when one was used
  const far=e.shiftKey?200:60,go={ArrowLeft:[far,0],ArrowRight:[-far,0],ArrowUp:[0,far],ArrowDown:[0,-far]}[e.key];
  if(e.ctrlKey||e.metaKey||e.altKey)return false;
  if(go)bd.move(bd.cam.x+go[0],bd.cam.y+go[1]);
  else if(e.key==='+'||e.key==='=')bd.zoom(1.25);else if(e.key==='-')bd.zoom(1/1.25);else if(e.key==='0')bd.zoom(1/bd.cam.z);else if(e.key==='1')bd.fit();
  else return false;
  e.preventDefault();return true;
}
/** How the linked tasks stand, now and every half minute while it is seen. */
function cvWatchLive(bd,projectId){
  const go=async()=>{if(!bd.node.isConnected||document.hidden)return;try{if(await cvLiveRead(bd.doc,projectId))bd.soon()}catch(e){}};
  let away=0;go();const t=setInterval(()=>{away=bd.node.isConnected?0:away+1;if(away>20)clearInterval(t);else go()},30000);return go;
}
/* ---- as a list ---- */
function cvList(doc,ctx){
  const box=el('div',undefined,'cv-list'),look=cvLook(doc);
  const items=(list,deep)=>{const ul=el('ul');for(const o of list){
    const li=el('li'),b=look.by.get(o.id),hub=o.type==='link'&&cvHubLink(o.raw.url),web=o.type==='link'&&cvWeb(o.raw.url),live=hub&&cvLiveOf(hub);li.dataset.id=o.id;
    if(o.type==='group')li.append(el('strong',o.title));
    else if(o.type==='file'&&ctx.has(cvStr(o.raw.file))){const n=el('button',cvStr(o.raw.file)+cvStr(o.raw.subpath,200),'link-button');n.type='button';n.onclick=run(()=>ctx.open(cvStr(o.raw.file)));li.append(n)}
    else if(hub){const n=el('button',cvBoxTitle(b),'link-button');n.type='button';n.onclick=run(()=>cvHubGo(hub));li.append(n);if(live)li.append(' ',pill(live.status,live.kind))}
    else if(web){const a=el('a',web);a.href=web;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';li.append(a)}
    else li.append(el('span',o.title));
    if(o.more)li.append(el('p',cvCut(o.more,600),'muted'));
    if(o.leads.length){const p=el('p',undefined,'cv-leads');p.append(o.leads.every(l=>l.how==='with')?'Joined with ':'Leads to ',o.leads.map(l=>cvBoxTitle(look.by.get(l.id))+(l.label?` (${l.label})`:'')).join(', '));li.append(p)}
    if(o.items.length&&deep<20)li.append(items(o.items,deep+1));ul.append(li)}return ul};
  const all=cvOutline(doc);box.append(all.length?items(all,0):el('p','Nothing on this canvas yet.','muted'));return box;
}
function cvWords(doc){   // "12 cards, 8 arrows", and what is not drawn
  const l=cvLook(doc),out=[countNoun(l.boxes.filter(b=>b.type!=='group').length,'card')];if(l.lines.length)out.push(countNoun(l.lines.length,'arrow'));
  const g=l.boxes.filter(b=>b.type==='group').length;if(g)out.push(countNoun(g,'group'));
  return out.join(', ')+(l.more?`. Too many to draw: the first ${CV_NODES.toLocaleString()} are shown`:'')+(l.odd+l.loose?`. ${countNoun(l.odd+l.loose,'entry','entries')} could not be drawn and ${l.odd+l.loose===1?'stays':'stay'} in the file`:'')+'.';
}
/* ---- the preview of a .canvas file (renderPreview in files.js, through file-views.js) ---- */
function cvShow(box,file,text){
  let doc;try{doc=cvParse(text)}catch(e){box.replaceChildren(el('p',e.message+' This is the file as it is.','note small-note'),cvRaw(text));return}
  const ctx=cvCtx(cvInfo(file),file.path,typeof box._open==='function'?p=>box._open(p):box.id==='file-pane-body'?p=>selectFile(p,[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===p)):null);
  const body=el('div',undefined,'cv-body'),bar=el('div',undefined,'cv-bar'),words=el('span',cvWords(doc),'muted small-note'),large=el('button','Open large','sm ghost');large.type='button';
  large.onclick=run(()=>{const d=box.closest('dialog');if(d&&d.open)shut(d);return cvOpen(file,{look:true})});large.hidden=typeof cvOpen!=='function';
  let bd=null;const show=k=>{
    if(k==='canvas'){
      if(!bd){bd=cvBoard({ctx,label:'Canvas '+file.path+'. As a list has the same in words.'});bd.doc=doc;cvHands(bd,{page:true});bd.node.addEventListener('keydown',e=>{if(e.target===bd.node)cvLookKeys(bd,e)});bd.node.append(cvZoomBar(bd))}
      body.replaceChildren(bd.node);bd.fit();bd.draw();cvWatchLive(bd,file.project_id);
    }else if(k==='list'){const copy=el('button','Copy as text','sm ghost');copy.type='button';copy.onclick=run(async()=>{await navigator.clipboard.writeText(cvOutlineText(doc));notice('The list is copied.')});const draw=()=>body.replaceChildren(cvList(doc,ctx),copy);draw();cvLiveRead(doc,file.project_id).then(n=>{if(n&&body.querySelector('.cv-list'))draw()},()=>{})}
    else body.replaceChildren(cvRaw(text));
  };
  const first=prefGet(CV_VIEW,'canvas')==='list'?'list':'canvas';
  bar.append(fvBar([['canvas','Canvas'],['list','As a list'],['raw','Raw text']],first,k=>{if(k!=='raw')prefSet(CV_VIEW,k);show(k)},'How this file shows'),words,large);
  box.replaceChildren(bar,body);show(first);
}
function cvRaw(text){const pre=el('pre',undefined,'preview-text');codeInto(pre,'canvas.json',text);return pre}
/* ---- a project's Tools, Canvas ---- */
async function cvTool(out,projectId){
  const p=await fxLoadProject(projectId),access=typeof edAccess==='function'?await edAccess(projectId).catch(()=>null):null,may=!!(access&&access.may_edit&&!access.archived)&&typeof cvNew==='function';
  let list=Object.keys(p.manifest).filter(cvIs).sort();
  if(list.length>1){const v=await api('file_versions',{project_id:projectId,paths:list.slice(0,200)}).catch(()=>null);if(v)list.sort((a,b)=>((v.files[b]||{}).changed||0)-((v.files[a]||{}).changed||0)||(a<b?-1:1))}
  const row=el('div',undefined,'actions start'),fresh=(label,cls,how)=>{const b=el('button',label,cls);b.type='button';b.onclick=run(async()=>{if(await cvNew(p,how)){const d=out.closest('dialog');if(d&&d.open)shut(d)}});return b};
  const kept=may&&typeof cvDrafts==='function'?cvDrafts(projectId).filter(d=>!p.manifest[d.path]):[];
  for(const d of kept){const line=el('p',undefined,'note small-note cv-kept'),b=el('button','Go on with it','sm');b.type='button';b.onclick=run(async()=>{const h=out.closest('dialog');if(h&&h.open)shut(h);await cvOpen({project_id:projectId,path:d.path},{fresh:cvEmpty()})});line.append(el('span',`${d.path} is not saved yet. `),b);out.append(line)}
  if(!list.length){
    out.append(el('p',may?'A canvas is a board to think on: cards, files and tasks joined by arrows. Agents can read and change it too, because it is a file in the project.':'This project has no canvas yet.'));
    if(may){row.append(fresh('Start from this project','primary',{from:'project'}),fresh('Start empty','ghost',{from:'empty'}));out.append(row)}
    return;
  }
  const box=el('div',undefined,'preview-box cv-tool'),pick=el('select'),edit=el('button',may?'Edit':'Open large','primary');edit.type='button';pick.setAttribute('aria-label','Canvas');
  for(const f of list){const o=el('option',f);o.value=f;pick.append(o)}
  const at=()=>({project_id:projectId,revision:p.revision,path:pick.value,hash:p.manifest[pick.value],size:p.sizes[pick.value],parts:p.parts.has(pick.value)}),show=()=>renderPreview(box,at());
  pick.onchange=run(show);box._open=path=>openFileDialog({...at(),path,hash:p.manifest[path],size:p.sizes[path],parts:p.parts.has(path)});
  edit.onclick=run(async()=>{const d=out.closest('dialog');if(d&&d.open)shut(d);await cvOpen(at(),{look:!may})});
  row.append(...(list.length>1?[pick]:[el('strong',list[0])]),edit,...(may?[fresh('New canvas','ghost',{})]:[]));out.append(row,box);
  if(list.length===1)pick.value=list[0];
  await show();
}
/** Canvas from Jump to: the open project's, else the one you pick. */
async function cvStart(){
  if(typeof current!=='undefined'&&current&&current.id&&currentView==='detail')return ptOpen('canvas');
  const all=(projects.length?projects:await api('list_projects',{})).filter(p=>!p.archived);if(!all.length)throw Error('Create a project first.');
  const id=await askChoice({title:'Canvas of which project?',label:'Project',options:all.map(p=>({value:p.id,label:p.name})),value:all[0].id,yes:'Open'});if(id===null)return;
  await openProject(id);await ptOpen('canvas');
}
/* ---- a widget on Home: one canvas, drawn small ---- */
const cvHome={node:null,key:'',at:0,busy:false,body:null};
function cvHomePick(){const v=prefGet(CV_HOME,null);return v&&typeof v==='object'&&v.project&&v.path?v:null}
async function cvHomeChoose(){
  const all=(await api('list_projects',{})).filter(p=>!p.archived);if(!all.length)throw Error('Create a project first.');
  const was=cvHomePick(),id=await askChoice({title:'Which project?',label:'Project',options:all.map(p=>({value:p.id,label:p.name})),value:was&&all.some(p=>p.id===was.project)?was.project:all[0].id,yes:'Next'});if(id===null)return;
  const p=await fxLoadProject(id),list=Object.keys(p.manifest).filter(cvIs).sort();
  if(!list.length){if(await askYesNo({title:'No canvas in '+p.name+' yet',text:'Start one now? It can show here once it is saved.',yes:'Start one'}))await cvNew(p,{});return}
  const path=list.length===1?list[0]:await askChoice({title:'Which canvas?',label:'Canvas',options:list.map(f=>({value:f,label:f})),value:was&&list.includes(was.path)?was.path:list[0],yes:'Show it on Home'});if(path===null)return;
  cvHomeSet(id,path);
}
function cvHomeSet(project,path){prefSet(CV_HOME,{project,path});cvHome.at=0;cvHomeRead()}
function cvHomePanel(){
  const was=cvHomePick(),key=was?was.project+' '+was.path:'';
  if(!cvHome.node||cvHome.key!==key){
    cvHome.key=key;cvHome.at=0;cvHome.bd=null;
    const n=cvHome.node=homePanel('Canvas',()=>was?cvHomeOpen():cvHomeChoose(),was?'Open':'Choose one'),body=cvHome.body=el('div',undefined,'cv-home');n.append(body);
    if(was){const b=homeButton('Another one',cvHomeChoose);n.querySelector('.home-head').append(b);body.append(el('p','Loading…','muted home-none'))}
    else body.append(el('p','Choose a canvas of one of your projects and it shows here.','muted home-none'));
  }
  if(was&&!cvHome.busy&&Date.now()-cvHome.at>60000)cvHomeRead();
  return cvHome.node;
}
async function cvHomeOpen(){const w=cvHomePick();if(w)await cvOpen({project_id:w.project,path:w.path},{look:true})}
async function cvHomeRead(){
  const was=cvHomePick();if(!was||cvHome.busy)return;cvHome.busy=true;cvHome.at=Date.now();
  try{
    if(cvHome.key!==was.project+' '+was.path){cvHomePanel();if(typeof homePaint==='function')homePaint()}
    const body=cvHome.body,p=await fxLoadProject(was.project),hash=p.manifest[was.path];
    if(body!==cvHome.body)return;
    if(!hash){body.replaceChildren(el('p',was.path+' is not in '+p.name+' any more.','muted home-none'));cvHome.hash='';return}
    if(cvHome.hash===hash+was.path&&cvHome.bd&&body.contains(cvHome.bd.node)){cvLiveRead(cvHome.bd.doc,was.project).then(n=>{if(n&&cvHome.bd)cvHome.bd.soon()},()=>{});return}
    const r=await api('read_file',{project_id:was.project,path:was.path,revision:p.revision,include_base64:false});if(body!==cvHome.body)return;
    const bd=cvBoard({ctx:cvCtx(p,was.path),edit:true,edge:12,label:'Canvas '+was.path});bd.doc=cvParse(r.text);bd.node.classList.remove('cv-edits');bd.node.classList.add('cv-still');bd.node.tabIndex=-1;
    bd.node.onclick=run(()=>cvHomeOpen());
    body.replaceChildren(el('p',was.path+' · '+p.name,'muted small-note'),bd.node);cvHome.bd=bd;cvHome.hash=hash+was.path;requestAnimationFrame(()=>{bd.fit();bd.draw();cvLiveRead(bd.doc,was.project).then(n=>{if(n)bd.soon()},()=>{})});
  }catch(e){if(!cvHome.bd)cvHome.body.replaceChildren(el('p','This canvas could not be read just now: '+e.message,'muted home-none'))}
  finally{cvHome.busy=false}
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>[{label:'Canvas: a board of cards and arrows (whiteboard, mind map, diagram)',hint:'Project',run:run(()=>cvStart())}]);
