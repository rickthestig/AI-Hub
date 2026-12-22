// A page for the node tests of hub 1.231.0 (project_race, home_and_panel, board_redraw, history_pages, lists_ask, ...): smalls_env.js plus the
// small names every portal script leans on, and an api() whose answers a test gives at once (auto) or holds back and lets go later (held).
const {page}=require('./smalls_env.js');
const settle=async(n=150)=>{for(let i=0;i<n;i++)await Promise.resolve()};
// One element against a selector: tag, #id, .class, [data-x], [data-x="v"], [attr="v"], descendant chains and comma lists.
function hits(n,sel){
  return sel.split(',').some(part=>{
    const chain=part.trim().split(/\s+/),one=(x,s)=>(s.match(/^[a-z][\w-]*|[.#][\w-]+|\[[^\]]+\]|:[\w-]+/gi)||[]).every(b=>{
      if(b[0]==='.')return x.classList.contains(b.slice(1));
      if(b[0]==='#')return x.id===b.slice(1);
      if(b[0]==='['){const [,k,v]=/^\[([\w-]+)(?:="?([^"\]]*)"?)?\]$/.exec(b)||[],have=k.startsWith('data-')?x.dataset[k.slice(5).replace(/-(\w)/g,(_,c)=>c.toUpperCase())]:k==='open'?(x.open?'':undefined):x.attrs[k];return v===undefined?have!==undefined:have===v}
      if(b[0]===':')return false;
      return x.tag===b.toLowerCase()});
    if(!one(n,chain[chain.length-1]))return false;
    let up=n.parentNode;
    for(const s of chain.slice(0,-1).reverse()){while(up&&!one(up,s))up=up.parentNode;if(!up)return false;up=up.parentNode}
    return true;
  });
}
const GLOBALS={matchMedia:()=>({matches:false,addEventListener(){}}),AbortSignal:undefined,AbortController:class{constructor(){this.signal={}}abort(){}},Symbol,Error,TypeError,CSS:{escape:x=>x},URL,MutationObserver:class{observe(){}disconnect(){}}};
function env(files,{pre='',ids={},now}={}){
  const p=page({globals:GLOBALS,now});
  // A dialog as a page has it: show() for one beside the page, and its close event also seen by the document's listeners.
  const make=p.make;p.document.createElement=t=>{const n=make(t);n.focus=()=>{p.document.activeElement=n};n.replaceWith=(...xs)=>{const up=n.parentNode;for(const x of xs)up.insertBefore(x,n);n.remove()};Object.defineProperty(n,'isConnected',{get(){return p.html.contains(n)}});n.matches=s=>hits(n,s);n.querySelectorAll=s=>p.walk(n).slice(1).filter(x=>x.tag!=='#text'&&hits(x,s));Object.defineProperty(n,'lastElementChild',{get(){return n.children.filter(c=>c.tag!=='#text').pop()||null}});if(t==='dialog'){n.show=()=>{n.open=true};n.close=()=>{if(!n.open)return;n.open=false;p.fire(p.document,'close',{target:n,stopImmediatePropagation(){}});p.fire(n,'close')}}return n};
  for(const [id,tag] of Object.entries(ids)){const n=p.make(tag||'div');n.id=id;p.main.append(n);if(tag==='select')Object.defineProperty(n,'options',{get(){return n.children}})}
  p.run(`var calls=[],held={},auto=()=>undefined,asked=[],answer=async()=>true,projects=[],current=null,currentView='detail',toasts=[];
   function api(op,a){calls.push([op,a]);return new Promise((y,n)=>{let r;try{r=auto(op,a)}catch(e){return n(e)}if(r!==undefined)y(r);else (held[op]=held[op]||[]).push({a,y,n})})}
   function notice(t,e){toasts.push(t)}
   function el(t,x,c){const n=document.createElement(t);if(x!==undefined)n.textContent=x;if(c)n.className=c;if(t==='select')Object.defineProperty(n,'options',{get(){return n.children}});return n}
   var Option=function(t,v){const o=el('option',t);o.value=v;return o};
   function icon(){return el('span')}function anim(){}function reveal(){}function skelRows(){return []}function skelStats(){return []}function skel(){return el('span')}function emptyState(a,b,c){return el('div',b+(c?' '+c:''))}
   function pill(t){return el('span',t)}function timeEl(){return el('time')}function openDialog(d){d.open=true}function shut(d){d.close()}
   function stat(l,v){return el('div',l+': '+v)}function fmtBytes(n){return n+' B'}function date(){return 'd'}function fmtTime(){return 'then'}function ago(){return 'ago'}function setCount(id,n){$(id).textContent=n?String(n):''}
   async function portalWho(){return {hub_account:true}}function motionOK(){return false}
   function view(n){currentView=n}
   async function askYesNo(o){asked.push(o);return answer(o)}async function askText(o){asked.push(o);return answer(o)}var askTyped=askYesNo;`);
  p.load('js/helpers.js');   // the real countNoun, projectStill, busyHandler, fold and the rest
  if(pre)p.run(pre);
  for(const f of files)p.load(f);
  p.flat=n=>p.walk(typeof n==='string'?p.nodes[n]:n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' | ');
  p.button=(root,label)=>p.walk(typeof root==='string'?p.nodes[root]:root).find(x=>x.tag==='button'&&(label instanceof RegExp?label.test(x.textContent):x.textContent===label));
  return p;
}
module.exports={env,settle};
