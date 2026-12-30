// EAIAG front page and menus (V2 design). Every story, link and page also works without this script.
(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  document.documentElement.classList.add("js");

  // The app: works without a connection, and can be put on the home screen from /app
  if ("serviceWorker" in navigator && window.isSecureContext) addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
  const install = $("[data-install]");
  if (install) {
    const own = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    let ask = null;
    const help = $("[data-install-help]"), ua = navigator.userAgent;
    const done = () => { install.hidden = true; help.hidden = true; $("[data-installed]").hidden = false; };
    const iphone = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
    if (own) done();
    else if (/FBAN|FBAV|FB_IAB|Instagram|musical_ly|BytedanceWebview|TikTok|Twitter|LinkedInApp/i.test(ua)) $("[data-in-app]").hidden = false;
    else install.hidden = false;
    addEventListener("beforeinstallprompt", e => { e.preventDefault(); ask = e; });
    addEventListener("appinstalled", done);
    // Only some browsers let a page open the install window. On the others the button says what to press.
    install.addEventListener("click", async () => {
      if (ask) { const p = ask; ask = null; p.prompt(); await p.userChoice; return; }
      help.textContent = iphone ? "On iPhone, press your browser’s Share button (the square with an arrow pointing up), then choose Add to Home Screen."
        : /Android/.test(ua) ? "Press your browser’s menu (⋮ or ≡), then choose Install app or Add to Home screen."
        : "On a computer, point your phone camera at the code below, or open eaiag.com/app on your phone. In Chrome or Edge you can also use the install icon in the address bar.";
      help.hidden = false;
      const steps = $(iphone ? "#iphone" : /Android/.test(ua) ? "#android" : ".app-qr");
      help.scrollIntoView({ block: "center" }); if (steps) steps.classList.add("look-here");
    });
  }

  // Sharing: the phone's own share window where there is one, otherwise the link is copied
  const say = (el, words) => { const was = el.dataset.label || (el.dataset.label = el.textContent); el.textContent = words; clearTimeout(el.back); el.back = setTimeout(() => { el.textContent = was; }, 2500); };
  const copy = async (el, url) => {
    try { await navigator.clipboard.writeText(url); say(el, "Link copied"); }
    catch { prompt("Copy this link:", url); }
  };
  $$("[data-copy]").forEach(b => { b.hidden = false; b.addEventListener("click", () => copy(b, b.dataset.copy)); });
  $$("[data-share]").forEach(b => {
    if (b.tagName === "BUTTON" && !navigator.share) return;
    b.hidden = false;
    b.addEventListener("click", async e => {
      e.preventDefault();
      const url = b.dataset.url || location.origin + location.pathname, title = b.dataset.title || document.title;
      if (!navigator.share) return copy(b, url);
      try { await navigator.share({ title, url }); } catch (x) { if (x.name !== "AbortError") copy(b, url); }
    });
  });
  const shareMenu = $(".share-menu");
  if (shareMenu) {
    document.addEventListener("click", e => { if (!shareMenu.contains(e.target) || e.target.closest(".share-panel a")) shareMenu.open = false; });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && shareMenu.open) { shareMenu.open = false; $("summary", shareMenu).focus(); } });
  }
  const offline = $("[data-offline-list]");
  if (offline && "caches" in window) (async () => {
    const stories = await caches.match("/stories.json"), pages = await caches.open("eaiag-pages-v1");
    if (!stories) return;
    for (const s of await stories.json()) {
      if (!await pages.match(`${location.origin}/brief/${Number(s.id)}`)) continue;
      const li = document.createElement("li"), a = document.createElement("a");
      a.href = `/brief/${Number(s.id)}`; a.textContent = s.headline; li.append(a); offline.append(li);
    }
    if (offline.children.length) $("[data-offline-text]").textContent = "This page is not saved on your phone, but these stories are:";
  })();

  // Menu and search windows
  $$("[data-open]").forEach(b => b.addEventListener("click", () => $("#" + b.dataset.open).showModal()));
  $$("dialog").forEach(d => d.addEventListener("click", e => {
    if (e.target === d || e.target.closest("[data-close]") || e.target.closest("a[href]")) d.close();
  }));
  const search = $("#search");
  if (search) {
    const input = $("input", search), list = $(".search-results", search), count = $("[data-search-count]", search);
    let stories = null;
    const show = () => {
      const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
      const hits = (stories || []).filter(s => words.every(w => s.text.includes(w)));
      count.textContent = words.length ? `${hits.length} matching ${hits.length === 1 ? "story" : "stories"}` : "Latest stories";
      list.replaceChildren(...hits.slice(0, 12).map(s => {
        const a = document.createElement("a"), tag = document.createElement("span"), title = document.createElement("strong"), day = document.createElement("small");
        a.href = `/brief/${Number(s.id)}.html`; tag.textContent = s.sector; title.textContent = s.headline; day.textContent = s.date;
        a.append(tag, title, day); return a;
      }));
      if (!hits.length) { const p = document.createElement("p"); p.className = "empty-search"; p.textContent = stories ? "No stories match. Try a country or a sector." : "Search could not load. Check your connection and try again."; list.append(p); }
    };
    $("[data-open=search]").addEventListener("click", async () => {
      input.focus();
      if (!stories) try {
        stories = (await (await fetch("/stories.json")).json()).map(s => ({ ...s, text: `${s.headline} ${s.sector} ${s.where} ${s.summary}`.toLowerCase() }));
      } catch { stories = null; }
      show();
    });
    input.addEventListener("input", show);
  }

  // Featured stories: change every 7 seconds until the reader pauses, points at them or moves focus inside
  const hero = $("[data-hero]");
  const total = hero ? $$(".hero-slide", hero).length : 0;
  if (total > 1) {
    let now = 0, held = false, paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const button = $("[data-pause]", hero);
    const go = n => {
      now = (n + total) % total;
      $$("[data-slide]", hero).forEach(e => { e.hidden = Number(e.dataset.slide) !== now; });
      $$("[data-next]", hero).forEach(e => { e.hidden = Number(e.dataset.next) === now; });
      $$("[data-go]", hero).forEach(e => e.classList.toggle("active", Number(e.dataset.go) === now));
      $("[data-counter]", hero).textContent = `0${now + 1} / 0${total}`;
    };
    // Every lead story gets the height of the tallest one, so the page below never moves when the story changes.
    const steady = () => {
      const boxes = $$(".hero-copy, .next-stories", hero), tall = boxes.map(() => 0), at = now;
      boxes.forEach(e => { e.style.minHeight = ""; });
      hero.classList.add("measuring");
      for (let n = 0; n < total; n++) { go(n); boxes.forEach((e, i) => { tall[i] = Math.max(tall[i], e.getBoundingClientRect().height); }); }
      go(at);
      hero.classList.remove("measuring");
      boxes.forEach((e, i) => { e.style.minHeight = `${Math.ceil(tall[i])}px`; });
    };
    let wide = innerWidth;
    steady();
    if (document.fonts) document.fonts.ready.then(steady);
    addEventListener("resize", () => { if (innerWidth !== wide) { wide = innerWidth; steady(); } });  // a phone's address bar changes only the height
    const state = p => {
      paused = p;
      $("[data-pause-text]", button).textContent = p ? "Resume" : "Pause";
      button.setAttribute("aria-label", p ? "Resume story rotation" : "Pause story rotation");
      $$("[data-when]", button).forEach(e => { e.hidden = e.dataset.when !== (p ? "paused" : "playing"); });
    };
    state(paused);
    button.addEventListener("click", () => state(!paused));
    $$("[data-step]", hero).forEach(b => b.addEventListener("click", () => { state(true); go(now + Number(b.dataset.step)); }));
    $$("[data-go]", hero).forEach(b => b.addEventListener("click", () => { state(true); go(Number(b.dataset.go)); }));
    hero.addEventListener("pointerenter", () => { held = true; });
    hero.addEventListener("pointerleave", () => { held = false; });
    let x = null;
    hero.addEventListener("touchstart", e => { x = e.touches[0].clientX; }, { passive: true });
    hero.addEventListener("touchend", e => {
      if (x !== null && Math.abs(e.changedTouches[0].clientX - x) > 40) { state(true); go(now + (e.changedTouches[0].clientX < x ? 1 : -1)); }
      x = null; held = false;
    });
    setInterval(() => { if (!paused && !held && !document.hidden && !$(".hero-slide:focus-within", hero)) go(now + 1); }, 7000);
  }

  // Audio briefings: the reader's own device reads the published summary aloud
  const audio = $("[data-audio]");
  if (audio && !("speechSynthesis" in window)) { $("[data-audio-none]", audio).hidden = false; $("[data-play]", audio).disabled = true; }
  else if (audio) {
    const speech = window.speechSynthesis, tracks = $$("[data-track]", audio), bar = $("progress", audio), play = $("[data-play]", audio), rate = $("[data-speed]", audio);
    const clock = s => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
    let at = 0, speed = 1, run = 0, playing = false;
    const look = p => { playing = p; $$("[data-when]", play).forEach(e => { e.hidden = e.dataset.when !== (p ? "playing" : "paused"); }); play.setAttribute("aria-label", p ? "Stop the briefing" : "Play the briefing"); };
    const progress = part => { bar.value = part * 100; $("[data-elapsed]", audio).textContent = clock(part * tracks[at].dataset.seconds / speed); };
    const stop = () => { run += 1; speech.cancel(); look(false); progress(0); };
    const start = () => {
      const mine = ++run, text = tracks[at].dataset.script, u = new SpeechSynthesisUtterance(text);
      u.lang = "en-GB"; u.rate = speed;
      u.onboundary = e => { if (mine === run) progress(Math.min(1, e.charIndex / text.length)); };
      u.onend = () => { if (mine === run) { look(false); progress(1); } };
      u.onerror = () => { if (mine === run) { look(false); $("[data-audio-none]", audio).hidden = false; } };
      speech.cancel(); speech.speak(u); look(true);
    };
    const choose = n => {
      stop(); at = n;
      tracks.forEach((t, i) => { t.hidden = i !== n; });
      $$("[data-select]", audio).forEach((b, i) => { b.classList.toggle("active", i === n); b.setAttribute("aria-pressed", i === n); });
      $("[data-total]", audio).textContent = clock(tracks[n].dataset.seconds / speed);
    };
    play.addEventListener("click", () => playing ? stop() : start());
    $$("[data-select]", audio).forEach(b => b.addEventListener("click", () => choose(Number(b.dataset.select))));
    rate.addEventListener("click", () => { speed = { 1: 1.25, 1.25: 1.5, 1.5: 1 }[speed]; rate.textContent = `${speed}×`; choose(at); });
    addEventListener("pagehide", () => speech.cancel());
  }

  // Deal Window filters
  const deals = $("[data-deals]");
  if (deals) {
    const rows = $$(".deal-row", deals), picks = $$("[data-filter]", deals);
    const filter = () => {
      let n = 0;
      rows.forEach(r => { const ok = picks.every(p => !p.value || r.dataset[p.dataset.filter].split("|").includes(p.value)); r.hidden = !ok; n += ok; });
      $("[data-result]", deals).textContent = `${n} listed`; $("[data-empty]", deals).hidden = n > 0;
    };
    picks.forEach(p => p.addEventListener("change", filter));
    $("[data-reset]", deals).addEventListener("click", () => { picks.forEach(p => { p.value = ""; }); filter(); });
  }

  // Sector desks
  const root = $("[data-desks-root]");
  if (root) $$("[data-desk]", root).forEach(tab => tab.addEventListener("click", () => {
    $$("[data-desk]", root).forEach(t => { t.classList.toggle("active", t === tab); t.setAttribute("aria-pressed", t === tab); });
    $$("[data-desks]", root).forEach(s => { s.hidden = !!tab.dataset.desk && !s.dataset.desks.split(" ").includes(tab.dataset.desk); });
  }));
})();
