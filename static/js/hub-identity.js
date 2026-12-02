/* The hub's name and sidebar links (hubstore/identity.py): one setting for the whole hub, changed in Settings, then Name and links.
   Puts the name in the tab title and the sidebar, lists the owner's links under the sections, and runs the Name and links dialog.
   Loaded before app.js, whose Settings block orders the menu (ORDER). The pages carry the default name until the hub answers. */
{
  const nav=document.querySelector('.nav-list'),nameEl=$('hub-name'),sep=$('settings-sep');
  const NS='http://www.w3.org/2000/svg';
  const glyph=(cls,d)=>{const s=document.createElementNS(NS,'svg'),p=document.createElementNS(NS,'path');s.setAttribute('class',cls);s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');p.setAttribute('d',d);s.append(p);return s};
  const LINK='M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1',EXT='M9 15 17 7M10 7h7v7';
  const onSite=url=>url.startsWith('/')&&!url.startsWith('//');
  const allowed=url=>typeof url==='string'&&(onSite(url)||/^https?:\/\/[^/\s]/i.test(url));   // the hub checks this too; a page never draws another kind
  let current=null,dlg=null;
  const show=s=>{
    current=s;
    document.title=s.name;
    if(nameEl)nameEl.textContent=s.name;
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
    const h=el('h2','Name and links');h.id='identity-title';
    const [nameWrap,name]=field('Name',current.custom_name?current.name:'',current.max_name,current.default_name);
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
      save.disabled=true;msg.textContent='';
      try{show(await api('hub_identity_set',{name:name.value.trim(),links}));shut(dlg);notice('Saved for everyone who opens this hub.')}
      catch(err){msg.textContent=err.message}
      finally{save.disabled=false}
    };
    actions.append(cancel,save);
    dlg.append(h,el('p','For the whole hub. The name shows in the browser tab, the sidebar and on the sign-in pages; leave it empty for '+current.default_name+'. Links show under the sections: a path on this site (starting with /) or a full https:// address.','muted small-note'),
      nameWrap,el('h3','Sidebar links'),list,add,msg,actions);
    dlg.addEventListener('cancel',e=>{e.preventDefault();shut(dlg)});
    dlg.addEventListener('close',()=>{if(toggle&&toggle.offsetParent)toggle.focus()});   // the button that opened it is in the closed menu now
    document.body.append(dlg);
    openDialog(dlg);name.focus();
  };
  if(sep){
    const btn=el('button','Name and links','ghost sm');btn.id='identity-toggle';btn.type='button';btn.hidden=true;
    btn.onclick=run(open);sep.before(btn);
  }
  api('hub_identity').then(s=>{show(s);const b=$('identity-toggle');if(b)b.hidden=false},()=>{});   // a hub that cannot say keeps the page's name and no links
}
