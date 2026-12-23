/* Explains whatever phrase the pointer rests on, from the glossary in `data` (see __init__.py).
 *
 * It reads the page and never edits it: phrases are found by their place on the screen, underlines use the CSS
 * Custom Highlight API, and the only things added are one card and one style sheet. It works in the web app, where
 * Streamlit owns the page, and in the stand-alone HTML pages. Returns a function that removes it again.
 */
function efrontierHover(data, host) {
  "use strict";
  if (window.__efrontierHover) window.__efrontierHover();
  const doc = document, REST = 420, LEAVE = 260, ROW = 2.1875;
  const labels = new Map(Object.entries(data.labels)), terms = new Map(Object.entries(data.terms)), quiet = new Set(data.quiet);
  const pages = new Map(Object.entries(data.pages).map(([p, m]) => [p, new Map(Object.entries(m))]));
  const patterns = data.patterns.map(([rx, key, page]) => [new RegExp(rx), key, page]);
  const escaped = [...terms.keys()].sort((a, b) => b.length - a.length).map(t => t.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&"));
  const termRx = new RegExp(data.edges[0] + "(" + (escaped.join("|") || "(?!)") + ")" + data.edges[1], "giu");

  // ------------------------------------------------------------------ looking phrases up
  const MARKS = /[\u200e\u200f\u2066-\u2069]/g, WESTERN = Object.fromEntries([..."۰۱۲۳۴۵۶۷۸۹٫٬٪"].map((c, i) => [c, "0123456789.,%"[i]]));
  const page = () => { if (data.page) return data.page; const p = location.pathname.split("/").filter(Boolean).pop() || ""; return p && p !== "+" ? p : "frontier"; };
  const norm = t => {
    const s = t.replace(MARKS, "").replace(/[۰-۹٫٬٪]/g, c => WESTERN[c]).replace(/\s+/g, " ").trim();
    return (s.replace(/^[\s■▶❚●○:.：。]+|[\s:.：。]+$/g, "") || s).toLowerCase();
  };
  const known = (p, here) => {
    const exact = (pages.get(here) && pages.get(here).get(p)) || labels.get(p);
    if (exact) return exact;
    const hit = patterns.find(([rx, , pg]) => pg && pg === here && rx.test(p)) || patterns.find(([rx, , pg]) => !pg && rx.test(p));
    return hit ? hit[1] : null;
  };
  const lookup = (text, here = page()) => {
    const p = norm(text);
    if (!p || p.length > 180) return null;
    return known(p, here) || known(p.replace(/ \([^()]*\)$|（[^（）]*）$/, ""), here) || known(p.replace(/ [-+−]?[\d.,]+ ?%?$/, ""), here) || known(p.split(/ [=≈] /)[0], here);
  };
  const termsIn = text => [...text.matchAll(termRx)].map(m => [m.index, m[0], terms.get(m[1].toLowerCase()), quiet.has(m[1].toLowerCase())]);

  // ------------------------------------------------------------------ what is under the pointer
  const NATIVE = ".stTooltipHoverTarget, [data-testid=stTooltipIcon], .stTooltipContent, [data-testid=stTooltipContent]";
  const ICON = "[data-testid=stIconMaterial], svg, script, style, input, textarea, .modebar";
  const has = (r, x, y, d = 0) => x >= r.left - d && x <= r.right + d && y >= r.top - d && y <= r.bottom + d;
  const textNodes = el => {
    const walk = doc.createTreeWalker(el, NodeFilter.SHOW_TEXT, { acceptNode: n =>
      n.parentElement && n.parentElement.closest(ICON) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    const out = [];
    while (walk.nextNode()) out.push(walk.currentNode);
    return out;
  };
  const rectAt = (nodes, x, y) => {
    for (const n of nodes) {
      const r = doc.createRange();
      r.selectNodeContents(n);
      for (const b of r.getClientRects()) if (has(b, x, y, 3)) return r.getBoundingClientRect();
    }
    return null;
  };
  const CONTROL = "button, [role=tab], [role=option], [role=radiogroup] label, [data-testid=stPageLink] a, [data-testid=stTopNavLink], [data-testid=stTopNavDropdownLink]";
  const LIST = "[role=option], [role=listbox], [role=menu], [data-testid=stTopNavDropdown], [data-testid=stTopNavPopover]";
  // The card stands above a phrase, so that the control below its label stays free, and beside headings and the entries
  // of a list. It stands beside a control as well, unless another one is next to it in the same row, such as a tab.
  function sideOf(el) {
    if (el.closest("h1, h2, h3, h4, " + LIST)) return "right";
    const control = el.closest(CONTROL);
    if (!control) return "above";
    const r = control.getBoundingClientRect(), y = (r.top + r.bottom) / 2;
    const taken = x => { const e = doc.elementFromPoint(x, y), c = e && e.closest(CONTROL); return c && c !== control; };
    return [12, 40, 90, 150].some(d => taken(r.right + d) || taken(r.left - d)) ? "above" : "right";
  }

  function inChart(plot, x, y) {
    let best = null;
    for (const t of plot.querySelectorAll("svg text")) {
      const r = t.getBoundingClientRect();
      if (!r.width || !has(r, x, y, 3)) continue;
      const spans = [...t.querySelectorAll("tspan")].filter(s => !s.querySelector("tspan")).map(s => s.textContent);
      const text = spans.length ? spans.join(" ") : t.textContent;
      const found = termsIn(text)[0];
      const key = lookup(text) || lookup(t.textContent) || (found && found[2]);
      if (key && (!best || r.width * r.height < best.rect.width * best.rect.height)) best = { key, rect: r, side: "above" };
    }
    if (best) { const box = plot.getBoundingClientRect(); if (best.rect.top > box.top + 0.75 * box.height) best.side = "below"; }
    return best;
  }

  // Streamlit paints its tables on a canvas, below a layer that scrolls. The text of the rows on screen stands in a
  // hidden table inside the canvas.
  const tableUnder = el => {
    if (el.tagName === "CANVAS") return el.querySelector("table") && el;
    const grid = el.closest(".dvn-scroller") && el.closest("[data-testid=stDataFrame]");
    return grid ? [...grid.querySelectorAll("canvas")].find(c => c.querySelector("table")) : null;
  };
  const pen = doc.createElement("canvas").getContext("2d");
  function inTable(canvas, x, y) {  // the row name under the pointer, its place computed from the row height
    const table = canvas.querySelector("table"), box = canvas.getBoundingClientRect();
    const row = ROW * parseFloat(getComputedStyle(doc.documentElement).fontSize || "16");
    const scroller = canvas.closest("[data-testid=stDataFrame]")?.querySelector(".dvn-scroller");
    const at = Math.floor((y - box.top - row + (scroller ? scroller.scrollTop : 0)) / row);
    if (y - box.top < row || at < 0) return null;
    const line = table.querySelector(`tbody tr[aria-rowindex="${at + 2}"]`);
    const cell = line && line.querySelector("td");
    if (!cell) return null;
    pen.font = `14px ${getComputedStyle(canvas).fontFamily || "sans-serif"}`;
    const text = cell.textContent.trim(), key = lookup(text);
    if (!key || x > box.left + 14 + pen.measureText(text).width) return null;
    const top = y - ((y - box.top - row + (scroller ? scroller.scrollTop : 0)) % row);
    return { key, rect: { left: box.left, right: box.left + 14 + pen.measureText(text).width, top, bottom: top + row }, side: "right" };
  }

  function phraseAt(x, y) {
    const el = doc.elementFromPoint(x, y);
    if (!el || card.contains(el) || el.closest(NATIVE)) return null;
    if (el.matches("input[role=combobox]") && el !== doc.activeElement) {  // the chosen value of a drop-down list
      const key = lookup(el.value);
      return key && { key, rect: el.getBoundingClientRect(), side: "above" };
    }
    if (el.closest("input, textarea, select, [contenteditable=true]")) return null;
    const plot = el.closest(".js-plotly-plot");
    if (plot) return inChart(plot, x, y);
    const canvas = tableUnder(el);
    if (canvas) return inTable(canvas, x, y);
    if (el.closest("[aria-haspopup][aria-expanded=true]")) return null;  // its menu is open, and a card would cover it
    const head = el.closest("[data-entry]");  // the heading of a table that says itself which entry explains it
    if (head) {
      const rect = data.entries[head.dataset.entry] && rectAt(textNodes(head), x, y);
      return rect && { key: head.dataset.entry, rect, side: "above", note: head.dataset.note };
    }
    const control = el.closest(CONTROL);  // answers as a whole, with its icon and its edges
    const whole = control && lookup(textNodes(control).map(n => n.textContent).join(" "));
    if (whole) return { key: whole, rect: control.getBoundingClientRect(), side: sideOf(control) };
    // a whole phrase: the smallest element around the pointer whose text has an entry of its own
    for (let e = el, i = 0; e && e !== doc.body && i < 6; e = e.parentElement, i++) {
      const nodes = textNodes(e), text = nodes.map(n => n.textContent).join(" ");
      if (text.length > 220) break;
      const key = lookup(text) || lookup(nodes.map(n => n.textContent).join(""));
      if (key) { const rect = rectAt(nodes, x, y); if (rect) return { key, rect, side: sideOf(e) }; break; }
    }
    // a term inside a sentence
    const c = doc.caretPositionFromPoint ? doc.caretPositionFromPoint(x, y) : doc.caretRangeFromPoint && doc.caretRangeFromPoint(x, y);
    const node = c && (c.offsetNode || c.startContainer), offset = c && (c.offset ?? c.startOffset);
    if (!node || node.nodeType !== 3 || node.parentElement.closest(ICON)) return null;
    for (const [from, word, key] of termsIn(node.textContent)) {
      if (offset < from || offset > from + word.length) continue;
      const r = doc.createRange();
      r.setStart(node, from);
      r.setEnd(node, from + word.length);
      for (const b of r.getClientRects()) if (has(b, x, y, 2)) return { key, rect: b, side: "above" };
    }
    return null;
  }

  // ------------------------------------------------------------------ the card
  const style = doc.createElement("style");
  style.textContent = `
    .efrontier-card { position: fixed; z-index: 2147483000; box-sizing: border-box; width: min(29rem, calc(100vw - 16px));
      max-height: min(23rem, calc(100vh - 16px)); overflow: auto; padding: .75rem .95rem .8rem; border-radius: .6rem;
      border: 1px solid var(--l); background: var(--b); color: var(--i); box-shadow: 0 6px 24px rgb(0 0 0 / .18);
      font: 400 .875rem/1.5 "Source Sans", "Source Sans Pro", ${data.font || "system-ui, sans-serif"}; text-align: start; }
    .efrontier-card[hidden] { display: none; }
    .efrontier-card p { margin: .45rem 0 0; font-size: inherit; line-height: inherit; color: inherit; max-width: none; }
    .efrontier-card .efrontier-title { font-weight: 650; }
    :root:not([lang|=en]) .efrontier-card em { font-style: normal; font-weight: 600; }
    :root:not([lang|=en]) .efrontier-card .efrontier-note em { font-weight: inherit; opacity: .8; }
    .efrontier-card a { color: var(--a); text-decoration: underline; }
    .efrontier-card code { font-size: .92em; background: none; color: inherit; padding: 0; direction: ltr; unicode-bidi: isolate; }
    @media (prefers-reduced-motion: no-preference) { .efrontier-card { animation: efrontier-in .12s ease-out; } }
    @keyframes efrontier-in { from { opacity: 0; } }
    ::highlight(efrontier-term) { text-decoration: underline dotted 1px; }
    [data-testid=stDataFrameTooltipContent] { visibility: hidden !important; }
    .stTooltipContent { max-width: min(42rem, calc(100vw - 32px)) !important; }`;  // too wide on phones before Streamlit 1.68
  doc.head.append(style);
  const card = doc.createElement("div");
  card.className = "efrontier-card";
  card.setAttribute("role", "tooltip");
  card.dir = data.rtl ? "rtl" : "ltr";
  card.hidden = true;
  doc.body.append(card);

  const LIGHT = { b: "#ffffff", i: "#25282e", l: "#d5d8de", a: "#1558b0" }, DARK = { b: "#24262d", i: "#f0f1f3", l: "#4a4e59", a: "#8fbcff" };
  function isDark() {
    for (const el of [doc.querySelector(".stApp"), doc.body, doc.documentElement]) {
      const c = el && getComputedStyle(el).backgroundColor.match(/[\d.]+/g);
      if (c && (c.length < 4 || +c[3] > 0)) return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] < 128;
    }
    return false;
  }
  let open = null, rest = 0, leave = 0, px = -1, py = -1, busy = false, touch = false;
  let used = null;  // the place of a phrase that was just clicked: no card for it until the pointer has left it
  function show(found, nodes) {
    clearTimeout(leave);
    leave = 0;
    if (open && open.key === found.key && !nodes && Math.abs(open.rect.top - found.rect.top) < 2) return;
    if (nodes) card.replaceChildren(...nodes);
    else {
      const [title, html, sources] = data.entries[found.key];
      card.innerHTML = `<div class="efrontier-title"></div>${html}` + (sources.length ? '<p class="efrontier-sources"></p>' : "");
      card.firstChild.textContent = title;
      if (found.note) card.firstChild.after(Object.assign(doc.createElement("p"), { className: "efrontier-note", innerHTML: "<em></em>" }));
      if (found.note) card.children[1].firstChild.textContent = found.note;
      sources.forEach(([text, url], i) => {
        const a = Object.assign(doc.createElement("a"), { textContent: text, href: url, target: "_blank", rel: "noopener" });
        card.lastChild.append(...(i ? [" · ", a] : [a]));
      });
    }
    for (const [k, v] of Object.entries(isDark() ? DARK : LIGHT)) card.style.setProperty("--" + k, v);
    card.hidden = false;
    card.scrollTop = 0;
    card.style.left = card.style.top = "0px";
    const c = card.getBoundingClientRect(), r = found.rect, W = doc.documentElement.clientWidth, H = window.innerHeight;
    const after = r.right + 10, before = r.left - 10 - c.width;  // beside: on the side where a line of text ends
    const right = data.rtl ? (before >= 8 ? before : after + c.width <= W - 8 ? after : -1) : after + c.width <= W - 8 ? after : before;
    const above = r.top - 6 - c.height, below = r.bottom + 6, fits = y => y >= 8 && y + c.height <= H - 8;
    let x = data.rtl ? r.right - c.width : r.left, y = r.top > H - r.bottom ? above : below;  // where there is more room, if it fits nowhere
    if (found.side === "right" && right >= 8) { x = right; y = r.top - 6; }
    else for (const place of found.side === "below" ? [above, below] : [below, above]) if (fits(place)) y = place;
    card.style.left = Math.max(8, Math.min(x, W - 8 - c.width)) + "px";
    card.style.top = Math.max(8, Math.min(y, H - 8 - c.height)) + "px";
    open = found;
  }
  function close() {  // leaves a card that is about to open for the next phrase alone
    clearTimeout(leave);
    leave = 0;
    open = null;
    card.hidden = true;
  }
  function hide() {
    clearTimeout(rest);
    close();
  }
  const near = () => open && (has(card.getBoundingClientRect(), px, py, 11) || has(open.rect, px, py, 5));
  function settle() {
    if (busy || used || (open && has(card.getBoundingClientRect(), px, py, 2))) return;
    const tip = doc.querySelector("[data-testid=stDataFrameTooltipContent]"), el = doc.elementFromPoint(px, py);
    if (tip && el && tableUnder(el)) return adopt(tip, tableUnder(el));
    const found = phraseAt(px, py);
    if (found) show(found);
  }
  // A table header's own tooltip closes before the pointer can reach its link, so the card shows its text instead.
  function adopt(tip, canvas) {
    if (px < 0) return;
    const el = doc.elementFromPoint(px, py);
    canvas = canvas || (el && tableUnder(el));
    if (!canvas) return;
    const box = canvas.getBoundingClientRect(), body = tip.querySelector("[data-testid=stMarkdownContainer]") || tip;
    const row = ROW * parseFloat(getComputedStyle(doc.documentElement).fontSize || "16");
    show({ key: "header " + body.textContent.slice(0, 60), side: "above",
           rect: { left: Math.max(box.left, px - 70), right: Math.min(box.right, px + 70), top: box.top, bottom: box.top + row } },
         [...body.childNodes].map(n => n.cloneNode(true)));
  }

  // ------------------------------------------------------------------ events
  const on = [];
  const listen = (target, type, fn, opt) => { target.addEventListener(type, fn, opt); on.push(() => target.removeEventListener(type, fn, opt)); };
  listen(doc, "pointermove", e => {
    touch = e.pointerType === "touch";
    if (touch) return;
    [px, py] = [e.clientX, e.clientY];
    if (used && !has(used, px, py, 2)) used = null;
    clearTimeout(rest);
    if (open) {
      if (near()) { clearTimeout(leave); leave = 0; }
      else if (!leave) leave = setTimeout(() => { leave = 0; if (!near()) close(); }, LEAVE);
    }
    if (!busy) rest = setTimeout(settle, REST);
  }, { passive: true, capture: true });
  listen(doc, "pointerdown", e => {
    touch = e.pointerType === "touch";
    if (card.contains(e.target)) return;
    const found = touch ? null : phraseAt(e.clientX, e.clientY);
    used = found && found.rect;
    busy = !touch;
    hide();
  }, true);
  listen(doc, "pointerup", () => { busy = false; }, true);
  listen(doc, "pointercancel", () => { busy = false; }, true);
  listen(doc, "click", e => {  // a tap on plain text explains it; a tap on a control still works the control
    if (!touch || card.contains(e.target)) return;
    if (e.target.closest && e.target.closest("a, button, input, label, select, textarea, summary, [role=tab], [role=option], [role=button]")) return;
    const found = phraseAt(e.clientX, e.clientY);
    if (found) show(found); else hide();
  });
  listen(doc, "keydown", e => { if (!["Shift", "Control", "Alt", "Meta"].includes(e.key)) hide(); }, true);
  listen(doc, "scroll", e => { if (!card.contains(e.target)) hide(); }, true);
  listen(doc.documentElement, "pointerleave", () => { if (open && !leave) leave = setTimeout(hide, LEAVE); });

  // ------------------------------------------------------------------ dotted underlines in running text
  const PROSE = "[data-testid=stMarkdownContainer] p, [data-testid=stMarkdownContainer] li, [data-testid=stCaptionContainer] p, main p, main li, footer";
  const NOT = "[data-testid=stWidgetLabel], [data-testid=stMetric], button, label, summary, a, h1, h2, h3, code, .katex, [role=tab], [role=option], .efrontier-card, " + NATIVE;
  function underline() {
    if (!window.CSS || !CSS.highlights || !window.Highlight) return;
    const ranges = [];
    for (const block of doc.querySelectorAll(PROSE)) {
      if (block.closest(NOT) || !block.offsetParent) continue;
      const seen = new Set();
      for (const n of textNodes(block)) {
        if (n.parentElement.closest(NOT)) continue;
        for (const [from, word, key, common] of termsIn(n.textContent)) {
          if (common || seen.has(key)) continue;
          seen.add(key);
          // a mark that steers the direction stays with the letter after it, or the browser draws that letter wrongly
          const start = n.textContent.slice(0, from).replace(/[\u200e\u200f]+$/, "").length;
          ranges.push(new StaticRange({ startContainer: n, startOffset: start, endContainer: n, endOffset: from + word.length }));
        }
      }
    }
    CSS.highlights.set("efrontier-term", new Highlight(...ranges));
  }
  let pending = 0;
  const watch = new MutationObserver(changes => {
    for (const c of changes) for (const n of c.addedNodes) {
      if (n.nodeType !== 1 || card.contains(n)) continue;
      const tip = n.matches("[data-testid=stDataFrameTooltipContent]") ? n : n.querySelector && n.querySelector("[data-testid=stDataFrameTooltipContent]");
      if (tip) adopt(tip);
    }
    if (changes.some(c => !card.contains(c.target))) { clearTimeout(pending); pending = setTimeout(underline, 350); }
  });
  watch.observe(doc.body, { childList: true, subtree: true, characterData: true });
  underline();

  const stop = () => {
    hide();
    clearTimeout(pending);
    watch.disconnect();
    on.forEach(off => off());
    card.remove();
    style.remove();
    if (window.CSS && CSS.highlights) CSS.highlights.delete("efrontier-term");
    if (window.__efrontierHover === stop) window.__efrontierHover = null;
  };
  stop.at = phraseAt;  // for tests: what a point on the screen, and what a phrase, would explain
  stop.find = lookup;
  window.__efrontierHover = stop;
  return stop;
}
