/* The reader (Research library): one PDF with its bar, the side with highlights and notes, contents and questions, and every way a file can fail to open. */
import {el,box,button,iconButton,menuButton,menu,dialog,field,input,state,toast,plural,isDirty} from './ui.mjs';
import {openPdf,Texts} from './pdf.mjs';
import {Pages} from './pages.mjs';
import {Marks} from './marks.mjs';
import {Finder} from './find.mjs';
import {isScan} from './text.mjs';
import {STATES,titleOf,toMarkdown,slug} from './describe.mjs';
import {reference,plain} from './references.mjs';
import {askWindow} from './ask.mjs';
import {details,shelfWindow} from './details.mjs';
import {citeWindow} from './cite.mjs';
/** Asks for a PDF's password in the frame. It goes to PDF.js and is kept nowhere. */
function askPassword(again){
  return new Promise(yes=>{
    const word=input('',{type:'password',autocomplete:'off'}),d=dialog('This PDF needs a password'),form=el('form');let given=null;
    form.append(field(again?'That was not the password. Try again.':'Password',word),el('p','It opens the file here and is not kept anywhere.','muted'));form.onsubmit=e=>{e.preventDefault();given=word.value;word.value='';d.close(true)};
    d.body.append(form);d.foot.append(button('Open',()=>form.requestSubmit(),{cls:'primary'}));d.node.addEventListener('close',()=>yes(given));word.focus();
  });
}
export class Reader{
  constructor(app,id){Object.assign(this,{app,id,lib:app.lib,hub:app.hub,dead:false,side:null});this.node=box('rl-reader')}
  get narrow(){return innerWidth<900}
  /** page: from a link; else where the person was. */
  async open(page=0){
    const row=this.lib.row(this.id),wait=el('p','Opening the paper','muted');this.node.replaceChildren(this.top(),box('rl-opening',box('skel'),box('skel'),wait));
    if(!row?.file){this.fail(Object.assign(Error(row?'This entry has no PDF in the project. Add one under Details.':'This paper is no longer in the library.'),{code:'nofile'}));return}
    try{
      const bytes=await this.hub.files.bytes(row.file.path,{onprogress:p=>{if(p.size)wait.textContent=`Opening the paper, ${Math.round(p.done/p.size*100)} %`}});if(this.dead)return;
      const got=await openPdf(this.hub,bytes,{password:askPassword});if(this.dead){got.close();return}
      this.doc=got;const texts=this.texts=new Texts(got.pdf),[was,labels]=await Promise.all([this.lib.view(this.id).catch(()=>({})),got.pdf.getPageLabels().catch(()=>null),this.lib.open(this.id)]);if(this.dead){got.close();return}
      const pages=this.pages=new Pages({js:got.js,pdf:got.pdf,texts,paint:p=>this.marks?.paint(p),link:a=>this.follow(a),moved:n=>this.moved(n)});
      this.marks=new Marks({app:this.app,id:this.id,hash:row.file.hash,texts,pages,labels,open:()=>this.showSide('notes')});
      this.finder=new Finder({texts,pages,repaint:n=>pages.repaint(n)});this.marks.finds=this.finder;this.build();if(!this.narrow)this.showSide('notes');
      await pages.start(was.zoom,page||was.page||1,page?0:was.part||0);this.moved(pages.now);
      this.marks.draw();this.after(row).catch(e=>{if(!this.dead&&e.code!=='closed')this.app.wrong(e)});
    }catch(e){if(!this.dead)this.fail(e)}
  }
  /** What goes on quietly once the pages are there. */
  async after(row){
    const {pdf}=this.doc,first=[];for(let n=1;n<=Math.min(4,pdf.numPages);n++)first.push((await this.texts.get(n)).text);if(this.dead)return;
    if(isScan(first))this.node.querySelector('.rl-strip').replaceChildren(el('span','This PDF is made of pictures of pages, so nothing in it can be selected, highlighted or found. A program that recognises text (OCR) can add the words; save that file in its place. Notes work all the same.'),iconButton('close','Close',e=>e.parentNode.replaceChildren(),'ghost sm'));
    await this.marks.settle(()=>!this.dead);if(this.dead)return;this.settled=true;
    const {index}=this.app;if(!this.app.mayKeep||index.done(row)||index.state)return;
    const changed=await index.fields(row,pdf,this.texts);if(changed.length&&!this.dead)this.title();
    await index.pages(row,pdf,this.texts,()=>!this.dead);
  }
  fail(e){
    this.close(true);const paper=this.lib.paper(this.id),again=button('Try again',()=>{this.dead=false;return this.open()},{cls:'primary'}),path=paper.file?.path;
    const title={password:'The PDF is locked',broken:'The PDF cannot be read',empty:'The PDF is empty',nofile:'There is no PDF to show',offline:'The hub cannot be reached',not_found:'The file is no longer there',too_large:'The PDF is too large to open here'}[e.code]||'The PDF could not be opened';
    this.node.replaceChildren(this.top(),state(title,this.app.say(e),...[!['nofile','broken','empty'].includes(e.code)&&again,this.lib.row(this.id)&&button('Details',()=>details(this.app,this.id)),path&&this.lib.row(this.id)?.file&&button('Open the file in the hub',()=>this.hub.ui.openFile(path))].filter(Boolean)));
  }
  top(){this.name=el('h1',titleOf(this.lib.paper(this.id)));this.name.title=this.name.textContent;return box('rl-top',iconButton('back','Back to the library',()=>this.app.home()),this.name)}
  title(){const t=titleOf(this.lib.paper(this.id));this.name.textContent=this.name.title=t;this.hub.ui.title(t).catch(()=>{})}
  build(){
    const top=this.top(),{pages}=this,count=pages.pdf.numPages,no=this.no=input('1',{inputMode:'numeric',className:'rl-no'}),tools=box('rl-tools');no.setAttribute('aria-label',`Page, of ${count}`);
    no.onfocus=()=>no.select();no.onchange=()=>{const v=no.value.trim(),i=this.marks.labels?.indexOf(v)??-1,n=i>=0?i+1:parseInt(v,10);if(n>=1&&n<=count)pages.go(n);else this.moved(pages.now);pages.node.focus()};
    const zoom=f=>{pages.setZoom(f);this.percent.textContent=pages.percent+' %';this.keep()};this.percent=el('button','','ghost rl-percent');this.percent.type='button';this.percent.title='Zoom';
    this.percent.onclick=()=>menu(this.percent,[['Fit the width',()=>zoom('width'),{on:pages.zoom==='width'}],null,...[.5,.75,1,1.25,1.5,2,3].map(z=>[z*100+' %',()=>zoom(z),{on:pages.zoom===z}])]);
    const by=f=>()=>zoom(pages.scale/(96/72)*f);
    this.tabs={notes:iconButton('notes','Highlights and notes',()=>this.toggle('notes')),outline:iconButton('list','Contents',()=>this.toggle('outline'))};
    tools.append(box('rl-page-no',no,el('span','of '+count,'muted')),box('rl-zoom',iconButton('minus','Smaller',by(1/1.2)),this.percent,iconButton('plus','Larger',by(1.2)),iconButton('width','Fit the width',()=>zoom('width'))),iconButton('search','Find in this paper',()=>this.finder.open()),this.tabs.outline,this.tabs.notes,
      ...(this.app.mayAsk?[iconButton('ask','Ask an agent',()=>askWindow(this.app,[this.id]))]:[]),menuButton('',()=>this.acts(),{ico:'more',title:'More',cls:'ghost'}));
    top.append(tools);this.panel=box('rl-side');this.panel.hidden=true;this.strip=box('rl-strip');
    this.node.replaceChildren(top,this.finder.node,this.strip,box('rl-body',pages.node,this.panel));
    this.node.onkeydown=e=>{
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){e.preventDefault();this.finder.open();return}if(e.target!==pages.node||e.ctrlKey||e.metaKey||e.altKey)return;
      const job={ArrowLeft:()=>pages.go(pages.now-1),ArrowRight:()=>pages.go(pages.now+1),Home:()=>pages.go(1),End:()=>pages.go(count),'+':by(1.2),'-':by(1/1.2),'0':()=>zoom('width')}[e.key];if(job){e.preventDefault();job()}
    };
  }
  acts(){
    const {app,id}=this,p=this.lib.paper(id);
    return [...STATES.map(([k,n])=>[n,()=>app.setState([id],k),{on:(p.state||'toread')===k}]),null,['Details',()=>details(app,id)],['Collections',()=>shelfWindow(app,[id])],['Cite',()=>citeWindow(app,[id])],null,['Copy highlights and notes',()=>this.asMarkdown(false)],...(app.mayWrite?[['Save highlights and notes as a file',()=>this.asMarkdown(true)]]:[]),['Open the file in the hub',()=>this.hub.ui.openFile(this.lib.row(id).file.path)]];
  }
  async asMarkdown(file){
    const p=this.lib.paper(this.id),text=toMarkdown(p,this.lib.under('highlights',this.id),this.lib.under('notes',this.id),plain(reference(p,this.app.style)));
    if(!file){await this.hub.ui.copy(text);return}
    const path=`library/notes/${slug(p.key||titleOf(p))}.md`;await this.hub.files.save([{path,text}],{summary:`Save the notes on ${titleOf(p).slice(0,80)}`});toast(`Saved as ${path}.`);
  }
  moved(n){if(!this.no)return;if(document.activeElement!==this.no)this.no.value=this.marks.label(n);this.percent.textContent=this.pages.percent+' %';this.keep()}
  keep(){clearTimeout(this.keeping);this.keeping=setTimeout(()=>this.keepNow(),1500)}
  keepNow(){clearTimeout(this.keeping);if(!this.pages?.tops.length)return;const {n,part}=this.pages.spot(),v={page:n,part:Math.round(part*1000)/1000,zoom:this.pages.zoom},s=JSON.stringify(v);if(s===this.kept)return;this.kept=s;this.lib.saveView(this.id,v).catch(()=>{})}
  /* ---- the side ---- */
  toggle(tab){if(this.side===tab)this.closeSide(true);else this.showSide(tab)}
  closeSide(always){if(!always&&!this.narrow||!this.panel)return;this.panel.hidden=true;this.side=null;this.press()}
  press(){for(const [k,b] of Object.entries(this.tabs))b.setAttribute('aria-pressed',String(this.side===k))}
  showSide(tab){
    if(this.side===tab&&!this.panel.hidden)return;this.side=tab;this.panel.hidden=false;this.press();
    const head=box('rl-side-head',el('h2',tab==='notes'?'Highlights and notes':'Contents'),iconButton('close','Close',()=>this.closeSide(true),'ghost sm'));
    if(tab==='outline'){const list=box('rl-outline',el('p','Reading the contents','muted'));this.panel.replaceChildren(head,list);this.outline(list).catch(()=>list.replaceChildren(el('p','The contents could not be read.','muted')));return}
    this.asks=box('');this.panel.replaceChildren(head,box('row',button('Write a note',()=>this.marks.edit(null),{cls:'sm',ico:'plus'})),this.asks,this.marks.list);this.drawAsks();
  }
  drawAsks(){if(!this.asks)return;const n=this.app.asked_.of(this.id).length;this.asks.replaceChildren();if(!n)return;const d=el('details');d.append(el('summary',`Asked of agents (${n})`),this.app.asked_.node(this.id));d.open=this.app.asked_.of(this.id).some(([,a])=>!a.over);this.asks.append(d)}
  showNote(note){this.showSide('notes');this.marks.choose(note.id,true)}
  async outline(list){
    const tree=await this.pages.pdf.getOutline();if(!tree?.length){list.replaceChildren(el('p','This PDF has no list of contents.','muted'));return}
    const draw=(items,deep)=>{const ul=el('ul');for(const it of items){const li=el('li'),b=el('button',it.title.trim()||'Untitled','ghost');b.type='button';b.onclick=()=>{this.closeSide();this.follow(it)};li.append(b);if(it.items?.length){if(deep<1)li.append(draw(it.items,deep+1));else{const d=el('details');d.append(el('summary',plural(it.items.length,'part')),draw(it.items,deep+1));li.append(d)}}ul.append(li)}return ul};
    list.replaceChildren(draw(tree,0));
  }
  /** A link in the PDF: inside it jumps, to the outside the hub shows the address and asks. */
  async follow(a){
    if(a.url){if(/^https?:/i.test(a.url))await this.hub.ui.openLink(a.url).catch(e=>this.app.wrong(e));else toast(`This link leads to ${a.url.slice(0,200)}`);return}
    const from=this.pages.spot(),{pdf}=this.pages;let n=0,part=0;
    if(a.action)n={NextPage:from.n+1,PrevPage:from.n-1,FirstPage:1,LastPage:pdf.numPages}[a.action]||0;
    else if(a.dest)try{
      const d=typeof a.dest==='string'?await pdf.getDestination(a.dest):a.dest;if(Array.isArray(d)){n=(Number.isInteger(d[0])?d[0]:await pdf.getPageIndex(d[0]))+1;const y=d[1]?.name==='XYZ'?d[3]:/^FitB?H$/.test(d[1]?.name)?d[2]:null;if(Number.isFinite(y)){const v=(await pdf.getPage(n)).getViewport({scale:1});part=Math.max(0,Math.min(.98,v.convertToViewportPoint(0,y)[1]/v.height-.02))}}
    }catch{n=0}
    if(!n){toast('This link leads to a place that is not in the file.');return}
    this.pages.go(n,part);if(from.n!==n)toast(`Page ${this.marks.label(n)}.`,async()=>this.pages.go(from.n,from.part),`Back to page ${this.marks.label(from.n)}`);
  }
  async fresh(){if(this.marks&&!this.dead){await this.lib.open(this.id);this.drawAsks();if(this.settled&&!this.dead)await this.marks.settle(()=>!this.dead)}}
  leave(){return this.app.mayDrop('',isDirty())}
  close(){if(this.pages)this.keepNow();this.dead=true;this.finder?.close();this.marks?.close();this.pages?.close();this.doc?.close();this.pages=this.marks=this.finder=this.doc=this.no=null}
}
