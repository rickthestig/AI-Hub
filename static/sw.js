/* The hub's service worker, served at the portal's own address as sw.js (server.py) so it may act for every portal page. It shows the alerts this
   hub pushes (hubstore/notify_send.py) and opens the portal when one is tapped. It caches nothing and answers no requests, so the portal always
   comes fresh from the hub, and it holds no key: a pushed alert is a short title and line, names and states only. */
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('push',e=>{
 let d={};
 try{d=e.data?e.data.json():{}}catch(x){d={}}
 const title=typeof d.title==='string'&&d.title?d.title.slice(0,80):'Alert';
 const body=typeof d.body==='string'?d.body.slice(0,300):'';
 e.waitUntil(self.registration.showNotification(title,{body,icon:'app-icon/icon-192.png',badge:'app-icon/icon-192.png',data:{event:String(d.event||'')}}));
});
self.addEventListener('notificationclick',e=>{
 e.notification.close();
 const home=self.registration.scope;   // the portal
 const ev=e.notification.data&&e.notification.data.event,approvals=ev==='approvals'||ev==='removal_asked';   // hub 1.43.0: open Settings, Approvals
 e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>{
  for(const c of list)if(c.url.startsWith(home)&&'focus' in c){if(approvals)c.postMessage({open:'approvals'});return c.focus()}
  return self.clients.openWindow(home+(approvals?'#approvals':''));
 }));
});
