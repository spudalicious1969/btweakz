"use strict";

/* ---------------------------------------------------------------------------
   THE DOORS

   Every circle and rail link is editable in the drawer (the cog, or d), saved in this browser's
   localStorage, and wins over the sets below. There is no password on the drawer because nothing
   is shared: the page has no server to write to, and every edit lands in the visitor's own
   browser. `id` is the layout key and must NEVER change once a door exists: the saved
   composition is keyed by it, so renaming a door keeps its place.

   Dash began as Brent's own homepage (dash.spudalicio.us, 2026-08) and joined Btweakz as its
   start page on 2026-12-15. That server copy brings Brent's doors in its defaults.js.
--------------------------------------------------------------------------- */

/* What "Start fresh" hands someone who is not Brent. It is a WORKING poster,
   not an empty field: a page that greets a new owner with nine blank circles
   looks broken, and nobody edits a thing that looks broken. Every link here is
   somewhere anyone can actually go. */
const STARTER = {
  doors: [
    { id:"clock",  weight:5.8, clock:true, name:"clock", what:"" },
    { id:"search", weight:6.0, search:true, name:"search", what:"", engine:"duckduckgo", url:"" },
    { id:"s-mail", weight:9.0, fill:true, name:"mail",  what:"the inbox",   url:"https://mail.google.com" },
    { id:"s-vid",  weight:6.6, fill:true, name:"watch", what:"youtube",     url:"https://youtube.com" },
    { id:"s-read", weight:6.0,            name:"read",  what:"whatever's on", url:"https://news.ycombinator.com" },
    { id:"s-wiki", weight:5.0, fill:true, name:"look",  what:"wikipedia",   url:"https://wikipedia.org" },
    { id:"s-map",  weight:4.6,            name:"maps",  what:"where to",    url:"https://maps.google.com" },
    { id:"s-code", weight:5.2, fill:true, name:"code",  what:"github",      url:"https://github.com" },
  ],
  rail: [
    { id:"s-r1", name:"Weather",     url:"https://weather.gov" },
    { id:"s-r2", name:"Wikipedia",   url:"https://wikipedia.org" },
    { id:"s-r3", name:"Hacker News", url:"https://news.ycombinator.com" },
  ],
};

/* The set a browser starts with. A copy of Dash served from somewhere (dash.spudalicio.us) can
   bring its own in defaults.js as DASH_SHIPPED; Btweakz's start page ships the STARTER above. */
const SHIPPED = (window.DASH_SHIPPED && typeof window.DASH_SHIPPED === "object") ? window.DASH_SHIPPED : STARTER;
if (window.DASH_TITLE) document.title = String(window.DASH_TITLE);

/* ---------------------------------------------------------------------------
   CONFIG

   Two keys, kept apart on purpose: WHAT the doors are (dash.doors) and WHERE
   they sit (dash.layout). They change on completely different rhythms — you
   edit a link once and shove the circle around for months — and keeping the
   composition out of the config means a bad import can never silently eat an
   arrangement you spent an evening on.
--------------------------------------------------------------------------- */

const DOORS_KEY = "dash.doors";
const LAYOUT_KEY = "dash.layout";
const SEEN_KEY  = "dash.seen";

const clone = o => JSON.parse(JSON.stringify(o));
const el = (t, cls) => { const n = document.createElement(t); if (cls) n.className = cls; return n; };

function newId() { return "d" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5); }

/* ---------------------------------------------------------------------------
   SEARCH

   Added 2026-11-10. Offered back when the page was first built and declined;
   after living with the page he asked for it. %s is the query. "custom" takes
   any template — e.g. the box's own SearXNG at http://127.0.0.1:8888/search?q=%s,
   which only answers on this machine.
--------------------------------------------------------------------------- */

const ENGINES = {
  duckduckgo: { label:"DuckDuckGo", url:"https://duckduckgo.com/?q=%s" },
  google:     { label:"Google",     url:"https://www.google.com/search?q=%s" },
  bing:       { label:"Bing",       url:"https://www.bing.com/search?q=%s" },
  brave:      { label:"Brave",      url:"https://search.brave.com/search?q=%s" },
  startpage:  { label:"Startpage",  url:"https://www.startpage.com/do/search?q=%s" },
  kagi:       { label:"Kagi",       url:"https://kagi.com/search?q=%s" },
  ecosia:     { label:"Ecosia",     url:"https://www.ecosia.org/search?q=%s" },
  wikipedia:  { label:"Wikipedia",  url:"https://en.wikipedia.org/w/index.php?search=%s" },
};

function engineLabel(d) {
  if (d.engine === "custom") return hostOf(d.url) || "custom";
  return (ENGINES[d.engine] || ENGINES.duckduckgo).label;
}

/* Only http(s) — an imported config is a stranger, and this string goes to
   window.open. A template with no %s gets the query on the end. */
