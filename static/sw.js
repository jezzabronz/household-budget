/* Shows a friendly page when the server can't be reached. Budget data is never stored on the device. */
const C='budget-shell-1';
addEventListener('install',e=>e.waitUntil(caches.open(C).then(c=>c.add(new Request('offline.html',{cache:'reload'}))).then(()=>skipWaiting())));
addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith('budget-shell-')&&x!==C).map(x=>caches.delete(x)))).then(()=>clients.claim())));
addEventListener('fetch',e=>{if(e.request.mode==='navigate')e.respondWith(fetch(e.request).catch(()=>caches.match('offline.html')))});
