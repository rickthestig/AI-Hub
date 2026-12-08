/* The way in for a browser that is not signed in (hub 1.72.0): the hub answers the portal's and a person's page with a short page that sends
   the browser to the sign-in page (server.py's Guard; served as /oauth/assets/keep-place.js, hubweb/oauth_page.py). The address after the #
   never reaches the hub, so this keeps it: the sign-in page gets it as next and comes back to the same place, such as an alert's Allow link
   (#allow/<token>). Without scripts the page's own refresh goes to the sign-in page as before. Reads nothing else and sends nothing. */
'use strict';
(()=>{
  const a=document.getElementById('sign-in');if(!a)return;
  let to=a.getAttribute('href')||'';if(!/^\/[A-Za-z0-9_\-\/.]*$/.test(to))return;
  const h=location.hash,p=location.pathname;
  if(/\/oauth\/portal$/.test(to)&&h.length>1&&h.length<=120&&/^#[A-Za-z0-9_\-\/.%]+$/.test(h)&&/^\/[A-Za-z0-9_\-\/.]*$/.test(p)&&!p.includes('//'))to+='?next='+encodeURIComponent(p+h);
  location.replace(to);
})();