function searchUrl(d, q) {
  const t = d.engine === "custom" ? d.url : (ENGINES[d.engine] || ENGINES.duckduckgo).url;
  if (!/^https?:\/\//i.test(t || "")) return null;
  const enc = encodeURIComponent(q);
  return t.includes("%s") ? t.split("%s").join(enc) : t + enc;
}

/* Anything that comes back out of localStorage, or in through the import box,
   is a stranger. A homepage that white-screens because one field was a number
   instead of a string is worse than useless — so every entry is coerced into
   shape and anything unsalvageable is dropped, never thrown. */
function cleanDoor(d, i) {
  if (!d || typeof d !== "object") return null;
  const name = String(d.name == null ? "" : d.name).trim();
  const isClock = !!d.clock;
  const isSearch = !isClock && !!d.search;
  if (!name && !isClock && !isSearch) return null;
  const out = {
    id: String(d.id == null ? "" : d.id).trim() || (newId() + i),
    name: isClock ? "clock" : isSearch ? (name || "search").slice(0, 40) : name.slice(0, 40),
    what: String(d.what == null ? "" : d.what).trim().slice(0, 60),
    url: isClock ? "" : String(d.url == null ? "" : d.url).trim().slice(0, 500),
    weight: Number(d.weight) > 0 ? Math.min(20, Number(d.weight)) : 5.4,
    fill: !!d.fill,
  };
  if (isClock) out.clock = true;
  if (isSearch) {
    out.search = true;
    out.engine = (d.engine === "custom" || ENGINES[d.engine]) ? d.engine : "duckduckgo";
  }
  return out;
}

function cleanDoors(raw) {
  if (!raw || typeof raw !== "object") return null;
  const doors = Array.isArray(raw.doors) ? raw.doors.map(cleanDoor).filter(Boolean) : null;
  const rail  = Array.isArray(raw.rail)  ? raw.rail.map(cleanDoor).filter(Boolean)  : null;
  if (!doors && !rail) return null;
  const cfg = { doors: doors || [], rail: rail || [] };
  // Duplicate ids would make two circles share one saved position, so the
  // second of a pair quietly becomes its own object.
  const seen = new Set();
  for (const d of [...cfg.doors, ...cfg.rail]) {
    while (seen.has(d.id)) d.id = d.id + "-" + Math.random().toString(36).slice(2, 5);
    seen.add(d.id);
  }
  // Exactly one clock, and only ever among the circles.
  let clockSeen = false;
  cfg.doors = cfg.doors.filter(d => !d.clock || (clockSeen ? false : (clockSeen = true)));
  // Same for search — and a search box has no meaning as a rail link.
  let searchSeen = false;
  cfg.doors = cfg.doors.filter(d => !d.search || (searchSeen ? false : (searchSeen = true)));
  cfg.rail = cfg.rail.filter(d => !d.search).map(d => { const c = { ...d }; delete c.clock; return c; });
  return cfg;
}

function cleanLayout(raw) {
  if (!raw || typeof raw !== "object") return {};
  const out = {};
  for (const [k, v] of Object.entries(raw)) {
    if (!v || typeof v !== "object") continue;
    const x = Number(v.x), y = Number(v.y), r = Number(v.r);
    if (![x, y, r].every(Number.isFinite)) continue;
    out[String(k)] = { x, y, r: Math.min(0.42, Math.max(0.03, r)) };
  }
  return out;
}

let CONFIG = (() => {
  try {
    const stored = cleanDoors(JSON.parse(localStorage.getItem(DOORS_KEY) || "null"));
    if (stored) return stored;
  } catch (e) { /* a corrupt config is not worth a blank page */ }
  return clone(SHIPPED);
})();

/* A browser that saved its doors before search existed never sees SHIPPED
   again, so the search circle is handed over ONCE. Delete it and it stays
   deleted; "+ Search" in the drawer brings it back. */
const SEARCH_OFFERED = "dash.search.offered";
try {
  if (!localStorage.getItem(SEARCH_OFFERED)) {
    if (!CONFIG.doors.some(d => d.search)) {
      CONFIG.doors.push(cleanDoor(SHIPPED.doors.find(d => d.search), 0));
      if (localStorage.getItem(DOORS_KEY)) localStorage.setItem(DOORS_KEY, JSON.stringify(CONFIG));
    }
    localStorage.setItem(SEARCH_OFFERED, "1");
  }
} catch (e) {}

/* Composition is stored NORMALISED (x/y as a fraction of the field, r as a
   fraction of its smaller side), so resizing the window scales the poster
   instead of re-laying it out. Muscle memory survives; so does his arrangement. */
let custom = {};
try { custom = cleanLayout(JSON.parse(localStorage.getItem(LAYOUT_KEY) || "{}")); } catch (e) {}

function saveConfig() { try { localStorage.setItem(DOORS_KEY, JSON.stringify(CONFIG)); } catch (e) {} }
function saveLayout() { try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(custom)); } catch (e) {} }

/* ---------------------------------------------------------------------------
   RENDER
--------------------------------------------------------------------------- */

/* Deterministic greedy packing: place the largest at the centre, then spiral
   each next one outward to the first position that clears everything already
   down. No randomness, so the constellation is identical on every new tab. */
function pack(items) {
  const placed = [];
  for (const it of [...items].sort((a, b) => b.r - a.r)) {
    if (!placed.length) { placed.push({ ...it, x: 0, y: 0 }); continue; }
    let put = null;
    for (let rad = it.r; rad < 40 && !put; rad += 0.55) {
      const steps = Math.max(24, Math.round(rad * 9));
      for (let s = 0; s < steps; s++) {
        // Golden-angle offset per ring stops every circle landing due-east.
        const th = (s / steps) * Math.PI * 2 + rad * 2.399963;
        const x = Math.cos(th) * rad, y = Math.sin(th) * rad;
        if (placed.every(p => Math.hypot(p.x - x, p.y - y) >= p.r + it.r + 0.9)) {
          put = { ...it, x, y }; break;
        }
      }
    }
    placed.push(put || { ...it, x: 0, y: 0 });
  }
  return placed;
}

let PACKED = [];
let DEFAULTS = {};

/* The packer's output, normalised once, is the DEFAULT composition. Anything
   he drags overrides it per-door and nothing else moves. Re-derived whenever
   the door set changes, so "Reset layout" always packs the CURRENT set rather
   than the one the page loaded with. */
function computeDefaults(packed) {
  if (!packed.length) return {};
  const minX = Math.min(...packed.map(p => p.x - p.r)), maxX = Math.max(...packed.map(p => p.x + p.r));
  const minY = Math.min(...packed.map(p => p.y - p.r)), maxY = Math.max(...packed.map(p => p.y + p.r));
  const spanX = (maxX - minX) || 1, spanY = (maxY - minY) || 1;
  const out = {};
  for (const p of packed) {
    out[p.id] = {
      x: (p.x - minX) / spanX,
      y: (p.y - minY) / spanY,
      r: p.r / Math.max(spanX, spanY),
    };
  }
  return out;
}

// A little over 1 means the composition runs past the edges and crops, the way
// a sleeve does. Below 1 it floats in the middle looking like a diagram.
const SPREAD = 1.06;

function posOf(id) { return custom[id] || DEFAULTS[id] || { x: .5, y: .5, r: .1 }; }

function fieldBox() {
  const f = document.getElementById("field");
  return { w: f.clientWidth, h: f.clientHeight, min: Math.min(f.clientWidth, f.clientHeight) };
}

function radiusPx(c, min) { return c.r * min * SPREAD * 1.35; }

function place(p) {
  const { w, h, min } = fieldBox();
  const c = posOf(p.id);
  const px = radiusPx(c, min);
  const n = p.node;
  n.style.width = n.style.height = (px * 2) + "px";
  n.style.left = (c.x * w) + "px";
  n.style.top  = (c.y * h) + "px";
  // The search box fits whatever is typed in it, so a query shrinks to stay
  // whole inside the circle — down to a floor, after which it scrolls.
  const label = p.clock ? "00:00"
    : p.search ? (n.querySelector(".name").value || p.name || "search")
    : (p.name || "—");
  const fit = p.fill
    ? (px * 1.5) / Math.max(4, label.length * 0.56)
    : (px * 0.94) / Math.max(4, label.length * 0.56);
  const size = Math.min(px * (p.fill ? 0.44 : 0.34), fit);
  n.querySelector(".name").style.fontSize = (p.search ? Math.max(size, Math.min(15, px * 0.12)) : size) + "px";
  // The input spans the flat core of an outline orb (53% of the radius) and a
  // little wider on a filled one, which has no core to stay inside.
  if (p.search) n.querySelector(".name").style.width = (px * (p.fill ? 1.4 : 0.98)) + "px";
  const what = n.querySelector(".what");
  what.style.display = px > 46 ? "" : "none";
  if (p.clock) what.style.fontSize = Math.max(7, Math.min(11, px * 0.075)) + "px";
}

function layout() { for (const p of PACKED) if (p.node) place(p); }

/* A new circle must not land on top of an existing one, and adding one must not
   move anything already on screen — the composition is muscle memory, and the
   whole reason positions are stored per-door is that a set change shouldn't
   reshuffle the poster. So we spiral outward from the middle in REAL pixels and
   take the first clear slot, instead of re-packing everything. */
