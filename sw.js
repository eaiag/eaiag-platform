// EAIAG app: keeps stories readable without a connection. The network always comes first, so a corrected
// or removed story is never replaced by an old copy while the reader is online.
const PAGES = "eaiag-pages-v1", FILES = "eaiag-files-v1", KEEP = 60, FRESH = 8, WAIT = 6000;
const SHELL = ["/", "/offline", "/static/site.css", "/static/v2.css", "/static/site.js", "/static/icons/icon-192.png",
  "/static/fonts/source-serif-4-latin-600-normal.woff2", "/static/fonts/inter-latin-wght-normal.woff2"];

const key = url => { const u = new URL(url, location.origin); return u.origin + (u.pathname.replace(/(\/index)?\.html$/, "") || "/"); };
// Browsers refuse a stored page that came through a redirect, so it is stored as a plain copy.
const plain = async r => r.redirected ? new Response(await r.blob(), { status: r.status, headers: { "Content-Type": r.headers.get("Content-Type") || "text/html" } }) : r;
const good = r => r.ok && r.type === "basic" && new URL(r.url).origin === location.origin;

async function keep(name, url, response) {
  const cache = await caches.open(name);
  await cache.put(name === PAGES ? key(url) : url, await plain(response));
  if (name !== PAGES) return;
  const stories = (await cache.keys()).filter(r => new URL(r.url).pathname.startsWith("/brief/"));
  for (const old of stories.slice(0, Math.max(0, stories.length - KEEP))) await cache.delete(old);
}
const get = async (name, url) => { const r = await fetch(url, { cache: "no-cache" }); if (good(r)) await keep(name, url, r); return r; };

// The newest stories are saved when the front page opens, unless the reader's phone asks to save data.
async function saveLatest() {
  if (self.navigator.connection && self.navigator.connection.saveData) return;
  const r = await get(FILES, "/stories.json");
  if (!r.ok) return;
  const stories = (await (await (await caches.open(FILES)).match("/stories.json")).json()).slice(0, FRESH).reverse();
  for (const s of stories) await get(PAGES, `/brief/${Number(s.id)}`).then(async x => { if (!x.ok) await get(PAGES, `/brief/${Number(s.id)}.html`); }).catch(() => {});
}

self.addEventListener("install", e => e.waitUntil((async () => {
  await Promise.all(SHELL.map(async u => {
    const r = await get(u.startsWith("/static/") ? FILES : PAGES, u);
    if (!r.ok && u === "/offline") await get(PAGES, "/offline.html");
  }));
  await self.skipWaiting();
})()));

self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const name of await caches.keys()) if (name.startsWith("eaiag-") && name !== PAGES && name !== FILES) await caches.delete(name);
  await self.clients.claim();
})()));

async function page(e) {
  const cache = await caches.open(PAGES), k = key(e.request.url), saved = await cache.match(k);
  const live = fetch(e.request).then(async r => {
    if (good(r)) e.waitUntil(keep(PAGES, k, r.clone()));
    else if (r.status === 404 || r.status === 410) await cache.delete(k);   // taken down: forget our copy too
    return r;
  });
  e.waitUntil(live.catch(() => {}));
  if (k === location.origin + "/") e.waitUntil(live.then(saveLatest).catch(() => {}));
  try {
    // On a very slow connection a saved copy is shown after six seconds; the new one is stored for next time.
    return saved ? await Promise.race([live, new Promise(done => setTimeout(() => done(saved), WAIT))]) : await live;
  } catch {
    return saved || (await cache.match(location.origin + "/offline")) || Response.error();
  }
}

async function file(e) {
  const cache = await caches.open(FILES), saved = await cache.match(e.request);
  const live = fetch(e.request).then(r => { if (good(r)) e.waitUntil(cache.put(e.request, r.clone())); return r; });
  if (saved) { e.waitUntil(live.catch(() => {})); return saved; }
  // Styles and the script carry their version in the address (?v=). A new version comes from the network and
  // replaces the older copies; without a connection the copy we have is used.
  try {
    const r = await live, u = new URL(e.request.url);
    if (u.search && good(r)) e.waitUntil((async () => {
      for (const old of await cache.keys()) { const o = new URL(old.url); if (o.pathname === u.pathname && o.search && o.search !== u.search) await cache.delete(old); }
    })());
    return r;
  } catch {
    return (await cache.match(e.request, { ignoreSearch: true })) || Response.error();
  }
}

self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (e.request.mode === "navigate") e.respondWith(page(e));
  else if (u.pathname === "/stories.json") e.respondWith(get(FILES, "/stories.json").then(r => r.ok ? caches.match("/stories.json") : r).catch(async () => (await caches.match("/stories.json")) || Response.error()));
  else if (u.pathname.startsWith("/static/") && !u.pathname.startsWith("/static/media/")) e.respondWith(file(e));
});
