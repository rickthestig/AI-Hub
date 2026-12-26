/* Portal entry point, loaded last (see index.html for the script order): theme switch, colours, then start. */
/* ---- Theme: follows the system unless the viewer picks one (kept in this browser, and synced to the account by static/js/prefs-sync.js) ---- */
{
  const modes=['auto','dark','light'],names={auto:'Auto',dark:'Dark',light:'Light'},root=document.documentElement,system=matchMedia('(prefers-color-scheme: light)');
  let mode='auto';
  try{mode=localStorage.getItem('aihub-theme')||'auto'}catch(e){}
  if(!modes.includes(mode))mode='auto';
  // data-scheme says which scheme the page shows now (dark or light), for the colour themes in static/palettes.css.
  const scheme=()=>{root.dataset.scheme=mode==='auto'?(system.matches?'light':'dark'):mode};
  const apply=()=>{
    if(mode==='auto')delete root.dataset.theme;else root.dataset.theme=mode;
    scheme();
    $('theme-toggle').textContent='Theme · '+names[mode];
    $('theme-toggle').setAttribute('aria-label','Colour theme: '+(mode==='auto'?'follow system':names[mode])+'. Activate to change.');
  };
  $('theme-toggle').onclick=()=>{mode=modes[(modes.indexOf(mode)+1)%modes.length];try{localStorage.setItem('aihub-theme',mode)}catch(e){}apply()};
  system.addEventListener('change',scheme);
  // 1.107.0: a theme picked on another device arrives through static/js/prefs-sync.js.
  addEventListener('aihub-prefs',()=>{let m='auto';try{m=localStorage.getItem('aihub-theme')||'auto'}catch(e){}mode=modes.includes(m)?m:'auto';apply()});
  apply();
}
/* ---- Colours: the accent and a light tint of the surfaces, from static/palettes.css (kept in this browser only; works with every theme),
   and an optional texture behind the page in the palette's colours (any texture with any palette; none by default). The page itself links
   palettes.css and holds the .hub-texture layer, and static/js/theme-boot.js sets the saved choices before the page is drawn.
   1.77.0: See-through panels (off by default) let the page show through the sidebar, panels, tiles and pop-ups, each colour theme no more
   than keeps text readable (portal_tests/palette_contrast.py works out the levels), with or without a blur behind them. ---- */
{
  const GROUPS=[['Gradients',[['default','Default'],['violet','Violet Daybreak'],['peach','Peach Sunrise'],['sakura','Sakura Pond'],['lagoon','Lagoon Morning'],['sunflower','Sunflower Noon'],['bamboo','Bamboo Light'],['camellia','Camellia Dusk'],['orchid','Orchid Twilight'],['star','Star River']]],
    ['More gradients',[['indigo','Indigo Hour'],['cedar','Cedar Smoke'],['moonhaze','Moon Haze'],['kyoto','Kyoto Dusk'],['harbor','Harbor Dawn'],['moss','Moss Light'],['yuzu','Yuzu Grove'],['aurora','Aurora Field'],['sage','Sage Horizon'],['kelp','Kelp Forest'],['lowtide','Low Tide'],['fuji','Fuji Morning'],['snow','Snow Country'],['lantern','Lantern Dusk'],['tottori','Tottori Dunes'],['autumn','Autumn Ridge'],['persimmon','Persimmon Haze'],['plumember','Plum Ember'],['shrine','Shrine Gate'],['redhorizon','Red Horizon']]],
    ['Textured gradients',[['ember','Ember Rain'],['bloom','Signal Bloom'],['dune','Satin Dune'],['lilac','Lilac Tide']]]];
  // Texture ids and names: the same list, in the same order, as EFFECTS in portal_tests/palette_contrast.py.
  const TEXTURES=[['none','None'],['hatching','Hatching'],['flow','Flow lines'],['grain','Film grain'],['digits','Digits'],['rings','Rings'],['engraving','Engraving'],['triangles','Triangles'],['led','LED dots'],['hexdots','Hex dots'],['fluted','Fluted glass'],['waves','Waves'],['contours','Contours'],['ascii','ASCII'],['braille','Braille'],['mezzotint','Mezzotint'],['diamonds','Diamonds'],['bayer','Bayer dither'],['pixels','Pixel dither'],['scanlines','Scanlines'],['halftone','Halftone'],['voronoi','Voronoi mosaic'],['bokeh','Bokeh'],['pixelsort','Pixel sort'],['satin','Satin folds'],['stepped','Stepped bands']];
  const STRENGTHS=[['subtle','Subtle'],['bold','Bold']],PALETTES=GROUPS.flatMap(([,list])=>list),root=document.documentElement;
  const GLASS=[['off','Off'],['light','Light'],['medium','Medium'],['strong','Strong']],BLUR=[['on','On'],['off','Off']];
  // A system that asks for less transparency or more contrast gets solid panels whatever the choice (static/palettes.css): say so in the dialog.
  const solidBySystem=matchMedia('(prefers-reduced-transparency: reduce), (prefers-contrast: more), (forced-colors: active)');
  // Pages without them (an older copy of a portal page) still get the stylesheet and the layer, a moment later.
  if(!window.__AIHUB_BUNDLED&&!document.querySelector('link[href*="palettes.css"]')){const css=document.createElement('link');css.rel='stylesheet';css.href='static/palettes.css';document.head.append(css)}
  if(!document.querySelector('.hub-texture')){const layer=document.createElement('div');layer.className='hub-texture';layer.setAttribute('aria-hidden','true');layer.append(document.createElement('i'));document.body.prepend(layer)}
  const read=(key,list,fallback)=>{let v=fallback;try{v=localStorage.getItem(key)||fallback}catch(e){}return list.some(([k])=>k===v)?v:fallback};
  const save=(key,v)=>{try{localStorage.setItem(key,v)}catch(e){}};
  let pick=read('aihub-palette',PALETTES,'default'),tex=read('aihub-texture',TEXTURES,'none'),strength=read('aihub-texture-strength',STRENGTHS,'subtle'),glass=read('aihub-glass',GLASS,'off'),blur=read('aihub-glass-blur',BLUR,'on');
  const btn=document.createElement('button');btn.id='palette-toggle';btn.type='button';btn.className='ghost sm';
  let dlg=null;
  const name=(list,k)=>list.find(([x])=>x===k)[1];
  const apply=()=>{
    if(pick==='default')delete root.dataset.palette;else root.dataset.palette=pick;
    root.dataset.texture=tex;root.dataset.textureStrength=strength;root.dataset.glass=glass;root.dataset.glassBlur=blur;
    btn.textContent='Colours · '+name(PALETTES,pick);
    btn.setAttribute('aria-label','Colours: '+name(PALETTES,pick)+(tex==='none'?'':', texture '+name(TEXTURES,tex)+' ('+strength+')')+(glass==='off'?'':', see-through panels '+name(GLASS,glass).toLowerCase())+'. Activate to choose another.');
    if(dlg){
      for(const b of dlg.querySelectorAll('.palette-pick'))b.setAttribute('aria-pressed',String(b.dataset.palette===pick));
      for(const b of dlg.querySelectorAll('.texture-pick'))b.setAttribute('aria-pressed',String(b.dataset.texture===tex));
      for(const b of dlg.querySelectorAll('.strength-row button'))b.setAttribute('aria-pressed',String(b.dataset.strength===strength));
      dlg.querySelector('.strength-row').hidden=tex==='none';
      for(const b of dlg.querySelectorAll('.glass-row button'))b.setAttribute('aria-pressed',String(b.dataset.glass===glass));
      for(const b of dlg.querySelectorAll('.blur-row button'))b.setAttribute('aria-pressed',String(b.dataset.blur===blur));
      dlg.querySelector('.blur-row').hidden=glass==='off';
      dlg.querySelector('.glass-system').hidden=!solidBySystem.matches;
    }
  };
  const picker=(cls,key,k,label,swatch,set)=>{
    const b=el('button',undefined,cls);b.type='button';b.dataset[key]=k;
    b.append(el('span',undefined,swatch),el('span',label));
    b.onclick=()=>{set(k);apply()};
    return b;
  };
  // A row of chips: one choice of several (See-through, Blur behind).
  const chips=(cls,label,id,list,key,set)=>{
    const row=el('div',undefined,'choice-row '+cls);row.setAttribute('role','group');row.setAttribute('aria-labelledby',id);
    const l=el('span',label);l.id=id;row.append(l);
    for(const [k,text] of list){const b=el('button',text,'chip');b.type='button';b.dataset[key]=k;b.onclick=()=>{set(k);apply()};row.append(b)}
    return row;
  };
  const open=focus=>{
    if(!dlg){
      dlg=document.createElement('dialog');dlg.id='palette-dialog';dlg.setAttribute('aria-labelledby','palette-title');
      const h=el('h2','Colours');h.id='palette-title';
      const grid=el('div',undefined,'palette-grid');grid.setAttribute('role','group');grid.setAttribute('aria-label','Colour themes and textures');
      for(const [group,list] of GROUPS){
        grid.append(el('h3',group,'palette-group'));
        for(const [k,label] of list)grid.append(picker('palette-pick','palette',k,label,'pal-swatch pal-'+k,v=>{pick=v;save('aihub-palette',v)}));
      }
      const glassHead=el('h3','See-through panels','palette-group');glassHead.id='glass-label';grid.append(glassHead);
      grid.append(el('p','Lets the page and its texture show through the sidebar, panels, tiles and pop-ups. Each colour theme lets through only as much as keeps text readable.','muted small-note glass-note'));
      grid.append(chips('glass-row','See-through','glass-level-label',GLASS,'glass',v=>{glass=v;save('aihub-glass',v)}));
      grid.append(chips('blur-row','Blur behind','glass-blur-label',BLUR,'blur',v=>{blur=v;save('aihub-glass-blur',v)}));
      grid.append(el('p','Your system asks for less transparency or more contrast, so panels stay solid here whatever you pick.','muted small-note glass-note glass-system'));
      const texHead=el('h3','Texture','palette-group');texHead.id='texture-label';grid.append(texHead);
      const row=el('div',undefined,'strength-row');row.setAttribute('role','group');row.setAttribute('aria-labelledby','strength-label');
      const rowLabel=el('span','Strength');rowLabel.id='strength-label';row.append(rowLabel);
      for(const [k,label] of STRENGTHS){
        const b=el('button',label,'chip');b.type='button';b.dataset.strength=k;
        b.onclick=()=>{strength=k;save('aihub-texture-strength',k);apply()};
        row.append(b);
      }
      grid.append(row);
      for(const [k,label] of TEXTURES)grid.append(picker('texture-pick','texture',k,label,'tex-swatch tex-'+k,v=>{tex=v;save('aihub-texture',v)}));
      const actions=el('div',undefined,'actions'),close=el('button','Done','primary');close.type='button';close.onclick=()=>dlg.close();
      actions.append(close);
      dlg.append(h,el('p','Kept in this browser, and on your account while syncing is on (Settings, Your account). Every colour theme works with the Auto, Dark and Light themes, and any texture and see-through level goes with any colour theme.','muted small-note'),grid,actions);
      dlg.addEventListener('click',e=>{if(e.target===dlg)dlg.close()});
      dlg.addEventListener('close',()=>setTimeout(()=>{   // 1.307.0: opened from the Settings menu, which closed: the keyboard goes to its button
        const at=document.activeElement,t=document.getElementById('settings-toggle');
        if(!at||at===document.body)(t&&t.offsetParent?t:document.getElementById('main'))?.focus({preventScroll:true});
      },0));
      document.body.append(dlg);
    }
    apply();
    if(!dlg.open)dlg.showModal();
    const first=focus==='glass'?dlg.querySelector('.glass-row button[aria-pressed=true]'):dlg.querySelector('.palette-pick[aria-pressed=true]');
    (first||dlg.querySelector('.palette-pick')).focus();
  };
  btn.onclick=()=>open();
  solidBySystem.addEventListener('change',apply);
  addEventListener('aihub-prefs',()=>{pick=read('aihub-palette',PALETTES,'default');tex=read('aihub-texture',TEXTURES,'none');strength=read('aihub-texture-strength',STRENGTHS,'subtle');glass=read('aihub-glass',GLASS,'off');blur=read('aihub-glass-blur',BLUR,'on');apply()});
  $('theme-toggle').after(btn);
  apply();
  window.aihubColours={open};
}
/* ---- Settings: one button at the bottom of the sidebar that opens a small menu holding All settings (the Settings page, static/js/settings-page.js),
   Theme, Colours, Look, Motion and Name and links (static/js/hub-identity.js), then the links to the Sign-in and passkeys page
   (static/login-setup.html) and the Alerts page (static/alerts.html), so the switches don't pile up there. The page holds the button, the menu and Theme (and Look); Colours (above) and Motion
   (static/ui/core.js) put themselves after Theme, so they land in the menu too. Jump to stays outside it. ---- */
{
  const toggle=$('settings-toggle'),menu=$('settings-menu'),wrap=toggle&&toggle.closest('.settings');
  if(toggle&&menu&&wrap){
    const appearance=el('details');
    appearance.id='quick-appearance';
    appearance.append(el('summary','Appearance'));
    menu.append(appearance);
    const ORDER=['settings-all','quick-appearance','identity-toggle','settings-sep','signin-link','alerts-link'];
    const show=on=>{menu.hidden=!on;toggle.setAttribute('aria-expanded',String(on))};
    toggle.onclick=()=>{
      if(!menu.hidden){show(false);return}
      appearance.open=false;
      for(const id of ['theme-toggle','palette-toggle','look-toggle','motion-toggle']){
        const button=$(id);
        if(button)appearance.append(button);
      }
      for(const id of ORDER){const b=$(id);if(b&&b.parentNode===menu)menu.append(b)}
      show(true);
    };
    wrap.addEventListener('keydown',e=>{if(e.key==='Escape'&&!menu.hidden){e.preventDefault();show(false);toggle.focus()}});
    wrap.addEventListener('focusout',e=>{if(e.relatedTarget&&!wrap.contains(e.relatedTarget))show(false)});
    document.addEventListener('click',e=>{
      if(menu.hidden)return;
      // Colours opens its own dialog, so the menu closes behind it; Theme and Motion keep it open to try each choice.
      if(e.target.closest('#palette-toggle')||!wrap.contains(e.target))show(false);
    });
    // The Colours dialog hands focus back to the button that opened it, which is now hidden in the closed menu: use Settings instead.
    document.addEventListener('close',e=>{
      if(e.target.id!=='palette-dialog')return;
      const at=document.activeElement;
      if((!at||at===document.body||menu.contains(at))&&toggle.offsetParent)toggle.focus();
    },true);
  }
}
moveNavIndicator();
run(refresh)();
if(typeof routeStart==='function')routeStart();   // static/js/route.js: open the place the address names (a reload, a sign-in that came back)
