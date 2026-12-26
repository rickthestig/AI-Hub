/* Citations (Research library): the window with a reference to copy, BibTeX out to the clipboard, a download or a file of the project, and BibTeX in. */
import {el,box,button,dialog,field,input,choose,dirty,plural,toast} from './ui.mjs';
import {readBib,toPaper,writeAll,twin} from './bibtex.mjs';
import {STYLES,reference,plain} from './references.mjs';
import {applyFound} from './metadata.mjs';
import {titleOf} from './describe.mjs';
/** The papers with a citation key each; one that had none gets one now and keeps it. */
async function withKeys(app,ids){
  const out=[];for(const id of ids){if(!app.lib.paper(id).key)await app.lib.edit(id,p=>({...p,key:p.key||app.newKey(p,id)}));out.push(app.lib.paper(id))}return out;
}
export async function citeWindow(app,ids){
  const papers=await withKeys(app,ids),{hub}=app,one=papers.length===1,d=dialog(one?'Cite this paper':`Cite ${plural(papers.length,'paper')}`,{cls:'rl-wide'}),refs=box('rl-refs'),bib=writeAll(papers);
  const all=()=>papers.map(p=>plain(reference(p,app.style))).sort((a,b)=>app.style==='apa'?a.localeCompare(b):0).join('\n\n');
  const draw=()=>refs.replaceChildren(...papers.map(p=>{const n=el('p');for(const [t,i] of reference(p,app.style))n.append(i?el('em',t):t);return n}));
  const copy=text=>hub.ui.copy(text);
  draw();d.body.append(box('row',choose(STYLES,app.style,v=>{app.setStyle(v);draw()},'Style'),button(one?'Copy the reference':'Copy the references',()=>copy(all()))),refs);
  const missing=[...new Set(papers.flatMap(p=>['title','authors','year'].filter(k=>!p[k]||!p[k].length)))];if(missing.length)d.body.append(el('p',`${one?'This paper has':'Some papers have'} no ${missing.join(', ').replace(/, ([^,]*)$/,' and $1')} yet. Add what is missing under Details.`,'rl-warn'));
  const text=input(bib,{area:true,rows:Math.min(14,4+papers.length*6),readOnly:true,spellcheck:false});text.className='rl-code';d.body.append(field('BibTeX',text));
  if(one)d.body.append(box('row',button('Copy the citation key',()=>copy(papers[0].key),{cls:'sm ghost'}),button('Copy \\cite{}',()=>copy(`\\cite{${papers[0].key}}`),{cls:'sm ghost'})));
  d.foot.append(button('Copy BibTeX',()=>copy(bib),{cls:'primary'}),button('Download',()=>hub.ui.download(one?papers[0].key+'.bib':'library.bib',bib)));
  if(app.mayWrite)d.foot.append(button('Save in the project',async()=>{
    const name=await hub.ui.ask({title:'Save the BibTeX file',label:'Name of the file, in the folder library',value:one?papers[0].key+'.bib':'library.bib'});if(!name)return;
    const path='library/'+name.trim().replace(/^library\//,'').replace(/[^\p{L}\p{N}._ -]+/gu,'-').replace(/^\.+/,'').replace(/(?:\.bib)?$/i,'.bib'),there=(await hub.files.list({types:['bib']})).files.some(f=>f.path===path);
    if(there&&!await hub.ui.confirm({title:'Replace the file?',text:`${path} is already in the project. The hub keeps the version before.`,yes:'Replace'}))return;
    await hub.files.save([{path,text:bib}],{summary:`Save ${plural(papers.length,'reference')} as ${path}`});toast(`Saved as ${path}.`);
  }));
}
/** Which entries are new and which are already here. */
export function sortIn(entries,lib){
  const fresh=[],known=[],seen=[];
  for(const e of entries){const p=toPaper(e);if(!p.title&&!p.doi)continue;const q=twin(p,seen);if(q){Object.assign(q,applyFound(q,p).paper);continue}seen.push(p)}
  const here=lib.rows.map(r=>({...r.value,title:titleOf(r.value),id:r.id}));for(const p of seen){const t=twin(p,here);if(t)known.push([t.id,p]);else fresh.push(p)}
  return {fresh,known};
}
export async function importWindow(app,first=''){
  const {lib,hub}=app,name='import',text=input(first,{area:true,rows:10,spellcheck:false,placeholder:'@article{…}'}),said=box('rl-said'),d=dialog('Add from BibTeX',{cls:'rl-wide',before:()=>app.mayDrop(name,!!text.value.trim())});
  text.className='rl-code';said.setAttribute('role','status');let got=null;
  const check=()=>{
    dirty(name,!!text.value.trim());got=null;said.replaceChildren();ok.disabled=true;if(!text.value.trim())return;
    const {entries,problems}=readBib(text.value);got=sortIn(entries,lib);const {fresh,known}=got;
    said.append(el('p',entries.length||problems.length?[fresh.length&&`${plural(fresh.length,'new paper')}.`,known.length&&`${known.length} already here; only what is missing is filled in.`,entries.length&&!fresh.length&&!known.length&&'No entry has a title or a DOI.'].filter(Boolean).join(' '):'There is no BibTeX entry in this text. An entry begins with @article{ or another kind.'));
    if(problems.length){const l=el('ul');for(const p of problems.slice(0,8))l.append(el('li',`Line ${p.line}: ${p.message}. This entry is left out.`));if(problems.length>8)l.append(el('li',`And ${problems.length-8} more.`));said.append(l)}
    ok.disabled=!fresh.length&&!known.length;
  };
  const ok=button('Add them',async()=>{
    if(!got)return;const {fresh,known}=got;let filled=0;
    if(fresh.length)await lib.addMany(fresh);
    for(const [id,p] of known){let any=false;await lib.edit(id,q=>{const r=applyFound(q,p,{better:true}),tags=[...new Set([...(q.tags||[]),...(p.tags||[])])],n={...r.paper,...(tags.length?{tags}:{}),...(!q.key&&p.key&&!lib.keys(id).has(p.key)?{key:p.key}:{}),...(p.extra&&!q.extra?{extra:p.extra}:{})};any=JSON.stringify(n)!==JSON.stringify(q);return any?n:null});filled+=any}
    dirty(name,false);d.close(true);toast(`${plural(fresh.length,'paper')} added${filled?`, ${filled} filled in`:''}.`);app.changed();
  },{cls:'primary'});ok.disabled=true;
  const pick=input('',{type:'file',accept:'.bib,.txt'});pick.onchange=async()=>{const f=pick.files[0];if(f){text.value=await f.text();check()}};
  let wait=0;text.oninput=()=>{clearTimeout(wait);wait=setTimeout(check,250);dirty(name,true)};
  d.body.append(field('Paste BibTeX here',text),field('Or a file from this computer',pick));d.foot.append(ok);
  const files=(await hub.files.list({types:['bib']}).catch(()=>({files:[]}))).files;
  if(files.length)d.body.append(field('Or a file of this project',choose([['','Choose a .bib file'],...files.map(f=>[f.path,f.path])],'',async p=>{if(!p)return;try{text.value=await hub.files.text(p);check()}catch(e){app.wrong(e)}})));
  d.body.append(said);if(first)check();else text.focus();
}
