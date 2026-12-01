/* P04: cache public static assets only, never API responses or credentials. */
const CACHE = 'immo-public-v2';
const PUBLIC = ['/offline.html','/logo.svg','/icon-192.png','/icon-512.png','/manifest.webmanifest'];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(PUBLIC)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil((async()=> {
    for(const key of await caches.keys()) if(key.startsWith('immo-public-') && key!==CACHE) await caches.delete(key);
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', event => {
  const request=event.request;
  const url=new URL(request.url);
  if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/')) return;
  if(request.mode==='navigate'&&(['/','/index.html','/tarifs','/tarifs/'].includes(url.pathname)||/^\/annonces(?:\/|$)/.test(url.pathname))){
    // Never interpret a server failure as an expired session or cache a private page.
    const unavailable=async()=> (await caches.match('/offline.html')) || Response.error();
    event.respondWith(fetch(request,{cache:'no-store'}).then(response=>[502,503,504].includes(response.status)?unavailable():response).catch(unavailable));
    return;
  }
  if(PUBLIC.includes(url.pathname)&&!url.search){
    event.respondWith((async()=> (await caches.match(request)) || fetch(request))());
  }
});
