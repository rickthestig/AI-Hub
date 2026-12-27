/* The list of papers (Research library): looking for one, filters, several at once, and adding PDFs by dropping or picking them. A row is made once and kept until its
   paper changes, so typing in the search stays quick with many hundred papers. */
import {el,box,button,iconButton,menuButton,input,choose,dialog,field,state,toast,plural,run} from './ui.mjs';
import {STATES,stateName,titleOf,byline,sift,choices,slug,newId,hands} from './describe.mjs';
import {details,shelfWindow} from './details.mjs';
import {citeWindow,importWindow} from './cite.mjs';
import {askWindow} from './ask.mjs';
const MOST=38*1024*1024;   // the hub takes 40 MiB in one save
const SORTS=[['added','Newest first'],['title','By title'],['author','By author'],['year','By year']];
export class List{
  constructor(app){
    Object.assign(this,{app,lib:app.lib,picked:new Set(),rows:new Map(),how:{words:'',state:'',tag:'',year:'',shelf:'',sort:'added'}});this.node=box('rl-library');this.build();
    this.lib.on(what=>{if(what==='papers')this.draw()});app.index.on(()=>this.progress());
  }
  build(){
    const {app}=this,again=()=>this.draw();
    this.find=input('',{type:'search',placeholder:'Find a paper'});this.find.setAttribute('aria-label','Find a paper by its title, authors, tags or abstract');this.find.oninput=()=>{this.how.words=this.find.value;this.draw()};
    this.find.onkeydown=e=>{if(e.key==='ArrowDown'){e.preventDefault();this.list.querySelector('.rl-title')?.focus()}};
    this.sort=choose(SORTS,'added',v=>{this.how.sort=v;again();app.keepLook()},'Order');
    this.adding=menuButton('Add',()=>[...(app.mayWrite?[['PDFs from this computer',()=>this.files.click()]]:[]),['From BibTeX',()=>importWindow(app)],['A paper without a file',()=>this.blank()]],{cls:'primary',ico:'plus'});
    this.files=input('',{type:'file',accept:'application/pdf,.pdf',multiple:true,hidden:true});this.files.onchange=()=>{const f=[...this.files.files];this.files.value='';run(this.adding,()=>this.add(f))};
    this.states=box('rl-states');this.states.setAttribute('role','group');this.states.setAttribute('aria-label','Reading');this.more=box('rl-filters');this.count=el('span','','muted');this.count.setAttribute('role','status');this.work=box('rl-work');
    this.list=el('ul',undefined,'rl-list');this.list.onkeydown=e=>this.key(e);this.hint=box('');this.bar=box('rl-picked');this.bar.hidden=true;
    this.node.append(box('rl-head',this.find,this.sort,this.adding,menuButton('',()=>this.acts(),{ico:'more',title:'More',cls:'ghost'}),this.files),box('rl-sieve',this.states,this.more),box('rl-count',this.count,this.work),this.hint,this.list,this.bar);
    const over=box('rl-drop',el('strong','Drop PDFs to add them to the library'));over.hidden=true;document.body.append(over);let deep=0;const files=e=>[...e.dataTransfer?.types||[]].includes('Files')&&app.mayWrite&&!app.reader;
    addEventListener('dragenter',e=>{if(files(e)){e.preventDefault();deep++;over.hidden=false}});addEventListener('dragleave',e=>{if(files(e)&&--deep<=0){deep=0;over.hidden=true}});addEventListener('dragover',e=>{if(files(e))e.preventDefault()});
    addEventListener('drop',e=>{if(!files(e))return;e.preventDefault();deep=0;over.hidden=true;run(this.adding,()=>this.add([...e.dataTransfer.files]))});
  }
  acts(){const {app}=this,rows=this.shown||[],left=app.index.left().length;return [['Cite all papers shown',()=>citeWindow(app,rows.map(r=>r.id))],...(rows.length?[['Pick all papers shown',()=>{for(const r of rows)this.picked.add(r.id);this.draw()}]]:[]),null,[left?`Make everything searchable (${left} left)`:'Everything is searchable',()=>left?app.makeSearchable():toast('The words of every PDF can be found.')]]}
  /** What the filters offer follows what the library holds. */
  sieve(){
    const {how}=this,{tags,years}=choices(this.lib.rows),n=s=>this.lib.rows.filter(r=>(r.value.state||'toread')===s).length;
    const focus=document.activeElement,was=this.states.contains(focus)?focus.dataset.state:null;
    this.states.replaceChildren(...[['','All',this.lib.rows.length],...STATES.map(([k,t])=>[k,t,n(k)])].map(([k,t,c])=>{const b=el('button',`${t} ${c}`,'sm');b.type='button';b.dataset.state=k;b.setAttribute('aria-pressed',String(how.state===k));b.onclick=()=>{how.state=k;this.draw()};return b}));if(was!==null)[...this.states.childNodes].find(b=>b.dataset.state===was)?.focus();
    const key=JSON.stringify([tags,years,this.lib.shelves().map(s=>[s.id,s.value.name,s.value.papers.length]),how.tag,how.year,how.shelf]);if(key===this.sieved)return;this.sieved=key;
    const kept=(k,list)=>{if(how[k]&&!list.includes(how[k]))how[k]=''};kept('tag',tags.map(t=>t[0]));kept('year',years);kept('shelf',this.lib.shelves().map(s=>s.id));
    const set=k=>v=>{how[k]=v;this.draw()},out=[];
    if(this.lib.shelves().length)out.push(choose([['','Every collection'],...this.lib.shelves().map(s=>[s.id,`${s.value.name} (${s.value.papers.filter(p=>this.lib.row(p)).length})`])],how.shelf,set('shelf'),'Collection'));
    if(how.shelf)out.push(menuButton('',()=>this.shelfActs(how.shelf),{ico:'more',title:'This collection',cls:'ghost sm'}));
    if(tags.length)out.push(choose([['','Every tag'],...tags.map(([t,c])=>[t,`${t} (${c})`])],how.tag,set('tag'),'Tag'));
    if(years.length>1)out.push(choose([['','Every year'],...years.map(y=>[y,y==='none'?'No year':y])],how.year,set('year'),'Year'));
    this.more.replaceChildren(...out);
  }
  shelfActs(id){
    const {lib,app}=this,s=lib.of('shelves').get(id);
    return [['Rename',async()=>{const name=await app.hub.ui.ask({title:'Rename the collection',label:'Name',value:s.value.name});if(name?.trim())await lib.shelve(id,[],true,name.trim().slice(0,80))}],['Delete the collection',async()=>{if(await app.hub.ui.confirm({title:'Delete this collection?',text:`${s.value.name} goes away. Its papers stay in the library.`,yes:'Delete',danger:true})){this.how.shelf='';await lib.dropShelf(id)}},{danger:true}]];
  }
  draw(){
    if(!this.lib.loaded)return;const {how,lib}=this;this.sieve();
    const shelf=how.shelf&&lib.of('shelves').get(how.shelf),rows=this.shown=sift(lib.rows,{...how,collection:shelf?new Set(shelf.value.papers):null}),focus=document.activeElement,at=this.list.contains(focus)?focus.closest('li')?.dataset.id:null;
    for(const id of [...this.picked])if(!lib.row(id))this.picked.delete(id);for(const id of [...this.rows.keys()])if(!lib.row(id))this.rows.delete(id);
    this.list.replaceChildren(...rows.map(r=>this.row(r)));if(at&&document.activeElement!==focus)(focus.isConnected?focus:this.rows.get(at)?.node.querySelector('.rl-title'))?.focus();
    const any=lib.rows.length,narrowed=how.words||how.state||how.tag||how.year||how.shelf;this.count.textContent=rows.length===any?plural(any,'paper'):`${rows.length} of ${plural(any,'paper')}`;
    this.hint.replaceChildren(...(!any?[state('No papers yet',this.app.mayWrite?'Drop PDFs here, or add them from this computer. Every PDF that is in this project shows up by itself.':'Every PDF in the files of this project shows up here by itself.',...(this.app.mayWrite?[button('Add PDFs',()=>this.files.click(),{cls:'primary'})]:[]),button('Add from BibTeX',()=>importWindow(this.app)))]
      :!rows.length?[state('No paper fits',shelf&&!shelf.value.papers.length?'This collection is empty. Pick papers in the list and put them in it.':'Try fewer words or another filter.',...(narrowed?[button('Show all papers',()=>{Object.assign(how,{words:'',state:'',tag:'',year:'',shelf:''});this.find.value='';this.draw()})]:[]))]:[]));
    this.drawBar();this.progress();
  }
  row(r){
    const had=this.rows.get(r.id),key=`${r.rev} ${r.file?.path||''} ${!!r.gone}`;if(had?.key===key){had.check.checked=this.picked.has(r.id);return had.node}
    const {app,lib}=this,p=r.value,li=el('li'),check=input('',{type:'checkbox',checked:this.picked.has(r.id)}),title=el('button',titleOf(p),'rl-title'),line=byline(p),state=menuButton(stateName(p.state),()=>STATES.map(([k,n])=>[n,()=>app.setState([r.id],k),{on:(this.lib.paper(r.id).state||'toread')===k}]),{cls:'sm ghost rl-state-'+(p.state||'toread')});
    li.dataset.id=r.id;check.setAttribute('aria-label','Pick '+titleOf(p));check.onchange=()=>{if(check.checked)this.picked.add(r.id);else this.picked.delete(r.id);this.drawBar()};
    title.type='button';title.onclick=()=>r.file?app.show(r.id):details(app,r.id);state.title='Reading';
    const about=el('p',line||(p.title?'':r.file?.path||''),'muted'),tags=(p.tags||[]).map(t=>{const b=el('button',t,'rl-tag');b.type='button';b.title='Show papers with this tag';b.onclick=()=>{this.how.tag=t;this.draw()};return b});
    if(!r.file)tags.unshift(el('span',r.gone?'The PDF is gone from the project':'No PDF','pill'+(r.gone?' warn':'')));
    const it=lib.of('papers').get(r.id);if(it?.made_agent){const s=el('span','Added by an agent','pill info');s.title=hands(it);tags.unshift(s)}
    li.append(check,box('rl-paper',title,about,tags.length?box('rl-tags',...tags):null),state,menuButton('',()=>[...(r.file?[['Read',()=>app.show(r.id)]]:[]),['Details',()=>details(app,r.id)],['Collections',()=>shelfWindow(app,[r.id])],['Cite',()=>citeWindow(app,[r.id])],...(app.mayAsk?[['Ask an agent',()=>askWindow(app,[r.id])]]:[])],{ico:'more',title:'More about '+titleOf(p),cls:'ghost sm'}));
    this.rows.set(r.id,{key,node:li,check});return li;
  }
  key(e){
    const li=e.target.closest('li');if(!li||!e.target.classList.contains('rl-title'))return;
    const to={ArrowDown:li.nextElementSibling,ArrowUp:li.previousElementSibling,Home:this.list.firstElementChild,End:this.list.lastElementChild}[e.key];
    if(to!==undefined){e.preventDefault();(to?.querySelector('.rl-title')||(e.key==='ArrowUp'?this.find:null))?.focus()}else if(e.key==='x'){e.preventDefault();li.querySelector('input').click()}
  }
  drawBar(){
    const {app}=this,ids=()=>[...this.picked],n=this.picked.size;this.bar.hidden=!n;if(!n){this.bar.replaceChildren();return}
    this.bar.replaceChildren(el('strong',`${n} picked`),menuButton('Reading',()=>STATES.map(([k,t])=>[t,()=>app.setState(ids(),k)]),{cls:'sm'}),button('Collections',()=>shelfWindow(app,ids()),{cls:'sm'}),button('Tag',()=>this.tag(ids()),{cls:'sm'}),button('Cite',()=>citeWindow(app,ids()),{cls:'sm'}),...(app.mayAsk?[button('Ask an agent',()=>n>12?toast('Pick at most 12 papers for one question.'):askWindow(app,ids()),{cls:'sm'})]:[]),el('span',undefined,'grow'),iconButton('close','Pick none',()=>{this.picked.clear();this.draw()},'ghost sm'));
  }
  async tag(ids){
    const t=await this.app.hub.ui.ask({title:'Add a tag',label:`Tag for ${plural(ids.length,'paper')}`,value:''}),list=(t||'').split(',').map(x=>x.trim()).filter(Boolean);if(!list.length)return;
    for(const id of ids)await this.lib.edit(id,p=>({...p,tags:[...new Set([...(p.tags||[]),...list])]}));toast(`Added to ${plural(ids.length,'paper')}.`);
  }
  progress(){
    const s=this.app.index.state,left=this.lib.loaded?this.app.index.left().length:0;
    if(s)this.work.replaceChildren(el('span',s.stop?'Stopping':`Reading ${s.at} of ${s.of}${s.count?`, page ${s.page} of ${s.count}`:''}`,'muted'),...(s.stop?[]:[button('Stop',()=>this.app.index.stop(),{cls:'sm ghost'})]));
    else this.work.replaceChildren(...(left&&this.app.mayKeep?[button(`Make everything searchable (${left} left)`,()=>this.app.makeSearchable(),{cls:'sm ghost'})]:[]));
  }
  /** A paper that is only known by its data, such as a book on the shelf. */
  blank(){
    const d=dialog('A paper without a file'),t=input('',{maxLength:500}),form=el('form');form.append(field('Title',t));d.body.append(form);form.onsubmit=e=>{e.preventDefault();ok.click()};
    const ok=button('Add it',async()=>{const title=t.value.trim();if(!title){t.focus();return}const id='e'+newId();await this.lib.edit(id,p=>({...p,title,typed:['title']}));d.close(true);details(this.app,id)},{cls:'primary'});d.foot.append(ok);t.focus();
  }
  /** Files from the computer: saved to library/ in one save, then read. */
  async add(files){
    const taken=new Set(this.lib.files.map(f=>f.path.toLowerCase())),put=[],no=[],big=[];
    for(const f of files){
      if(f.size>MOST){big.push(f.name);continue}const bytes=await f.arrayBuffer();if(!new TextDecoder('latin1').decode(bytes.slice(0,1024)).includes('%PDF-')){no.push(f.name);continue}
      const base=slug(f.name.replace(/\.pdf$/i,''),90);let path=`library/${base}.pdf`;for(let n=2;taken.has(path.toLowerCase());n++)path=`library/${base}-${n}.pdf`;taken.add(path.toLowerCase());put.push({path,bytes});
    }
    if(put.length){
      for(let i=0;i<put.length;){const some=[];let sum=0;while(i<put.length&&some.length<100&&(!some.length||sum+put[i].bytes.byteLength<=MOST))sum+=put[i].bytes.byteLength,some.push(put[i++]);await this.app.hub.files.save(some,{summary:`Add ${plural(some.length,'PDF')} to the library`})}   // one save, unless they are too large together
      await this.lib.load();
      const rows=put.map(p=>this.lib.rowOfFile(p.path)).filter(Boolean);if(this.app.mayKeep)this.app.makeSearchable(rows,true);
    }
    toast([put.length&&`${plural(put.length,'PDF')} added.`,no.length&&`${no.slice(0,3).join(', ')}${no.length>3?` and ${no.length-3} more`:''} ${no.length===1?'is':'are'} not a PDF and ${no.length===1?'was':'were'} left out.`,big.length&&`${big.slice(0,3).join(', ')} ${big.length===1?'is':'are'} larger than 38 MiB, more than the hub takes from here. Save such a file to the project another way and it shows up by itself.`].filter(Boolean).join(' ')||'Nothing was added.');
  }
}
