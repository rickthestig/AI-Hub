/* The notes that are not sent yet: made by a pick or a picture, put in order, and sent together or one by one. */
import {el,box,button,plural,toast,run} from './ui.mjs';
import {nameOf,ready,requestOf} from './request.mjs';
import {takeIn,finished,markWindow,wantField} from './picture.mjs';
const newId=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,8);
export class Notes{
  constructor(app){
    this.app=app;this.hub=app.hub;this.all=new Map();this.pictures=new Map();this.rows=new Map();this.waits=new Map();
    this.list=el('ol',undefined,'pf-notes');this.foot=box('pf-send');this.node=box('',this.list,this.foot);let turn=Promise.resolve();this.hub.on('pick',p=>{turn=turn.then(()=>run(null,()=>this.fromPick(p)))});   // one after the other, so that they keep their order
  }
  async load(){for(const i of await this.hub.data.all('notes'))this.all.set(i.id,{...i.value,id:i.id,rev:i.rev});this.draw()}
  /** What others wrote, sent or deleted meanwhile. A note somebody is typing in here stays as it is. */
  async look(){
    const had=new Map([...this.all].map(([id,n])=>[id,n.rev])),got=new Map((await this.hub.data.all('notes')).map(i=>[i.id,i]));let moved=false;
    const free=id=>this.all.get(id)?.rev===had.get(id)&&!this.waits.has(id)&&!this.rows.get(id)?.node.contains(document.activeElement);
    for(const [id,i] of got)if(i.rev!==had.get(id)&&free(id)){this.all.set(id,{...i.value,id,rev:i.rev});this.rows.delete(id);moved=true}
    for(const id of had.keys())if(!got.has(id)&&free(id)){this.all.delete(id);moved=true}
    if(moved)this.draw();
  }
  open(){return [...this.all.values()].filter(n=>!n.sent).sort((a,b)=>a.n-b.n||(a.id<b.id?-1:1))}
  async save(note){
    const {id,rev,...value}=note,o={title:nameOf(note),text:[note.want,...(note.quick||[]),note.pick?.text].filter(Boolean).join('\n').slice(0,4000)};let r;
    try{r=await this.hub.data.put('notes',id,value,{...o,rev:rev||0})}
    catch(e){if(e.code!=='changed')throw e;const now=await this.hub.data.get('notes',id);if(!now||now.value.sent)throw e;r=await this.hub.data.put('notes',id,{...now.value,want:note.want,quick:note.quick,marks:note.marks,n:note.n},{...o,rev:now.rev})}   // somebody saved in between: what was typed here goes on top
    note.rev=r.rev;this.all.set(id,note);
  }
  async add(value){
    const last=this.open().at(-1),note={n:(last?.n||0)+1,want:'',quick:[],marks:[],sent:'',by:this.hub.info.viewer?.name||'',made:Date.now(),...value,id:value.id||newId()};await this.save(note);this.draw();
    const row=this.rows.get(note.id);row?.node.classList.add('pf-new');row?.node.scrollIntoView({block:'nearest'});return note;
  }
  async fromPick(p){
    const {preview,slot,...pick}=p;if(!this.app.mayKeep)return;await this.add({kind:'pick',pick,width:p.view.w,revision:this.app.app.seen(preview)});if(this.app.tab!=='notes')await this.app.go('notes',true);
  }
  async fromPicture(file){
    const picture=await takeIn(file);
    await markWindow(picture,{},async v=>{const id=newId();await this.hub.data.put('pictures',id,picture,{title:'',text:''});this.pictures.set(id,picture);await this.add({id,kind:'picture',...v});if(this.app.tab!=='notes')await this.app.go('notes',true)});
  }
  async picture(id){if(!this.pictures.has(id)){const i=await this.hub.data.get('pictures',id);if(!i)throw Object.assign(Error('gone'),{code:'not_found'});this.pictures.set(id,i.value)}return this.pictures.get(id)}
  /** Typed text is kept a moment after the last letter, and before anything is sent. */
  later(note,v){
    Object.assign(note,v);clearTimeout(this.waits.get(note.id));this.app.dirty(note.id,true);this.waits.set(note.id,setTimeout(()=>run(null,()=>this.keep(note)),700));this.drawFoot();
  }
  async keep(note){if(!this.waits.has(note.id))return;clearTimeout(this.waits.get(note.id));this.waits.delete(note.id);try{await this.save(note);if(!this.waits.has(note.id))this.app.dirty(note.id,false)}catch(e){if(!this.waits.has(note.id))this.waits.set(note.id,0);throw e}}
  async move(note,by){const l=this.open(),i=l.indexOf(note),o=l[i+by];if(!o)return;l.splice(i,1);l.splice(i+by,0,note);for(const [k,x] of l.entries())if(x.n!==k+1){x.n=k+1;await this.save(x)}this.draw();const b=this.rows.get(note.id).node.querySelector(by<0?'.pf-up':'.pf-down');(b.disabled?this.rows.get(note.id).node.querySelector('textarea'):b).focus()}
  async remove(note){
    clearTimeout(this.waits.get(note.id));this.waits.delete(note.id);this.app.dirty(note.id,false);const picture=note.kind==='picture'?await this.picture(note.id).catch(()=>null):null;
    await this.hub.data.remove('notes',[note.id]);if(note.kind==='picture')await this.hub.data.remove('pictures',[note.id]);this.all.delete(note.id);this.draw();
    toast('The note was deleted.',async()=>{if(picture)await this.hub.data.put('pictures',note.id,picture,{title:'',text:''});note.rev=0;await this.save(note);this.draw()});
  }
  row(note){
    const node=el('li',undefined,'panel pf-note'),head=box('row',el('span','','pf-n'),el('strong',nameOf(note),'grow pf-name')),up=button('↑',()=>this.move(note,-1),{cls:'ghost sm pf-up',title:'Move up'}),down=button('↓',()=>this.move(note,1),{cls:'ghost sm pf-down',title:'Move down'});
    const words=wantField(note,v=>this.later(note,v)),seen=[note.width&&`Seen ${note.width} pixels wide`,note.revision&&`revision ${note.revision}`,note.by].filter(Boolean).join(', ');words.node.inert=!this.app.mayKeep;
    if(this.app.mayKeep)head.append(up,down,button('Delete',()=>this.remove(note),{cls:'ghost sm'}));node.append(head,el('p',seen,'muted pf-seen'));
    if(note.kind==='picture'){
      const holder=box('pf-shot');node.append(holder);this.picture(note.id).then(async p=>{
        const i=el('img');i.alt='The picture with what was marked on it';const show=async()=>{if(i.src)URL.revokeObjectURL(i.src);i.src=URL.createObjectURL(new Blob([await finished(p,note.marks)],{type:'image/jpeg'}))};await show();holder.append(i);
        if(this.app.mayKeep)holder.append(button('Change the marks',()=>markWindow(p,note,async v=>{Object.assign(note,v);await this.save(note);this.rows.delete(note.id);this.draw()}),{cls:'sm'}));
      }).catch(()=>holder.append(el('p','The picture of this note is not there any more. Delete the note and make it again.','muted')));
    }
    node.append(words.node);return {node,up,down,n:head.firstChild,words};
  }
  draw(){
    const l=this.open(),ids=new Set(l.map(n=>n.id));for(const id of [...this.rows.keys()])if(!ids.has(id))this.rows.delete(id);
    l.forEach((n,i)=>{if(!this.rows.has(n.id))this.rows.set(n.id,this.row(n));const r=this.rows.get(n.id);r.n.textContent=String(i+1);r.up.disabled=!i;r.down.disabled=i===l.length-1});
    const nodes=l.map(n=>this.rows.get(n.id).node);if(nodes.length!==this.list.children.length||nodes.some((n,i)=>this.list.children[i]!==n))this.list.replaceChildren(...nodes);this.drawFoot();this.app.count();
  }
  drawFoot(){
    const l=this.open(),full=l.filter(ready),less=l.length-full.length,key=`${l.length}/${full.length}`;if(key===this.footKey)return;this.footKey=key;this.foot.hidden=!l.length;if(!l.length)return;
    if(!this.app.mayAsk){this.foot.replaceChildren(el('p','Sending notes to an agent needs the right to add work to this project’s board.','muted'));return}
    const all=button(full.length>1?`Send ${full.length} notes as one request`:'Send the note',()=>this.send([this.open().filter(ready)]),{cls:'primary'});all.disabled=!full.length;
    this.foot.replaceChildren(box('row',all,full.length>1?button('Send one request each',()=>this.send(this.open().filter(ready).map(n=>[n]))):null),el('p',less?`${plural(less,'note')} ${less===1?'does':'do'} not say yet what should change, and ${less===1?'waits':'wait'} here.`:'The hub shows you the whole request before it goes.','muted'));
  }
  async send(groups){
    let sent=0;for(const id of [...this.waits.keys()])await this.keep(this.all.get(id));if(this.app.app.picking)await this.app.app.pick(false);
    const now=new Map((await this.hub.data.all('notes')).map(i=>[i.id,i.value]));let gone=0;   // somebody else may have sent or deleted some meanwhile
    groups=groups.map(g=>g.filter(n=>{const v=now.get(n.id);if(v&&!v.sent)return true;gone++;if(v)n.sent=v.sent;else this.all.delete(n.id);return false})).filter(g=>g.length);
    if(gone){this.draw();if(!groups.length)return toast('Somebody else sent or deleted these already.')}
    try{
      for(const notes of groups){
        const {title,detail,places}=requestOf(notes,this.app.project.name),files=[];
        for(const [i,n] of notes.entries())if(n.kind==='picture')files.push({name:`note-${i+1}.jpg`,bytes:await finished(await this.picture(n.id),n.marks)});
        if(places)files.push({name:'places.json',bytes:new TextEncoder().encode(places)});
        const r=await this.hub.board.ask({title,detail,size:'small',agent:'fixer',...(files.length?{files}:{})});if(!r)break;
        sent++;await this.app.sent.add(r,notes);for(const n of notes){n.sent=r.id;await this.save(n)}this.draw();
      }
    }finally{if(sent){await this.app.go('sent',true);this.app.sent.look().catch(()=>{})}}
    if(sent)toast(sent>1?`${sent} requests were sent.`:'The request was sent. An agent takes it from here.');
  }
  async again(ask,first){const n=await this.add({kind:first?.pick?'pick':'again',...(first?.pick?{pick:first.pick,width:first.width}:{}),earlier:{id:ask.id,title:ask.title}});await this.app.go('notes',true);this.rows.get(n.id).words.focus()}
}
