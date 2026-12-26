/* What a PDF says about itself (Research library): title, authors, year, DOI, arXiv number and abstract, from its own fields and its first page, and the answer of
   Crossref for a DOI. Runs in node too. Guesses are careful: what is not clear stays empty, and applyFound never touches what a person typed. */
import {fold,tidy} from './text.mjs';
import {readNames} from './names.mjs';
import {fromTex} from './bibtex.mjs';
export const FIELDS=['title','authors','year','venue','type','volume','issue','pages','publisher','edition','doi','arxiv','url','abstract'];
const trimDoi=d=>{d=d.replace(/[.,;:'"\u201d\u2019>\]}]+$/,'');while(/\)$/.test(d)&&(d.match(/\(/g)||[]).length<(d.match(/\)/g)||[]).length)d=d.slice(0,-1).replace(/[.,;:]+$/,'');return d};
/** A DOI in a text; the one that says it is one comes first. A DOI cut by the end of a line is joined. */
export function findDoi(text){
  const s=String(text||'').replace(/(10\.\d{4,9}\/[^\s"<>]*(?:[-/_(]\n(?=\S)|\.\n(?=\d)))/g,m=>m.replace('\n',''));
  const m=/(?:doi\s*(?:\.org\/|:|\s)\s*(?:https?:\/\/(?:dx\.)?doi\.org\/)?)(10\.\d{4,9}\/[^\s"<>]+)/i.exec(s)||/\b(10\.\d{4,9}\/[^\s"<>]+)/.exec(s);
  return m?trimDoi(m[1]):'';
}
export function findArxiv(text){
  const m=/arxiv(?:\.org\/(?:abs|pdf)\/|\s*:\s*)(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?\/\d{7}(?:v\d+)?)/i.exec(String(text||''));return m?m[1]:'';
}
export function arxivYear(id){const m=/^(?:[a-z.-]+\/)?(\d\d)(\d\d)/i.exec(id||'');if(!m||+m[2]<1||+m[2]>12)return '';return String(+m[1]>90?1900+ +m[1]:2000+ +m[1])}
const JUNK=/^(?:untitled|title|document\d*|microsoft (?:word|powerpoint)|powerpoint|slide \d+|.*\.(?:docx?|dvi|tex|pdf|indd|qxd|rtf|pptx?)\b|(?:doi|pii|arxiv)[:\s].*|\d+(?:\.\.\d+)?|[\w-]*\d{4,}[\w.-]*|main|paper|manuscript|template|latex|ieee .*template.*|proceedings template.*|acm.*template.*)$/i;
export const goodTitle=t=>{t=tidy(t);return t.length>7&&/\p{L}{3}/u.test(t)&&/\s/.test(t)&&!JUNK.test(t)};
/** The biggest letters in the upper part of the first page: nearly always the title. page: pageText(). */
export function titleOf(page){
  const lines=[];
  for(const it of page.items){
    if(!it.str.trim()||Math.abs(it.dy)>.05||it.y>page.height*.62)continue;
    const l=lines.at(-1);if(l&&Math.abs(l.y-it.y)<it.h*.45&&it.x>=l.to-it.h){l.s+=(it.x-l.to>it.h*.16&&!/\s$/.test(l.s)?' ':'')+it.str;l.to=it.x+it.w;l.h=Math.max(l.h,it.h)}else lines.push({s:it.str,y:it.y,h:it.h,to:it.x+it.w});
  }
  const real=l=>(l.s.match(/\p{L}/gu)||[]).length>2,big=lines.filter(l=>real(l)&&!/^\s*arxiv/i.test(l.s)).map(l=>l.h).sort((a,b)=>b-a),sizes=new Map();
  for(const it of page.items){const h=Math.round(it.h*2)/2;sizes.set(h,(sizes.get(h)||0)+it.str.length)}const body=[...sizes].sort((a,b)=>b[1]-a[1])[0]?.[0]||0;   // the size of most letters
  for(const h of [...new Set(big.map(x=>Math.round(x*2)/2))].slice(0,3)){
    const at=lines.findIndex(l=>real(l)&&Math.abs(l.h-h)<=.6);if(at<0||h<body*1.1)continue;
    let s=lines[at].s;for(let i=at+1;i<lines.length&&i<at+6&&Math.abs(lines[i].h-h)<=.8&&lines[i].y-lines[i-1].y<h*2.2;i++)s+='\n'+lines[i].s;
    s=tidy(s);if(goodTitle(s)&&s.length<320)return s.replace(/\s*[*\u2217\u2020\u2021]+$/,'');
  }
  return '';
}
export function abstractOf(text){
  const m=/(?:^|\n)\s*a\s?b\s?s\s?t\s?r\s?a\s?c\s?t\b[\s.:\u2014\u2013-]*/i.exec(text||'');if(!m)return '';
  const rest=text.slice(m.index+m[0].length),end=/\n\s*(?:(?:\d+|I)?\.?\s*introduction\b|(?:key\s?words|index terms|ccs concepts|categories and subject|acm reference format|contents)\b|1\s*\.?\s+\p{Lu})/iu.exec(rest);
  const s=tidy(rest.slice(0,Math.min(end?end.index:2600,4000)));return s.length>80?(end?s:s.replace(/([.!?])\s+[^.!?]*$/,'$1')):'';
}
const fileTitle=path=>String(path||'').split('/').pop().replace(/\.pdf$/i,'').replace(/[_+]+/g,' ').replace(/\s+/g,' ').trim();
export const nameOf=path=>fileTitle(path)||'Untitled';
/** info: the PDF's own fields; xmp(key): its other fields; pages: pageText() of the first page or two. -> the fields that were found */
export function fromPdf({info={},xmp=()=>'',pages=[]}){
  const text=pages.map(p=>p.text).join('\n'),head=(pages[0]?.text||'')+'\n'+(pages[1]?.text||'').slice(0,1500),out={},first=x=>Array.isArray(x)?x.join('; '):String(x||'');
  const own=[info.Title,first(xmp('dc:title'))].map(tidy).find(goodTitle)||'',seen=pages[0]?titleOf(pages[0]):'';
  out.title=own&&(!seen||fold(text).text.replace(/ /g,'').includes(fold(own).text.replace(/ /g,'')))?own:seen||own;
  const who=tidy(info.Author)||tidy(first(xmp('dc:creator')));if(who&&who.length<1500&&!/^(?:admin|administrator|user|owner|unknown|author|anonymous|microsoft.*|.*@.*|\S*\d\S*)$/i.test(who))out.authors=readNames(who);
  out.doi=trimDoi(/10\.\d{4,9}\/\S+/.exec(first(xmp('prism:doi'))||first(xmp('dc:identifier'))||info.doi||info.DOI||info.Subject||'')?.[0]||'')||findDoi(head.split(/\n\s*references\s*\n/i)[0]);
  out.arxiv=findArxiv(head);if(/^10\.48550\/arxiv\./i.test(out.doi))out.arxiv||=out.doi.replace(/^10\.48550\/arxiv\./i,'');
  const y=/(?:\u00a9|\(c\)|copyright|published|accepted|proceedings|conference|symposium|workshop|vol(?:ume)?\.?|journal)[^\n]{0,80}?\b((?:19|20)\d\d)\b/i.exec(head);out.year=arxivYear(out.arxiv)||(y&&+y[1]<=new Date().getFullYear()+1?y[1]:'');
  out.abstract=abstractOf(text);
  for(const k of Object.keys(out))if(!out[k]||(Array.isArray(out[k])&&!out[k].length))delete out[k];
  return out;
}
/** What Crossref says about a DOI -> the fields of a paper. */
export function fromCrossref(answer){
  const m=answer?.message||{},one=x=>fromMarkup(Array.isArray(x)?x[0]:x),date=(m['published-print']||m.issued||m.published||m['published-online'])?.['date-parts']?.[0]?.[0],out={};
  const kinds={'journal-article':'article','proceedings-article':'inproceedings','book-chapter':'incollection',book:'book',monograph:'book','edited-book':'book',dissertation:'phdthesis',report:'techreport'};
  Object.assign(out,{title:[one(m.title),one(m.subtitle)].filter(Boolean).join(': '),authors:(m.author||[]).map(a=>a.family?{family:tidy(a.family),...(a.given?{given:tidy(a.given)}:{}),...(a.suffix?{suffix:tidy(a.suffix)}:{})}:a.name?{literal:tidy(a.name)}:null).filter(Boolean),year:date?String(date):'',venue:one(m['container-title']),type:kinds[m.type]||'',volume:tidy(m.volume),issue:tidy(m.issue),pages:tidy(m.page),publisher:one(m.publisher),doi:tidy(m.DOI),abstract:one(m.abstract).replace(/^abstract[\s:.]*/i,'')});
  for(const k of Object.keys(out))if(!out[k]||(Array.isArray(out[k])&&!out[k].length))delete out[k];
  return out;
}
const fromMarkup=s=>tidy(fromTex(String(s||'').replace(/<[^>]*>/g,' ').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&quot;/g,'"').replace(/&#39;|&apos;/g,"'").replace(/&amp;/g,'&').replace(/([\\{}$~])/g,'\\$1')).replace(/\\/g,''));
/** Puts found fields into a paper: never over a field a person typed; over an earlier guess only when better says so (Crossref over the PDF). */
export function applyFound(paper,found,{better=false}={}){
  const typed=new Set(paper.typed||[]),out={...paper};let changed=[];
  for(const k of FIELDS){const v=found[k];if(v===undefined||v===''||(Array.isArray(v)&&!v.length)||typed.has(k))continue;const had=paper[k],empty=!had||(Array.isArray(had)&&!had.length);if((empty||better)&&JSON.stringify(had)!==JSON.stringify(v)){out[k]=v;changed.push(k)}}
  return {paper:out,changed};
}
