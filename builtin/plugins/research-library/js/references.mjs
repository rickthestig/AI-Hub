/* A paper as a reference in APA (7th), IEEE and ACM style (Research library). Runs in node too. A reference is a list of [text, italic], so the page can show it and the
   clipboard gets plain words. What is missing is left out; nothing is made up. */
import {initials,full,last,short} from './names.mjs';
export const STYLES=[['apa','APA'],['ieee','IEEE'],['acm','ACM']];
const range=p=>String(p||'').replace(/\s*[-\u2013\u2014]+\s*/g,'\u2013'),many=p=>/[\u2013,]/.test(range(p)),stop=s=>/[.?!]$/.test(s)?s:s+'.';
const link=p=>p.doi?'https://doi.org/'+p.doi:p.arxiv&&!p.url?'https://arxiv.org/abs/'+p.arxiv:p.url||'';
const where=p=>p.venue||(p.arxiv?'arXiv':''),inside=p=>['inproceedings','incollection'].includes(p.type),alone=p=>['book','phdthesis','mastersthesis','techreport'].includes(p.type);
const thesis=p=>p.type==='phdthesis'?'Doctoral dissertation':p.type==='mastersthesis'?"Master's thesis":'';
const listed=(a,and,comma=true)=>a.length<2?a.join(''):a.length===2?a.join(` ${and} `):a.slice(0,-1).join(', ')+(comma?', ':' ')+and+' '+a.at(-1);
/** The authors; the source itself may say that there are others. */
const more=(p,a,last)=>p.more?a.join(', ')+', et al.':last();
/** Pieces with words, joined; a piece is a string or [string, italic]. */
const put=(...parts)=>{const out=[];for(const p of parts.flat(1)){if(!p)continue;const [t,i]=Array.isArray(p)?p:[p,false];if(!t)continue;const l=out.at(-1);if(l&&l[1]===!!i)l[0]+=t;else out.push([t,!!i])}return out};
const it=s=>[[s,true]];
function apa(p){
  const one=n=>n.literal||[last(n)+(n.given?', '+initials(n.given):''),n.suffix].filter(Boolean).join(', '),a=(p.authors||[]).map(one);
  const who=more(p,a,()=>a.length>20?a.slice(0,19).join(', ')+', … '+a.at(-1):a.length===2?a.join(', & '):listed(a,'&')),year=` (${p.year||'n.d.'}). `,title=p.title||'Untitled',by=p.publisher||'';
  const head=t=>who?put(stop(who),year,t,' '):put(t,year);
  const end=link(p);
  if(alone(p)){const kind=thesis(p),note=kind?` [${kind}${p.venue||by?', '+(p.venue||by):''}].`:p.edition?` (${p.edition} ed.).`:'.';return put(who?[stop(who),year,[title,true],note]:[[title,true],note,year.trimEnd()],kind?'':by?' '+stop(by):'',end?' '+end:'')}
  if(inside(p))return put(head(stop(title)),p.venue?['In ',...it(p.venue),p.pages?` (${many(p.pages)?'pp':'p'}. ${range(p.pages)}).`:'.']:'',by?' '+stop(by):'',end?' '+end:'');
  const j=where(p);
  if(!j)return put(head(stop(title)),end);
  if(!p.venue&&p.arxiv)return put(who?[stop(who),year,[title,true],` (arXiv:${p.arxiv}). arXiv.`]:[[title,true],` (arXiv:${p.arxiv}).`,year,'arXiv.'],end?' '+end:'');
  return put(head(stop(title)),it(j),p.volume?[', ',...it(p.volume)]:'',p.issue?(p.volume?`(${p.issue})`:`, (${p.issue})`):'',p.pages?', '+range(p.pages):'','.',end?' '+end:'');
}
function ieee(p){
  const one=n=>n.literal||[initials(n.given),last(n)].filter(Boolean).join(' ')+(n.suffix?' '+n.suffix:''),a=(p.authors||[]).map(one),who=a.length>6?a[0]+' et al.':more(p,a,()=>listed(a,'and')),title=p.title||'Untitled',year=p.year?String(p.year):'';
  const pages=p.pages?`${many(p.pages)?'pp':'p'}. ${range(p.pages)}`:'',end=p.doi?'doi: '+p.doi:p.url?'[Online]. Available: '+p.url:'',lead=who?who+', ':'';
  const rest=(...x)=>{const got=x.filter(Boolean);return got.length?got.join(', ')+'.':''},tailOf=(...x)=>rest(...x,p.doi?end:'')+(end&&!p.doi?' '+end:'');
  if(alone(p)&&!thesis(p))return put(lead,it(title),p.edition?`, ${p.edition} ed. `:/[?!.]$/.test(title)?' ':'. ',tailOf(p.publisher||p.venue,year));
  const quoted=lead+'\u201c'+title+(/[?!]$/.test(title)?'':',')+'\u201d ';
  if(thesis(p))return put(quoted,tailOf(p.type==='phdthesis'?'Ph.D. dissertation':"M.S. thesis",p.venue||p.publisher,year));
  if(inside(p))return put(quoted,p.venue?['in ',...it(p.venue),', ']:'',tailOf(year,pages));
  if(!p.venue&&p.arxiv)return put(quoted,tailOf(year,'arXiv:'+p.arxiv));
  return put(quoted,p.venue?[...it(p.venue),', ']:'',tailOf(p.volume?'vol. '+p.volume:'',p.issue?'no. '+p.issue:'',pages,year));
}
function acm(p){
  const a=(p.authors||[]).map(full),who=more(p,a,()=>listed(a,'and')),title=p.title||'Untitled',end=link(p),year=p.year?stop(String(p.year)):'n.d.',lead=who?stop(who)+' '+year+' ':year+' ';
  if(alone(p))return put(lead,it(title),thesis(p)?`. ${p.type==='phdthesis'?'Ph.D. Dissertation':"Master's thesis"}.`:p.edition?` (${p.edition} ed.).`:/[?!.]$/.test(title)?'':'.',p.publisher||p.venue?' '+stop(p.publisher||p.venue):'',end?' '+end:'');
  if(inside(p))return put(lead,stop(title)+' ',p.venue?['In ',...it(p.venue),'.']:'',p.publisher||p.pages?' '+[p.publisher,range(p.pages)].filter(Boolean).join(', ')+'.':'',end?' '+end:'');
  if(!p.venue)return put(lead,stop(title)+' ',p.arxiv?`arXiv:${p.arxiv}.`:'',end?' '+end:'');
  return put(lead,stop(title)+' ',it(p.venue),p.volume||p.issue?' '+[p.volume,p.issue].filter(Boolean).join(', '):'',p.year?` (${p.year})`:'',p.pages?', '+range(p.pages):'','.',end?' '+end:'');
}
const MAKE={apa,ieee,acm};
export const reference=(p,style='apa')=>(MAKE[style]||apa)(p||{});
export const plain=parts=>parts.map(x=>x[0]).join('').replace(/ {2,}/g,' ').trim();
/** Words from a paper to paste into one's own text: the quotation, where it stands, and the reference under it. */
export function quotation(p,quote,page,style='apa'){
  const at=page?`p. ${page}`:'',ref=plain(reference(p,style)),q='\u201c'+String(quote||'').trim()+'\u201d';
  if(style==='apa')return `${q} (${[p.authors?.length?short(p.authors,'&'):p.title||'Untitled',p.year||'n.d.',at].filter(Boolean).join(', ')})\n\n${ref}`;
  return `${q} [${['1',at].filter(Boolean).join(', ')}]\n\n[1] ${ref}`;
}