function findFreeSpot(rNorm, skipId) {
  const { w, h, min } = fieldBox();
  if (!w || !h) return { x: .5, y: .5, r: rNorm };
  const taken = PACKED.filter(p => p.node && p.id !== skipId).map(p => {
    const c = posOf(p.id);
    return { x: c.x * w, y: c.y * h, r: radiusPx(c, min) };
  });
  const clearance = (x, y, rp) =>
    taken.reduce((m, t) => Math.min(m, Math.hypot(t.x - x, t.y - y) - t.r - rp), Infinity);

  // ⚠ THE POSTER IS PACKED TIGHT ON PURPOSE, so at full size a genuinely empty
  // slot usually does not exist — the first version's "no room, drop it in the
  // middle" fallback put a new circle 42px from the centre of Pressmark, the
  // largest door on the page. So: try smaller before giving up, and if nothing
  // is ever clear, take the roomiest spot found rather than the worst one. A
  // small circle you scroll bigger beats one buried under another.
  let best = null;
  for (const scale of [1, 0.72, 0.5, 0.34]) {
    const r = rNorm * scale, rp = radiusPx({ r }, min);
    for (let rad = 0; rad < Math.max(w, h); rad += Math.max(10, rp * 0.3)) {
      const steps = Math.max(16, Math.round(rad / 10));
      for (let s = 0; s < steps; s++) {
        const th = (s / steps) * Math.PI * 2 + rad * 0.61;
        const x = w / 2 + Math.cos(th) * rad, y = h / 2 + Math.sin(th) * rad;
        // Cropping at the edge is the sleeve look and stays allowed — but you
        // DRAG a circle off the edge on purpose. One that arrives half gone
        // reads as a bug, and it is the one you are about to go and type into.
        if (x < rp || x > w - rp || y < rp || y > h - rp) continue;
        const c = clearance(x, y, rp);
        if (c >= 8) return { x: x / w, y: y / h, r };
        if (!best || c > best.c) best = { c, x: x / w, y: y / h, r };
      }
    }
  }
  return best ? { x: best.x, y: best.y, r: best.r } : { x: .5, y: .5, r: rNorm };
}

/* Freeze the CURRENT composition into `custom` before the door set changes.
   Unmoved circles fall back to DEFAULTS, and DEFAULTS is re-derived from a
   fresh pack of whatever doors now exist — so without this, adding one circle
   re-lays out the whole poster. Measured on the shipped set: adding a single
   door moved 10 of 10 existing circles. Positions are muscle memory; storing
   them per-door only pays off if a set change is not a re-layout. */
function pinAll() {
  for (const p of PACKED) if (!custom[p.id]) custom[p.id] = { ...posOf(p.id) };
  saveLayout();
}

function medianRadius() {
  const rs = PACKED.filter(p => p.node).map(p => posOf(p.id).r).sort((a, b) => a - b);
  return rs.length ? rs[Math.floor(rs.length / 2)] : 0.09;
}

/* Drag to move, wheel to resize, PINCH to resize on a phone (no wheel there).
   A drag must NOT navigate, so the click is suppressed only when the pointer
   actually travelled — otherwise a plain click on a circle would stop opening
   the door, which is the page's whole job.

   Pinch: the first finger has to land ON the circle — that is what picks it.
   The second may land anywhere, because on a small circle two fingertips
   won't both fit inside it. While a circle is held, <html> carries .held,
   which turns off the browser's own pinch-zoom for the second finger;
   touch-action is read when a finger lands, so it has to be set by then.
   One circle at a time: GESTURE names the owner, and a finger landing on a
   second circle while one is held belongs to the first circle's pinch. */
let GESTURE = null;

function wire(p) {
  const n = p.node;
  let start = null, moved = false, pinch = null;
  const fingers = new Map();            // pointerId -> {x, y}

  const spread = () => {
    const [a, b] = [...fingers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };

  // ⚠ Listeners go on the WINDOW for the life of the drag, not on the orb with
  // setPointerCapture. Capture was silently dropped after the first move — the
  // orb received pointerdown and exactly one pointermove, so a 190px drag
  // travelled 14px. Window listeners cannot be stolen by the element moving
  // out from under the cursor.
  const onMove = e => {
    if (!start || !fingers.has(e.pointerId)) return;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch) {
      const r = Math.min(0.42, Math.max(0.03, pinch.r * spread() / pinch.d));
      custom[p.id] = { ...posOf(p.id), r };
      place(p);
      return;
    }
    if (e.pointerId !== start.id) return;
    const dx = e.clientX - start.px, dy = e.clientY - start.py;
    if (!moved && Math.hypot(dx, dy) < 4) return;
    moved = true;
    custom[p.id] = { ...posOf(p.id), x: start.x + dx / start.w, y: start.y + dy / start.h };
    place(p);
  };

  // A second finger, anywhere on the page, turns the hold into a pinch.
  const onSecond = e => {
    if (!start || fingers.has(e.pointerId) || fingers.size >= 2) return;
    e.preventDefault();
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const d = spread();
    if (d < 1) { fingers.delete(e.pointerId); return; }
    pinch = { d, r: posOf(p.id).r };
    moved = true;                       // a pinch must never navigate either
  };

  // Lifting EITHER finger ends the whole gesture — carrying on as a one-finger
  // drag from wherever the other finger happens to be would make the circle jump.
  const onUp = e => {
    if (!start || (e && !fingers.has(e.pointerId))) return;
    start = null; pinch = null; GESTURE = null;
    fingers.clear();
    n.classList.remove("dragging");
    document.documentElement.classList.remove("held");
    removeEventListener("pointerdown", onSecond);
    removeEventListener("pointermove", onMove);
    removeEventListener("pointerup", onUp);
    removeEventListener("pointercancel", onUp);
    if (moved) saveLayout();
  };

  n.addEventListener("pointerdown", e => {
    if (e.button !== 0) return;
    if (GESTURE) return;                // already held — onSecond takes this finger
    // The search box's own text is for typing into; the rings drag it.
    if (e.target.closest && e.target.closest("input")) return;
    e.preventDefault();                 // don't let the browser start a link drag
    const { w, h } = fieldBox();
    const c = posOf(p.id);
    start = { id: e.pointerId, px: e.clientX, py: e.clientY, x: c.x, y: c.y, w, h };
    moved = false; pinch = null;
    fingers.clear();
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    GESTURE = p;
    n.classList.add("dragging");
    document.documentElement.classList.add("held");
    // Added mid-dispatch, so this very event would still reach the window
    // listener as it bubbles — onSecond ignores it because the id is known.
    addEventListener("pointerdown", onSecond);
    addEventListener("pointermove", onMove);
    addEventListener("pointerup", onUp);
    addEventListener("pointercancel", onUp);
  });

  // A drag must never navigate; a plain click always must. A door with no link
  // yet must not navigate either — it would reload the page onto itself.
  n.addEventListener("click", e => {
    if (moved) { e.preventDefault(); moved = false; return; }
    if (!p.clock && !p.search && !p.url) e.preventDefault();
  });
  n.addEventListener("dragstart", e => e.preventDefault());

  n.addEventListener("wheel", e => {
    e.preventDefault();
    const c = posOf(p.id);
    const r = Math.min(0.42, Math.max(0.03, c.r * (e.deltaY < 0 ? 1.07 : 1 / 1.07)));
    custom[p.id] = { ...c, r };
    place(p);
    clearTimeout(wire._t); wire._t = setTimeout(saveLayout, 350);
  }, { passive: false });
}

