/* Highlights and notes of one paper (Research library): the boxes on its pages, the bar over a selection, and the list beside the pages where they are read, changed and
   deleted. A highlight whose file was saved anew is looked for by its words. An open editor is never redrawn, so nobody's typing is lost when others change things. */
import {el,box,button,menuButton,input,choose,dirty,toast} from './ui.mjs';
import {around,tidy,locate,outward,fold,rectsOf} from './text.mjs';
import {newId,noteText,byAgent,byName} from './describe.mjs';
import {quotation} from './references.mjs';
import {askWindow,noteBody} from './ask.mjs';
export const COLOURS=[['yellow','Yellow'],['green','Green'],['blue','Blue'],['pink','Pink']];
export class Marks{
  constructor({app,id,hash,texts,pages,labels,open}){
    Object.assign(this,{app,lib:app.lib,id,hash,texts,pages,labels,open,placed:new Map(),tried:new Map(),editors:new Map(),chosen:'',finds:null,ends:new AbortController()});
    this.list=box('rl-side-list');this.bar=this.makeBar();
    const on=(t,name,f)=>t.addEventListener(name,f,{signal:this.ends.signal});let wait=0,down=false;
    on(document,'selectionchange',()=>{clearTimeout(wait);if(getSelection().isCollapsed)this.bar.hidden=true;else if(!down)wait=setTimeout(()=>this.showBar(),220)});
    on(document,'pointerdown',e=>{if(e.pointerType==='mouse'&&!this.bar.contains(e.target))down=true});on(document,'pointerup',()=>{if(down){down=false;setTimeout(()=>this.showBar(),0)}});
    on(pages.node,'click',e=>this.press(e));on(pages.node,'scroll',()=>{if(!this.pages.small)this.bar.hidden=true});
    this.off=this.lib.on(what=>{if(what==='marks'){this.pages.repaint();this.draw()}});
  }
  close(){this.ends.abort();this.off();this.bar.remove();for(const k of this.editors.keys())dirty(k,false)}
  label(n){return this.labels?.[n-1]||String(n)}
  /* ---- on the pages ---- */
  spot(it){const v=it.value,p=this.placed.get(it.id);return p===undefined?{page:v.page,rects:v.rects||[],lost:false}:p||{page:v.page,rects:[],lost:true}}
  paint(p){
    const out=[];
    for(const it of this.lib.under('highlights',this.id)){const s=this.spot(it);if(s.page!==p.n)continue;for(const r of s.rects)out.push(this.at(r,`rl-c-${it.value.colour||'yellow'}${it.id===this.chosen?' chosen':''}`))}
    if(this.finds)for(const f of this.finds.on(p.n))for(const r of this.pages.rects(p.n,f.start,f.end,p.text))out.push(this.at(r,'rl-found'+(f.now?' now':'')));
    p.marks.replaceChildren(...out);
  }
  at(r,cls){const n=el('i',undefined,cls);n.style.left=r[0]*100+'%';n.style.top=r[1]*100+'%';n.style.width=r[2]*100+'%';n.style.height=r[3]*100+'%';return n}
  press(e){
    if(!getSelection().isCollapsed)return;const page=e.target.closest('.rl-page');if(!page||e.target.closest('button'))return;
    const b=page.getBoundingClientRect(),x=(e.clientX-b.left)/b.width,y=(e.clientY-b.top)/b.height,n=+page.dataset.page;
    const hit=this.lib.under('highlights',this.id).find(it=>{const s=this.spot(it);return s.page===n&&s.rects.some(r=>x>=r[0]&&x<=r[0]+r[2]&&y>=r[1]&&y<=r[1]+r[3])});if(hit)this.choose(hit.id,true);
  }
  choose(id,list){this.chosen=id;this.pages.repaint();if(list){this.open();this.draw();this.list.querySelector('[data-id="'+id+'"]')?.scrollIntoView({block:'nearest'})}else for(const n of this.list.querySelectorAll('.rl-mark'))n.classList.toggle('chosen',n.dataset.id===id)}
  jump(it){const s=this.spot(it);this.choose(it.id);this.app.closeSide();this.pages.show(s.page,s.rects?.[0])}
  /** Highlights made on an earlier version of the file, or by an agent, who knows the words and not their place: found by their words, first near where they were. */
  async settle(goOn=()=>true){
    const old=this.lib.under('highlights',this.id).filter(it=>it.value.hash!==this.hash&&this.tried.get(it.id)!==it.rev);let lost=0,agents=0;
    for(const it of old)this.tried.set(it.id,it.rev);
    for(const it of old){
      let best=null;
      for(const n of outward(it.value.page,this.pages.pdf.numPages)){
        if(!goOn())return;const t=await this.texts.get(n);t.folded||=fold(t.text);const got=locate(t.text,it.value,t.folded);
        if(got&&(!best||got.score>best.score))best={...got,n,t};if(best?.score>=(it.value.before||it.value.after?.85:.75))break;
      }
      if(!best||best.score<.45){this.placed.set(it.id,null);if(it.value.hash)lost++;else agents++;continue}
      const at={page:best.n,rects:rectsOf(best.t,best.start,best.end)};this.placed.set(it.id,at);
      this.lib.change('highlights',it.id,v=>({...v,...at,label:this.label(at.page),hash:this.hash}),v=>({...this.about(v),auto:true})).then(()=>this.placed.delete(it.id)).catch(()=>{});   // shown where it is even when it cannot be saved
    }
    if(old.length){this.pages.repaint();this.draw();if(lost)toast(`This PDF was changed. ${lost} of its highlights ${lost===1?'has':'have'} words that are no longer in it; the list still has them.`);else if(agents)toast(`${agents} highlight${agents===1?'':'s'} of an agent ${agents===1?'has':'have'} words that are not in this PDF. The list shows ${agents===1?'it':'them'}.`)}
  }
  about(v){const p=this.lib.paper(this.id);return {title:`Highlight on page ${v.label||v.page} of ${p.title||''}`.slice(0,200),text:[v.quote,v.note].filter(Boolean).join('\n')}}
  /* ---- the bar over a selection ---- */
  makeBar(){
    const b=box('rl-bar');b.hidden=true;b.setAttribute('role','toolbar');b.setAttribute('aria-label','What is selected');b.onpointerdown=e=>e.preventDefault();
    for(const [c,name] of COLOURS){const s=button('',()=>this.make(c),{cls:'rl-swatch rl-c-'+c});s.title='Highlight in '+name.toLowerCase();s.setAttribute('aria-label',s.title);b.append(s)}
    b.append(button('Note',()=>this.make(this.last||'yellow',true),{cls:'sm ghost'}),button('Copy',()=>this.copy(false),{cls:'sm ghost'}),button('Copy with reference',()=>this.copy(true),{cls:'sm ghost'}));document.body.append(b);return b;
  }
  showBar(){
    const got=this.pages.selected();this.bar.hidden=!got.length;if(!got.length||this.pages.small)return;
    const r=getSelection().getRangeAt(0).getBoundingClientRect(),w=this.bar.offsetWidth,h=this.bar.offsetHeight;
    this.bar.style.left=Math.max(8,Math.min(r.left+r.width/2-w/2,innerWidth-w-8))+'px';this.bar.style.top=(r.top-h-8>50?r.top-h-8:Math.min(innerHeight-h-8,r.bottom+8))+'px';
  }
  async make(colour,write){
    const got=this.pages.selected();if(!got.length)return;this.last=colour;let first='';
    for(const s of got.slice(0,10)){
      const id=`${this.id}.${newId()}`,v={paper:this.id,page:s.n,label:this.label(s.n),...around(s.text.text,s.start,s.end),rects:this.pages.rects(s.n,s.start,s.end,s.text),colour,note:'',hash:this.hash,made:Date.now(),by:this.app.hub.info.viewer?.name||''};
      v.quote=v.quote.slice(0,8000);await this.lib.saveMark(id,v);first||=id;
    }
    getSelection().removeAllRanges();this.bar.hidden=true;if(write){this.choose(first,true);this.edit(this.lib.of('highlights').get(first),'highlights')}
  }
  async copy(cite){
    const got=this.pages.selected();if(!got.length)return;const words=tidy(got.map(s=>s.text.text.slice(s.start,s.end)).join('\n'));
    await this.app.hub.ui.copy(cite?quotation(this.lib.paper(this.id),words,this.label(got[0].n),this.app.style):words);this.bar.hidden=true;
  }
  /* ---- the list ---- */
  draw(){
    const marks=this.lib.under('highlights',this.id),notes=this.lib.under('notes',this.id),whole=notes.filter(n=>!n.value?.page).sort((a,b)=>(b.value?.made||b.updated||0)-(a.value?.made||a.updated||0));
    const paged=[...marks.map(it=>({it,c:'highlights',s:this.spot(it)})),...notes.filter(n=>n.value?.page).map(it=>({it,c:'notes',s:{page:it.value.page,rects:[[0,2]]}}))].sort((a,b)=>a.s.page-b.s.page||(a.s.rects[0]?.[1]??0)-(b.s.rects[0]?.[1]??0));
    const out=[...this.fresh(),...whole.map(it=>this.item(it,'notes',{})),...paged.map(x=>this.item(x.it,x.c,x.s))];
    const focus=document.activeElement,keep=this.list.contains(focus);
    this.list.replaceChildren(...(out.length?out:[el('p','Nothing here yet. Select text on a page to highlight it, or write a note.','muted')]));if(keep&&focus.isConnected)focus.focus();
  }
  fresh(){return [...this.editors].filter(([k])=>k.startsWith('new ')).map(([,n])=>n)}
  item(it,c,s){
    const v=it.value||{},n=el('article',undefined,`rl-mark ${c==='highlights'?'rl-c-'+(v.colour||'yellow'):''}${it.id===this.chosen?' chosen':''}`),ed=this.editors.get(it.id);n.dataset.id=it.id;
    const where=v.page?button(`Page ${v.label||s.page}`,()=>c==='highlights'?this.jump(it):(this.app.closeSide(),this.pages.go(v.page)),{cls:'sm ghost rl-where'}):el('strong','About the paper');if(v.page)where.disabled=!!s.lost;
    n.append(box('rl-mark-head',where,el('span',(typeof v.by==='string'&&v.by)||(byAgent(it)?'':byName(it)),'muted grow'),menuButton('',()=>this.acts(it,c),{ico:'more',title:'What to do with it',cls:'ghost sm'})));
    if(c==='highlights'){n.append(el('blockquote',v.quote));if(s.lost)n.append(el('p','These words are no longer in the file.','rl-warn'))}
    if(ed)n.append(ed);else if(c==='notes')n.append(noteBody(it));else{if(byAgent(it))n.append(el('span','Marked by an agent'+(byName(it)?`: ${byName(it)}`:''),'pill info'));if(v.note)n.append(noteBody({value:v.note}))}
    return n;
  }
  acts(it,c){
    const v=it.value||{},{hub}=this.app,paper=()=>this.lib.paper(this.id),copy=t=>hub.ui.copy(t);
    return [[c==='notes'?'Change the note':v.note?'Change the note':'Write a note',()=>this.edit(it,c)],
      ...(c==='highlights'?[...COLOURS.map(([k,name])=>[name,()=>this.lib.change('highlights',it.id,x=>({...x,colour:k}),x=>this.about(x)).then(()=>this.lib.tell('marks')),{on:(v.colour||'yellow')===k}]),null,['Copy',()=>copy(v.quote)],['Copy with reference',()=>copy(quotation(paper(),v.quote,v.label||v.page,this.app.style))]]:[['Copy',()=>copy(noteText(v))]]),
      ...(c==='highlights'&&this.app.mayAsk?[['Ask an agent',()=>askWindow(this.app,[this.id],it)]]:[]),null,
      ['Delete',async()=>{const back=await this.lib.remove(c,it.id);toast(c==='notes'?'The note is deleted.':'The highlight is deleted.',back)},{danger:true}]];
  }
  /** The field to write in. For a new note it is null; where it goes is chosen then. */
  edit(it,c='notes'){
    const key=it?it.id:'new '+newId(),was=it?(c==='notes'?noteText(it.value):it.value.note||''):'';if(this.editors.has(key)){this.editors.get(key).querySelector('textarea').focus();return}
    let base=it;const text=input(was,{area:true,rows:4}),now=this.pages.now,where=it?null:choose([['0','About the whole paper'],[String(now),`On page ${this.label(now)}`]],'0',null,'Where the note goes'),said=box('');
    text.setAttribute('aria-label','Note');text.oninput=()=>dirty(key,text.value!==was);
    const done=()=>{this.editors.delete(key);dirty(key,false);this.draw()};
    const save=async()=>{
      const words=text.value.trim();if(c==='notes'&&!words){text.focus();return}
      const id=it?it.id:`${this.id}.${newId()}`,page=+(where?.value||0);
      const value=c==='notes'?(it?{...(typeof base.value==='object'?base.value:{}),paper:this.id,text:words}:{paper:this.id,text:words,...(page?{page,label:this.label(page)}:{}),by:this.app.hub.info.viewer?.name||'',made:Date.now()}):{...base.value,note:words};
      const r=await this.lib[c==='notes'?'saveNote':'saveMark'](id,value,base);
      if(!r.clash){done();return}
      base=r.clash;const theirs=c==='notes'?noteText(base.value):base.value.note||'';if(theirs===was)return save();   // only its place or colour changed
      // both stay on the screen until the person chose
      said.replaceChildren(box('rl-clash',el('strong','Somebody else changed this at the same time. Their version:'),el('p',theirs||'(empty)'),box('row',button('Put both together',()=>{text.value=theirs+'\n\n'+text.value;said.replaceChildren()},{cls:'sm'}),button('Keep mine',()=>save(),{cls:'sm'}),button('Use theirs',done,{cls:'sm'}))));
    };
    const ok=button('Save',save,{cls:'primary sm'}),stop=button('Cancel',async()=>{if(await this.app.mayDrop(key,text.value!==was))done()},{cls:'sm ghost'});
    text.onkeydown=e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();ok.click()}else if(e.key==='Escape'){e.stopPropagation();stop.click()}};
    const node=box('rl-editor',where,text,said,box('row',ok,stop));this.editors.set(key,node);this.open();this.draw();text.focus();
  }
}
