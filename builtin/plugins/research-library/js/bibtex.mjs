/* BibTeX in and out (Research library). Runs in node too. Reading forgives: one broken entry is named with its line and the others still come in.
   Accents come in as letters and go out as LaTeX, which both BibTeX and biber read. */
import {readName,nameLine,last} from './names.mjs';
import {fold} from './text.mjs';
const MONTHS=Object.fromEntries('jan feb mar apr may jun jul aug sep oct nov dec'.split(' ').map((m,i)=>[m,String(i+1)]));
const ACCENT={'`':'\u0300',"'":'\u0301','^':'\u0302','~':'\u0303','=':'\u0304','u':'\u0306','.':'\u0307','"':'\u0308','r':'\u030a','H':'\u030b','v':'\u030c','d':'\u0323','c':'\u0327','k':'\u0328','b':'\u0331'};
const LETTER={ss:'ß',o:'ø',O:'Ø',l:'ł',L:'Ł',ae:'æ',AE:'Æ',oe:'œ',OE:'Œ',aa:'å',AA:'Å',i:'ı',j:'ȷ',dh:'ð',DH:'Ð',th:'þ',TH:'Þ',dj:'đ',DJ:'Đ',textendash:'–',textemdash:'—',textquoteright:'’',textquoteleft:'‘',ldots:'…',dots:'…',textregistered:'®',texttrademark:'™',copyright:'©',textasciitilde:'\ue004',textbackslash:'\ue005',S:'§'};
const OUT=Object.fromEntries(Object.entries(LETTER).filter(([k])=>!/^(?:i|j|text(?:asciitilde|backslash)|dots)$/.test(k)).map(([k,v])=>[v,`{\\${k}}`])),MARK=Object.fromEntries(Object.entries(ACCENT).map(([k,v])=>[v,k]));
/** LaTeX to plain letters. Formulas between $ stay as they are. */
export function fromTex(s,{braces=false}={}){
  const maths=[];
  s=String(s??'').replace(/(?<!\\)\$[^$]*\$/g,m=>{maths.push(m);return `\ue000${maths.length-1}\ue001`});
  s=s.replace(/\\([`'^~=."])\s*(?:\{\s*(\\?[a-zA-Z])\s*\}|(\\?[a-zA-Z]))/g,(_,a,x,y)=>mark(x||y,a)).replace(/\\([uvHcdbkr])(?:\s*\{\s*(\\?[a-zA-Z])\s*\}|\s+(\\?[a-zA-Z])(?![a-zA-Z]))/g,(_,a,x,y)=>mark(x||y,a));
  s=s.replace(/\\(?:emph|text(?:it|bf|sc|rm|tt|sf|up|sl|normal)?|mbox|url|uppercase|MakeUppercase)\s*\{([^{}]*)\}/g,'$1').replace(/\\href\s*\{[^{}]*\}\s*\{([^{}]*)\}/g,'$1').replace(/\{\\(?:it|bf|em|sc|rm|tt)\s+([^{}]*)\}/g,'$1');
  s=s.replace(/\\([a-zA-Z]+)(?:\{\}|\s+|(?![a-zA-Z]))/g,(m,w)=>LETTER[w]??'').replace(/\\([&%$#_{}])/g,(_,c)=>c==='{'?'\ue002':c==='}'?'\ue003':c).replace(/\\[,;:! ]/g,' ').replace(/\\\\/g,' ');
  s=s.replace(/~/g,' ').replace(/---/g,'—').replace(/--/g,'–').replace(/``/g,'“').replace(/''/g,'”');
  if(!braces)s=s.replace(/[{}]/g,'');
  return s.replace(/\ue004/g,'~').replace(/\ue005/g,'\\').replace(/\ue002/g,'{').replace(/\ue003/g,'}').replace(/\ue000(\d+)\ue001/g,(_,n)=>maths[n]).normalize('NFC').replace(/\s+/g,' ').trim();
}
const mark=(c,a)=>(c==='\\i'?'i':c==='\\j'?'j':c.replace('\\',''))+ACCENT[a];
/** Plain letters to LaTeX. What has no LaTeX word stays as it is. */
export function toTex(s){
  return String(s??'').split(/((?<!\\)\$[^$\s](?:[^$]*[^$\s])?\$)/).map((part,i)=>i%2?part:[...part].map(c=>{
    if('&%$#_{}'.includes(c))return '\\'+c;if(c==='\\')return '{\\textbackslash}';if(c==='~')return '{\\textasciitilde}';
    if(c<'\x80')return c;if(c==='–')return '--';if(c==='—')return '---';if(c==='“')return '``';if(c==='”')return "''";if(c==='’')return "'";if(c==='‘')return '`';if(OUT[c])return OUT[c];
    const d=c.normalize('NFD');return d.length===2&&/[a-zA-Z]/.test(d[0])&&MARK[d[1]]?`{\\${MARK[d[1]]}${/[a-zA-Z]/.test(MARK[d[1]])?`{${d[0]}}`:d[0]}}`:c}).join('')).join('');
}
/** Reads a .bib text -> {entries:[{type,key,fields,line}], problems:[{line,message}]}. */
export function readBib(text){
  text=String(text??'').replace(/^\ufeff/,'');
  const entries=[],problems=[],macros={...MONTHS};let i=0;
  const lineAt=n=>{let l=1;for(let k=text.indexOf('\n');k>=0&&k<n;k=text.indexOf('\n',k+1))l++;return l};
  const space=()=>{for(;;){while(i<text.length&&/\s/.test(text[i]))i++;if(text[i]!=='%')return;while(i<text.length&&text[i]!=='\n')i++}};
  const need=(ok,what)=>{if(!ok)throw Error(what)};
  const braced=()=>{let deep=0;const from=i+1;for(;i<text.length;i++){if(text[i]==='\\'){i++;continue}if(text[i]==='{')deep++;else if(text[i]==='}'&&!--deep)return text.slice(from,i++)}throw Error('a { is never closed')};
  const quoted=()=>{let deep=0;const from=++i;for(;i<text.length;i++){if(text[i]==='\\'){i++;continue}if(text[i]==='{')deep++;else if(text[i]==='}')deep--;else if(text[i]==='"'&&deep<=0)return text.slice(from,i++)}throw Error('a " is never closed')};
  const word=re=>{const m=re.exec(text.slice(i,i+300));if(m)i+=m[0].length;return m?m[0]:''};
  const value=()=>{let out='';for(;;){space();if(text[i]==='{')out+=braced();else if(text[i]==='"')out+=quoted();else{const w=word(/^[^\s,#{}()"=]+/);need(w,'a value is missing');out+=/^\d+$/.test(w)?w:macros[w.toLowerCase()]??w}space();if(text[i]!=='#')return out;i++}};
  while((i=text.indexOf('@',i))>=0){
    const start=i++;let type='';
    try{
      type=word(/^\s*[a-zA-Z]+/).trim().toLowerCase();space();if(!type||!'{('.includes(text[i]||' '))continue;
      if(type==='comment'||type==='preamble'){if(text[i]==='{')braced();continue}
      const end=text[i++]==='{'?'}':')';space();
      if(type==='string'){const k=word(/^[^\s=,{}()]+/);space();need(text[i]==='=','= is missing');i++;macros[k.toLowerCase()]=value();space();if(text[i]===end)i++;continue}
      const key=word(end==='}'?/^[^\s,}]*/:/^[^\s,)]*/);space();const fields={};
      while(text[i]===','){i++;space();if(text[i]===end)break;const f=word(/^[^\s=,{}()"#]+/).toLowerCase();need(f,'a field\'s name is missing');space();need(text[i]==='=',`= is missing after ${f}`);i++;const v=value();if(!(f in fields))fields[f]=v;space()}
      need(text[i]===end,text[i]===undefined?'the entry is never closed':'a comma is missing');i++;
      entries.push({type,key,fields,line:lineAt(start)});
    }catch(e){
      problems.push({line:lineAt(start),message:e.message});
      const next=/\n\s*@[a-zA-Z]+\s*[{(]/g;next.lastIndex=start+1;const m=next.exec(text);i=m?m.index+1:text.length;
    }
  }
  return {entries,problems};
}
const splitAnd=s=>{const out=[];let deep=0,from=0;for(let i=0;i<s.length;i++){if(s[i]==='{')deep++;else if(s[i]==='}')deep--;else if(!deep&&/^\s+and\s+/i.test(s.slice(i,i+20))){out.push(s.slice(from,i));i+=/^\s+and\s+/i.exec(s.slice(i))[0].length-1;from=i+1}}out.push(s.slice(from));return out.map(x=>x.trim()).filter(Boolean)};
const TYPES={article:'article',inproceedings:'inproceedings',conference:'inproceedings',proceedings:'book',book:'book',mvbook:'book',booklet:'book',inbook:'incollection',incollection:'incollection',phdthesis:'phdthesis',thesis:'phdthesis',mastersthesis:'mastersthesis',techreport:'techreport',report:'techreport'};
const USED=['title','author','year','date','month','journal','journaltitle','booktitle','school','institution','volume','number','issue','pages','publisher','edition','doi','eprint','archiveprefix','eprinttype','primaryclass','url','abstract','keywords'];
/** A BibTeX entry as a paper. Fields the library has no place for are kept in extra and go out again. */
export function toPaper({type,key,fields:f}){
  const t=k=>fromTex(f[k]),p={type:TYPES[type]||'misc',key:key||''};
  if(type==='thesis'&&/master|mathesis/i.test(f.type||''))p.type='mastersthesis';
  const names=splitAnd(f.author||''),people=names.filter(x=>x.toLowerCase()!=='others').map(x=>readName(fromTex(x,{braces:/^\{.*\}$/.test(x)&&!/^\{\\/.test(x)}))).filter(Boolean);
  const doi=/10\.\d{4,9}\/\S+/.exec(t('doi')||(/doi\.org/.test(f.url||'')?t('url'):''))?.[0]||'',year=/\d{4}/.exec(t('year')||t('date'))?.[0]||'';
  const eprint=/arxiv/i.test((f.archiveprefix||'')+(f.eprinttype||''))||/^\d{4}\.\d{4,5}(v\d+)?$/.test((f.eprint||'').trim())?t('eprint'):'';
  Object.assign(p,{title:t('title'),authors:people,year,venue:t('journal')||t('journaltitle')||t('booktitle')||t('school')||(p.type==='techreport'?t('institution'):''),volume:t('volume'),issue:t('number')||t('issue'),pages:t('pages'),publisher:t('publisher'),edition:t('edition'),doi,arxiv:eprint.replace(/^arxiv:/i,''),url:f.url?String(f.url).replace(/^\\url\{(.*)\}$/,'$1').replace(/\\([&%$#_{}~])/g,'$1').trim():'',abstract:t('abstract')});
  if(people.length<names.length)p.more=true;
  const tags=t('keywords').split(/[,;]/).map(x=>x.trim()).filter(Boolean);if(tags.length)p.tags=tags;
  const extra=Object.fromEntries(Object.entries(f).filter(([k])=>!USED.includes(k)&&!/^(?:file|timestamp|bdsk-.*|date-.*|owner)$/.test(k)).slice(0,20).map(([k,v])=>[k,String(v).slice(0,2000)]));if(Object.keys(extra).length)p.extra=extra;
  for(const k of Object.keys(p))if(p[k]===''||(Array.isArray(p[k])&&!p[k].length))delete p[k];
  return p;
}
const keep=t=>toTex(t).replace(/(?<![\\{\p{L}\p{N}])[\p{L}\p{N}]*\p{L}*\p{Lu}[\p{L}\p{N}-]*/gu,w=>/^\p{Lu}[\p{Ll}-]*$/u.test(w)||w.length<2?w:`{${w}}`);
/** One paper as a BibTeX entry. */
export function writeBib(p,key=p.key||makeKey(p)){
  const f=[],add=(k,v,raw)=>{v=raw?String(v??''):toTex(v);if(v)f.push([k,v])},type=p.type&&p.type!=='misc'?p.type:p.venue?'article':'misc';
  add('title',keep(p.title||'Untitled'),true);add('author',(p.authors||[]).map(n=>n.literal?`{${toTex(n.literal)}}`:toTex(nameLine(n))).concat(p.more?['others']:[]).join(' and '),true);add('year',p.year);
  add({article:'journal',inproceedings:'booktitle',incollection:'booktitle',phdthesis:'school',mastersthesis:'school',techreport:'institution'}[type]||'howpublished',p.venue);
  add('volume',p.volume);add('number',p.issue);add('pages',String(p.pages||'').replace(/\s*[-\u2013\u2014]+\s*/g,'--'),true);add('publisher',p.publisher);add('edition',p.edition);add('doi',p.doi,true);
  if(p.arxiv){add('eprint',p.arxiv,true);add('archiveprefix','arXiv')}
  add('url',p.url,true);add('abstract',p.abstract);add('keywords',(p.tags||[]).join(', '));
  for(const [k,v] of Object.entries(p.extra||{}))if(/^[a-z][\w-]*$/.test(k)&&!f.some(x=>x[0]===k)&&whole(v))add(k,v,true);
  return `@${type}{${key},\n${f.map(([k,v])=>`  ${k} = {${whole(v)?v:v.replace(/[{}]/g,'')}}`).join(',\n')}\n}\n`;
}
const whole=v=>{let d=0;for(let i=0;i<v.length;i++){if(v[i]==='\\')i++;else if(v[i]==='{')d++;else if(v[i]==='}'&&--d<0)return false}return !d};
export const writeAll=papers=>papers.map(p=>writeBib(p)).join('\n');
const SMALL=new Set('a an the on in of for and to with from by at is are do does how what why towards toward using via'.split(' '));
/** "doe2020attention"; taken: keys in use, a letter is added until it is new. */
export function makeKey(p,taken=new Set()){
  const flat=s=>fold(String(s||'').replace(/ß/g,'ss').replace(/[øØ]/g,'o').replace(/[łŁ]/g,'l').replace(/[æÆ]/g,'ae')).text.replace(/[^a-z0-9]/g,''),words=fold(p.title).text.split(/[^a-z0-9]+/).filter(w=>w&&!SMALL.has(w));
  const base=(flat(last(p.authors?.[0])).slice(0,24)||'')+(p.year||'')+(words[0]||'').slice(0,20)||'paper';
  if(!taken.has(base))return base;
  for(let n=0;;n++){const k=base+(n<26?String.fromCharCode(97+n):'-'+(n-24));if(!taken.has(k))return k}
}
/** The library's paper that this one is: the same DOI, arXiv number, key with the same year, or title. */
export function twin(p,papers){
  const t=fold(p.title).text.replace(/[^\p{L}\p{N}]/gu,''),low=s=>String(s||'').toLowerCase(),av=s=>low(s).replace(/v\d+$/,'');
  return papers.find(q=>p.doi&&low(q.doi)===low(p.doi))||papers.find(q=>p.arxiv&&av(q.arxiv)===av(p.arxiv))||papers.find(q=>t.length>11&&fold(q.title).text.replace(/[^\p{L}\p{N}]/gu,'')===t&&(!p.year||!q.year||Math.abs(p.year-q.year)<2))||null;
}
