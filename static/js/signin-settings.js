/* Sign-in and passkeys on Settings, Your account (hub 1.115.0). The page static/login-setup.html used to be the only place for the hub
   account's passkeys, password and authenticator app, portal sign-in, your own sign-in provider and new apps. Its sections now show here too:
   this script reads that page from the hub (the same file, so the two never drift), copies its sections into #settings-signin with every id
   prefixed "ls-" (so nothing clashes with the portal's own ids), and runs static/login-setup.js on them with loginSetupStart. A sign-in or a
   "Confirm it is you" comes back to #settings/account/signin/<section>. The old page stays for links from before and the provider's return.
   settings-page.js makes the box and calls signinSettingsLoad when Your account opens; route.js calls signinSettingsGo for a section.
   No inline code, no innerHTML: the copied nodes come from the hub's own static page through DOMParser. Every top-level name here starts
   with signinSettings. */
const SIGNIN_SETTINGS_PREFIX='ls-';
let signinSettingsPage=null,signinSettingsBusy=null,signinSettingsWant='';
async function signinSettingsBuild(){
  const box=$('settings-signin');
  if(!box||typeof loginSetupStart!=='function')return null;
  if(signinSettingsPage)return signinSettingsPage;
  if(signinSettingsBusy)return signinSettingsBusy;
  signinSettingsBusy=(async()=>{
    const r=await fetch('static/login-setup.html',{credentials:'same-origin'});
    if(!r.ok)throw Error('Sign-in and passkeys did not load. Try again in a moment.');
    const doc=new DOMParser().parseFromString(await r.text(),'text/html');
    const main=doc.querySelector('main.login-setup');
    if(!main)throw Error('Sign-in and passkeys did not load. Try again in a moment.');
    const P=SIGNIN_SETTINGS_PREFIX;
    main.querySelector('h1')?.remove();   // Settings names it already (the Sign-in and passkeys part)
    for(const a of main.querySelectorAll('.ls-top a'))a.remove();   // "Back to the portal": this is the portal
    for(const n of main.querySelectorAll('[id]'))n.id=P+n.id;
    for(const n of main.querySelectorAll('label[for]'))n.setAttribute('for',P+n.getAttribute('for'));
    for(const name of ['aria-labelledby','aria-describedby','aria-controls'])
      for(const n of main.querySelectorAll('['+name+']'))n.setAttribute(name,n.getAttribute(name).split(/\s+/).filter(Boolean).map(x=>P+x).join(' '));
    // Headings one level down, under the Settings page's own.
    for(const [from,to] of [['h3','h4'],['h2','h3']])for(const h of main.querySelectorAll(from)){const n=doc.createElement(to);for(const a of h.attributes)n.setAttribute(a.name,a.value);n.append(...h.childNodes);h.replaceWith(n)}
    for(const a of main.querySelectorAll('a[href]')){
      const h=a.getAttribute('href');
      if(h.startsWith('../'))a.setAttribute('href',h.slice(3));   // the page sits in static/, the portal one folder up
      else if(/^#[a-z-]+$/.test(h))a.setAttribute('href','#settings/account/signin/'+h.slice(1));
    }
    const nodes=[...main.childNodes].map(n=>document.importNode(n,true));
    box.replaceChildren(...nodes);
    // In-page links ("Add a passkey") move within Settings without leaving it.
    for(const a of box.querySelectorAll('a[href^="#settings/account/signin/"]'))
      a.addEventListener('click',e=>{e.preventDefault();signinSettingsGo(a.getAttribute('href').split('/').pop())});
    signinSettingsPage=loginSetupStart({prefix:P,base:'',where:signinSettingsWant});
    await signinSettingsPage.loaded;
    return signinSettingsPage;
  })();
  try{return await signinSettingsBusy}finally{signinSettingsBusy=null}
}
async function signinSettingsLoad(){
  const box=$('settings-signin');if(!box||box.hidden)return;
  if(signinSettingsPage){await signinSettingsPage.reload();return}
  try{await signinSettingsBuild()}
  catch(e){box.replaceChildren(el('p',e.message||String(e),'muted small-note'))}
}
// Show one section (passkeys, password, portal, sso, apps): from an address or an in-page link.
async function signinSettingsGo(section){
  section=/^[a-z-]{1,20}$/.test(section||'')?section:'';
  signinSettingsWant=section;
  if(typeof settingsSubShow==='function')settingsSubShow('account','signin');
  const page=signinSettingsPage||await signinSettingsBuild().catch(()=>null);
  if(page)page.go(section);
}
