/* People's names (Research library): {family, given, suffix} or {literal} for a group. Runs in node too. */
const PARTICLE=/^(?:von|van|de|der|den|del|della|di|da|dos|das|du|la|le|ten|ter|zu|zur|af|av|bin|ibn|al|el)$/i,SUFFIX=/^(?:jr|sr|ii|iii|iv)\.?$/i;
const name=(family,given='',suffix='')=>({family,...(given?{given}:{}),...(suffix?{suffix}:{})});
/** One name as people and BibTeX write it: "First von Last", "von Last, First", "von Last, Jr, First". {Braces} at the outside make it a group. */
export function readName(s){
  s=String(s||'').replace(/\s+/g,' ').trim();if(!s)return null;
  if(/^\{.*\}$/.test(s)&&!s.slice(1,-1).includes('{'))return {literal:s.slice(1,-1).trim()};
  s=s.replace(/[{}]/g,'');
  const parts=s.split(',').map(x=>x.trim());
  if(parts.length>2)return SUFFIX.test(parts[1])?name(parts[0],parts.slice(2).join(' '),parts[1]):name(parts[0],parts[1],parts[2]);
  if(parts.length===2)return SUFFIX.test(parts[1])?{...readName(parts[0]),suffix:parts[1]}:name(parts[0],parts[1]);
  const words=s.split(' ');if(words.length===1)return name(s);
  let suffix='';if(words.length>2&&SUFFIX.test(words.at(-1)))suffix=words.pop();
  let at=words.findIndex((w,i)=>i>0&&i<words.length-1&&PARTICLE.test(w)&&w[0]===w[0].toLowerCase());if(at<0)at=words.length-1;
  return name(words.slice(at).join(' '),words.slice(0,at).join(' '),suffix);
}
/** The authors a person types, one a line or with ; between them, or a PDF's own line with commas and "and". */
export function readNames(s){
  s=String(s||'').trim();if(!s)return [];
  let parts;
  if(/[;\n]/.test(s))parts=s.split(/[;\n]/);
  else{
    parts=s.split(/\s+(?:and|&)\s+/i);
    parts=parts.flatMap(p=>{const c=p.split(',').map(x=>x.trim()).filter(Boolean);return c.length>1&&c.every(x=>x.includes(' ')||SUFFIX.test(x))?c.reduce((a,x)=>{if(SUFFIX.test(x)&&a.length)a[a.length-1]+=' '+x;else a.push(x);return a},[]):[p]});
  }
  return parts.map(p=>readName(p.replace(/^\s*(?:and|&)\s+/i,'').replace(/,\s*$/,''))).filter(Boolean);
}
export const nameLine=n=>n.literal?'{'+n.literal+'}':[n.family,n.suffix,n.given].filter(Boolean).join(', ');
export const nameLines=list=>(list||[]).map(nameLine).join('\n');
export const full=n=>n.literal||[n.given,n.family,n.suffix].filter(Boolean).join(' ');
export const last=n=>n?.literal||n?.family||'';
/** "Jean-Luc Marie" -> "J.-L. M." */
export const initials=given=>String(given||'').split(/\s+/).filter(Boolean).map(w=>w.split('-').filter(Boolean).map(p=>/^\p{L}\.?$/u.test(p)?p[0].toUpperCase()+'.':/^(?:\p{L}\.)+$/u.test(p)?p.toUpperCase().replace(/\.(?=\p{L})/gu,'. '):[...p][0].toUpperCase()+'.').join('-')).join(' ');
/** "Doe", "Doe and Lee", "Doe et al." */
export function short(list,and='and'){const a=(list||[]).map(last);return a.length>2?a[0]+' et al.':a.join(` ${and} `)}
