/* What you typed and did not send, through a reload (hub 1.305.0; docs/my-words.md, What you typed comes back). One small keeper for the boxes that lose
   their words when the page goes away: the reply to an agent, Edit task, Add, a new memory and memory edits, a routine or saved prompt, a checkpoint,
   a quick task, Request changes. Talk, quick notes, notes on files and the canvas have had theirs since they were made.
   What must hold here:
   - A draft is kept in this browser under this hub's address and your account, for 30 days, WD_KEPT at most, and is gone once it was sent. Before the hub said
     who you are, or when the browser keeps nothing, it lasts for this visit (wdHeld).
   - Only boxes that are named here by their own scripts are kept: never a password box, and never a text that looks like it holds a password or a key
     (static/js/bring-in-read.js knows the shapes): that one stays in memory.
   - One line says that it is back, with Start fresh (wdBack). Nothing is sent by itself.
   Loaded before the scripts that use it. Every top-level name here and in my-words.js and use-again.js starts with wd or WD. */
const WD_DAYS=30,WD_KEPT=80,WD_HEAD='aihub.draft|',WD_FILES=20*3600000;   // files that wait at the hub do so for a day: after 20 hours a draft no longer counts on them
const wdHeld=new Map();   // key -> what the browser would not keep, for this visit
let wdTidied='';
function wdWho(){return typeof prefAccount==='function'?prefAccount():''}
/* Once the hub said who you are. */
async function wdReady(){if(!wdWho()&&typeof portalWho==='function')try{await portalWho()}catch(e){}return wdWho()}
function wdAt(who){return WD_HEAD+location.pathname.replace(/[^/]*$/,'')+'|'+encodeURIComponent(who)+'|'}
function wdSecret(v){if(typeof v==='string')return typeof bringInBlank==='function'&&bringInBlank(v)!==v;return !!v&&typeof v==='object'&&Object.values(v).some(wdSecret)}
/* Old ones go, and the oldest above WD_KEPT. */
function wdTidy(start){
  const mine=[];
  for(let i=localStorage.length-1;i>=0;i--){
    const k=localStorage.key(i);if(!k||!k.startsWith(WD_HEAD))continue;
    let at=0;try{at=JSON.parse(localStorage.getItem(k)).at||0}catch(e){}
    if(!(Date.now()-at<WD_DAYS*86400000))localStorage.removeItem(k);else if(k.startsWith(start))mine.push([at,k]);
  }
  for(const [,k] of mine.sort((a,b)=>b[0]-a[0]).slice(WD_KEPT-1))localStorage.removeItem(k);
}
function wdDraftGet(key){const d=wdDraftAll(key);return d?d.v:null}
function wdDraftAll(key){   // {v, at}, or null
  if(wdHeld.has(key))return wdHeld.get(key);
  const who=wdWho();if(!who)return null;
  try{const d=JSON.parse(localStorage.getItem(wdAt(who)+key)||'null');return d&&d.v&&Date.now()-d.at<WD_DAYS*86400000?d:null}catch(e){return null}
}
function wdDraftPut(key,v){   // v: anything JSON holds; null forgets it
  const who=wdWho(),d={v,at:Date.now()};wdHeld.delete(key);
  if(v===null||v===undefined){try{if(who)localStorage.removeItem(wdAt(who)+key)}catch(e){}return}
  if(!who||wdSecret(v)){wdHeld.set(key,d);if(who)try{localStorage.removeItem(wdAt(who)+key)}catch(e){}return}
  const at=wdAt(who);
  try{if(wdTidied!==at){wdTidied=at;wdTidy(at)}localStorage.setItem(at+key,JSON.stringify(d))}
  catch(e){try{wdTidy(at);localStorage.setItem(at+key,JSON.stringify(d))}catch(x){wdHeld.set(key,d)}}
}
/* For a script that keeps its drafts in a Map by id: the same four words, and they outlive the page. */
function wdStore(kind){return {get:id=>wdDraftGet(kind+':'+id)??undefined,set(id,v){wdDraftPut(kind+':'+id,v);return this},delete(id){wdDraftPut(kind+':'+id,null)},has:id=>wdDraftGet(kind+':'+id)!==null}}
/* The one line. fresh() empties the boxes. */
function wdBack(fresh,text){
  const p=el('p',(text||'What you typed before is back.')+' ','muted small-note wd-back'),b=el('button','Start fresh','sm');b.type='button';b.onclick=()=>{p.remove();fresh()};
  p.setAttribute('role','status');p.append(b);return p;
}
function wdValue(n){return n.type==='checkbox'?n.checked:n.value}
function wdPut(n,v){
  if(n.type==='checkbox'){n.checked=!!v;return}
  if(n.tagName!=='SELECT'){n.value=v;return}
  for(const o of [...n.options])if(o.dataset&&o.dataset.wdGone)o.remove();
  if(n.dataset)delete n.dataset.want;if([...n.options].some(o=>o.value===v)||!v){n.value=v;return}
  // Its list comes later (wdWant), or the choice is gone: it stands there as itself and never turns into another one, such as any computer or every project. The hub refuses what it does not know.
  const o=new Option('As before (not in the list now)',v);o.dataset.wdGone='1';n.append(o);n.value=v;n.dataset.want=v;
}
/* A menu that was filled: the choice that waited for it. */
function wdWant(n){if(!n||!n.dataset||n.dataset.want===undefined)return false;wdPut(n,n.dataset.want);return n.dataset.want===undefined}
function wdSaid(n){n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}))}   // what hangs on the box (blanks, what a menu shows) follows
/* Keep a form. fields: {name: box}; into: where the line goes, on top; files: its rfBox; old: the form changes something that is on the hub, and only what you changed goes on top of it; left(): what is chosen beside these fields and does not come back, in words. Gives {sent(), typed(), put(values)}: sent() once it is at the hub. */
function wdDraft({key,fields,into,files,old,fresh,left}){
  const names=Object.keys(fields).filter(k=>fields[k]&&fields[k].type!=='password'),read=()=>Object.fromEntries(names.map(k=>[k,wdValue(fields[k])])),start=read();
  let line=null,quiet=false,touched=false,kept=null;
  const same=(a,b)=>names.every(k=>a[k]===undefined||b[k]===undefined||a[k]===b[k]),bare=v=>same(v,start),words=k=>fields[k].tagName==='TEXTAREA'||(fields[k].tagName==='INPUT'&&/^(text|)$/.test(fields[k].type||'')),worth=v=>old?!bare(v):names.some(k=>words(k)&&v[k]&&v[k]!==start[k]);   // worth: a menu alone is no draft of something new
  const put=v=>{quiet=true;try{for(const k of names)if(v[k]!==undefined)wdPut(fields[k],v[k]);for(const k of names)wdSaid(fields[k])}finally{quiet=false}};
  const typed=()=>{
    if(quiet)return;const now=read(),has=files?files.kept():[];
    for(const k of names){const w=fields[k].dataset&&fields[k].dataset.want;if(w!==undefined)now[k]=w}   // a menu still being filled: what was picked before
    wdDraftPut(key,!worth(now)&&!has.length?null:{now,start:kept?kept.start:start,...(left&&left()?{left:left()}:{}),...(has.length?{files:has}:{})});
  };
  const heard=e=>{if(quiet)return;touched=true;if(e&&e.type==='change'&&e.target.dataset)delete e.target.dataset.want;typed()};
  const gone=()=>{if(line){line.remove();line=null}};
  const back=()=>{
    const d=wdDraftAll(key),v=d&&d.v;if(!v||!v.now||touched)return;
    const list=files&&Array.isArray(v.files)?v.files:[],late=list.length&&Date.now()-d.at>WD_FILES;
    let now=v.now,from=v.start,other=false,more=false;
    if(old&&from){   // what you did not touch is the hub's, as it is now
      const mine=names.filter(k=>now[k]!==undefined&&now[k]!==from[k]),its=k=>from[k]!==undefined&&from[k]!==start[k];other=mine.some(its);more=!other&&names.some(its);
      now={...start,...Object.fromEntries(mine.map(k=>[k,now[k]]))};from={...start,...Object.fromEntries(mine.map(k=>[k,from[k]]))};
    }
    if(!worth(now)&&!list.length)return;
    kept={...v,start:from};put(now);if(list.length&&!late)files.have(list);
    gone();line=wdBack(()=>{line=null;kept=null;wdDraftPut(key,null);put(start);if(files)files.clear();wdDraftPut(key,null);if(fresh)fresh();const n=fields[names[0]];if(n&&n.focus)n.focus()},
      'What you typed before is back.'+(other?' It changed on the hub since: saving puts yours in its place.':more?' It is on top of what changed on the hub since.':'')+(v.left?' '+v.left:'')+(late?' Its files are not: add them again.':''));
    if(into)into.prepend(line);
  };
  back();if(!wdWho())wdReady().then(()=>{if(!line)back()});
  for(const k of names){fields[k].addEventListener('input',heard);fields[k].addEventListener('change',heard)}
  return {typed,put(v){touched=true;put({...start,...v});gone();typed()},sent(){wdDraftPut(key,null);kept=null;gone()},has:()=>worth(read())||!!(files&&files.count())};
}
