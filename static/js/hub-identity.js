/* The hub's name, logo and sidebar links (hubstore/identity.py): one setting for the whole hub, changed in Settings, then Name, logo and links.
   Puts the name in the tab title and the sidebar, the owner's own logo in place of the mark and their icon in the tab (hub 1.50.0), lists the
   owner's links under the sections, and runs the dialog. Loaded before app.js, whose Settings block orders the menu (ORDER). The pages carry the
   default name and mark until the hub answers.
   The owner picks a PNG, JPEG, WebP, GIF or SVG; this page draws it onto canvases and sends only PNGs (a logo 128 pixels tall, the icon at every
   size the hub asks for), which the hub checks again (hubstore/images.py). The pictures live at oauth/assets/, the address the sign-in pages use. */
{
  const nav=document.querySelector('.nav-list'),nameEl=$('hub-name'),sep=$('settings-sep');
  const NS='http://www.w3.org/2000/svg';
  const glyph=(cls,d)=>{const s=document.createElementNS(NS,'svg'),p=document.createElementNS(NS,'path');s.setAttribute('class',cls);s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');p.setAttribute('d',d);s.append(p);return s};
  const LINK='M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',EXT='M9 15 17 7M10 7h7v7';
  const onSite=url=>url.startsWith('/')&&!url.startsWith('//');
  const allowed=url=>typeof url==='string'&&(onSite(url)||/^https?:\/\/[^/\s]/i.test(url));   // the hub checks this too; a page never draws another kind
  let current=null,dlg=null;
  // The owner's own logo and tab icon (1.50.0). ASSETS: where this page reaches oauth/assets/, read from its own icon link.
  const brandLink=document.querySelector('a.brand'),mark=brandLink&&brandLink.querySelector('.mark'),hubMark=mark?[...mark.childNodes].map(n=>n.cloneNode(true)):[];
  const iconLink=document.querySelector('link[rel=icon][href*="oauth/assets/"]');
  const ASSETS=iconLink?iconLink.getAttribute('href').replace(/oauth\/assets\/.*$/,'oauth/assets/'):'oauth/assets/';
  const asset=(file,b)=>ASSETS+file+'?v='+encodeURIComponent(b.version);
  const brand=(b,name)=>{
    if(!b)return;
    for(const l of document.querySelectorAll('link[rel=icon],link[rel=apple-touch-icon]')){   // a new address makes the browser fetch the new icon
      const h=l.getAttribute('href')||'';if(h.includes('oauth/assets/'))l.setAttribute('href',h.split('?')[0]+'?v='+encodeURIComponent(b.version));
    }
    if(mark){
      const own=b.logo||b.icon;
      mark.classList.toggle('own',!!own);mark.classList.toggle('square',!b.logo&&!!b.icon);
      if(own){const img=document.createElement('img');img.alt='';img.src=asset(b.logo?'logo.png':'apple-touch-icon.png',b);mark.replaceChildren(img)}
      else mark.replaceChildren(...hubMark.map(n=>n.cloneNode(true)));
    }
    if(nameEl)nameEl.hidden=!b.show_name;
    if(brandLink){if(b.show_name)brandLink.removeAttribute('aria-label');else brandLink.setAttribute('aria-label',name)}   // the name stays readable to a screen reader
  };
  // Drawing the picked file: read it as a data: address (the portal's rules allow those, not blob:), then onto canvases.
  const SOURCE_MAX=8*1024*1024,KINDS=/^image\/(png|jpeg|webp|gif|svg\+xml)$/;
  const readImage=file=>new Promise((ok,fail)=>{
    if(file.size>SOURCE_MAX)return fail(Error('That file is over 8 MB; pick a smaller one.'));
    if(!KINDS.test(file.type))return fail(Error('Pick a PNG, JPEG, WebP, GIF or SVG image.'));
    const r=new FileReader();r.onerror=()=>fail(Error('Could not read that file.'));
    r.onload=()=>{const img=new Image();img.onload=()=>ok(img);img.onerror=()=>fail(Error('This browser cannot show that file as an image.'));img.src=r.result};
    r.readAsDataURL(file);
  });
  const sizeOf=img=>[img.naturalWidth||512,img.naturalHeight||512];   // an SVG with no size of its own is drawn as a square
  const draw=(img,w,h,fill)=>{   // img scaled to fit inside w x h, centred; the PNG as base64
    const c=document.createElement('canvas');c.width=w;c.height=h;const g=c.getContext('2d');
    if(fill){g.fillStyle=fill;g.fillRect(0,0,w,h)}
    const [iw,ih]=sizeOf(img),k=Math.min(w/iw,h/ih),dw=iw*k,dh=ih*k;
    g.imageSmoothingQuality='high';g.drawImage(img,(w-dw)/2,(h-dh)/2,dw,dh);
    let url;try{url=c.toDataURL('image/png')}catch{throw Error('This browser cannot convert that image; save it as a PNG and pick that.')}
    return url.slice(url.indexOf(',')+1);
  };
  const bytes=b64=>Math.floor(b64.length*3/4);
  const logoFrom=(img,b)=>{
    const [iw,ih]=sizeOf(img);
    if(Math.max(iw,ih)>b.logo_ratio*Math.min(iw,ih))throw Error(`That image is more than ${b.logo_ratio} times as wide as it is tall (or tall as it is wide); crop it first.`);
    for(const tall of [128,96,64]){   // shown 32 pixels tall, so 128 stays sharp on a high-density screen; smaller only if the file is too big
      let h=tall,w=Math.round(iw*h/ih);
      if(w>b.logo_side){w=b.logo_side;h=Math.round(ih*w/iw)}
      if(w<16){w=16;h=Math.round(ih*w/iw)}
      const png=draw(img,w,h);if(bytes(png)<=b.logo_max_bytes)return png;
    }
    throw Error('That logo has too much detail to keep small enough; try a simpler image.');
  };
  const iconsFrom=(img,b)=>{
    const out={};
    for(const n of b.icon_sizes){   // the 180 pixel one is the home-screen icon, which some phones show on black where it is clear
      const png=draw(img,n,n,n===180?'#fff':null);
      if(bytes(png)>b.icon_max_bytes[n])throw Error(`That image has too much detail for a ${n} pixel icon; try a simpler one.`);
      out[n]=png;
    }
    return out;
  };
  const show=s=>{
    current=s;
    document.title=s.name;if(typeof polishTitle==='function')polishTitle(s.name);   // 1.210.1: the title also says where you are (static/js/polish.js)
    if(nameEl)nameEl.textContent=s.name;
    brand(s.branding,s.name);
    if(!nav)return;
    for(const a of nav.querySelectorAll('a.owner-link'))a.remove();
    for(const link of s.links){
      if(!allowed(link.url))continue;
      const a=el('a',undefined,'nav owner-link');a.href=link.url;
      if(!onSite(link.url)){a.target='_blank';a.rel='noopener noreferrer'}   // another site opens in a new tab
      a.append(glyph('ico',LINK),el('span',link.label),glyph('ico ext',EXT));
      nav.append(a);
    }
  };
  const field=(label,value,max,placeholder)=>{
    const wrap=el('label',label),input=document.createElement('input');
    input.value=value||'';input.maxLength=max;input.autocomplete='off';input.spellcheck=false;if(placeholder)input.placeholder=placeholder;
    wrap.append(input);return [wrap,input];
  };
  const linkRow=(list,link={})=>{
    const row=el('div',undefined,'token-row identity-link'),info=el('span',undefined,'row-info'),pair=el('div',undefined,'field-pair'),actions=el('span',undefined,'row-actions');
    const [labelWrap,label]=field('Label',link.label,current.max_label,'Server monitor'),[urlWrap,url]=field('Address',link.url,500,'/monitor/ or https://…');
    label.dataset.part='label';url.dataset.part='url';
    const remove=el('button','Remove','ghost sm');remove.type='button';remove.onclick=()=>{row.remove();refreshAdd()};
    pair.append(labelWrap,urlWrap);info.append(pair);actions.append(remove);row.append(info,actions);list.append(row);
    return label;
  };
  let refreshAdd=()=>{};
  const open=()=>{
    if(!current)return;
    const menu=$('settings-menu'),toggle=$('settings-toggle');
    if(menu&&toggle){menu.hidden=true;toggle.setAttribute('aria-expanded','false')}   // the dialog takes over from the menu, as Colours does
    if(dlg)dlg.remove();
    dlg=document.createElement('dialog');dlg.id='identity-dialog';dlg.setAttribute('aria-labelledby','identity-title');
    const h=el('h2','Name, logo and links');h.id='identity-title';
    const [nameWrap,name]=field('Name',current.custom_name?current.name:'',current.max_name,current.default_name);
    // Logo and tab icon: what Save sends to hub_branding_set (pend), shown before it is saved
    const b=current.branding,pend={};
    const logoPic=el('div',undefined,'brand-row'),tabPic=el('div',undefined,'brand-row'),pickMsg=el('p','','small-note');pickMsg.setAttribute('role','status');
    const pic=(src,cls,alt)=>{const i=document.createElement('img');i.src=src;i.alt=alt;i.className=cls;return i};
    const paint=()=>{
      const logo=pend.logo_base64!==undefined?pend.logo_base64:null,icons=pend.icons_base64;
      if(logo)logoPic.replaceChildren(pic('data:image/png;base64,'+logo,'brand-pic','New logo'),el('span','New, saved when you press Save','muted small-note'));
      else if(logo===null&&b.logo)logoPic.replaceChildren(pic(asset('logo.png',b),'brand-pic','Your logo'),el('span','Your logo','muted small-note'));
      else logoPic.replaceChildren(el('span','None: the sidebar shows the hub\'s own mark'+(icons&&Object.keys(icons).length||(!icons&&b.icon)?' (or your icon)':''),'muted small-note'));
      if(icons&&Object.keys(icons).length)tabPic.replaceChildren(pic('data:image/png;base64,'+icons[192],'brand-tab','New tab icon'),el('span','New tab icon, saved when you press Save','muted small-note'));
      else if(icons||!b.icon)tabPic.replaceChildren(el('span','Tab icon: the hub\'s own','muted small-note'));
      else tabPic.replaceChildren(pic(asset('favicon.svg',b),'brand-tab','Your tab icon'),el('span','Your tab icon','muted small-note'));
      reset.hidden=!(b.logo||b.icon||pend.logo_base64||(pend.icons_base64&&Object.keys(pend.icons_base64).length));
    };
    const chooser=(label,use)=>{
      const btn=el('button',label,'ghost sm'),input=document.createElement('input');
      btn.type='button';input.type='file';input.accept='image/png,image/jpeg,image/webp,image/gif,image/svg+xml';input.hidden=true;
      btn.onclick=()=>input.click();
      input.onchange=async()=>{
        const file=input.files&&input.files[0];input.value='';if(!file)return;
        pickMsg.textContent='';
        try{use(await readImage(file));paint()}catch(err){pickMsg.textContent=err.message}
      };
      return [btn,input];
    };
    const [logoBtn,logoInput]=chooser('Choose logo',img=>{pend.logo_base64=logoFrom(img,b);pend.icons_base64=iconsFrom(img,b)});   // the logo is the tab icon too, unless a separate one follows
    const [iconBtn,iconInput]=chooser('Choose tab icon',img=>{pend.icons_base64=iconsFrom(img,b)});
    const reset=el('button','Use the hub\'s own','ghost sm');reset.type='button';
    reset.onclick=()=>{pend.logo_base64='';pend.icons_base64={};pickMsg.textContent='';paint()};
    const nameShown=el('label',undefined,'inline'),showBox=document.createElement('input');showBox.type='checkbox';showBox.id='identity-show-name';
    showBox.checked=!b.hide_name;nameShown.append(showBox,' Show the hub\'s name beside your logo');
    const pickRow=el('div',undefined,'row-actions');pickRow.append(logoBtn,iconBtn,reset,logoInput,iconInput);
    paint();
    const list=el('div',undefined,'rows'),add=el('button','Add link','ghost sm'),msg=el('p','','small-note');
    add.type='button';msg.setAttribute('role','alert');
    refreshAdd=()=>{add.disabled=list.children.length>=current.max_links};
    add.onclick=()=>{linkRow(list).focus();refreshAdd()};
    for(const link of current.links)linkRow(list,link);
    refreshAdd();
    const actions=el('div',undefined,'actions'),cancel=el('button','Cancel','ghost'),save=el('button','Save','primary');
    cancel.type=save.type='button';cancel.onclick=()=>shut(dlg);
    save.onclick=async()=>{
      const links=[...list.querySelectorAll('.identity-link')].map(row=>({label:row.querySelector('[data-part=label]').value.trim(),url:row.querySelector('[data-part=url]').value.trim()}))
        .filter(l=>l.label||l.url);
      const look={...pend};if(showBox.checked===!!b.hide_name)look.show_name=showBox.checked;
      save.disabled=true;msg.textContent='';
      try{
        if(Object.keys(look).length)await api('hub_branding_set',look);   // first: a picture the hub refuses leaves the name and links as they were
        show(await api('hub_identity_set',{name:name.value.trim(),links}));shut(dlg);notice('Saved for everyone who opens this hub.');
      }
      catch(err){msg.textContent=err.message}
      finally{save.disabled=false}
    };
    actions.append(cancel,save);
    dlg.append(h,el('p','For the whole hub. The name shows in the browser tab, the sidebar and on the sign-in pages; leave it empty for '+current.default_name+'. Links show under the sections: a path on this site (starting with /) or a full https:// address.','muted small-note'),
      nameWrap,el('h3','Logo and tab icon'),
      el('p','Your logo shows in the sidebar, on each person\'s page and on the sign-in pages, and becomes the tab icon too unless you choose a separate one after it. PNG, JPEG, WebP, GIF or SVG; it is saved as a PNG.','muted small-note'),
      logoPic,tabPic,pickRow,nameShown,pickMsg,el('h3','Sidebar links'),list,add,msg,actions);
    dlg.addEventListener('cancel',e=>{e.preventDefault();shut(dlg)});
    dlg.addEventListener('close',()=>{if(toggle&&toggle.offsetParent)toggle.focus()});   // the button that opened it is in the closed menu now
    document.body.append(dlg);
    openDialog(dlg);name.focus();
  };
  if(sep){
    const btn=el('button','Name, logo and links','ghost sm');btn.id='identity-toggle';btn.type='button';btn.hidden=true;
    btn.onclick=run(open);sep.before(btn);
  }
  Promise.all([api('hub_identity'),typeof portalWho==='function'?portalWho():null]).then(([s,w])=>{show(s);const b=$('identity-toggle');if(b)b.hidden=typeof portalMay==='function'&&!portalMay('hub_identity_set',w)},()=>{});   // a hub that cannot say keeps the page's name and no links
}
