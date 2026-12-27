/* What the library knows about a paper, to read and to change (Research library), and the choice of its collections. */
import {el,box,button,dialog,field,input,choose,dirty,plural,toast} from './ui.mjs';
import {readNames,nameLines,full} from './names.mjs';
import {FIELDS,fromCrossref} from './metadata.mjs';
import {STATES,titleOf,newId,hands} from './describe.mjs';
export const TYPES=[['','Not set'],['article','Journal article'],['inproceedings','Conference paper'],['incollection','Chapter in a book'],['book','Book'],['phdthesis','Doctoral thesis'],['mastersthesis',"Master's thesis"],['techreport','Report'],['misc','Something else']];
const NAMES={title:'Title',authors:'Authors',year:'Year',venue:'Journal, conference or school',type:'Kind',volume:'Volume',issue:'Number',pages:'Pages',publisher:'Publisher',edition:'Edition',doi:'DOI',arxiv:'arXiv number',url:'Link',abstract:'Abstract',key:'Citation key',tags:'Tags',state:'Reading'};
const words=(k,v)=>k==='authors'?(v||[]).map(full).join(', '):Array.isArray(v)?v.join(', '):k==='type'?TYPES.find(t=>t[0]===(v||''))?.[1]:k==='state'?STATES.find(s=>s[0]===(v||'toread'))?.[1]:v||'(empty)';
/** Asks Crossref about a DOI; only the DOI leaves the hub. */
export async function lookUp(doi){
  let r;try{r=await fetch('https://api.crossref.org/works/'+encodeURIComponent(doi),{credentials:'omit',referrerPolicy:'no-referrer'})}catch{throw Error('Crossref could not be reached. Try again later, or fill it in by hand.')}
  if(r.status===404)throw Error('Crossref does not know this DOI. Check it for a typing mistake.');if(!r.ok)throw Error(`Crossref did not answer (${r.status}). Try again later.`);
  return fromCrossref(await r.json());
}
export function details(app,id){
  const {lib,hub}=app,row=lib.row(id);if(!row)return;
  let base=structuredClone(row.value);const name='details '+id,at={};
  const d=dialog('Details',{cls:'rl-wide',before:()=>app.mayDrop(name,changed().length>0)}),form=el('form',undefined,'rl-form'),said=box('rl-said');said.setAttribute('role','status');
  const show=(k,v)=>k==='authors'?nameLines(v):k==='tags'?(v||[]).join(', '):k==='state'?v||'toread':String(v??'');
  const read=k=>{const v=at[k].value.trim();return k==='authors'?readNames(v.includes('\n')||!v.includes(';')?v+'\n':v):k==='tags'?[...new Set(v.split(',').map(x=>x.trim()).filter(Boolean))]:k==='doi'?v.replace(/^(?:https?:\/\/(?:dx\.)?doi\.org\/|doi:\s*)/i,''):k==='key'?v.replace(/[\s{},%#\\"'~()=]+/g,''):v};
  const changed=()=>Object.keys(at).filter(k=>at[k].value.trim()!==show(k,base[k]).trim());
  const put=(k,node,hint)=>{at[k]=node;node.value=show(k,base[k]);node.oninput=node.onchange=()=>dirty(name,changed().length>0);return field(NAMES[k],node,hint)},line=(k,o)=>put(k,input('',o));
  const look=button('Look it up',async()=>{
    const doi=read('doi');if(!doi){at.doi.focus();return}
    const got=await lookUp(doi),typed=new Set([...(base.typed||[]),...changed()]);let n=0;
    for(const k of FIELDS)if(got[k]!==undefined&&at[k]&&!typed.has(k)&&show(k,got[k])!==at[k].value){at[k].value=show(k,got[k]);found.add(k);n++}
    dirty(name,changed().length>0);said.replaceChildren(el('p',n?`Crossref filled in ${plural(n,'field')}. Look them over and save.`:'Crossref had nothing new. What you typed stays.'));
  },{cls:'sm'}),found=new Set(),may=(hub.info.may.sites||[]).includes('api.crossref.org');
  const doi=line('doi',{placeholder:'10.1000/xyz123'}),more=el('details'),pair=(...x)=>box('rl-pair',...x);
  more.append(el('summary','More fields'),pair(line('volume'),line('issue'),line('pages')),pair(line('publisher'),line('edition')),pair(line('arxiv'),line('url',{type:'url'})));
  form.append(line('title',{required:true}),put('authors',input('',{area:true,rows:3}),'One name a line, such as Doe, Jane. Put a group in braces, such as {World Health Organization}.'),pair(line('year',{inputMode:'numeric',maxLength:9}),put('type',choose(TYPES,''))),line('venue'),may?box('rl-doi',doi,look):doi,
    pair(put('state',choose(STATES,'toread')),line('tags',{placeholder:'methods, chapter 2'})),line('key'),put('abstract',input('',{area:true,rows:6})),more);
  if(!may)more.append(el('p','An owner can let the library look papers up by their DOI at Crossref, in Settings, Plugins.','muted'));
  const file=box('rl-file',el('strong','File'));
  if(row.file)file.append(el('span',row.file.path),button('Open the file in the hub',()=>hub.ui.openFile(row.file.path),{cls:'sm ghost'}));
  else{
    file.append(el('span',row.gone?`${row.value.file.path} is no longer in the project.`:'This entry has no PDF.','muted'));
    const free=lib.rows.filter(r=>r.file&&r.id!==id).sort((a,b)=>a.file.path.localeCompare(b.file.path));
    if(free.length){const pick=choose([['','Choose a PDF of this project'],...free.map(r=>[r.file.path,r.file.path])],'',null,'PDF for this entry');file.append(pick,button('Use this PDF',async()=>{if(!pick.value)return;if(changed().length&&!await app.mayDrop(name,true))return;const to=await lib.attach(id,pick.value);dirty(name,false);d.close(true);toast('The PDF and the entry are one paper now.');details(app,to)},{cls:'sm'}))}
  }
  form.append(file);d.body.append(form,said);const by=hands(lib.of('papers').get(id));if(by)form.append(el('p',by,'muted'));
  const save=async()=>{
    if(!read('title')){at.title.focus();return}
    const keys=changed(),mine={...base};for(const k of keys)mine[k]=read(k);
    const taken=lib.keys(id);if(mine.key&&taken.has(mine.key)){said.replaceChildren(el('p',`Another paper has the citation key ${mine.key}. Choose a different one.`,'rl-bad'));at.key.focus();return}
    if(keys.includes('authors'))delete mine.more;
    mine.typed=[...new Set([...(base.typed||[]),...keys.filter(k=>(FIELDS.includes(k)||k==='key')&&!found.has(k))])];
    const r=await lib.saveForm(id,base,mine);
    if(r.clashes){clash(r);return}
    dirty(name,false);d.close(true);app.changed(id);
  };
  // both versions of each field that somebody else changed too; the form keeps what was typed
  const clash=({clashes,theirs})=>{
    const list=box('rl-clash',el('strong','Somebody else changed this paper while you did. Choose for each field.'));let left=clashes.length;
    for(const c of clashes){const one=box('',el('span',NAMES[c.key]||c.key,'muted')),pick=(label,v)=>{const b=button(`${label}: ${words(c.key,v)}`,()=>{if(at[c.key])at[c.key].value=show(c.key,v);one.remove();if(!--left)said.replaceChildren(el('p','Press Save to keep what the form shows now.'))},{cls:'rl-choice'});one.append(b)};pick('Yours',c.mine);pick('Theirs',c.theirs);list.append(one)}
    for(const k of Object.keys(at))if(!clashes.some(c=>c.key===k)&&at[k].value.trim()===show(k,base[k]).trim())at[k].value=show(k,theirs[k]);
    base=structuredClone(theirs);said.replaceChildren(list);
  };
  form.onsubmit=e=>{e.preventDefault();ok.click()};const ok=button('Save',save,{cls:'primary'});
  if(!row.file||row.file.path.startsWith('library/'))d.foot.append(button('Remove',()=>app.removePapers([id]).then(gone=>{if(gone){dirty(name,false);d.close(true)}}),{cls:'danger'}));
  d.foot.append(el('span',undefined,'grow'),ok);
  if(row.file&&!row.rev&&!base.title)said.append(el('p','Open the paper once and the library reads its title and authors from the PDF.','muted'));
  return d;
}
/** Which collections hold these papers; a new one can be made here. */
export function shelfWindow(app,ids){
  const {lib}=app,d=dialog('Collections'),list=box('rl-shelves'),name=input('',{placeholder:'Such as Chapter 2',maxLength:80});
  const draw=()=>{list.replaceChildren(...lib.shelves().map(s=>{
    const l=el('label',undefined,'rl-check'),c=input('',{type:'checkbox'}),n=ids.filter(i=>s.value.papers.includes(i)).length;c.checked=n===ids.length;c.indeterminate=n>0&&n<ids.length;
    c.onchange=async()=>{c.disabled=true;try{await lib.shelve(s.id,ids,c.checked)}catch(e){app.wrong(e)}draw()};l.append(c,s.value.name);return l;
  }));if(!list.childNodes.length)list.append(el('p','There is no collection yet. A collection holds papers that belong together, such as a chapter or a course.','muted'))};
  const add=button('Make it',async()=>{const v=name.value.trim();if(!v){name.focus();return}const had=lib.shelves().find(s=>s.value.name.toLowerCase()===v.toLowerCase());await lib.shelve(had?.id||'c'+newId(),ids,true,had?.value.name||v);name.value='';draw()});
  const form=el('form',undefined,'rl-inline');form.append(field('A new collection',name),add);form.onsubmit=e=>{e.preventDefault();add.click()};
  draw();d.body.append(el('p',ids.length>1?`For ${plural(ids.length,'paper')}.`:titleOf(lib.paper(ids[0])),'muted'),list,form);d.foot.append(button('Done',()=>d.close(),{cls:'primary'}));
}
