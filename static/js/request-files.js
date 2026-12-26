/* Pictures and files with a request (hub 1.241.0; hubstore/ask_files.py, docs/talk-with-an-agent.md): a quick task, a message to an agent, an item
   of the board. rfBox makes the "Add files" button with the list of what goes along: files come by the button, by paste into the box they belong
   to, or by drop. Each is sent to the hub at once and waits there for the request that names it, so a large one never holds the request up. rfShown
   lists the files of a request that went out: pictures small, others by name and size; a press opens a picture or downloads a file.
   The hub decides (names, sizes, secrets); the limits here only say so sooner. Names are people's text and only ever set as text. The portal and a
   person's own page load this; it needs nothing but el(). Every top-level name starts with rf or RF. */
const RF_ONE=10*1024*1024,RF_COUNT=10,RF_ALL=25*1024*1024,RF_PICTURE=/^image\/(png|jpeg|webp|gif)$/;
const rfSeen=new Map();   // file id -> its data: address, for the newest few
function rfSize(n){return n<1024?n+' bytes':n<1048576?Math.round(n/1024)+' KB':(n/1048576).toFixed(1)+' MB'}
function rfRead(file){return new Promise((y,n)=>{const r=new FileReader();r.onload=()=>y(String(r.result));r.onerror=()=>n(Error('it could not be read (a folder, or it was moved)'));r.readAsDataURL(file)})}
/* put(name, base64) sends one and gives {id,name,size,mime,warnings}; drop(id) forgets it. changed() is called when the list changes. */
function rfBox({put,drop,changed=()=>{},label='Add files'}){
  const node=el('div',undefined,'rf'),list=el('ul',undefined,'rf-list'),button=el('button',label,'sm ghost rf-add'),input=el('input'),said=el('p','','sr-only');
  let items=[],n=0;
  button.type='button';input.type='file';input.multiple=true;input.hidden=true;input.tabIndex=-1;input.setAttribute('aria-hidden','true');
  list.setAttribute('aria-label','Files that go with it');said.setAttribute('role','status');button.title=`Up to ${RF_COUNT} files of ${RF_ONE/1048576} MB. You can also paste or drop them.`;
  node.append(list,input,said);
  const good=()=>items.filter(i=>i.state!=='bad'),total=()=>good().reduce((a,i)=>a+i.size,0);
  function away(item,quiet){
    items=items.filter(i=>i!==item);if(item.id&&drop&&!quiet)Promise.resolve(drop(item.id)).catch(()=>{});
    if(!quiet)said.textContent=item.name+' removed';draw();changed();
  }
  function draw(){
    list.hidden=!items.length;
    list.replaceChildren(...items.map(i=>{
      const li=el('li',undefined,'rf-item rf-'+i.state),text=el('span',undefined,'rf-text');
      if(i.url){const p=el('img',undefined,'rf-thumb');p.src=i.url;p.alt='';li.append(p)}
      text.append(el('span',i.name,'rf-name'),el('small',i.state==='bad'?'Not added: '+i.why:i.state==='sending'?'Adding…':rfSize(i.size)+(i.warn?' · '+i.warn:''),i.state==='bad'?'rf-why':'muted'));
      const x=el('button','Remove','sm ghost');x.type='button';x.setAttribute('aria-label','Remove '+i.name);x.onclick=()=>{away(i);button.focus()};
      li.append(text,x);return li;
    }));
  }
  async function one(file,name){
    const i={key:++n,name,size:file.size,state:'sending',url:'',why:''};
    const bad=why=>{i.state='bad';i.why=why;i.url='';said.textContent=name+' was not added: '+why};
    if(file.size>RF_ONE)bad(`it is ${rfSize(file.size)}, and ${RF_ONE/1048576} MB is the most for one file.`);
    else if(good().length>=RF_COUNT)bad(`${RF_COUNT} files is the most for one request.`);
    else if(total()+file.size>RF_ALL)bad(`together they are more than ${RF_ALL/1048576} MB.`);
    items.push(i);draw();changed();
    if(i.state==='bad')return;
    try{
      const url=await rfRead(file);
      if(RF_PICTURE.test(file.type)&&file.size<4194304)i.url=url;
      const got=await put(name,url.slice(url.indexOf(',')+1));
      if(!items.includes(i)){if(drop)Promise.resolve(drop(got.id)).catch(()=>{});return}   // removed while it was on its way
      Object.assign(i,{id:got.id,name:got.name,size:got.size,state:'ready',warn:got.warnings&&got.warnings.length?'it may hold a secret':''});
      said.textContent=i.name+' added'+(i.warn?', '+i.warn:'');
    }catch(e){bad(String(e.message||'it could not be sent').replace(new RegExp('^'+name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+' (is |was )?'),(m,w)=>w?'it '+w:''))}
    draw();changed();
  }
  // One after another, so the counts hold and the hub is not asked for ten at once.
  let line=Promise.resolve();
  function add(files,pasted){
    for(const f of files){
      const name=pasted&&/^image\.(png|jpe?g|gif|webp)$/i.test(f.name||'')?`pasted-${++n}.${f.name.split('.').pop()}`:f.name||'file';
      line=line.then(()=>one(f,name));
    }
    return line;
  }
  button.onclick=()=>input.click();
  input.onchange=()=>{const fs=[...input.files];input.value='';add(fs)};
  draw();
  const self={node,button,add,on:(zone,box)=>rfZone(zone,box,()=>self),ids:()=>items.filter(i=>i.state==='ready').map(i=>i.id),kept:()=>items.filter(i=>i.state==='ready').map(({id,name,size})=>({id,name,size})),
    have(list){items.push(...list.map(f=>({key:++n,id:f.id,name:f.name,size:f.size,state:'ready',url:'',why:''})));draw();changed()},   // 1.292.0: files that are at the hub already (static/js/quick-notes.js)
    busy:()=>items.some(i=>i.state==='sending'),count:()=>items.length,
    clear(){items=[];draw();changed()}};   // they went with the request: nothing to forget at the hub
  return self;
}
/* zone: where a drop counts; box: the text a paste goes into; get(): the rfBox that takes them. A paste that has text too stays a paste of text. */
function rfZone(zone,box,get){
  let deep=0;const has=e=>[...(e.dataTransfer&&e.dataTransfer.types||[])].includes('Files');
  zone.addEventListener('dragenter',e=>{if(has(e)){e.preventDefault();deep++;zone.classList.add('rf-over')}});
  zone.addEventListener('dragover',e=>{if(has(e)){e.preventDefault();e.dataTransfer.dropEffect='copy'}});
  zone.addEventListener('dragleave',e=>{if(has(e)&&--deep<=0){deep=0;zone.classList.remove('rf-over')}});
  zone.addEventListener('drop',e=>{if(!has(e))return;e.preventDefault();e.stopPropagation();deep=0;zone.classList.remove('rf-over');get().add([...e.dataTransfer.files])});
  if(box)box.addEventListener('paste',e=>{const fs=[...(e.clipboardData&&e.clipboardData.files||[])];if(fs.length&&!e.clipboardData.getData('text/plain')){e.preventDefault();get().add(fs,true)}});
}
function rfShown(files,read){
  if(!files||!files.length)return null;
  const list=el('ul',undefined,'rf-list rf-shown');list.setAttribute('aria-label','Files sent with it');
  const data=async f=>{
    if(!rfSeen.has(f.id)){const got=await read(f.id);rfSeen.set(f.id,`data:${got.mime||'application/octet-stream'};base64,${got.data}`);if(rfSeen.size>30)rfSeen.delete(rfSeen.keys().next().value)}
    return rfSeen.get(f.id);
  };
  for(const f of files){
    const li=el('li',undefined,'rf-item'),b=el('button',undefined,'rf-open');b.type='button';
    if(f.mime){
      const p=el('img',undefined,'rf-thumb');p.alt='';b.append(p);b.setAttribute('aria-label','Show '+f.name);
      if(rfSeen.has(f.id))p.src=rfSeen.get(f.id);else if(f.size<4194304)data(f).then(u=>{p.src=u},()=>{});
    }else b.setAttribute('aria-label','Download '+f.name);
    const text=el('span',undefined,'rf-text');text.append(el('span',f.name,'rf-name'),el('small',rfSize(f.size),'muted'));b.append(text);
    b.onclick=async()=>{
      b.disabled=true;
      try{
        const url=await data(f);
        if(f.mime)rfLook(f,url);else{const a=el('a');a.href=url;a.download=f.name;document.body.append(a);a.click();a.remove()}
      }catch(e){if(typeof notice==='function')notice(e.message,true)}
      finally{b.disabled=false}
    };
    li.append(b);list.append(li);
  }
  return list;
}
function rfLook(f,url){
  const d=el('dialog',undefined,'wide rf-look'),h=el('h2',f.name),p=el('img'),acts=el('div',undefined,'actions'),save=el('a','Download','button'),close=el('button','Close');
  h.id='rf-look-title';d.setAttribute('aria-labelledby',h.id);p.src=url;p.alt=f.name;save.href=url;save.download=f.name;close.type='button';close.onclick=()=>d.close();
  d.addEventListener('close',()=>d.remove());d.addEventListener('click',e=>{if(e.target===d)d.close()});
  acts.append(save,close);d.append(h,p,acts);document.body.append(d);d.showModal();close.focus();
}
