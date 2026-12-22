/* Formatting and busy-state helpers used across the portal (bytes, durations, busy buttons, counting figures, stat tiles). */
/* ---- Helpers ---- */
function fmtBytes(n){
  if(typeof n!=='number'||!isFinite(n))return '—';
  const units=['B','KiB','MiB','GiB','TiB'];
  let i=0;
  while(n>=1024&&i<units.length-1){n/=1024;i++}
  return (i===0?String(n):n.toFixed(n>=100?0:1))+' '+units[i];
}
/* "1 file", "3 files" (hub 1.210.1). Its own name on purpose: widgets.js, clashes.js and ui/core.js each keep a plural() of their own that
   the other portal scripts cannot see. */
function countNoun(n,one,many){return n+' '+(n===1?one:(many||one+'s'))}
function dur(s){
  if(s<3600)return Math.floor(s/60)+' min';
  if(s<86400)return Math.floor(s/3600)+' h';
  return Math.floor(s/86400)+' d '+Math.floor(s%86400/3600)+' h';
}
async function withBusy(btn,fn){
  const was=btn.disabled;
  btn.disabled=true;btn.setAttribute('aria-busy','true');
  try{await fn()}finally{btn.disabled=was;btn.removeAttribute('aria-busy')}
}
function busyHandler(btn,fn){return run(()=>withBusy(btn,fn))}
// Figures count up from their previous value (or 0) the first time they are shown or when they change.
const shownStats=new Map();
function countUp(node,key,value){
  const text=String(value),m=/^(\d+(?:\.\d+)?)(.*)$/s.exec(text),prev=shownStats.get(key);
  shownStats.set(key,text);
  node.textContent=text;
  if(!m||prev===text||!motionOK())return;
  const to=parseFloat(m[1]),dec=(m[1].split('.')[1]||'').length,pm=prev&&/^(\d+(?:\.\d+)?)/.exec(prev);
  const from=pm&&prev.slice(pm[1].length)===m[2]?parseFloat(pm[1]):0;
  if(from===to)return;
  const t0=performance.now(),D=700;let done=false;
  const finish=()=>{done=true;node.textContent=text};
  const step=now=>{
    if(done)return;
    const p=Math.max(0,Math.min(1,(now-t0)/D)),e=1-Math.pow(1-p,3);
    if(p>=1)return finish();
    node.textContent=(from+(to-from)*e).toFixed(dec)+m[2];
    requestAnimationFrame(step);
  };
  node.textContent=from.toFixed(dec)+m[2];
  requestAnimationFrame(step);
  setTimeout(finish,D+150); // the final value never depends on frames being rendered (background tabs, headless)
}
function stat(label,value,cls,opts={}){
  const box=el('div',undefined,'stat'+(cls?' '+cls:''));
  const strong=el('strong');
  if(opts.count===false)strong.textContent=String(value);else countUp(strong,(opts.scope||'')+label,value);
  box.append(strong,el('small',label,'muted'));
  if(opts.sub)box.append(el('span',opts.sub,'stat-sub'));
  return box;
}
/* ---- Long lists: show the first few rows and a button for the rest. The choice is kept per list while the page is open.
   rows: the rows to fold (default: the box's children); pin(row): rows always shown (a failed task, the open revision). ---- */
const foldOpen=new Set();
function fold(box,{keep=2,rows,noun='items',key,pin}={}){
  if(!box)return;
  if(box._foldBtn){box._foldBtn.remove();box._foldBtn=null}
  const list=rows||[...box.children];
  const extra=list.filter((r,i)=>i>=keep&&!(pin&&pin(r)));
  if(extra.length<2){for(const r of extra)r.hidden=false;return}   // one more row is shorter than a button
  const k=key||box.id;
  const btn=el('button',undefined,'fold-toggle ghost sm');btn.type='button';
  const paint=()=>{
    const open=foldOpen.has(k);
    for(const r of extra)r.hidden=!open;
    btn.textContent=open?'Show fewer':`Show all ${list.length} ${noun}`;
    btn.setAttribute('aria-expanded',String(open));
  };
  btn.onclick=()=>{if(foldOpen.has(k))foldOpen.delete(k);else foldOpen.add(k);paint()};
  paint();
  box.after(btn);
  box._foldBtn=btn;
}
