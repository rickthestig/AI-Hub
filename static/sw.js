/* The hub's service worker, served at the portal's own address as sw.js (server.py) so it may act for every portal page. It shows the alerts this
   hub pushes (hubstore/notify_send.py) and opens the portal when one is tapped. It caches nothing and answers no requests, so the portal always
   comes fresh from the hub, and it holds no key: a pushed alert is a short title and line, names and states only. Hub 1.72.0: a removal alert
   may carry an Allow button (hubstore/allow_links.py). It only opens the hub's page at that ask (#allow/<token> on the portal, me#allow/<token>
   on a person's own page), where the yes is given signed in; tapping the alert itself opens the same page. */
const ALLOW_RE=/^(me)?#allow\/[A-Za-z0-9_-]{16,64}$/;
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('push',e=>{
 let d={};
 try{d=e.data?e.data.json():{}}catch(x){d={}}
 const title=typeof d.title==='string'&&d.title?d.title.slice(0,80):'Alert';
 const body=typeof d.body==='string'?d.body.slice(0,300):'';
 const allow=typeof d.allow==='string'&&ALLOW_RE.test(d.allow)?d.allow:'';
 const options={body,icon:'app-icon/icon-192.png',badge:'app-icon/icon-192.png',data:{event:String(d.event||''),allow}};
 if(allow)options.actions=[{action:'allow',title:'Allow'}];   // where the system shows buttons; elsewhere tapping the alert opens the same page
 e.waitUntil(self.registration.showNotification(title,options));
});
self.addEventListener('notificationclick',e=>{
 e.notification.close();
 const home=self.registration.scope;   // the portal
 const data=e.notification.data||{},ev=data.event,approvals=ev==='approvals'||ev==='removal_asked';   // hub 1.43.0: open Settings, Approvals
 const allow=typeof data.allow==='string'&&ALLOW_RE.test(data.allow)?data.allow:'';
 e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>{
  if(allow){   // 1.72.0: the ask's own page, in a window already open on that page if there is one
   const page=home+(allow.startsWith('me')?'me':'');
   for(const c of list)if(c.url.split('#')[0]===page&&'focus' in c){c.postMessage({allow});return c.focus()}
   return self.clients.openWindow(home+allow);
  }
  for(const c of list)if(c.url.startsWith(home)&&'focus' in c){if(approvals)c.postMessage({open:'approvals'});return c.focus()}
  return self.clients.openWindow(home+(approvals?'#approvals':''));
 }));
});
