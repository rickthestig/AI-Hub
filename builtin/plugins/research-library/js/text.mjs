/* The words of a page (Research library). No page in it: everything here runs in node too.
   pageText turns what PDF.js reads into one string and remembers where each piece stands, so a place in the string is a place on the page and the other way round.
   fold makes text comparable (case, accents, ligatures, hyphens and line ends do not count) and keeps the way back.
   A highlight is kept as its words, the words around it and its boxes as parts of the page. locate finds it again when the file was saved anew. */
const mult=(a,b)=>[a[0]*b[0]+a[2]*b[1],a[1]*b[0]+a[3]*b[1],a[0]*b[2]+a[2]*b[3],a[1]*b[2]+a[3]*b[3],a[0]*b[4]+a[2]*b[5]+a[4],a[1]*b[4]+a[3]*b[5]+a[5]];
/** content: PDF.js getTextContent(); view: {transform,width,height} of the page at scale 1. -> {text, items:[{at,end,...}], width, height} */
export function pageText(content,view){
  const items=[];let text='';
  for(const it of content?.items||[]){
    if(it.str===undefined)continue;
    const m=mult(view.transform,it.transform),w=Math.hypot(m[0],m[1])||1,up=Math.hypot(m[2],m[3])||1;
    items.push({at:text.length,end:text.length+it.str.length,str:it.str,x:m[4],y:m[5],dx:m[0]/w,dy:m[1]/w,ux:m[2]/up,uy:m[3]/up,w:it.width||0,h:up});
    text+=it.str+(it.hasEOL?'\n':'');
  }
  return {text,items,width:view.width,height:view.height};
}
const wide=c=>/[ilj.,:;'|!()[\]{} ]/.test(c)?.5:/[mwMW@%]/.test(c)?1.55:/[A-Z]/.test(c)?1.25:1;
const run=(s,to)=>{let n=0;for(let i=0;i<to;i++)n+=wide(s[i]);return n};
/** Boxes of a stretch of the text, as parts of the page: [[x,y,w,h],…]. Inside a piece the letters' widths are guessed. */
export function rectsOf(page,start,end){
  const out=[];
  for(const it of page.items){
    if(it.end<=start||it.at>=end||!it.str.trim())continue;
    const all=run(it.str,it.str.length)||1,a=run(it.str,Math.max(0,start-it.at))/all*it.w,b=run(it.str,Math.min(it.str.length,end-it.at))/all*it.w,xs=[],ys=[];
    for(const along of [a,b])for(const high of [-.22*it.h,.86*it.h]){xs.push(it.x+it.dx*along+it.ux*high);ys.push(it.y+it.dy*along+it.uy*high)}
    const x=Math.min(...xs),y=Math.min(...ys);out.push([x,y,Math.max(...xs)-x,Math.max(...ys)-y]);
  }
  return joinRects(out.map(r=>[r[0]/page.width,r[1]/page.height,r[2]/page.width,r[3]/page.height]),page.height/page.width);
}
/** Boxes on one line become one box. tall: the page's height for a width of 1. */
export function joinRects(rects,tall=1.4){
  const out=[];
  for(const r of rects.filter(r=>r[2]>0&&r[3]>0).sort((a,b)=>a[1]-b[1]||a[0]-b[0])){
    const same=out.find(o=>{const over=Math.min(o[1]+o[3],r[1]+r[3])-Math.max(o[1],r[1]),gap=Math.max(o[0],r[0])-Math.min(o[0]+o[2],r[0]+r[2]);return over>.55*Math.min(o[3],r[3])&&gap<1.2*tall*Math.max(o[3],r[3])});
    if(!same){out.push([...r]);continue}
    const x=Math.min(same[0],r[0]),y=Math.min(same[1],r[1]);same[2]=Math.max(same[0]+same[2],r[0]+r[2])-x;same[3]=Math.max(same[1]+same[3],r[1]+r[3])-y;same[0]=x;same[1]=y;
  }
  return out.map(r=>r.map(v=>Math.round(Math.min(1,Math.max(0,v))*1e5)/1e5)).filter(r=>r[2]>0&&r[3]>0);
}
const DASH=/[-\u00ad\u2010-\u2015\u2212]/,QUOTE={'\u2018':"'",'\u2019':"'",'\u201c':'"','\u201d':'"','\u201e':'"','\u00ab':'"','\u00bb':'"'};
/** {text, map}: map[i] is where letter i of the folded text begins in the text; map[length] is its end. */
export function fold(s){
  s=String(s??'');let out='';const map=[];let hyphen=false;
  for(let i=0;i<s.length;){
    const c=String.fromCodePoint(s.codePointAt(i)),at=i;i+=c.length;
    if(DASH.test(c)){hyphen=true;continue}
    if(/\s/.test(c)){if(hyphen&&/[\n\r]/.test(c))continue;hyphen=false;if(out&&!out.endsWith(' ')){out+=' ';map.push(at)}continue}
    hyphen=false;
    const plain=c<'\x80'?c.toLowerCase():(QUOTE[c]||c.normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase());
    for(let k=0;k<plain.length;k++){out+=plain[k];map.push(at)}
  }
  if(out.endsWith(' ')){out=out.slice(0,-1);map.pop()}
  map.push(s.length);return {text:out,map};
}
const past=(f,i,s)=>{const at=f.map[i-1];if(at===undefined)return 0;return at+String.fromCodePoint(s.codePointAt(at)??32).length};
/** Every place of the words in a text: [[start,end],…] in the text as it was. */
export function findAll(text,words,folded=fold(text),most=2000){
  const want=fold(words).text,out=[];if(!want)return out;
  for(let i=folded.text.indexOf(want);i>=0&&out.length<most;i=folded.text.indexOf(want,i+want.length))out.push([folded.map[i],past(folded,i+want.length,text)]);
  return out;
}
/** Text as a person would copy it: words broken at a line's end are whole again. */
export const tidy=s=>String(s??'').replace(/\u00ad/g,'').replace(/(\p{L})[-\u2010]\s*\n\s*(?=\p{Ll})/gu,'$1').replace(/([-\u2010])\s*\n\s*/g,'$1').replace(/\s+/g,' ').trim();
/** The words of a stretch and up to n letters before and after them. */
export function around(text,start,end,n=48){return {quote:tidy(text.slice(start,end)),before:tidy(text.slice(Math.max(0,start-n),start)),after:tidy(text.slice(end,end+n))}}
const tail=(a,b)=>{let n=0;while(n<a.length&&n<b.length&&a[a.length-1-n]===b[b.length-1-n])n++;return n},head=(a,b)=>{let n=0;while(n<a.length&&n<b.length&&a[n]===b[n])n++;return n};
/** Where a highlight's words stand in this text: {start,end,score 0 to 1} or null. Several places: the words around it decide. A few changed letters are forgiven. */
export function locate(text,mark,folded=fold(text)){
  const f=folded,want=fold(mark.quote).text,before=fold(mark.before).text,after=fold(mark.after).text;if(!want)return null;
  let best=null;
  const weigh=(i,j,worth)=>{
    const room=Math.min(24,before.length)+Math.min(24,after.length),got=Math.min(24,tail(f.text.slice(0,i).trimEnd(),before))+Math.min(24,head(f.text.slice(j).trimStart(),after)),score=worth*(room?.5+.5*Math.min(1,got/room):.75);
    if(!best||score>best.score)best={start:f.map[i],end:past(f,j,text),score};
  };
  for(let i=f.text.indexOf(want);i>=0;i=f.text.indexOf(want,i+1))weigh(i,i+want.length,1);
  if(best||want.length<24)return best;
  const n=Math.min(24,Math.floor(want.length/3)),first=want.slice(0,n),last=want.slice(-n);
  for(let i=f.text.indexOf(first);i>=0;i=f.text.indexOf(first,i+1)){
    const j=f.text.indexOf(last,i+n);if(j<0)break;
    const long=j+n-i;if(Math.abs(long-want.length)<=want.length*.25)weigh(i,j+n,.8);
  }
  return best;
}
/** The pages to look at for something that was on page p: p, then its neighbours, further and further out. */
export function outward(p,count){const out=[];if(p>=1&&p<=count)out.push(p);for(let d=1;d<count+Math.abs(p);d++)for(const q of [p-d,p+d])if(q>=1&&q<=count)out.push(q);return out}
/** A file without words: pictures of pages. */
export const isScan=pages=>pages.length>0&&pages.reduce((n,t)=>n+t.replace(/\s/g,'').length,0)/pages.length<16;