/* Anything with neither a dragged position nor a packed default — today only
   the search circle — gets the first clear spot on the poster, a touch larger
   than the middle-sized door so the box is big enough to type into. Saved at
   once, so it lands in the same place on every new tab after. */
function placeUnplaced() {
  let changed = false;
  for (const p of PACKED) {
    if (!p.node || custom[p.id] || DEFAULTS[p.id]) continue;
    const others = PACKED.filter(x => x.node && x.id !== p.id).map(x => posOf(x.id).r).sort((a, b) => a - b);
    const med = others.length ? others[Math.floor(others.length / 2)] : 0.09;
    custom[p.id] = findFreeSpot(med * 1.1, p.id);
    changed = true;
  }
  if (changed) saveLayout();
}

function buildField() {
  const field = document.getElementById("field");
  field.textContent = "";
  /* ⚠ Search is never PACKED. The packer's output is the default home of every
     circle he has not dragged, so feeding it one more circle would move them.
     It is placed into the poster afterwards instead, in the first clear spot,
     and it goes on the END so the ring colours (picked by index) stay put. */
  const packed = pack(CONFIG.doors.filter(d => !d.search).map(d => ({ ...d, r: d.weight })));
  DEFAULTS = computeDefaults(packed);
  PACKED = packed.concat(CONFIG.doors.filter(d => d.search).map(d => ({ ...d, r: d.weight, x: 0, y: 0 })));
  for (const p of PACKED) {
    const plain = p.clock || p.search;
    const a = el(plain ? "div" : "a",
                 "orb" + (p.fill ? " filled" : "") + (p.clock ? " clockface" : "")
                       + (p.search ? " searchface" : "")
                       + (!plain && !p.url ? " blank" : ""));
    if (!plain) {
      a.href = p.url || "#"; a.title = p.what || p.name;
      if (p.url) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    }
    a.appendChild(el("i", "paint"));
    const wh = el("span", "what mono");
    if (p.search) {
      const form = el("form"); form.setAttribute("role", "search");
      const nm = el("input", "name");
      nm.type = "search"; nm.placeholder = p.name || "search";
      nm.autocomplete = "off"; nm.spellcheck = false; nm.enterKeyHint = "search";
      nm.setAttribute("aria-label", "Search the web");
      form.appendChild(nm);
      nm.addEventListener("input", () => place(p));
      form.addEventListener("submit", e => {
        e.preventDefault();
        const q = nm.value.trim();
        if (!q) return;
        const u = searchUrl(p, q);
        if (!u) return;
        // Like every door on the page: a new tab, and the poster stays put.
        window.open(u, "_blank", "noopener");
        nm.value = ""; nm.blur(); place(p);
      });
      wh.textContent = engineLabel(p);
      a.append(form, wh);
    } else {
      const nm = el("span", "name"); nm.textContent = p.name;
      wh.textContent = p.what;
      a.append(nm, wh);
    }
    field.appendChild(a);
    p.node = a;
    wire(p);
  }
  placeUnplaced();
  layout();
  repaint();
  tick();
}

function buildRail() {
  const out = document.getElementById("out");
  out.textContent = "";
  for (const o of CONFIG.rail) {
    const a = el("a", o.url ? "" : "blank");
    a.href = o.url || "#"; a.textContent = o.name; a.dataset.id = o.id;
    if (o.url) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    else a.addEventListener("click", e => e.preventDefault());
    out.appendChild(a);
  }
  // A rail with nothing in it should take up no room, not leave a stranded rule.
  document.getElementById("band").hidden = !CONFIG.rail.length;
}

function rebuild() { buildField(); buildRail(); }

/* Typing in the editor should show up on the poster as you type, but a full
   rebuild on every keystroke would tear down the node under your cursor. Text
   and links are patched in place; only structural changes rebuild. */
function refreshDoor(d) {
  const p = PACKED.find(x => x.id === d.id);
  if (p && p.node) {
    p.name = d.name; p.what = d.what; p.url = d.url; p.engine = d.engine;
    if (p.search) {
      p.node.querySelector(".name").placeholder = d.name || "search";
      p.node.querySelector(".what").textContent = engineLabel(d);
    } else if (!p.clock) {
      p.node.href = d.url || "#";
      p.node.title = d.what || d.name;
      p.node.classList.toggle("blank", !d.url);
      p.node.querySelector(".name").textContent = d.name;
      if (d.url) { p.node.target = "_blank"; p.node.rel = "noopener noreferrer"; }
      else { p.node.removeAttribute("target"); p.node.removeAttribute("rel"); }
    }
    if (!p.clock && !p.search) p.node.querySelector(".what").textContent = d.what;
    place(p);
  }
  for (const a of document.querySelectorAll("#out a")) {
    if (a.dataset.id !== d.id) continue;
    a.href = d.url || "#"; a.textContent = d.name; a.classList.toggle("blank", !d.url);
    if (d.url) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    else a.removeAttribute("target");
  }
}

/* ---------------------------------------------------------------------------
   THE EDITOR

   What it does NOT have is the point: no size field, no position field. The
   poster already is that editor — you drag and scroll the circle itself, which
   beats any pair of number boxes. So this drawer only handles identity and
   membership: what a door is called, where it goes, and which half of the page
   it lives in.
--------------------------------------------------------------------------- */

let OPEN_DOOR = null;

function hostOf(u) {
  try { return new URL(u, location.href).host.replace(/^www\./, ""); } catch (e) { return ""; }
}

/* A link typed without a scheme is a link, not a relative path — "github.com"
   in an address bar goes to github.com, and it should here too. */
function normUrl(v) {
  v = String(v || "").trim();
  if (!v) return "";
  if (/^[a-z][a-z0-9+.-]*:/i.test(v) || v[0] === "/" || v[0] === "#") return v;
  return "https://" + v;
}

function chip(label, onClick, opts) {
  const b = el("button", "chip" + (opts && opts.end ? " end" : ""));
  b.type = "button"; b.textContent = label;
  if (opts && opts.pressed !== undefined) b.setAttribute("aria-pressed", String(!!opts.pressed));
  if (opts && opts.disabled) b.disabled = true;
  if (onClick) b.addEventListener("click", onClick);
  return b;
}

/* Destructive buttons arm rather than confirm(). A modal for "start fresh" on a
   poster is a jarring piece of borrowed chrome; two clicks say the same thing
   and stay inside the page's own vocabulary. */
function arm(btn, action) {
  const label = btn.textContent;
  let hot = false, t = null;
  btn.addEventListener("click", () => {
    if (hot) { clearTimeout(t); hot = false; btn.textContent = label; action(); return; }
    hot = true; btn.textContent = "sure?";
    t = setTimeout(() => { hot = false; btn.textContent = label; }, 4000);
  });
}

