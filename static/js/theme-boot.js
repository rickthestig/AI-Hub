/* Sets the portal's look on <html> before the page is drawn, so a reload never shows the default theme, colours or texture first:
   data-theme (Theme: dark or light; none means follow the system), data-scheme (dark or light, as the page shows it), data-palette
   (Colours), data-texture (a texture id, or none), data-texture-strength (subtle or bold), data-glass (see-through panels: off, light,
   medium or strong; off by default) and data-glass-blur (on or off). Kept in this browser only.
   Loaded without defer in the <head> of the portal pages, after the stylesheets, and of the sign-in pages (served there as
   /oauth/assets/theme-boot.js by hubweb/oauth_page.py). static/app.js keeps the same attributes up to date when they change. */
(()=>{
  const root=document.documentElement,system=matchMedia('(prefers-color-scheme: light)');
  const get=k=>{try{return localStorage.getItem(k)||''}catch(e){return ''}};
  const id=v=>/^[a-z]{2,24}$/.test(v)?v:'';
  const theme=get('aihub-theme'),palette=id(get('aihub-palette')),texture=id(get('aihub-texture'));
  if(theme==='dark'||theme==='light')root.dataset.theme=theme;
  const scheme=()=>{const t=root.dataset.theme;root.dataset.scheme=t==='light'||(t!=='dark'&&system.matches)?'light':'dark'};
  scheme();
  // Follow the system while no theme is chosen (static/app.js removes data-theme for Auto).
  system.addEventListener('change',()=>{if(!root.dataset.theme)scheme()});
  if(palette&&palette!=='default')root.dataset.palette=palette;
  root.dataset.texture=texture||'none';
  root.dataset.textureStrength=get('aihub-texture-strength')==='bold'?'bold':'subtle';
  const glass=get('aihub-glass');
  root.dataset.glass=['light','medium','strong'].includes(glass)?glass:'off';
  root.dataset.glassBlur=get('aihub-glass-blur')==='off'?'off':'on';
  if(get('aihub-sidebar')==='full')root.dataset.sidebar='full';   // 1.213.0: the full sidebar kept open at tablet widths (static/js/rail.js)
})();
