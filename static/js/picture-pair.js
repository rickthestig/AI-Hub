/* A picture before and after (hub 1.302.0, docs/easier-to-read.md): in a change, a picture that was changed shows as it was and as it is, beside each other or one
   over the other with a slider; a new or a removed one shows alone. Guided review (guided-review.js) and History's compare (history.js) ask here.
   The bytes come from api/blob/<hash> when the file is opened, up to PREVIEW_IMAGE_MAX each, and show only in <img> with a data: address of a known picture
   type, where a script in an SVG does not run. The slider is an ordinary range input, so it works with the keys and a screen reader.
   Every top-level name starts with rd or RD. */
const RD_PAIR='aihub.pictures.view';
function rdPicture(path){return typeof IMAGE_TYPES!=='undefined'?IMAGE_TYPES[fileExt(path)]||'':''}
async function rdPictureUrl(hash,type){
  const r=await fetch('api/blob/'+encodeURIComponent(hash),{credentials:'same-origin'});
  if(!r.ok)throw Error(r.status===404?'It is no longer kept here.':'It could not be loaded.');
  const n=+r.headers.get('Content-Length')||0;if(n>PREVIEW_IMAGE_MAX)throw Error(`Too large to show here (${fmtBytes(n)}).`);
  const b=await r.blob();if(b.size>PREVIEW_IMAGE_MAX)throw Error(`Too large to show here (${fmtBytes(b.size)}).`);
  const url=await new Promise((y,no)=>{const f=new FileReader();f.onload=()=>y(String(f.result));f.onerror=()=>no(Error('It could not be loaded.'));f.readAsDataURL(b)});
  return {url:`data:${type};base64,`+url.slice(url.indexOf(',')+1),size:b.size};
}
/** The node for one changed picture. was, now: the stored hashes, '' where there is none. */
function rdPair(path,was,now){
  const type=rdPicture(path),box=el('div',undefined,'rd-pair'),stage=el('div',undefined,'rd-pair-stage'),sides=[];
  for(const [hash,name] of [[was,'Before'],[now,'After']])if(hash){
    const fig=el('figure'),img=el('img'),cap=el('figcaption',was&&now?name:was?'Removed':'New picture'),label=cap.textContent;
    img.alt=`${label}: ${path}`;img.decoding='async';fig.append(cap,img);stage.append(fig);const side={fig,img,ok:false};sides.push(side);
    const load=async()=>{
      try{
        const got=await rdPictureUrl(hash,type);
        await new Promise((y,no)=>{img.onload=y;img.onerror=()=>no(Error('This picture could not be shown.'));img.src=got.url});
        side.ok=true;cap.textContent=[label,img.naturalWidth?`${img.naturalWidth} × ${img.naturalHeight}`:'',fmtBytes(got.size)].filter(Boolean).join(' · ');ready();
      }catch(e){const p=el('p',e.message+' ','muted small-note'),again=el('button','Try again','sm');again.type='button';again.onclick=()=>{p.replaceWith(img);load()};p.append(again);img.replaceWith(p)}
    };
    side.load=load;
  }
  box.append(stage);
  const ready=()=>{   // both are there: the choice, and the slider
    if(sides.length<2||!sides.every(s=>s.ok)||box._bar)return;
    const [a,b]=sides,range=el('input'),row=el('label',undefined,'rd-slide');range.type='range';range.min='0';range.max='100';range.value='50';range.setAttribute('aria-label','How much of the picture before shows');
    row.append(el('span','Before','muted small-note'),range,el('span','After','muted small-note'));
    const wide=Math.max(a.img.naturalWidth||0,b.img.naturalWidth||0)||300;   // the edge stands over the slider's handle: one width for all three
    const move=()=>{const v=+range.value;a.img.style.clipPath=`inset(0 ${100-v}% 0 0)`;b.img.style.clipPath=`inset(0 0 0 ${v}%)`;range.setAttribute('aria-valuetext',v+' percent before')};range.oninput=move;
    const draw=mode=>{const over=mode==='slide';stage.classList.toggle('rd-over',over);row.hidden=!over;for(const n of [a.img,b.img,row])n.style.width=over?`min(100%,${wide}px)`:'';if(over)move();else a.img.style.clipPath=b.img.style.clipPath=''};
    const mode=rdGet(RD_PAIR)==='slide'?'slide':'side';box._bar=fvBar([['side','Side by side'],['slide','Slide']],mode,k=>{rdSet(RD_PAIR,k);draw(k)},'How the pictures show');
    box.prepend(box._bar);stage.after(row);draw(mode);
  };
  for(const s of sides)s.load();
  return box;
}
/** For a compared file of History: the pictures, or null when it is none. f: diff_revisions' answer for the file. */
function rdPairDiff(path,f){return f&&rdPicture(path)&&(f.old_hash||f.new_hash)&&f.old_hash!==f.new_hash?rdPair(path,f.old_hash||'',f.new_hash||''):null}