function textField(labelText, value, oninput, onblur) {
  const frag = document.createDocumentFragment();
  const l = el("label"); l.textContent = labelText;
  const i = document.createElement("input");
  i.type = "text"; i.value = value || ""; i.spellcheck = false; i.autocomplete = "off";
  i.addEventListener("input", () => oninput(i.value));
  if (onblur) i.addEventListener("blur", () => { i.value = onblur(i.value); });
  frag.append(l, i);
  return frag;
}

function listOf(where) { return where === "rail" ? CONFIG.rail : CONFIG.doors; }

function commit(structural) {
  saveConfig();
  if (structural) { rebuild(); renderEditor(); }
}

function moveDoor(d, from, to) {
  pinAll();
  const src = listOf(from), dst = listOf(to);
  const i = src.indexOf(d);
  if (i < 0) return;
  src.splice(i, 1);
  dst.push(d);
  // Coming back to the field needs somewhere to land. An id that has been a
  // circle before keeps its old spot — go out to the rail and back and you
  // return to where you were, which is what anyone would expect.
  if (to === "doors" && !custom[d.id] && !DEFAULTS[d.id]) {
    custom[d.id] = findFreeSpot(medianRadius());
    saveLayout();
  }
  commit(true);
}

function nudge(d, where, dir) {
  const arr = listOf(where);
  const i = arr.indexOf(d), j = i + dir;
  if (i < 0 || j < 0 || j >= arr.length) return;
  arr.splice(j, 0, arr.splice(i, 1)[0]);
  commit(true);
}

function removeDoor(d, where) {
  pinAll();
  const arr = listOf(where);
  const i = arr.indexOf(d);
  if (i < 0) return;
  arr.splice(i, 1);
  // The position is deliberately KEPT. Delete a circle by accident, add it
  // back, and it lands where it was rather than somewhere random.
  if (OPEN_DOOR === d.id) OPEN_DOOR = null;
  commit(true);
}

function doorRow(d, where) {
  const wrap = el("div", "door" + (OPEN_DOOR === d.id ? " open" : ""));
  wrap.dataset.id = d.id;

  const head = el("button", "door-head"); head.type = "button";
  head.setAttribute("aria-expanded", String(OPEN_DOOR === d.id));
  const dot = el("i", "dot" + (d.fill ? " filled" : ""));
  const lab = el("span", "label");
  const sub = el("span", "sub");
  // The head sits directly above the fields that feed it, so a head reading
  // "seek" over a name box reading "finder" looks like the edit did not take.
  const head_sync = () => {
    lab.textContent = d.clock ? "clock" : (d.name || "untitled");
    sub.textContent = d.clock ? "the time" : d.search ? engineLabel(d) : (hostOf(d.url) || "no link yet");
  };
  head_sync();
  head.append(dot, lab, sub);
  head.addEventListener("click", () => {
    OPEN_DOOR = OPEN_DOOR === d.id ? null : d.id;
    renderEditor();
  });
  wrap.appendChild(head);

  const body = el("div", "door-body");

  if (d.clock) {
    const p = el("p", "hint mono");
    p.innerHTML = "a circle like any other &mdash; <b>drag</b> it, <b>scroll</b> it.<br>it has no link and no name to change.";
    body.appendChild(p);
    const row = el("div", "chips");
    row.append(chip("Remove", () => removeDoor(d, where), { end: true }));
    body.appendChild(row);
  } else if (d.search) {
    const p = el("p", "hint mono");
    p.innerHTML = "type in it and press <b>enter</b> &mdash; results open in a new tab.<br>" +
                  "<b>/</b> anywhere jumps to it. drag it by the rings.";
    body.appendChild(p);
    const lab = el("label"); lab.textContent = "Search with";
    body.appendChild(lab);
    const engines = el("div", "chips"); engines.style.marginTop = ".2rem";
    for (const [k, e] of Object.entries(ENGINES))
      engines.append(chip(e.label, () => { d.engine = k; commit(true); }, { pressed: d.engine === k }));
    engines.append(chip("Custom", () => { d.engine = "custom"; commit(true); }, { pressed: d.engine === "custom" }));
    body.appendChild(engines);
    if (d.engine === "custom") {
      const touch = () => { refreshDoor(d); head_sync(); saveSoon(); };
      body.appendChild(textField("Search link — %s is where the words go", d.url,
        v => { d.url = v; touch(); },
        v => { d.url = normUrl(v); refreshDoor(d); head_sync(); commit(false); return d.url; }));
      body.lastElementChild.placeholder = "https://duckduckgo.com/?q=%s";
    }
    body.appendChild(textField("Name", d.name, v => { d.name = v; refreshDoor(d); head_sync(); saveSoon(); }));
    const row = el("div", "chips");
    row.append(chip("Filled", () => { d.fill = !d.fill; commit(true); }, { pressed: d.fill }));
    row.append(chip("Remove", () => removeDoor(d, where), { end: true }));
    body.appendChild(row);
  } else {
    const touch = () => { refreshDoor(d); head_sync(); saveSoon(); };
    body.appendChild(textField("Name", d.name, v => { d.name = v; touch(); }));
    if (where === "doors")
      body.appendChild(textField("Subtitle", d.what, v => { d.what = v; touch(); }));
    body.appendChild(textField("Link", d.url,
      v => { d.url = v; touch(); },
      v => { d.url = normUrl(v); refreshDoor(d); head_sync(); commit(false); return d.url; }));

    const row = el("div", "chips");
    if (where === "doors") {
      row.append(chip("Filled", () => { d.fill = !d.fill; commit(true); }, { pressed: d.fill }));
      row.append(chip("To rail", () => moveDoor(d, "doors", "rail")));
    } else {
      const arr = CONFIG.rail, i = arr.indexOf(d);
      row.append(chip("↑", () => nudge(d, "rail", -1), { disabled: i <= 0 }));
      row.append(chip("↓", () => nudge(d, "rail", 1), { disabled: i < 0 || i >= arr.length - 1 }));
      row.append(chip("To circle", () => moveDoor(d, "rail", "doors")));
    }
    const del = chip("Delete", null, { end: true });
    arm(del, () => removeDoor(d, where));
    row.append(del);
    body.appendChild(row);
  }

  wrap.appendChild(body);
  return wrap;
}

let saveTimer = null;
function saveSoon() { clearTimeout(saveTimer); saveTimer = setTimeout(saveConfig, 300); }

function renderEditor() {
  const box = document.getElementById("doors-list");
  box.textContent = "";

  const h1 = el("h3"); h1.textContent = "Circles";
  box.appendChild(h1);
  if (!CONFIG.doors.length) box.appendChild(emptyNote("no circles — add one below"));
  for (const d of CONFIG.doors) box.appendChild(doorRow(d, "doors"));

  const h2 = el("h3"); h2.textContent = "Rail";
  box.appendChild(h2);
  if (!CONFIG.rail.length) box.appendChild(emptyNote("no rail links — the bar at the foot of the page"));
  for (const d of CONFIG.rail) box.appendChild(doorRow(d, "rail"));

  document.getElementById("add-clock").hidden = CONFIG.doors.some(d => d.clock);
  document.getElementById("add-search").hidden = CONFIG.doors.some(d => d.search);

  const open = box.querySelector(".door.open input");
  if (open && OPEN_DOOR === FOCUS_NEW) { open.focus(); open.select(); FOCUS_NEW = null; }
}

