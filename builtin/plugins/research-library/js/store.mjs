/* The library's data (Research library): the project's PDFs and what the plugin keeps about them, put together as one list, and saving that never loses anybody's work.
   Collections: papers, highlights, notes and pages (agents may find them), shelves (a person's collections), and only for this plugin views, indexed and asks.
   Every change is worked out again on the newest version when somebody else saved in between. A form that clashes is given back to its page, with both versions. */
import {hashOf,newId,paperItem,markItem,noteItem} from './describe.mjs';
import {applyFound} from './metadata.mjs';
import {makeKey} from './bibtex.mjs';
const same=(a,b)=>JSON.stringify(a??null)===JSON.stringify(b??null);
/** base: what I started from, mine, theirs -> {value, clashes:[{key,mine,theirs}]}. Fields only one of us changed go together. */
export function merge3(base,mine,theirs){
  const value={...theirs},clashes=[];
  for(const k of new Set([...Object.keys(base||{}),...Object.keys(mine),...Object.keys(theirs||{})])){
    if(same(mine[k],base?.[k])||same(mine[k],theirs?.[k]))continue;
    if(Array.isArray(theirs?.[k])&&['tags','typed'].includes(k)){const was=base?.[k]||[];value[k]=[...theirs[k].filter(x=>!was.includes(x)||(mine[k]||[]).includes(x)),...(mine[k]||[]).filter(x=>!was.includes(x)&&!theirs[k].includes(x))];continue}
    if(!same(theirs?.[k],base?.[k]))clashes.push({key:k,mine:mine[k],theirs:theirs?.[k]});
    if(mine[k]===undefined)delete value[k];else value[k]=mine[k];
  }
  return {value,clashes};
}
/** What went wrong, in words for a person. */
export function sayError(e){
  return ({offline:'The hub cannot be reached right now. Nothing was lost here. Try again in a moment.',closed:'This screen was closed by the hub. Open the library again.',full:'The library has used all the room this hub gives it. An owner can give it more in Settings, Plugins.',too_large:'This is too large to save.',
    changed:'Somebody else changed this at the same time.',not_approved:'The hub does not let the library do this. An owner can allow it in Settings, Plugins.',refused:e?.message||'The hub did not allow this.',off:'The library was turned off on this hub.',not_found:'This is no longer there.',busy:'The hub is busy. Try again in a moment.'})[e?.code]||e?.message||'Something went wrong.';
}
/** A collection as the screen counts on it, whoever saved it. */
const shelfOf=i=>({...i,value:{...i.value,name:String(i.value?.name||'Without a name'),papers:Array.isArray(i.value?.papers)?i.value.papers:[]}});
export class Library{
  constructor(hub){this.hub=hub;this.items={};this.files=[];this.revision=0;this.rows=[];this.byId=new Map();this.heard=new Set();this.me=String(hub.info.viewer?.id||'me').replace(/[^\w-]+/g,'-');this.waits=new Map()}
  on(f){this.heard.add(f);return()=>this.heard.delete(f)}
  tell(what){for(const f of [...this.heard])f(what)}
  of(collection){return this.items[collection]||=new Map()}
  async load(){
    const [files,papers,shelves]=await Promise.all([this.hub.files.list({types:['pdf']}),this.hub.data.all('papers'),this.hub.data.all('shelves')]);
    this.files=files.files;this.revision=files.revision;this.items.papers=new Map(papers.map(i=>[i.id,i]));this.items.shelves=new Map(shelves.map(i=>[i.id,shelfOf(i)]));this.compose();
  }
  /** One list out of the files and the entries. A file that was moved is known by its content. */
  compose(){
    const files=new Map(this.files.map(f=>[f.path,f])),rows=[],used=new Set(),lost=[];
    for(const it of this.of('papers').values()){
      const v=it.value||{},p=v.file?.path,f=p&&files.get(p);
      if(f&&!used.has(p)){used.add(p);rows.push({id:it.id,rev:it.rev,value:v,file:f})}else if(p)lost.push(it);else rows.push({id:it.id,rev:it.rev,value:v,file:null});
    }
    for(const it of lost){
      const f=it.value.file.hash&&this.files.find(f=>f.hash===it.value.file.hash&&!used.has(f.path));if(f)used.add(f.path);
      rows.push({id:it.id,rev:it.rev,value:f?{...it.value,file:{path:f.path,hash:f.hash}}:it.value,file:f||null,gone:!f});
    }
    for(const f of this.files)if(!used.has(f.path))rows.push({id:this.idFor(f.path),rev:0,value:{file:{path:f.path,hash:f.hash}},file:f});
    this.rows=rows;this.byId=new Map(rows.map(r=>[r.id,r]));this.tell('papers');
  }
  idFor(path){for(let n=0;;n++){const id='p'+hashOf(path+(n?'\n'+n:'')),it=this.of('papers').get(id);if(!it||it.value?.file?.path===path)return id}}
  row(id){return this.byId.get(id)}
  rowOfFile(path){return this.rows.find(r=>r.file?.path===path)}
  paper(id){return {...this.row(id)?.value,id}}
  /** Collections of a paper's own things, fetched when it is opened. */
  async open(id){
    const got=await Promise.all(['highlights','notes'].map(c=>this.hub.data.all(c,{prefix:id+'.'})));
    ['highlights','notes'].forEach((c,i)=>{const m=this.of(c);for(const k of [...m.keys()])if(k.startsWith(id+'.')&&!got[i].some(x=>x.id===k))m.delete(k);for(const x of got[i])m.set(x.id,x)});
    this.tell('marks');
  }
  under(collection,id){return [...this.of(collection).values()].filter(i=>i.id.startsWith(id+'.'))}
  /** Saves one after another for each item, so that two quick presses do not race each other. */
  inTurn(key,job){const was=this.waits.get(key)||Promise.resolve(),now=was.catch(()=>{}).then(job);this.waits.set(key,now);const done=()=>{if(this.waits.get(key)===now)this.waits.delete(key)};now.then(done,done);return now}
  async write(collection,id,value,rev,about){
    const r=await this.hub.data.put(collection,id,value,{...about,rev});this.of(collection).set(id,{...this.of(collection).get(id),id,value,rev:r.rev,title:about.title,...(about.auto?{}:{by:this.hub.info.viewer?.name||'',agent:false}),updated:r.updated});return r;
  }
  /** edit(value) gives the new value, or null for no change; it runs again on the newest version when somebody saved in between. */
  change(collection,id,edit,about,first={}){
    return this.inTurn(collection+' '+id,async()=>{
      for(let n=0;;n++){
        const had=this.of(collection).get(id),value=edit(structuredClone(had?.value??first));if(!value)return had?.value;
        try{await this.write(collection,id,value,had?.rev||0,about(value));return value}
        catch(e){if(e.code!=='changed'||n>4)throw e;await this.fresh(collection,id)}
      }
    });
  }
  async fresh(collection,id){const it=await this.hub.data.get(collection,id);if(it)this.of(collection).set(id,collection==='shelves'?shelfOf(it):it);else this.of(collection).delete(id);return it}
  /** Changes a paper. The entry of a PDF is made at its first change. auto: the library does it on its own, so it is no person's change. */
  async edit(id,edit,auto=false){
    const start=this.row(id)?.value||{};
    const v=await this.change('papers',id,p=>{if(start.file&&!p.gone)p.file=start.file;const q=edit(p);return q&&this.ready(id,q)},auto?p=>({...paperItem(p),auto}):paperItem,start);
    this.compose();return v;
  }
  ready(id,p){p.added||=Date.now();if(!p.key&&p.title&&(p.authors?.length||p.year))p.key=makeKey(p,this.keys(id));return p}
  keys(but){return new Set(this.rows.filter(r=>r.id!==but&&r.value.key).map(r=>r.value.key))}
  /** Makes the entry of a PDF that has none yet, so that others can put notes and collections on it. */
  async enter(id){if(!this.of('papers').has(id)&&this.row(id))await this.edit(id,p=>p,true)}
  /** A form: base is what it showed first. -> {clashes} when somebody changed the same field; nothing is saved then. */
  async saveForm(id,base,mine){
    return this.inTurn('papers '+id,async()=>{
      for(let n=0;;n++){
        const had=this.of('papers').get(id),{value,clashes}=merge3(base,mine,had?.value||base);if(clashes.length)return {clashes,theirs:had.value};
        const p=this.ready(id,value);
        try{await this.write('papers',id,p,had?.rev||0,paperItem(p));this.compose();return {value:p}}
        catch(e){if(e.code!=='changed'||n>4)throw e;await this.fresh('papers',id)}
      }
    });
  }
  /** Fields found in the PDF or at Crossref; what a person typed stays. -> the names of the fields that changed */
  async found(id,fields,how){let changed=[];await this.edit(id,p=>{const r=applyFound(p,fields,how);changed=r.changed;return changed.length||!this.of('papers').has(id)?r.paper:null},true);return changed}
  /** Entries without a file, many at once. */
  async addMany(papers){
    const taken=this.keys(),items=papers.map(p=>{const q={...p,added:Date.now()};if(!q.key||taken.has(q.key))q.key=makeKey(q,taken);taken.add(q.key);return {id:'e'+newId(),value:q,...paperItem(q)}});
    for(let i=0;i<items.length;i+=100)await this.hub.data.putMany('papers',items.slice(i,i+100));
    await this.load();return items.map(i=>i.id);
  }
  /** What somebody else changed since the last look. */
  async news(){for(const c of ['papers','shelves']){const last=Math.max(0,...[...this.of(c).values()].map(i=>+i.updated||0)),r=await this.hub.data.list(c,{since:last,limit:200});if(r.items.some(i=>this.of(c).get(i.id)?.rev!==i.rev)){await this.load();return}}}
  /* ---- highlights and notes ---- */
  saveMark(id,value){return this.saveUnder('highlights',id,value,markItem)}
  saveNote(id,value){return this.saveUnder('notes',id,value,noteItem)}
  /** base: the version the writer started from. -> the item, or {clash: the other version} */
  async saveUnder(collection,id,value,item,base){
    const paper=this.paper(id.split('.')[0]);
    return this.inTurn(collection+' '+id,async()=>{
      const had=this.of(collection).get(id);
      try{await this.write(collection,id,value,(base||had)?.rev||0,item(value,paper))}
      catch(e){if(e.code!=='changed')throw e;const theirs=await this.fresh(collection,id);if(theirs)return {clash:theirs};await this.write(collection,id,value,0,item(value,paper))}
      this.tell('marks');return this.of(collection).get(id);
    });
  }
  /** Takes things away and gives the way back. */
  async remove(collection,id){const had=this.of(collection).get(id);await this.hub.data.remove(collection,id);this.of(collection).delete(id);this.tell(collection==='papers'?'papers':'marks');return async()=>{const p=this.paper(id.split('.')[0]);await this.write(collection,id,had.value,0,collection==='highlights'?markItem(had.value,p):noteItem(had.value,p));this.tell('marks')}}
  async removePaper(id){
    const kept={};for(const c of ['highlights','notes','pages','indexed','views']){const all=await this.hub.data.all(c,{prefix:c==='indexed'?id:c==='views'?`${this.me}.${id}`:id+'.'});kept[c]=all.map(i=>i.id)}
    for(const [c,ids] of Object.entries(kept))for(let i=0;i<ids.length;i+=200)await this.hub.data.remove(c,ids.slice(i,i+200));
    for(const s of this.of('shelves').values())if(s.value.papers.includes(id))await this.shelve(s.id,[id],false);
    if(this.of('papers').has(id)){await this.hub.data.remove('papers',id);this.of('papers').delete(id)}
    this.compose();
  }
  /** Gives an entry without a file a PDF of the project: everything goes to the PDF's own entry, and only then does the old one go. */
  async attach(id,path){
    const from=this.paper(id),to=this.rowOfFile(path)?.id||this.idFor(path);delete from.id;delete from.file;
    await this.edit(to,p=>({...p,...from,tags:[...new Set([...(p.tags||[]),...(from.tags||[])])],typed:[...new Set([...(p.typed||[]),...(from.typed||[])])],file:{path,hash:this.files.find(f=>f.path===path)?.hash}}));
    for(const c of ['notes','highlights'])for(const n of await this.hub.data.all(c,{prefix:id+'.'}))await this.hub.data.put(c,to+n.id.slice(id.length),{...n.value,paper:to},(c==='notes'?noteItem:markItem)(n.value,this.paper(to)));
    for(const s of this.of('shelves').values())if(s.value.papers.includes(id))await this.shelve(s.id,[to],true);
    await this.removePaper(id);return to;
  }
  /* ---- collections ---- */
  shelves(){return [...this.of('shelves').values()].sort((a,b)=>a.value.name.localeCompare(b.value.name))}
  async shelve(id,papers,on,name){
    await this.change('shelves',id,s=>{const was=s.papers||[];return {...s,name:name??s.name,papers:on?[...new Set([...was,...papers])]:was.filter(x=>!papers.includes(x))}},v=>({title:'Collection: '+v.name,text:v.papers.map(p=>this.paper(p).title).filter(Boolean).join('\n').slice(0,8000)}),{name:'',papers:[]});
    this.tell('papers');
  }
  async dropShelf(id){await this.hub.data.remove('shelves',id);this.of('shelves').delete(id);this.tell('papers')}
  /* ---- where a person was ---- */
  async view(paper){return (await this.hub.data.get('views',`${this.me}.${paper}`))?.value||{}}
  saveView(paper,v){return this.hub.data.put('views',`${this.me}.${paper}`,v,{title:'',text:''})}
}
