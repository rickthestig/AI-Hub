/* The Research library's screen: starts the parts, goes between the list and the reader, and holds what they share. Everything outside of this frame is the hub's
   (window.aihub, docs/plugins.md). */
import {box,button,state,toast,onError,watchDirty,clearDirty,dirty,dialog,el,plural,sure} from './ui.mjs';
import {Library,sayError} from './store.mjs';
import {Indexer} from './indexer.mjs';
import {makeKey} from './bibtex.mjs';
import {STYLES} from './references.mjs';
import {stateName,titleOf} from './describe.mjs';
import {Asked} from './ask.mjs';
import {List} from './library.mjs';
import {Reader} from './reader.mjs';
export class App{
  constructor(hub,root){
    const {may}=hub.info,some=v=>Array.isArray(v)?v.length>0:!!v;Object.assign(this,{hub,root,mayWrite:some(may.files_write),mayKeep:some(may.data),mayAsk:!!may.board,style:'apa',asks:new Map(),reader:null,shown:true});
    this.lib=new Library(hub);this.index=new Indexer(this.lib);this.asked_=new Asked(this);onError(e=>this.wrong(e));watchDirty(on=>hub.ui.dirty(on).catch(()=>{}));
  }
  say(e){return sayError(e)}
  wrong(e){console.warn(e);toast(this.say(e))}
  async start(){
    this.root.replaceChildren(box('rl-opening',box('skel'),box('skel'),box('skel')));
    if(!this.hub.info.project){this.root.replaceChildren(state('Open it in a project','The research library belongs to a project. Open a project and choose its Library tab.'));return}
    try{
      const [look]=await Promise.all([this.hub.data.get('views',this.lib.me+'.look'),this.lib.load(),this.index.load(),this.asked_.load()]);this.look=look?.value||{};
    }catch(e){this.root.replaceChildren(state('The library could not be opened',this.say(e),button('Try again',()=>this.start(),{cls:'primary'})));return}
    this.lib.loaded=true;if(STYLES.some(s=>s[0]===this.look.style))this.style=this.look.style;this.list=new List(this);if(this.look.sort){this.list.how.sort=this.look.sort;this.list.sort.value=this.look.sort}
    this.hub.on('params',p=>this.route(p));this.hub.on('show',()=>{this.shown=true;this.refresh(true)});this.hub.on('hide',()=>{this.shown=false});this.hub.on('off',()=>this.index.stop());
    setInterval(()=>{if(this.shown&&!document.hidden)this.refresh()},30000);await this.route(this.hub.params.get());this.refresh();
  }
  /** What others changed meanwhile, and answers that came. Quiet when the hub is away for a moment. */
  async refresh(all){
    if(this.busy)return;this.busy=true;
    try{if(all)await this.lib.load();else await this.lib.news();if(this.mayAsk&&await this.asked_.look())this.reader?.drawAsks();if(this.reader)await this.reader.fresh()}catch{}finally{this.busy=false}
  }
  /** The address says what is shown: {paper,page} or {file} from the hub's file preview, or nothing for the list. */
  async route(p){
    const id=p.file?this.lib.rowOfFile(p.file)?.id:p.paper;if(id&&this.reader?.id===id){if(p.page)this.reader.pages?.go(+p.page);return}if(!id&&!this.reader&&this.root.contains(this.list.node))return;
    if(this.reader){if(!await this.reader.leave()){this.hub.params.set({paper:this.reader.id}).catch(()=>{});return}this.reader.close();this.reader=null}
    if(id){this.reader=new Reader(this,id);this.root.replaceChildren(this.reader.node);document.body.classList.add('rl-reading');this.hub.ui.title(titleOf(this.lib.paper(id))).catch(()=>{});await this.reader.open(+p.page||0);return}
    document.body.classList.remove('rl-reading');this.root.replaceChildren(this.list.node);this.list.draw();this.hub.ui.title('').catch(()=>{});if(p.file)toast(`${p.file} is not in the library.`);
    if(this.last){this.list.rows.get(this.last)?.node.querySelector('.rl-title')?.focus();this.last=''}
  }
  async show(id,page){const p={paper:id,...(page?{page:String(page)}:{})};await this.hub.params.set(p);await this.route(p)}
  async home(){if(this.reader&&!await this.reader.leave())return;clearDirty();this.last=this.reader?.id;await this.hub.params.set({});await this.route({})}
  closeSide(){this.reader?.closeSide()}
  showNote(note){this.reader?.showNote(note)}
  asked(paper){if(this.reader?.id===paper)this.reader.drawAsks();toast('Sent to the board. The answer comes back as a note.')}
  changed(id){if(this.reader&&(!id||this.reader.id===id))this.reader.title();this.list.draw()}
  setStyle(v){this.style=v;this.keepLook()}
  keepLook(){this.hub.data.put('views',this.lib.me+'.look',{style:this.style,sort:this.list.how.sort},{title:'',text:''}).catch(()=>{})}
  newKey(p,id){return makeKey(p,this.lib.keys(id))}
  /** Asks before typed text goes. name: what stops being unsaved then. */
  async mayDrop(name,on){if(!on)return true;const yes=await sure('Leave without saving?','What you typed here is not saved yet.','Leave it');if(yes&&name)dirty(name,false);return yes}
  async setState(ids,k){for(const id of ids)await this.lib.edit(id,p=>({...p,state:k}));if(ids.length>1)toast(`${plural(ids.length,'paper')}: ${stateName(k)}.`)}
  async removePapers(ids){
    const rows=ids.map(i=>this.lib.row(i)).filter(Boolean),files=rows.filter(r=>r.file).map(r=>r.file.path);
    if(!await this.hub.ui.confirm({title:rows.length>1?`Remove ${rows.length} papers?`:'Remove this paper?',text:`Its details, highlights and notes are deleted${files.length?', and the PDF leaves the files of the project. The hub keeps earlier versions of the project':''}.`,yes:'Remove',danger:true}))return false;
    if(files.length)await this.hub.files.save(files.map(path=>({path,remove:true})),{summary:`Remove ${plural(files.length,'PDF')} from the library`});
    for(const r of rows)await this.lib.removePaper(r.id);await this.lib.load();if(this.reader&&ids.includes(this.reader.id)){clearDirty();await this.home()}toast('Removed.');return true;
  }
  async makeSearchable(rows,quiet){
    if(this.index.state){toast('Papers are being read already.');return}
    let r;try{r=await this.index.all(rows)}catch(e){toast(`${this.say(e)} What was read so far is kept.`);return}
    if(!r)return;if(r.failed.length){
      const d=dialog('Some papers could not be read'),l=el('ul');for(const f of r.failed.slice(0,40))l.append(el('li',`${titleOf(this.lib.paper(f.id))}: ${f.why}`));d.body.append(l);d.foot.append(button('Close',()=>d.close(),{cls:'primary'}));
    }else if(!quiet)toast(r.stopped?'Stopped. It goes on from here the next time.':`${plural(r.done,'paper')} read. People and agents can find their words now.`);
  }
}
export async function begin(){
  const root=document.getElementById('app');
  try{const hub=await window.aihub.ready();const app=new App(hub,root);await app.start();return app}catch(e){root.replaceChildren(state('The library could not start',sayError(e)))}
}