let FOCUS_NEW = null;

function emptyNote(text) {
  const p = el("p", "hint mono"); p.textContent = text; return p;
}

function addDoor(where) {
  pinAll();
  const d = where === "rail"
    ? { id: newId(), name: "new link", what: "", url: "", weight: 5.4, fill: false }
    : { id: newId(), name: "new", what: "", url: "", weight: 5.4, fill: false };
  listOf(where).push(d);
  if (where === "doors") { custom[d.id] = findFreeSpot(medianRadius()); saveLayout(); }
  OPEN_DOOR = d.id; FOCUS_NEW = d.id;
  commit(true);
}

function addClock() {
  if (CONFIG.doors.some(x => x.clock)) return;
  pinAll();
  const d = { id: "clock", clock: true, name: "clock", what: "", weight: 5.8, fill: false, url: "" };
  CONFIG.doors.unshift(d);
  if (!custom.clock) { custom.clock = findFreeSpot(medianRadius()); saveLayout(); }
  OPEN_DOOR = d.id;
  commit(true);
}

document.getElementById("add-circle").addEventListener("click", () => addDoor("doors"));
document.getElementById("add-rail").addEventListener("click", () => addDoor("rail"));
document.getElementById("add-clock").addEventListener("click", addClock);

function addSearch() {
  if (CONFIG.doors.some(x => x.search)) return;
  pinAll();
  const d = cleanDoor(SHIPPED.doors.find(x => x.search), 0);
  CONFIG.doors.push(d);
  OPEN_DOOR = d.id;
  commit(true);           // buildField finds it a spot
}
document.getElementById("add-search").addEventListener("click", addSearch);

document.getElementById("reset").addEventListener("click", () => {
  custom = {};
  try { localStorage.removeItem(LAYOUT_KEY); } catch (e) {}
  placeUnplaced();
  layout();
});

function replaceAll(cfg) {
  CONFIG = clone(cfg);
  custom = {};
  OPEN_DOOR = null;
  saveConfig(); saveLayout();
  rebuild(); renderEditor();
}

arm(document.getElementById("start-fresh"), () => { replaceAll(STARTER); markSeen(); });
arm(document.getElementById("restore-shipped"), () => replaceAll(SHIPPED));

/* ---------------------------------------------------------------------------
   CARRY IT SOMEWHERE

   Export bundles the composition WITH the doors. Splitting them in storage is
   right — they change on different rhythms — but a config that arrives on a new
   machine as ten circles in a default pile is not the poster you exported.
--------------------------------------------------------------------------- */

const io = document.getElementById("io");
const ioActions = document.getElementById("io-actions");
const ioMsg = document.getElementById("io-msg");

function msg(t) { ioMsg.textContent = t || ""; }

function showIo(value, note) {
  io.hidden = false; ioActions.hidden = false;
  io.value = value;
  msg(note);
  io.focus();
  if (value) io.select();
}

document.getElementById("do-export").addEventListener("click", () => {
  showIo(JSON.stringify({ dash: 1, doors: CONFIG.doors, rail: CONFIG.rail, layout: custom }, null, 2),
         "copy this — it is the whole page");
});

document.getElementById("do-import").addEventListener("click", () => {
  showIo("", "paste an exported config, then Apply");
});

document.getElementById("io-copy").addEventListener("click", async () => {
  io.select();
  try { await navigator.clipboard.writeText(io.value); msg("copied"); }
  catch (e) { msg("selected — press ctrl/cmd-c"); }
});

document.getElementById("io-hide").addEventListener("click", () => {
  io.hidden = true; ioActions.hidden = true; io.value = ""; msg("");
});

document.getElementById("io-apply").addEventListener("click", () => {
  let raw = null;
  try { raw = JSON.parse(io.value); } catch (e) { return msg("that is not valid json — nothing changed"); }
  const cfg = cleanDoors(raw);
  if (!cfg) return msg("no doors or rail in there — nothing changed");
  CONFIG = cfg;
  custom = cleanLayout(raw.layout);
  OPEN_DOOR = null;
  saveConfig(); saveLayout();
  rebuild(); renderEditor(); markSeen();
  msg("imported — " + CONFIG.doors.length + " circles, " + CONFIG.rail.length + " rail links");
});

/* ---------------------------------------------------------------------------
   CLOCK
--------------------------------------------------------------------------- */

function tick() {
  const orb = PACKED.find(p => p.clock);
  if (!orb || !orb.node) return;
  const now = new Date();
  orb.node.querySelector(".name").textContent =
    String(now.getHours()).padStart(2, "0") + ":" + String(now.getMinutes()).padStart(2, "0");
  orb.node.querySelector(".what").textContent =
    now.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}
setInterval(tick, 10000);

/* ---------------------------------------------------------------------------
   THEMES

   themes.json is btweakz's own base16 library, rendered by its dash exporter.
   Served from this box — no third-party fetch on a page that opens with every
   new tab, and base16's slots carry meaning, so one mapping is correct for all
   688 schemes instead of guessed per-scheme.
--------------------------------------------------------------------------- */

const ROLES = ["bg","surface","line","dim","mid","fg","soft","accent"];
const STORE = "dash.theme";
let THEMES = [];

