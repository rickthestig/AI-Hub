/* Print one file, or save it as a PDF (hub 1.302.0, docs/easier-to-read.md). The entry stands in the More beside a file's buttons (the file pane, the
   large file pop-up and the explorer on Projects) and in Jump to. It reads the file again at the revision shown, builds a sheet of its own (#rd-print:
   name, project, revision, date, then the text, Markdown drawn as in the preview, with every address written out behind its link), waits for its
   pictures and opens the browser's own print dialog, which can save a PDF. While it prints, everything else on the page is hidden (style.css, "Easier to
   read"); after that the sheet is taken away. Text nodes only. Every top-level name starts with rd or RD. */
const RD_PRINT_ASK=250000,RD_PRINT_MOST=3000000,RD_PRINT_WAIT=15000;
const rdPlaces=[];   // {box, file, item, wrap}: where a file's More stands
let rdPrinting=false;
/** Called by renderPreview: this box shows this text file now (file null: something else, or nothing yet). */
function rdHas(box,file){
  let p=rdPlaces.find(x=>x.box===box);
  if(!p){
    const at={'file-pane-body':'file-pane-download','file-dialog-body':'download-file'}[box.id],a=at?$(at):typeof fxh!=='undefined'&&fxh&&fxh.pbody===box?fxh.dl:null;
    if(!a||!file||typeof moreMenu!=='function')return;
    p={box,anchor:a,file:null,item:null,wrap:null};rdPlaces.push(p);
    const mine=p;new MutationObserver(()=>rdPlaceSync(mine)).observe(a,{attributes:true,attributeFilter:['hidden']});   // no file chosen any more: Download goes, and this with it
  }
  p.file=file;if(file||p.item)rdPlaceSync(p);
}
/** The entry goes into the More that the row has already (1.299.0: for somebody who may change the file), while that shows; else into one of its own. */
function rdPlaceSync(p){
  const off=!p.file||p.anchor.hidden,there=[...p.anchor.parentNode.children].find(n=>n.classList&&n.classList.contains('more-menu')&&n!==p.wrap);
  if(there&&p.there!==there){p.there=there;new MutationObserver(()=>rdPlaceSync(p)).observe(there,{attributes:true,attributeFilter:['hidden']})}
  if(!p.item){p.item=el('button','Print or save as PDF');p.item.type='button';p.item.onclick=run(()=>rdPrint(p.file))}
  const joins=!!there&&!there.hidden;
  if(!joins&&!p.wrap&&!off){
    const more=moreMenu('rd-more-'+rdPlaces.indexOf(p),'More','More for this file');more.button.className=p.anchor.classList.contains('sm')?'sm':'';more.wrap.classList.add('rd-file-more');p.wrap=more.wrap;p.menu=more.menu;p.anchor.after(more.wrap);
  }
  const menu=joins?there.lastElementChild:p.menu;if(menu&&p.item.parentNode!==menu)menu.append(p.item);
  p.item.hidden=off;if(p.wrap)p.wrap.hidden=off||joins;
}
async function rdPrint(file){
  if(!file||rdPrinting)return;
  rdPrinting=true;
  try{
    const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,include_base64:false});
    if(typeof r.text!=='string'){notice('This file is not text, so it is not printed here. Download it instead.',true);return}
    if(r.text.length>RD_PRINT_MOST){notice('This file is too long to print from here. Download it instead.',true);return}
    const pages=Math.max(1,Math.round(r.text.length/2600));
    if(r.text.length>RD_PRINT_ASK&&!await askYesNo({title:'Print about '+pages+' pages?',text:'It is a long file. In the print dialog you can choose some of the pages.',yes:'Go on'}))return;
    const sheet=rdSheet(file,r.text);document.body.append(sheet.node);
    await Promise.race([Promise.allSettled(sheet.waits.map(f=>f())),new Promise(y=>setTimeout(y,RD_PRINT_WAIT))]);
    await rdPrintNow(sheet.node,file.path.split('/').pop());
  }finally{rdPrinting=false}
}
/** {node, waits}: the sheet, and what to wait for before it goes to the printer. */
function rdSheet(file,text){
  const node=el('div'),head=el('header'),waits=[],p=[typeof current!=='undefined'&&current,...(typeof projects==='object'&&projects||[])].find(x=>x&&x.id===file.project_id);
  node.id='rd-print';node.className='rd-print';
  head.append(el('h1',file.path.split('/').pop()),el('p',[p&&p.name,file.path.includes('/')?file.path:'','revision '+file.revision,new Date().toLocaleDateString(undefined,{dateStyle:'long'})].filter(Boolean).join(' · ')));
  let body=null;
  if(mdIs(file.path)&&text.length<=MD_MAX)try{
    const info=mdManifest(file),ctx={path:file.path,still:true,has:x=>!!(info&&info.manifest[x]),open:()=>{},image:async path=>{
      const size=info.sizes&&info.sizes[path];if(size!=null&&size>PREVIEW_IMAGE_MAX)return null;
      const r=await api('read_file',{project_id:file.project_id,path,revision:file.revision,include_text:false});return r.content_base64?`data:${IMAGE_TYPES[fileExt(path)]};base64,${r.content_base64}`:null}};
    const asked=[],image=ctx.image;ctx.image=x=>{const got=image(x);asked.push(got);return got};
    body=mdBuild(mdParse(text),ctx);waits.push(async()=>{await Promise.allSettled(asked);await Promise.resolve();await Promise.allSettled([...node.querySelectorAll('img')].map(i=>i.decode?i.decode():null))});
    if(typeof dgDone==='function')waits.push(()=>dgDone(node));   // 1.303.0: its diagrams, all of them
    for(const i of body.querySelectorAll('img'))i.loading='eager';
    for(const a of body.querySelectorAll('a')){const to=a.href.replace(/^mailto:/,'');if(a.textContent.trim()!==to&&a.textContent.trim()!==to.replace(/\/$/,''))a.append(el('span',' ('+to+')','rd-url'))}
  }catch(e){body=null}
  if(!body){body=el('pre',undefined,'preview-text');codeInto(body,file.path,typeof rdKind==='function'&&rdKind(file.path)==='log'?fvPlain(text):text)}
  node.append(head,body);return {node,waits};
}
/** The browser's print dialog for the sheet alone. The page's title is the file's name meanwhile: that is what a PDF is called. */
function rdPrintNow(node,name){
  const title=document.title;
  return new Promise(done=>{
    let over=false;const end=()=>{if(over)return;over=true;removeEventListener('afterprint',end);document.removeEventListener('pointerdown',end,true);document.removeEventListener('keydown',end,true);document.body.classList.remove('rd-printing');document.title=title;node.remove();done()};
    document.body.classList.add('rd-printing');document.title=name;addEventListener('afterprint',end);
    try{window.print()}catch(e){end();throw e}
    // Some phones print from the page a while after print() came back and never say when it is over: the next touch or key ends it.
    if(!over)setTimeout(()=>{if(!over){document.addEventListener('pointerdown',end,true);document.addEventListener('keydown',end,true)}},1000);
  });
}
/** The text file a person is looking at: the pop-up first. */
function rdPrintHere(){const seen=rdPlaces.filter(p=>p.file&&p.box.isConnected!==false&&p.box.offsetParent!==null);return seen.find(p=>p.box.closest('dialog'))||seen[0]||null}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>[{label:'Print the open file, or save it as PDF',hint:'Files',words:'print pdf paper export document markdown report',run:run(async()=>{
  const p=rdPrintHere();if(p)return rdPrint(p.file);
  if(current&&currentView==='detail')showPane('files');else view('projects');
  notice('Open a text or Markdown file, then choose Print or save as PDF under More.');
})}]);
