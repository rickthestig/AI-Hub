function stepUpTarget(url){
  let target='oauth/portal?stepup=1';
  if(typeof url==='string'&&url){
    try{
      const p=new URL(url,location.href);
      if(p.origin===location.origin&&p.pathname===new URL('oauth/sso-start',location.href).pathname)target=p.pathname+p.search;
    }catch{}
  }
  return target+(target.includes('?')?'&':'?')+'next='+encodeURIComponent(location.pathname+location.hash);
}
function stepUp(url,expiredTarget=''){
  if($('hub-reauth'))return;
  const d=el('dialog'),title=el('h2','Confirm your identity'),actions=el('div',undefined,'actions');
  d.id='hub-reauth';title.id='reauth-title';d.setAttribute('aria-labelledby',title.id);
  const note=el('p','A separate window will open for sign-in. Your changes will stay here. Retry the action after signing in.');
  const cancel=el('button','Cancel','ghost'),sign=el('button','Sign in','primary');
  let popup,timer;
  cancel.onclick=()=>d.close();
  d.onclose=()=>{clearInterval(timer);if(popup&&!popup.closed)popup.close();d.remove()};
  sign.onclick=()=>{
    if(popup&&!popup.closed){popup.focus();return}
    popup=window.open('about:blank','_blank','popup,width=520,height=700');
    if(!popup){note.textContent='Allow pop-ups for this Hub, then select Sign in again.';return}
    popup.opener=null;
    popup.location.replace(new URL(expiredTarget||stepUpTarget(url),location.href).href);
    sign.textContent='Show sign-in window';
    clearInterval(timer);
    timer=setInterval(()=>{
      if(popup.closed){clearInterval(timer);sign.textContent='Sign in';note.textContent='Window closed. Retry your action if you signed in, or sign in again.';cancel.textContent='Return';return}
      try{
        if(popup.location.origin===location.origin&&popup.location.pathname===location.pathname){
          clearInterval(timer);d.close();if(typeof portalWho==='function')portalWho(true);notice('Sign-in returned. Retry your action.');
        }
      }catch{} // Identity provider is on another origin.
    },400);
  };
  actions.append(cancel,sign);d.append(title,note,actions);document.body.append(d);d.showModal();sign.focus();
}
