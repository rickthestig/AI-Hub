/* What search finds (Research library): a title and a text for everything the plugin keeps, for people and for agents, and the ids. Runs in node too. */
import {fold,tidy} from './text.mjs';
import {full,short} from './names.mjs';
import {nameOf} from './metadata.mjs';
const cut=(s,n)=>{s=String(s||'');return s.length>n?s.slice(0,n-1)+'…':s};
/** A short steady number for a text, so that two people who open the same file make the same entry. */
export function hashOf(s){let a=0xdeadbeef,b=0x41c6ce57;for(let i=0;i<s.length;i++){const c=s.charCodeAt(i);a=Math.imul(a^c,2654435761);b=Math.imul(b^c,1597334677)}a=Math.imul(a^a>>>16,2246822507)^Math.imul(b^b>>>13,3266489909);b=Math.imul(b^b>>>16,2246822507)^Math.imul(a^a>>>13,3266489909);return ((b>>>0).toString(16).padStart(8,'0')+(a>>>0).toString(16).padStart(8,'0'))}
export const newId=()=>[...crypto.getRandomValues(new Uint8Array(6))].map(b=>b.toString(16).padStart(2,'0')).join('');
export const STATES=[['toread','To read'],['reading','Reading'],['read','Read']],stateName=s=>(STATES.find(x=>x[0]===s)||STATES[0])[1];
export const titleOf=p=>p.title||nameOf(p.file?.path);
export const byline=p=>[p.authors?.length?short(p.authors)+(p.more&&p.authors.length<3?' et al.':''):'',p.year,p.venue||(p.arxiv?'arXiv':'')].filter(Boolean).join(', ');
export const paperItem=p=>({title:cut(titleOf(p),200),text:[(p.authors||[]).map(full).join(', '),[p.year,p.venue].filter(Boolean).join(', '),p.key&&'Citation key: '+p.key,p.doi&&'DOI: '+p.doi,p.arxiv&&'arXiv: '+p.arxiv,p.tags?.length&&'Tags: '+p.tags.join(', '),'State: '+stateName(p.state),p.file?.path&&'File: '+p.file.path,p.abstract].filter(Boolean).join('\n')});
export const markItem=(h,p)=>({title:cut(`Highlight on page ${h.label||h.page} of ${titleOf(p)}`,200),text:[h.quote,h.note&&'Note: '+h.note].filter(Boolean).join('\n')});
export const noteItem=(n,p)=>({title:cut(`Note on ${n.page?'page '+(n.label||n.page)+' of ':''}${titleOf(p)}`,200),text:noteText(n)});
export const pageItem=(p,page,text)=>({id:`${p.id}.${String(page).padStart(5,'0')}`,value:{paper:p.id,page,text},title:cut(`Page ${page} of ${titleOf(p)}`,200),text,auto:true});
/** A note's words, also when an agent saved it in another shape. */
export const noteText=n=>typeof n==='string'?n:String(n?.text??n?.note??n?.markdown??n?.summary??'');
/** Whether an agent made an item. The hub says who made it (made_by, made_agent) and who saved it last (by, agent). */
export const byAgent=it=>{const b=it?.by;return !!it?.value?.agent||!!(it?.made_agent??it?.agent)||(typeof b==='object'&&b?b.kind==='agent'||!!b.agent:/^agent\b/i.test(String(b||'')))};
export const byName=it=>{const b=it?.made_by||it?.by;return String((typeof b==='object'&&b?b.name||b.agent||b.label:b)||'').replace(/^(?:agent|person|user):\s*/i,'')};
/** Who added an item and who changed it last, when an agent had a hand in it; else ''. */
export const hands=it=>{
  if(!it?.made_agent&&!it?.agent)return '';const who=(name,agent)=>agent?(name?`${name}, an agent`:'an agent'):name||'a person';
  return `Added by ${who(it.made_by,it.made_agent)}.`+(it.rev>1&&(it.by!==it.made_by||!it.agent!==!it.made_agent)?` Last changed by ${who(typeof it.by==='string'?it.by:'',it.agent)}.`:'');
};
/* ---- finding in the list ---- */
const hays=new WeakMap();
const hay=p=>{let h=hays.get(p);if(!h){h=fold([titleOf(p),(p.authors||[]).map(full).join(' '),p.year,p.venue,p.key,(p.tags||[]).join(' '),p.doi,p.arxiv,p.file?.path,p.abstract].filter(Boolean).join(' ')).text;hays.set(p,h)}return h};
/** rows: [{id,value}]; how: {words,state,tag,year,collection:Set|null,sort} */
export function sift(rows,how={}){
  const words=fold(how.words||'').text.split(' ').filter(Boolean);
  const got=rows.filter(({id,value:p})=>(!how.state||(p.state||'toread')===how.state)&&(!how.tag||(p.tags||[]).includes(how.tag))&&(!how.year||(how.year==='none'?!p.year:String(p.year)===how.year))&&(!how.collection||how.collection.has(id))&&(!words.length||words.every(w=>hay(p).includes(w))));
  const text=(a,b)=>a.localeCompare(b,undefined,{sensitivity:'base',numeric:true}),title=(a,b)=>text(titleOf(a.value),titleOf(b.value)),blank=(a,b,k)=>!k(a)-!k(b);
  const who=r=>short(r.value.authors),year=r=>+r.value.year||0,added=r=>r.value.added||0,by={title,author:(a,b)=>blank(a,b,who)||text(who(a),who(b))||year(b)-year(a)||title(a,b),year:(a,b)=>year(b)-year(a)||title(a,b),added:(a,b)=>added(b)-added(a)||title(a,b)};
  return got.sort(by[how.sort]||by.added);
}
/** The tags and years in use, for the choices of the filter. */
export function choices(rows){
  const tags=new Map(),years=new Set();for(const {value:p} of rows){for(const t of p.tags||[])tags.set(t,(tags.get(t)||0)+1);years.add(p.year?String(p.year):'none')}
  return {tags:[...tags].sort((a,b)=>a[0].localeCompare(b[0])),years:[...years].sort((a,b)=>(a==='none')-(b==='none')||b-a)};
}
/* ---- highlights and notes as Markdown ---- */
const quoteMd=s=>tidy(s).replace(/([\\`*_<>[\]])/g,'\\$1');
/** One paper's highlights and notes, in the order of its pages. ref: the reference as text. */
export function toMarkdown(p,marks,notes,ref){
  const out=[`# ${quoteMd(titleOf(p))}`,'',ref,''],whole=notes.filter(n=>!n.value?.page),said=n=>(byAgent(n)?`*Written by an agent${byName(n)?' ('+quoteMd(byName(n))+')':''}.*\n\n`:'')+noteText(n.value).trim();
  if(whole.length)out.push('## Notes','',...whole.flatMap(n=>[said(n),'']));
  const on=[...marks.map(h=>({page:h.value.page,y:h.value.rects?.[0]?.[1]??0,label:h.value.label,md:`> ${quoteMd(h.value.quote)}${h.value.note?'\n\n'+h.value.note.trim():''}`})),...notes.filter(n=>n.value?.page).map(n=>({page:n.value.page,y:2,label:n.value.label,md:said(n)}))].sort((a,b)=>a.page-b.page||a.y-b.y);
  if(on.length)out.push('## By page','');
  let at=0;for(const x of on){if(x.page!==at)out.push(`### Page ${x.label||x.page}`,'');at=x.page;out.push(x.md,'')}
  return out.join('\n').replace(/\n{3,}/g,'\n\n').trim()+'\n';
}
/** A file name from a title. */
export const slug=(s,most=60)=>fold(s).text.replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-+|-+$/g,'').slice(0,most).replace(/-+$/,'')||'paper';