function relLum(hex) {
  const h = hex.replace("#", "");
  const c = [0, 2, 4].map(i => parseInt(h.substr(i, 2), 16) / 255)
    .map(x => x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}

/* Kanagawa's own hues, so the page is a poster before themes.json lands rather
   than eight empty outlines. Remembered, not just applied, because adding or
   deleting a circle rebuilds the field and the new nodes need repainting in
   whatever scheme is already on screen. */
let HUES = ["#c34043","#ffa066","#c0a36e","#76946a","#6a9589","#7e9cd8","#957fb8","#d27e99"];
let HUE_BG = "#1f1f28";
// The head script already painted the ground from LAST; the orbs follow it.
const LAST = "dash.theme.last";
try {
  const c = JSON.parse(localStorage.getItem(LAST) || "null");
  if (c && c.hues && c.hues.length >= 4) { HUES = c.hues; HUE_BG = c.bg; }
} catch (e) {}

function repaint() { paintOrbs(HUES, HUE_BG); }

function paintOrbs(hues, bg) {
  if (!hues || hues.length < 4) return;
  HUES = hues;
  const core = bg || getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  HUE_BG = core;
  // Overprinting two inks DARKENS on paper and LIGHTENS on a lit screen, so the
  // blend has to follow the ground or the overlap reads as mud.
  document.documentElement.style.setProperty(
    "--overprint", relLum(core) > 0.5 ? "multiply" : "screen");

  PACKED.forEach((p, i) => {
    if (!p.node) return;
    // Step 3 is coprime with 8, so no two targets read as twins.
    const pick = n => hues[(i * 3 + n) % hues.length];
    const paint = p.node.querySelector(".paint");
    paint.style.background = p.fill
      ? `radial-gradient(circle at 50% 50%,` +
        ` ${pick(0)} 0 38%, ${pick(1)} 38% 58%,` +
        ` ${pick(2)} 58% 79%, ${pick(3)} 79% 100%)`
      : `radial-gradient(circle at 50% 50%,` +
        ` ${core} 0 53%, ${pick(0)} 53% 65%,` +
        ` ${pick(1)} 65% 76%, ${pick(2)} 76% 87%, ${pick(3)} 87% 100%)`;
  });
}

function applyTheme(t, following) {
  const r = document.documentElement.style;
  for (const k of ROLES) if (t[k]) r.setProperty("--" + k, t[k]);
  paintOrbs(t.hues, t.bg);
  const now = document.getElementById("theme-now"); if (now) now.textContent = t.name;
  for (const b of document.querySelectorAll(".theme-row"))
    b.setAttribute("aria-current", String(b.dataset.slug === t.slug));
  // Following the box is the ABSENCE of a pin, not a pin of its own — so a
  // later `btweakz apply` keeps moving the page.
  try {
    if (following) localStorage.removeItem(STORE);
    else localStorage.setItem(STORE, t.slug);
  } catch (e) {}
  // What was last SHOWN, pinned or followed, so the next tab opens in it.
  try {
    const c = { hues: t.hues,
      overprint: document.documentElement.style.getPropertyValue("--overprint") };
    for (const k of ROLES) if (t[k]) c[k] = t[k];
    localStorage.setItem(LAST, JSON.stringify(c));
  } catch (e) {}
  const f = document.getElementById("follow-row");
  if (f) f.setAttribute("aria-current", String(!!following));
}

/* THIS computer's theme, built from the colours Btweakz's "Sites built for Btweakz" userscript
   put on <html> (--btz-base00..0F, --btz-accent, data-btz-name). Since 2026-12-15 Dash wears
   them directly, so a theme the server's themes.json has never seen (made or edited on that
   computer) is followed too. Same mapping as btweakz's dash exporter. */
let BOX_ACTIVE = null;

function pickAccent(c) {
  const contrast = (a, b) => { const x = relLum(a), y = relLum(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  if (contrast(c.base0D, c.base00) >= 3) return c.base0D;
  return ["base0D","base08","base09","base0A","base0B","base0C","base0E"]
    .map(k => c[k]).sort((a, b) => contrast(b, c.base00) - contrast(a, c.base00))[0];
}

function fromThisComputer() {
  const root = document.documentElement, c = {};
  for (const d of "0123456789ABCDEF") {
    const v = root.style.getPropertyValue("--btz-base0" + d).trim();
    if (!/^#[0-9a-fA-F]{6}$/.test(v)) return null;   // no userscript (a phone, a friend): nothing to follow
    c["base0" + d] = v.toLowerCase();
  }
  const accent = root.style.getPropertyValue("--btz-accent").trim();
  return {
    slug: root.dataset.btzScheme || "this-computer",
    name: root.dataset.btzName || "This computer",
    bg: c.base00, surface: c.base01, line: c.base02, dim: c.base03, mid: c.base04,
    fg: c.base05, soft: c.base06,
    accent: /^#[0-9a-fA-F]{6}$/.test(accent) ? accent : pickAccent(c),
    hues: ["base08","base09","base0A","base0B","base0C","base0D","base0E","base0F"].map(k => c[k]),
  };
}

function renderThemes(list, active) {
  if (active !== undefined) BOX_ACTIVE = active;
  const box = document.getElementById("theme-list");
  box.textContent = "";
  const current = (() => { try { return localStorage.getItem(STORE); } catch (e) { return null; } })();

  if (BOX_ACTIVE) {
    const t = BOX_ACTIVE;
    {
      const b = el("button", "theme-row");
      b.type = "button"; b.id = "follow-row";
      b.setAttribute("aria-current", String(!current));
      const sw = el("span", "swatch");
      for (const k of ["bg", "fg", "accent"]) {
        const i = document.createElement("i"); i.style.background = t[k]; sw.appendChild(i);
      }
      const label = document.createElement("span");
      // A copy downloaded from the gallery carries one theme baked in, with no Btweakz to follow.
      label.textContent = (document.documentElement.dataset.btzBaked ? "The theme it came in — " :
                           "Follow this computer — ") + t.name;
      b.append(sw, label);
      b.addEventListener("click", () => applyTheme(t, true));
      box.appendChild(b);
    }
  }
  for (const t of list) {
    const b = el("button", "theme-row");
    b.type = "button";
    b.dataset.slug = t.slug;
    b.setAttribute("aria-current", String(t.slug === current));
    const sw = el("span", "swatch");
    for (const k of ["bg","fg","accent"]) {
      const i = document.createElement("i");
      i.style.background = t[k];
      sw.appendChild(i);
    }
    const label = document.createElement("span");
    label.textContent = t.name;
    b.append(sw, label);
    b.addEventListener("click", () => applyTheme(t));
    box.appendChild(b);
  }
}

/* A copy downloaded from the gallery has no Btweakz to rebuild its list, so it asks the gallery
   for the current one (palette.js's themes_url) each time the palette opens, at most once a
   minute, and keeps the last good answer for next time and for offline. Every colour is checked
   to be #rrggbb before it's kept: it all ends up in style properties. */
const REMOTE = (typeof BTWEAKZ_PALETTE !== "undefined" && BTWEAKZ_PALETTE && BTWEAKZ_PALETTE.themes_url) || null;
const REMOTE_KEY = "dash.themes.remote";
const HEX = /^#[0-9a-f]{6}$/i;
let remoteAt = 0;

function cleanRemote(list) {
  if (!Array.isArray(list)) return null;
  const out = list.filter(t => t && typeof t.slug === "string" && typeof t.name === "string"
    && ["bg", "surface", "line", "dim", "mid", "fg", "soft", "accent"].every(k => HEX.test(t[k] || ""))
    && Array.isArray(t.hues) && t.hues.every(h => HEX.test(h)))
    .map(t => ({ slug: t.slug.slice(0, 80), name: t.name.slice(0, 80), bg: t.bg, surface: t.surface, line: t.line,
                 dim: t.dim, mid: t.mid, fg: t.fg, soft: t.soft, accent: t.accent, hues: t.hues.slice(0, 8) }));
  return out.length ? out : null;
}

function showCount() {
  const search = document.getElementById("theme-search");
  if (search) search.placeholder = "search " + THEMES.length + (THEMES.length === 1 ? " scheme…" : " schemes…");
}

async function refreshRemote() {
  if (!REMOTE || Date.now() - remoteAt < 60000) return;
  remoteAt = Date.now();
  try {
    const res = await fetch(REMOTE, { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    const list = cleanRemote((await res.json()).themes);
    if (!list) return;
    try { localStorage.setItem(REMOTE_KEY, JSON.stringify(list)); } catch (e) {}
    THEMES = list;
    showCount();
    const q = (document.getElementById("theme-search").value || "").trim().toLowerCase();
    renderThemes(q ? THEMES.filter(t => t.name.toLowerCase().includes(q)) : THEMES);
  } catch (e) {
    console.warn("the gallery's theme list is unavailable; keeping the last one", e);
  }
}

async function loadThemes() {
  // This computer's colours are on the page before anything loads: follow them even if the
  // list never arrives.
  const here = fromThisComputer();
  let want0 = null;
  try { want0 = localStorage.getItem(STORE); } catch (e) {}
  if (here && !want0) applyTheme(here, true);
  try {
    if (typeof BTZ_THEMES !== "undefined") {   // Firefox opens this as a file, where fetch isn't allowed
      THEMES = BTZ_THEMES.themes || [];
    } else {
      const res = await fetch("themes.json", { cache:"no-cache" });
      if (!res.ok) throw new Error(res.status);
      THEMES = (await res.json()).themes || [];
    }
    if (REMOTE) {   // the last list the gallery gave, if newer than the one it was downloaded with
      try { THEMES = cleanRemote(JSON.parse(localStorage.getItem(REMOTE_KEY) || "null")) || THEMES; } catch (e) {}
    }
    showCount();
  } catch (e) {
    // A homepage with no palette list is still a working homepage — the
    // inlined Kanagawa above already rendered. Fail quiet, not blank.
    console.warn("themes.json unavailable; keeping the built-in palette", e);
    return;
  }
  // THIS computer's Btweakz theme, from its userscript (see btweakz's
  // docs/websites.md), not the server's. Since 2026-12-14 each computer follows
  // its own desktop; without the userscript (a phone, a friend) there is nothing
  // to follow and the page keeps its pin, or Kanagawa.
  const slug = document.documentElement.dataset.btzScheme || null;
  const active = here || THEMES.find(x => x.slug === slug) || null;

  renderThemes(THEMES, active);

  let want = null;
  try { want = localStorage.getItem(STORE); } catch (e) {}
  const pinned = THEMES.find(x => x.slug === want);
  if (pinned) return applyTheme(pinned, false);
  if (active) return applyTheme(active, true);
  const t = THEMES.find(x => x.slug === "kanagawa");
  if (t) applyTheme(t, true);
}

document.getElementById("theme-search").addEventListener("input", e => {
  const q = e.target.value.trim().toLowerCase();
  renderThemes(q ? THEMES.filter(t => t.name.toLowerCase().includes(q)) : THEMES);
});

/* ---------------------------------------------------------------------------
   THE DRAWER
--------------------------------------------------------------------------- */

const drawer = document.getElementById("drawer");
const scrim  = document.getElementById("scrim");
const TABS = ["doors", "palette", "setup"];
let TAB = "palette";

function setTab(name, focus) {
  TAB = name;
  for (const t of TABS) {
    document.getElementById("tab-" + t).setAttribute("aria-selected", String(t === name));
    document.getElementById("panel-" + t).classList.toggle("on", t === name);
  }
  if (name === "doors") { markSeen(); renderEditor(); }
  if (name === "palette") refreshRemote();
  if (focus !== false) {
    if (name === "palette") document.getElementById("theme-search").focus();
    else document.getElementById("tab-" + name).focus();
  }
}
for (const t of TABS)
  document.getElementById("tab-" + t).addEventListener("click", () => setTab(t));

function setDrawer(open, tab) {
  drawer.classList.toggle("open", open);
  scrim.classList.toggle("on", open);
  // Closing must hand the keyboard back to the page — focus left in a hidden
  // drawer field swallowed every shortcut (/ t d) until you clicked somewhere.
  if (!open) { if (drawer.contains(document.activeElement)) document.activeElement.blur(); return; }
  setTab(tab || TAB);
}
document.getElementById("cog").addEventListener("click", () => setDrawer(true));
document.getElementById("drawer-close").addEventListener("click", () => setDrawer(false));
scrim.addEventListener("click", () => setDrawer(false));
document.addEventListener("keydown", e => {
  if (e.key === "Escape") {
    const a = document.activeElement;
    if (a && a.closest && a.closest(".searchface")) {
      a.value = ""; a.blur();
      const p = PACKED.find(x => x.search); if (p) place(p);
      return;
    }
    setDrawer(false); return;
  }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
  // "t" anywhere but a field opens the palette; "d" opens the doors.
  if (e.key === "t") { e.preventDefault(); setDrawer(true, "palette"); }
  if (e.key === "d") { e.preventDefault(); setDrawer(true, "doors"); }
  if (e.key === "/" && !drawer.classList.contains("open")) {
    const s = document.querySelector(".searchface input");
    if (s) { e.preventDefault(); s.focus(); }
  }
});

/* ---------------------------------------------------------------------------
   FIRST RUN

   The page is meant to be handed to people now, so it says so — once, quietly,
   and only to a browser that has never touched the settings. Brent sees it a
   single time and dismisses it forever.
--------------------------------------------------------------------------- */

function markSeen() { try { localStorage.setItem(SEEN_KEY, "1"); } catch (e) {} }

(function hello() {
  let skip = false;
  try { skip = !!(localStorage.getItem(SEEN_KEY) || localStorage.getItem(DOORS_KEY)); } catch (e) { skip = true; }
  if (skip) return;

  const box = el("div", "hello");
  const text = el("div");
  text.innerHTML = "these are somebody else&rsquo;s links. <b>make them yours</b> &mdash; " +
                   "everything you change stays in this browser. ";
  const go = el("button", "go"); go.type = "button"; go.textContent = "set it up";
  text.appendChild(go);
  const x = el("button", "x"); x.type = "button"; x.textContent = "×";
  x.setAttribute("aria-label", "Dismiss");
  box.append(text, x);
  document.body.appendChild(box);

  const close = () => { markSeen(); box.classList.remove("on"); setTimeout(() => box.remove(), 600); };
  go.addEventListener("click", () => { close(); setDrawer(true, "doors"); });
  x.addEventListener("click", close);

  // Late enough that the poster lands first — the circles are the greeting, the
  // note is the footnote.
  setTimeout(() => box.classList.add("on"), 1400);
})();

/* ---------------------------------------------------------------------------
   GO
--------------------------------------------------------------------------- */

rebuild();

/* ⚠ A WINDOW RESIZE IS NOT THE ONLY THING THAT RESIZES THE FIELD, and until
   2026-08-20 it was the only thing we listened for. The field is `flex:1`
   between the header padding and the rail, so its height also moves when the
   rail wraps to another line — and, measured, when the webfonts finally land:
   the poster was first laid out against an 846px field that settled to 823px,
   so every circle rendered ~2.8% larger than its own stored radius and simply
   stayed that way, because nothing ever re-placed it. Invisible on its own; it
   surfaced the moment the editor made a second layout pass possible, as every
   circle "jumping" when one was added. Watch the box itself. */
const fieldEl = document.getElementById("field");
if (window.ResizeObserver) new ResizeObserver(() => layout()).observe(fieldEl);
else addEventListener("resize", layout);

loadThemes().finally(() => requestAnimationFrame(() =>
  document.documentElement.classList.remove("first")));
