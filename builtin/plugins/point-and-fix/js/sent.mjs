/* What was sent: how each request stands, what the agent said, its pictures before and after, and the change running beside the app as it is. */
import {el,box,button} from './ui.mjs';
import {nameOf,wantOf} from './request.mjs';
export class Sent{
  constructor(app){this.app=app;this.hub=app.hub;this.at=0;this.all=new Map();this.now=new Map();this.more=new Map();this.keys=new Map();this.node=box('pf-sent')}
  async load(){for(const i of await this.hub.data.all('asks'))this.all.set(i.id,{...i.value,id:i.id})}
  open(){return [...this.all.values()].filter(a=>a.state!=='good')}
  async add(r,notes){const a={title:r.title,notes:notes.map(n=>n.id),state:'',made:Date.now(),by:this.hub.info.viewer?.name||''};this.all.set(r.id,{...a,id:r.id});await this.hub.data.put('asks',r.id,a,{title:'',text:''})}
  async mark(ask,state){const {id,...v}={...ask,state};await this.hub.data.put('asks',id,v,{title:'',text:''});ask.state=state;this.draw();this.app.count()}
  /** How the requests stand now; the whole of one only when it moved on. */
  async look(){
    if(!this.all.size||!this.app.mayAsk)return;const at=Date.now(),list=await this.hub.board.list();this.now=new Map(list.map(t=>[t.id,t]));this.at=at;
    for(const a of this.open()){const t=this.now.get(a.id),had=this.more.get(a.id);if(t&&(!had||had.updated!==t.updated))this.more.set(a.id,await this.hub.board.get(a.id))}
    if(this.app.tab==='sent')this.draw();
  }
  draw(){
    const l=[...this.all.values()].sort((a,b)=>b.made-a.made),open=l.filter(a=>a.state!=='good'),good=l.filter(a=>a.state==='good'),key=JSON.stringify([l.map(a=>[a.id,a.state,this.now.get(a.id),this.more.get(a.id)?.updated,this.at>a.made]),this.app.app.list?.on]);
    if(key===this.key||this.node.contains(document.activeElement)&&document.activeElement.type==='range')return;this.key=key;const had=document.activeElement?.dataset?.k;
    for(const f of this.urls||[])URL.revokeObjectURL(f);this.urls=[];const was=this.node.querySelector('details')?.open;
    if(!l.length){this.node.replaceChildren(box('empty',el('h2','Nothing sent yet'),el('p','Notes you send to an agent show here, with how they stand and pictures of before and after.')));return}
    const fold=good.length?el('details'):null;if(fold){fold.open=!!was;fold.append(el('summary',`Looks good (${good.length})`),...good.map(a=>box('row pf-good',el('span',a.title,'grow'),this.press(a,'Open the task',()=>this.hub.ui.openTask(a.id),'ghost'),this.app.mayKeep&&this.press(a,'Take it up again',()=>this.mark(a,''),'ghost'))))}
    this.node.replaceChildren(...[open.length?null:el('p','Everything you sent looks good.','muted'),...open.map(a=>this.card(a)),fold].filter(Boolean));if(had)this.node.querySelector(`[data-k="${had}"]`)?.focus();
  }
  press(a,label,job,cls=''){const b=button(label,job,{cls:'sm '+cls});b.dataset.k=a.id+'.'+label.split(' ')[0];return b}
  card(a){
    const t=this.now.get(a.id),gone=!t&&this.at>a.made,m=this.more.get(a.id),notes=a.notes.map(id=>this.app.notes.all.get(id)).filter(Boolean),over=t&&['done','cancelled'].includes(t.status),back=m&&(m.result||m.pictures.length),node=el('article',undefined,'panel pf-ask');
    node.append(box('row',el('h3',a.title,'grow'),el('span',t?(t.needs_you?'Needs you':t.words):gone?'Not on the board':'Sent','pill '+(t?.needs_you?'warn':t?.status==='done'?'success':'info'))));
    if(t?.needs_you)node.append(box('row pf-needs',el('p',(m?.note||'The work waits for you: a question, or a change to approve.').replace(/[.\s]*$/,'.'),'grow'),this.press(a,'Open the task',()=>this.hub.ui.openTask(a.id),'primary')));
    if(notes.length>1||!back){const ol=el('ol','','pf-what');for(const n of notes)ol.append(el('li',`${nameOf(n)}: ${wantOf(n)}`));node.append(ol)}
    if(gone)node.append(el('p','This work is not on the board any more. Send the notes again if it is still wrong.','muted'));
    if(m?.pictures.length)node.append(this.pairs(a,m.pictures));
    if(m?.result){const r=el('p',m.result.length>700?m.result.slice(0,700).trimEnd()+' …':m.result,'pf-result');node.append(el('h4','What the agent says'),r);if(m.result.length>700)node.append(this.press(a,'Read all of it',b=>{r.textContent=m.result;b.remove()},'ghost'))}
    const acts=box('row');
    if(back&&!over&&this.app.mayStart&&this.app.app.list?.on)acts.append(this.press(a,'Show it running',()=>this.running(a,m)));
    if(this.app.mayKeep&&(back||over))acts.append(this.press(a,'Looks good',()=>this.mark(a,'good'),back?'primary':''),this.press(a,'Not right yet',()=>this.app.notes.again(a,notes.length===1?notes[0]:null)));
    if(!t?.needs_you&&t)acts.append(this.press(a,'Open the task',()=>this.hub.ui.openTask(a.id),'ghost'));node.append(acts);
    if(back&&t&&!over)node.append(el('p','Looks good only marks it here. The change itself is approved in the hub, in its task.','muted'));return node;
  }
  /** The change beside the app as it is now, to switch between. */
  async running(a,m){
    const ids=new Set([a.id,...m.tasks.map(t=>t.id)]),list=(await this.hub.previews.list()).previews,had=list.find(p=>ids.has(p.task)),r=had||await this.hub.previews.startTask(a.id);if(!r)return;
    const now=list.find(p=>p.revision);if(now)await this.hub.previews.show(now.id,{slot:'before'});await this.hub.previews.show(r.id,{slot:'after'});await this.app.app.look();
  }
  /** Before and after of each page, one over the other, with a slider. */
  pairs(a,pictures){
    const pages=new Map(),out=box('pf-pairs');for(const p of pictures){const m=/^(.*\/)(before|after)-(.+)\.\w+$/.exec(p.name);if(!m)continue;const k=m[1]+m[3];if(!pages.has(k))pages.set(k,{page:m[3]});pages.get(k)[m[2]]=p.name}
    for(const g of pages.values()){
      const f=el('figure'),frame=box('pf-pair'),words=g.page.replace(/-/g,' ');f.append(el('figcaption',words),frame);out.append(f);
      const put=side=>{const i=el('img',undefined,'pf-'+side);i.alt=`${side==='before'?'Before':'After'}: ${words}`;frame.append(i);this.hub.board.picture(a.id,g[side]).then(b=>{const u=URL.createObjectURL(b);this.urls.push(u);i.src=u}).catch(()=>{i.remove();f.append(el('p',`The picture of ${side} is not there any more.`,'muted'))});return i};
      if(g.before)put('before');if(g.after)put('after');
      if(g.before&&g.after){
        const r=el('input'),set=()=>{frame.style.setProperty('--at',r.value+'%');r.setAttribute('aria-valuetext',`${r.value} percent before`)};r.type='range';r.min=0;r.max=100;r.value='50';r.oninput=set;r.setAttribute('aria-label',`Before and after: ${words}`);set();
        f.append(r,box('pf-sides muted',el('span','Before, left of the slider'),el('span','After, right of it')));
      }else f.append(el('p',g.after?'Only a picture of after came.':'Only a picture of before came.','muted'));
    }
    return out;
  }
}
