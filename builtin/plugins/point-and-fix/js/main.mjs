/* The Point and fix screen: holds what its parts share, and goes between Notes and Sent. Everything outside of this frame is the hub's (window.aihub,
   docs/plugin-api.md). The app itself never shows in here: the hub shows it beside this screen and says what was clicked. */
import {el,box,button,toast,run,onError,sayError} from './ui.mjs';
import {AppPart} from './app.mjs';
import {Notes} from './notes.mjs';
import {Sent} from './sent.mjs';
export class App{
  constructor(hub,root){
    const {may,project}=hub.info;Object.assign(this,{hub,root,project,mayKeep:!!may.data,mayAsk:!!may.board,mayStart:!!may.previews,tab:'notes',on:true,unsaved:new Set()});
    onError(e=>this.wrong(e));this.app=new AppPart(this);this.notes=new Notes(this);this.sent=new Sent(this);
  }
  wrong(e){console.warn(e);toast(sayError(e))}
  dirty(name,on){const was=this.unsaved.size;this.unsaved[on?'add':'delete'](name);if(!was!==!this.unsaved.size)this.hub.ui.dirty(!!this.unsaved.size).catch(()=>{})}
  async start(){
    if(!this.project){this.root.replaceChildren(box('empty',el('h2','Open it in a project'),el('p','Open a project and choose its Fix tab.')));return}
    this.root.replaceChildren(box('',el('span',undefined,'skel'),el('span',undefined,'skel')));
    try{await Promise.all([this.notes.load(),this.sent.load()])}
    catch(e){this.root.replaceChildren(box('empty',el('h2','Your notes could not be opened'),el('p',sayError(e)),button('Try again',()=>this.start(),{cls:'primary'})));return}
    this.tabs=['notes','sent'].map(k=>{const b=button('',()=>this.go(k,true),{cls:'pf-tab'});b.id='tab-'+k;b.setAttribute('role','tab');b.setAttribute('aria-controls','pane-'+k);b.dataset.k=k;return b});
    const list=box('pf-tabs',...this.tabs);list.setAttribute('role','tablist');list.setAttribute('aria-label','Point and fix');
    list.onkeydown=e=>{if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;e.preventDefault();const k=this.tab==='notes'?'sent':'notes';this.go(k,true).then(()=>this.tabs.find(b=>b.dataset.k===k).focus())};
    this.panes={notes:box('',this.app.node,this.notes.node),sent:box('',this.sent.node)};for(const [k,n] of Object.entries(this.panes)){n.id='pane-'+k;n.setAttribute('role','tabpanel');n.setAttribute('aria-labelledby','tab-'+k)}
    this.root.replaceChildren(list,this.panes.notes,this.panes.sent);await this.go(this.hub.params.get().tab);
    this.hub.on('params',p=>this.go(p.tab));this.hub.on('show',()=>{this.on=true;this.fresh()});this.hub.on('hide',()=>{this.on=false});
    setInterval(()=>{if(this.on&&!document.hidden)this.fresh()},15000);await this.fresh(true);
  }
  async go(tab,keep){
    this.tab=tab==='sent'?'sent':'notes';this.count();for(const [k,n] of Object.entries(this.panes))n.hidden=k!==this.tab;if(this.tab==='sent')this.sent.draw();
    if(keep)await this.hub.params.set(this.tab==='sent'?{tab:'sent'}:{});
  }
  count(){
    if(!this.tabs)return;const n={notes:this.notes.open().length,sent:this.sent.open().length};
    for(const b of this.tabs){const k=b.dataset.k,on=k===this.tab;b.textContent=(k==='notes'?'Notes':'Sent')+(n[k]?` (${n[k]})`:'');b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1}
  }
  /** What moved on meanwhile. Quiet when the hub is away for a moment, but for the first time. */
  async fresh(first){
    const all=await Promise.allSettled([this.app.look(),this.sent.look(),first?null:this.notes.look()]);if(first)for(const x of all)if(x.status==='rejected')this.wrong(x.reason);this.count();
  }
}
export async function begin(){
  const root=document.getElementById('app');
  try{const app=new App(await window.aihub.ready(),root);await app.start();return app}catch(e){root.replaceChildren(box('empty',el('h2','This screen could not start'),el('p',sayError(e))))}
}
