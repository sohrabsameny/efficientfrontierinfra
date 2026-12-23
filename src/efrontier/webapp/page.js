/* What the page itself needs in the language in use: its direction, a style sheet with fonts, Streamlit's own words,
 * and sorting for the tables of display.py. Runs again whenever the language changes; see languages.py for `data`.
 */
function efrontierPage(data) {
  "use strict";
  const doc = document, root = doc.documentElement;
  root.lang = data.code;
  root.dir = data.rtl ? "rtl" : "ltr";
  // Sliders, date fields and calendars go by the browser's language: tell them the page's, with the usual calendar.
  const LOCALES = { en: "en-US", ar: "ar-AE-u-ca-gregory-nu-latn", fa: "fa-IR-u-ca-gregory", "zh-Hans": "zh-CN" };
  const own = Object.getOwnPropertyDescriptor(Navigator.prototype, "language").get.call(navigator) || "";
  const locale = data.code === "en" && own.startsWith("en") ? own : LOCALES[data.code];
  window[Symbol.for("react-aria.i18n.locale")] = locale;
  for (const [name, value] of [["language", locale], ["languages", Object.freeze([locale])]])
    Object.defineProperty(navigator, name, { get: () => value, configurable: true });
  window.dispatchEvent(new Event("languagechange"));
  let sheet = doc.getElementById("efrontier-style");
  if (!sheet) doc.head.append(sheet = Object.assign(doc.createElement("style"), { id: "efrontier-style" }));
  if (sheet.textContent !== data.css) {
    sheet.textContent = data.css;
    // tables and charts measure their text, so they are drawn again once the letters have arrived
    const families = new Set([...data.css.matchAll(/@font-face\{font-family:"([^"]+)"/g)].map(m => m[1]));
    if (doc.fonts && families.size)
      Promise.all([...families].flatMap(f => ["400", "600"].map(w => doc.fonts.load(`${w} 16px "${f}"`, "\u0633\u0644\u0627\u0645 0123"))))
        .then(() => window.dispatchEvent(new Event("resize")));
  }
  if (data.cookie) doc.cookie = `${data.cookie}; path=/; max-age=31536000; samesite=lax`;

  // ------------------------------------------------------------------ a place for the list of languages, beside the buttons in the header
  const buttons = doc.querySelector("[data-testid=stToolbarActions]");  // Community Cloud puts its own there
  const measure = new ResizeObserver(() => {
    root.style.setProperty("--efrontier-buttons", `${buttons.offsetWidth}px`);
    root.toggleAttribute("data-efrontier-narrow", root.clientWidth < buttons.offsetWidth + 226);  // the list, both menus and gaps
  });
  if (buttons) { measure.observe(buttons); measure.observe(root); }

  // ------------------------------------------------------------------ Streamlit's own words
  if (window.__efrontierWords) window.__efrontierWords();
  const NATIVE = Object.fromEntries([..."0123456789.,%-"].map((c, i) => [c, data.digits[i]]));  // nothing where 0 to 9 are used
  const native = t => data.digits.length && /^[-−+]?[\d.,]+%?$/.test(t) ? t.replace(/[\d.,%-]/g, c => NATIVE[c]) : t;
  const words = new Map(Object.entries(data.words)), ATTRIBUTES = ["placeholder", "aria-label", "aria-valuetext", "title", "data-title"];
  const escape = t => t.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");
  const patterns = data.patterns.map(([text, translation]) => {
    const names = [];
    const rx = text.split(/\{(\w+)\}/).map((part, i) => i % 2 ? (names.push(part), part === "n" ? "(\\d+)" : "(.+?)") : escape(part)).join("");
    return [new RegExp(`^${rx}$`), names, translation];
  });
  const HAN_GAP = /(?<=[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]) (?=[\u3000-\u303f\u3400-\u9fff\uff00-\uffef])/g;  // as in i18n.py
  const translate = text => {
    const t = text.trim();
    if (!t || t.length > 200) return null;
    if (words.has(t)) return text.replace(t, () => words.get(t));
    for (const [rx, names, translation] of patterns) {
      const m = rx.exec(t);
      if (!m) continue;
      const value = name => m[names.indexOf(name) + 1];
      if (names.includes("action") && !words.has(value("action"))) continue;
      const filled = translation.replace(/\{(\w+)\}/g, (_, name) => words.get(value(name)) || native(value(name)));
      return data.code === "zh-Hans" ? filled.replace(HAN_GAP, "") : filled;
    }
    return null;
  };
  const changed = new Map();  // what was changed, and its English original
  const SKIP = "script, style, textarea, code, .katex, .js-plotly-plot, .efrontier-card, .efrontier-table, [data-testid=stMarkdownContainer]";
  const OWN = "[data-testid=stFileUploader], [role=dialog]";  // Streamlit's own words even there
  // Where lines run from right to left, "KEY · Name in Latin letters" that is too long loses its end, not its beginning.
  const aim = e => { if (data.rtl) e.dir = /^[^A-Za-z]*[\u0600-\u06ff]/.test(e.textContent.split(" · ").pop()) ? "rtl" : "ltr"; };
  const NAMES = "[data-tag] > span, [data-item-hl]";
  const visitText = n => {
    if (n.parentElement && n.parentElement.matches(NAMES)) aim(n.parentElement);
    const was = changed.get(n);
    if (was && was[1] === n.nodeValue) return;
    if (n.parentElement && n.parentElement.closest(SKIP) && !n.parentElement.closest(OWN)) return;
    const now = translate(n.nodeValue);
    if (now !== null && now !== n.nodeValue) { changed.set(n, [n.nodeValue, now]); n.nodeValue = now; }
  };
  const visitElement = e => {
    for (const a of ATTRIBUTES) {
      const text = e.getAttribute(a), now = text && translate(text);
      if (now && now !== text) {
        if (!changed.has(e)) changed.set(e, {});
        changed.get(e)[a] = [text, now];
        e.setAttribute(a, now);
      }
    }
  };
  const visit = node => {
    if (node.nodeType === 3) return visitText(node);
    if (node.nodeType !== 1 || node.matches("script, style, svg, canvas")) return;
    const walk = doc.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    visitElement(node);
    while (walk.nextNode()) walk.currentNode.nodeType === 3 ? visitText(walk.currentNode) : visitElement(walk.currentNode);
  };
  let watch = null;
  if (words.size || patterns.length) {
    visit(doc.body);
    watch = new MutationObserver(changes => {
      for (const c of changes) {
        if (c.type === "childList") c.addedNodes.forEach(visit);
        else if (c.type === "characterData") visitText(c.target);
        else visitElement(c.target);
      }
    });
    watch.observe(doc.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES });
  }

  // ------------------------------------------------------------------ numbers typed on a Persian or Arabic keyboard
  const latin = t => t.replace(/[\u0660-\u0669\u06f0-\u06f9]/g, c => c.charCodeAt(0) & 15).replace(/\u066b/g, ".");
  const type = e => {
    const box = e.target;
    if (!e.data || !box.matches || !box.matches("input[type=number], input[inputmode=numeric], [role=spinbutton]")) return;
    const digits = latin(e.data);
    if (digits === e.data) return;
    e.preventDefault(); e.stopPropagation();
    if (box.matches("input")) doc.execCommand("insertText", false, digits);
    else box.dispatchEvent(new InputEvent("beforeinput", { data: digits, inputType: "insertText", bubbles: true, cancelable: true }));  // a date
  };
  const press = e => {  // a digit pressed on a chosen cell of a table opens its editor
    const digit = latin(e.key || "");
    if (digit === e.key || !e.target.closest || !e.target.closest("[data-testid=stDataFrame]")) return;
    e.preventDefault(); e.stopPropagation();
    e.target.dispatchEvent(new KeyboardEvent("keydown", { key: digit, code: e.code, bubbles: true, cancelable: true }));
  };
  doc.addEventListener("beforeinput", type, true);
  doc.addEventListener("keydown", press, true);

  // ------------------------------------------------------------------ the table editor, which draws on a canvas
  const canvas = CanvasRenderingContext2D.prototype, fillText = canvas.fillText;
  if (words.size) canvas.fillText = function (text, ...place) {
    return fillText.call(this, text === "None" ? words.get(text) || text : native(text), ...place);
  };

  // ------------------------------------------------------------------ the tables of display.py: the page's colours, and sorting
  const app = doc.querySelector(".stApp"), colours = () => {
    const s = getComputedStyle(app);
    root.style.setProperty("--efrontier-ground", s.backgroundColor);
    root.style.setProperty("--efrontier-ink", s.color);
  };
  const theme = new MutationObserver(colours);
  if (app) { colours(); theme.observe(app, { attributes: true, attributeFilter: ["class"] }); }
  const sort = e => {
    const head = e.target.closest && e.target.closest(".efrontier-table th");
    if (!head) return;
    const table = head.closest("table"), body = table.tBodies[0], at = head.cellIndex;
    const rows = [...body.rows];
    if (!table.efrontierRows) table.efrontierRows = rows.slice();
    const turn = { none: "descending", descending: "ascending", ascending: "none" }[head.getAttribute("aria-sort") || "none"];
    table.querySelectorAll("th").forEach(h => h.removeAttribute("aria-sort"));
    if (turn !== "none") head.setAttribute("aria-sort", turn);
    const value = r => { const c = r.cells[at], v = c.dataset.v; return v === undefined ? c.textContent : +v; };
    const compare = (a, b) => typeof a === "number" && typeof b === "number" ? a - b : typeof a === "number" ? -1 : typeof b === "number" ? 1 : a.localeCompare(b, data.code);
    const sorted = turn === "none" ? table.efrontierRows : rows.sort((a, b) => (turn === "ascending" ? 1 : -1) * compare(value(a), value(b)));
    body.append(...sorted);
  };
  doc.addEventListener("click", sort);

  // ------------------------------------------------------------------ the arrow beside tabs that do not fit
  const turn = e => {
    const arrow = data.rtl && e.target.closest && e.target.closest("[data-testid=stTabsScrollRight]");
    if (!arrow) return;
    e.preventDefault(); e.stopPropagation();
    const list = arrow.closest("[data-testid=stTabs]").querySelector("[role=tablist]");
    const last = list.scrollWidth - list.clientWidth + list.scrollLeft < 4;
    list.scrollTo({ left: last ? 0 : list.scrollLeft - 0.8 * list.clientWidth, behavior: "smooth" });
  };
  doc.addEventListener("click", turn, true);

  // ------------------------------------------------------------------ undoing it, before the next language
  const stop = () => {
    if (watch) watch.disconnect();
    measure.disconnect();
    theme.disconnect();
    doc.querySelectorAll(NAMES).forEach(e => e.removeAttribute("dir"));
    doc.removeEventListener("click", sort);
    doc.removeEventListener("click", turn, true);
    doc.removeEventListener("beforeinput", type, true);
    doc.removeEventListener("keydown", press, true);
    canvas.fillText = fillText;
    for (const [n, was] of changed) {
      if (n.nodeType === 3) { if (n.nodeValue === was[1]) n.nodeValue = was[0]; }
      else for (const [a, [text, now]] of Object.entries(was)) if (n.getAttribute(a) === now) n.setAttribute(a, text);
    }
    if (window.__efrontierWords === stop) window.__efrontierWords = null;
  };
  window.__efrontierWords = stop;
  return stop;
}
