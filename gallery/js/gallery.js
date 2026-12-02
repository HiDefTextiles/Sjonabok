// Sjónabók gallery: client-side filters and the detail (zoom) view.
// Data: patterns/patterns.json, written by scripts/build_gallery.py.
(() => {
  "use strict";

  const BASE = "patterns/";
  // HI palette (honnun.hi.is): [label, pattern colour, background]
  const COLOURS = [
    ["HI blue", "#10099F", "#ffffff"],
    ["HI pink", "#d61f69", "#ffffff"],
    ["HI teal", "#10099F", "#2DD2C0"],
    ["Light pink", "#d61f69", "#F4B8CE"],
    ["Inverse", "#ffffff", "#10099F"],
  ];
  const ROTATION_FILTER = ["rotation", "Any rotation", "Has half-turn or quarter-turn symmetry"];
  const KIND_LABELS = {
    border: "Border band",
    edging: "Narrow edging",
    rosette: "Rosette / star",
    motif: "Motif",
    "vertical band": "Vertical band",
    alphabet: "Alphabet",
  };
  // Charts with several kinds of mark (patterns/colour) hold digits 2-5 for
  // the other marks; they get the first HI colours that differ from the
  // chosen scheme's pattern and background colours.
  const MARK_COLOURS = ["#d61f69", "#2DD2C0", "#FAC55B", "#10099F", "#F4B8CE"];
  function markColours(fg, bg) {
    const rest = MARK_COLOURS.filter((c) => c.toLowerCase() !== fg.toLowerCase() && c.toLowerCase() !== bg.toLowerCase());
    return { 1: fg, 2: rest[0], 3: rest[1], 4: rest[2], 5: rest[3] };
  }
  const SYM = [
    ["mirror_lr", "Left–right mirror", "The left half mirrors the right half"],
    ["mirror_tb", "Top–bottom mirror", "The top half mirrors the bottom half"],
    ["turn180", "Half-turn", "Looks the same turned upside down (180°)"],
    ["turn90", "Quarter-turn", "Looks the same turned on its side (90°)"],
    ["diagonal", "Diagonal mirror", "A square pattern mirrors across a diagonal"],
    ["glide", "Glide (bands)", "Flipped top to bottom and moved half a repeat along, like footprints"],
    ["none", "No symmetry", "No mirror, turn or glide found"],
  ];
  // Symmetry group codes in plain words; pictures on about.html#symmetry
  const SYM_FILTERS = [ROTATION_FILTER, ...SYM];
  const GROUP_INFO = {
    p1: "Band: repeats only, every copy faces the same way",
    p11g: "Band: glide, copies flip top to bottom as they repeat, like footprints",
    p1m1: "Band: mirror lines across the band",
    p2: "Band: half-turns, same upside down, no mirror",
    p2mg: "Band: mirror lines across the band, and a glide",
    p11m: "Band: one mirror line along the middle, top mirrors bottom",
    p2mm: "Band: mirror lines across and along the band",
    C1: "Motif: no symmetry",
    D1: "Motif: one mirror line",
    C2: "Motif: half-turn only, same upside down, no mirror",
    D2: "Motif: two mirror lines at right angles",
    C4: "Motif: quarter-turns, no mirror (pinwheel)",
    D4: "Motif: quarter-turns and four mirror lines (square star)",
    "—": "No group: a band without a clear repeat",
  };
  const RANGES = [
    ["trim_width", "Width (cells)"],
    ["trim_height", "Height (cells)"],
    ["density", "Density (share of filled cells)"],
  ];

  // Facets measured from the chart itself (scripts/facets.py) and look-alike families
  // (analysis/subjects/families.R): no labels, see the Methods page.
  const FACETS = [["family", "Look-alike family"], ["fit", "Fit on 85 needles"], ["outline", "Outline"], ["stroke", "Stroke"], ["open", "Openness"]];
  const FILTER_KEYS = ["kind", "theme", "subject", "sym", "group", "source", "coll", "colours", "holder", ...FACETS.map((f) => f[0])];

  const $ = (id) => document.getElementById(id);
  const state = { range: {}, q: "", sort: "name", wip: false };
  for (const k of FILTER_KEYS) state[k] = new Set();
  let FACET_LABELS = {};
  let FAMILIES = {};
  let THEMES = {};     // main group key -> label (Animals, Plants, Ornament)
  let SUBJECTS = {};   // subject key -> label, only those reviewed so far
  // Charts from the European books are still being digitised (work in
  // progress); they are left out unless the "Work in progress" switch is on.
  const isWip = (p) => (p.collection || "iceland") !== "iceland";
  let all = [];   // every chart in patterns.json
  let data = [];  // the charts in play: Sjónabók only, or all with the switch on
  let byId = {};
  let current = null;

  const isAsym = (p) => !(p.mirror_lr || p.mirror_tb || p.turn180 || p.turn90 || p.diagonal || p.glide);
  function hasSymmetry(p, key) {
    if (key === "none") return isAsym(p);
    if (key === "rotation") return p.turn180 || p.turn90;
    return p[key];
  }
  const group = (p) => p.frieze || p.point || "—";
  // a chart reviewed as "not sure" has subjects but no group: it is reviewed, not unsorted
  const themes = (p) => (p.themes && p.themes.length ? p.themes : p.subjects && p.subjects.length ? ["unclear"] : ["unsorted"]);
  const subjects = (p) => (p.subjects && p.subjects.length ? p.subjects : ["unsorted"]);
  const facet = (k) => (p) => (k === "family" ? p.family || "—" : (p.facets || {})[k] || "—");

  // ── filter controls ────────────────────────────────────────────────────
  function chips(el, key, entries) {
    el.innerHTML = "";
    for (const [value, label, thumb, title] of entries) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.dataset.value = value;
      b.setAttribute("aria-pressed", "false");
      b.innerHTML = (thumb ? `<img src="${BASE}thumb/${thumb}.png" alt="" loading="lazy">` : "") + `${label} <span class="n"></span>`;
      if (title) b.title = title;
      b.addEventListener("click", () => {
        state[key].has(value) ? state[key].delete(value) : state[key].add(value);
        update();
      });
      el.appendChild(b);
    }
  }

  function ranges(el) {
    for (const [key, label] of RANGES) {
      const vals = all.map((p) => p[key]);
      const step = key === "density" ? 0.01 : 1;
      const lo = Math.floor(Math.min(...vals) / step) * step;
      const hi = Math.ceil(Math.max(...vals) / step) * step;
      state.range[key] = [lo, hi];
      const wrap = document.createElement("div");
      wrap.className = "range";
      wrap.innerHTML = `<span class="lbl">${label}: <output></output></span>
        <div class="range-track">
          <input type="range" min="${lo}" max="${hi}" step="${step}" value="${lo}" aria-label="${label} minimum">
          <input type="range" min="${lo}" max="${hi}" step="${step}" value="${hi}" aria-label="${label} maximum">
        </div>`;
      const [a, b] = wrap.querySelectorAll("input");
      const track = wrap.querySelector(".range-track");
      const out = wrap.querySelector("output");
      const fmt = (v) => (key === "density" ? Math.round(v * 100) + "%" : v);
      const sync = () => {
        const x = +a.value, y = +b.value;
        const percent = (v) => hi === lo ? 0 : (v - lo) / (hi - lo) * 100;
        track.style.setProperty("--lower", `${percent(x)}%`);
        track.style.setProperty("--upper", `${percent(y)}%`);
        state.range[key] = [x, y];
        out.textContent = `${fmt(x)}–${fmt(y)}`;
      };
      a.addEventListener("input", () => {
        if (+a.value > +b.value) a.value = b.value;
        sync();
        update();
      });
      b.addEventListener("input", () => {
        if (+b.value < +a.value) b.value = a.value;
        sync();
        update();
      });
      wrap.reset = () => { a.value = lo; b.value = hi; sync(); };
      sync();
      el.appendChild(wrap);
    }
  }

  // ── filtering ──────────────────────────────────────────────────────────
  // colours in the chart, the background included: a one-mark chart has 2
  function colourBucket(p) {
    const count = (p.colours?.length ?? 1) + 1;
    return count >= 6 ? "6+" : String(count);
  }

  function holdingInstitution(p) {
    if (p.book_holder === "Clark Art Institute Library") return "Sterling and Francine Clark Art Institute Library";
    if (p.book_holder) return p.book_holder;
    if (p.source.startsWith("thjms")) return "Þjóðminjasafn Íslands";
    if (p.source === "natmus453") return "Nationalmuseet";
    return "Unknown";
  }

  function passes(p, skip) {
    if (skip !== "holder" && state.holder.size && !state.holder.has(holdingInstitution(p))) return false;
    if (skip !== "colours" && state.colours.size && !state.colours.has(colourBucket(p))) return false;
    if (state.q && !p.id.toLowerCase().includes(state.q) && !p.source_label.toLowerCase().includes(state.q)) return false;
    if (skip !== "kind" && state.kind.size && !state.kind.has(p.kind)) return false;
    if (skip !== "theme" && state.theme.size && !themes(p).some((s) => state.theme.has(s))) return false;
    if (skip !== "subject" && state.subject.size && !subjects(p).some((s) => state.subject.has(s))) return false;
    if (skip !== "source" && state.source.size && !state.source.has(p.source)) return false;
    if (skip !== "coll" && state.coll.size && !state.coll.has(p.collection || "iceland")) return false;
    if (skip !== "group" && state.group.size && !state.group.has(group(p))) return false;
    for (const [k] of FACETS) if (skip !== k && state[k].size && !state[k].has(facet(k)(p))) return false;
    if (skip !== "sym") {
      for (const s of state.sym) if (!hasSymmetry(p, s)) return false;
    }
    for (const [key, [lo, hi]] of Object.entries(state.range)) {
      if (p[key] < lo - 1e-9 || p[key] > hi + 1e-9) return false;
    }
    return true;
  }

  const SORTS = {
    name: (a, b) => a.source.localeCompare(b.source) || a.number - b.number || (a.part || 0) - (b.part || 0),
    cells: (a, b) => b.cells - a.cells,
    "cells-asc": (a, b) => a.cells - b.cells,
    density: (a, b) => b.density - a.density,
    "density-asc": (a, b) => a.density - b.density,
    pieces: (a, b) => b.pieces - a.pieces,
    float: (a, b) => b.float_fg - a.float_fg,
    // along the look-alike tree: neighbours look alike (motifs first, then bands)
    alike: (a, b) => (a.order || 1e9) - (b.order || 1e9),
  };

  // counts on each chip show how many patterns it would add, given the other filters
  function counts(el, key, fn) {
    const c = {};
    for (const p of data) if (passes(p, key)) for (const v of [].concat(fn(p))) c[v] = (c[v] || 0) + 1;
    for (const b of el.querySelectorAll(".chip")) {
      const on = state[key].has(b.dataset.value);
      b.setAttribute("aria-pressed", on);
      b.querySelector(".n").textContent = c[b.dataset.value] || 0;
      b.classList.toggle("empty", !c[b.dataset.value] && !on);
    }
  }

  function update() {
    const shown = data.filter((p) => passes(p)).sort(SORTS[state.sort]);
    const grid = $("grid");
    const frag = document.createDocumentFragment();
    for (const p of shown) frag.appendChild(p.card);
    // dense packing keeps wide band tiles from leaving holes in the grid
    grid.style.gridAutoFlow = state.sort === "name" ? "row dense" : "row";
    // in look-alike order, mark where one family ends and the next begins
    let last = null;
    for (const p of shown) { p.card.classList.toggle("family-start", state.sort === "alike" && p.family !== last); p.card.dataset.family = p.family || ""; last = p.family; }
    grid.replaceChildren(frag);
    $("count").textContent = `Showing ${shown.length} of ${data.length} patterns`;
    counts($("f-kind"), "kind", (p) => p.kind);
    counts($("f-colours"), "colours", colourBucket);
    counts($("f-holder"), "holder", holdingInstitution);
    counts($("f-source"), "source", (p) => p.source);
    counts($("f-theme"), "theme", themes);
    counts($("f-subject"), "subject", subjects);
    counts($("f-coll"), "coll", (p) => p.collection || "iceland");
    counts($("f-group"), "group", group);
    for (const [k] of FACETS) if ($("f-" + k)) counts($("f-" + k), k, facet(k));
    counts($("f-sym"), "sym", (p) => SYM_FILTERS.map(([key]) => key).filter((key) => hasSymmetry(p, key)));
    const active = FILTER_KEYS.reduce((n, k) => n + state[k].size, 0) + (state.q ? 1 : 0);
    $("active-n").textContent = active ? `(${active} on) · ${shown.length} shown` : `· ${shown.length} patterns`;
    saveUrl();
  }

  function card(p) {
    const a = document.createElement("a");
    const [sw, sh] = p.show || [p.trim_width, p.trim_height];
    a.className = sw >= 2.5 * sh ? "tile wide" : "tile";
    a.href = `#${p.id}`;
    a.title = `${p.id}: ${KIND_LABELS[p.kind]}, ${p.trim_width}×${p.trim_height}`;
    a.innerHTML = `<span class="thumb"><img loading="lazy" src="${BASE}thumb/${p.id}.png" alt="Pattern ${p.id}"></span>
      <span class="cap"><b>${p.source_label}</b> ${p.printed ? "pl." : "p."} ${p.number}${p.part ? ` · ${p.part}/${p.on_page}` : ""}<br>
      <small>${KIND_LABELS[p.kind]} · ${p.trim_width}×${p.trim_height}${p.turned ? " · turned" : ""}</small></span>`;
    return a;
  }

  // ── URL state (shareable filters) ──────────────────────────────────────
  function saveUrl() {
    const u = new URLSearchParams();
    for (const k of FILTER_KEYS) if (state[k].size) u.set(k, [...state[k]].join(","));
    if (state.q) u.set("q", state.q);
    if (state.sort !== "name") u.set("sort", state.sort);
    if (state.wip) u.set("wip", "1");
    const qs = u.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + location.hash);
  }

  function loadUrl() {
    const u = new URLSearchParams(location.search);
    for (const k of FILTER_KEYS) if (u.get(k)) u.get(k).split(",").forEach((v) => state[k].add(v));
    state.q = (u.get("q") || "").toLowerCase();
    state.sort = SORTS[u.get("sort")] ? u.get("sort") : "name";
    state.wip = u.get("wip") === "1";
    $("wip").checked = state.wip;
    $("q").value = state.q;
    $("sort").value = state.sort;
  }

  // ── detail view ────────────────────────────────────────────────────────
  const view = { zoom: 8, grid: true, colour: 0, tile: false, turn: false, matrix: null };

  // A vertical border is shown lying down (patterns.json "turned"): the
  // layout is worked out on the chart as drawn, then turned a quarter
  // anticlockwise, so the top row becomes the left column. Cell read-outs
  // still give the row and column in the chart file.
  function turned(L) {
    const src = (x, y) => L.src(L.W - 1 - y, x);
    return {
      W: L.H, H: L.W, src,
      at: (x, y) => L.at(L.W - 1 - y, x),
      seam: L.seamY, seamY: L.seam ? L.W - L.seam : undefined,
    };
  }

  // Bounds of the filled area (charts can carry empty margins)
  function inkBounds(m) {
    let x0 = Infinity, x1 = -1, y0 = Infinity, y1 = -1;
    m.forEach((row, y) => {
      const f = row.search(/[1-9]/), l = row.length - 1 - [...row].reverse().join("").search(/[1-9]/);
      if (f >= 0) { x0 = Math.min(x0, f); x1 = Math.max(x1, l); y0 = Math.min(y0, y); y1 = y; }
    });
    return x1 < 0 ? { x0: 0, x1: m[0].length - 1, y0: 0, y1: m.length - 1 } : { x0, x1, y0, y1 };
  }

  // Repeat view. A band stored as one repeat unit is simply repeated. A
  // full band chart keeps its own start (its edge piece) and then continues
  // from the last full repeat, so the seam always falls in phase. Other
  // patterns are tiled with a spacer of SPACER empty cells between copies.
  const SPACER = 1;
  const isMotif = (p) => p.kind === "motif" || p.kind === "rosette";
  function repeatLayout(m) {
    const h = m.length, w = m[0].length, p = current.period;
    const along = current.kind === "vertical band" ? "y" : "x";
    const layout = (W, H, src, extra = {}) =>
      ({ W, H, src, at: (x, y) => { const c = src(x, y); return c ? m[c[1]][c[0]] : "0"; }, ...extra });
    if (isMotif(current) && current.lattice && view.tile) {
      // a piece cut out of an all-over pattern (often a diamond, turned 45°):
      // copies sit on the pattern's own lattice, rows `step` apart, each next
      // row moved `shift` across and `drop` down; where copies overlap they
      // carry the same marks, so the stitches run on across the joins
      const b = inkBounds(m), iw = b.x1 - b.x0 + 1, ih = b.y1 - b.y0 + 1;
      const [step, shift, drop] = current.lattice;
      const W = Math.max(2 * step, 2 * iw), H = Math.max(3 * drop, 2 * ih);
      return layout(W, H, (x, y) => {
        let hit = null;
        for (let j = Math.floor(y / drop); j * drop > y - ih; j--) {
          const cy = y - j * drop, xx = x - j * shift;
          for (let i = Math.floor(xx / step); i * step > xx - iw; i--) {
            const c = [b.x0 + xx - i * step, b.y0 + cy];
            if (m[c[1]][c[0]] !== "0") return c;
            hit = hit || c;
          }
        }
        return hit;
      });
    }
    if (isMotif(current)) {
      // chart: the motif with a 1-cell margin all round; repeat: copies with a
      // 1-cell spacer between them (one repeat = motif + 1 right and below)
      const b = inkBounds(m), iw = b.x1 - b.x0 + 1, ih = b.y1 - b.y0 + 1;
      const tw = iw + SPACER, th = ih + SPACER, n = view.tile ? 3 : 1;
      return layout(n * tw + SPACER, n * th + SPACER, (x, y) => {
        const cx = (x - SPACER) % tw, cy = (y - SPACER) % th;
        return x >= SPACER && y >= SPACER && cx < iw && cy < ih ? [b.x0 + cx, b.y0 + cy] : null;
      });
    }
    if (!view.tile) return layout(w, h, (x, y) => [x, y]);
    if (current.unit)
      return along === "x"
        ? layout(Math.max(3 * w, 72), h, (x, y) => [x % w, y])
        : layout(w, Math.max(3 * h, 72), (x, y) => [x, y % h]);
    if (!p || !["border", "edging", "vertical band"].includes(current.kind))
      return current.kind === "border" || current.kind === "edging"
        ? layout(3 * w, h, (x, y) => [x % w, y])
        : layout(2 * w, 2 * h, (x, y) => [x % w, y % h]);
    const b = inkBounds(m);
    if (along === "x") {
      const end = b.x1 + 1;
      return layout(end + Math.max(2 * p, end), h,
        (x, y) => [x < end ? x : end - p + ((x - end) % p), y], { seam: end });
    }
    const end = b.y1 + 1;
    return layout(w, end + Math.max(2 * p, end),
      (x, y) => [x, y < end ? y : end - p + ((y - end) % p)], { seamY: end });
  }

  function draw() {
    const m = view.matrix;
    if (!m) return;
    const [fg, bg] = COLOURS[view.colour].slice(1);
    const z = view.zoom;
    const L = view.layout = view.turn ? turned(repeatLayout(m)) : repeatLayout(m);
    const cv = $("d-canvas");
    cv.width = L.W * z;
    cv.height = L.H * z;
    const ctx = cv.getContext("2d");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, cv.width, cv.height);
    const mc = markColours(fg, bg);
    for (let y = 0; y < L.H; y++)
      for (let x = 0; x < L.W; x++) {
        const c = L.at(x, y);
        if (c && c !== "0") { ctx.fillStyle = mc[c] || fg; ctx.fillRect(x * z, y * z, z, z); }
      }
    if (view.grid && z >= 4) {
      ctx.strokeStyle = "rgba(38,38,38,0.18)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = 0; x <= cv.width; x += z) { ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, cv.height); }
      for (let y = 0; y <= cv.height; y += z) { ctx.moveTo(0, y + 0.5); ctx.lineTo(cv.width, y + 0.5); }
      ctx.stroke();
      // every tenth line darker, as on a printed chart
      ctx.strokeStyle = "rgba(38,38,38,0.45)";
      ctx.beginPath();
      for (let x = 0; x <= cv.width; x += 10 * z) { ctx.moveTo(x + 0.5, 0); ctx.lineTo(x + 0.5, cv.height); }
      for (let y = 0; y <= cv.height; y += 10 * z) { ctx.moveTo(0, y + 0.5); ctx.lineTo(cv.width, y + 0.5); }
      ctx.stroke();
    }
    if (L.seam || L.seamY) {   // where the original chart ends
      ctx.strokeStyle = "#2DD2C0";
      ctx.lineWidth = 2;
      ctx.setLineDash([z, z]);
      ctx.beginPath();
      if (L.seam) { ctx.moveTo(L.seam * z, 0); ctx.lineTo(L.seam * z, cv.height); }
      else { ctx.moveTo(0, L.seamY * z); ctx.lineTo(cv.width, L.seamY * z); }
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  function fact(label, value) {
    return value === null || value === undefined || value === "" ? "" : `<dt>${label}</dt><dd>${value}</dd>`;
  }

  const pct = (v) => Math.round(v * 100) + "%";

  async function openDetail(id) {
    const p = byId[id];
    if (!p) return;
    current = p;
    $("d-title").textContent = p.source_label;
    const syms = SYM.filter(([k]) => k !== "none" && p[k]).map((s) => s[1]).join(", ") || "None found";
    const grp = p.frieze ? `${p.frieze} (${p.frieze_name})` : p.point ? `${p.point} (${p.point_name})` : "—";
    $("d-facts").innerHTML =
      (p.printed
        ? fact("Plate", `${p.number} in <i>${p.book_title}</i> (${p.book_place} ${p.book_year})`) +
          fact("Designer", p.book_author) +
          fact("Band", p.part ? `${p.part} of ${p.on_page} on this plate` : null) +
          fact("Original", `<a href="${p.book_url}" target="_blank" rel="noopener">${p.book_holder}, ${p.book_accession}</a> · ${p.book_rights}`) +
          fact("Chart", "read from the museum's scan by grid detection; CC BY 4.0, Helga Ingimundardóttir (HiDef Textiles)")
        : fact("Page", `${p.number} in <i>Íslensk sjónabók</i> (2009)`) +
          fact("Motif", p.part ? `${p.part} of ${p.on_page} on this page` : null)) +
      fact("File", `<code>${p.id}</code>`) +
      fact("Type", KIND_LABELS[p.kind]) +
      (p.turned ? fact("Shown", "turned a quarter to lie flat; drawn upright in the book (untick Turned to see it as drawn)") : "") +
      fact("Main group", p.themes && p.themes.length ? p.themes.map((k) => THEMES[k] || k).join(", ") : null) +
      fact("Subject", p.subjects && p.subjects.length ? p.subjects.map((k) => SUBJECTS[k] || k).join(", ") : null) +
      fact("Look-alike family", p.family ? `${p.family} (${(FAMILIES[p.family] || {}).n || "?"} charts; close family ${p.close})` : null) +
      fact("Look", p.facets ? ["outline", "stroke", "open", "fit"].map((k) => (FACET_LABELS[k] || {})[p.facets[k]] || p.facets[k]).join(", ") : null) +
      (p.kind === "alphabet"
        ? fact("As a font", p.font_page
            ? `<a href="${p.font_page}" target="_blank" rel="noopener">this alphabet as a TrueType font</a>, from <a href="${p.font_repo}" target="_blank" rel="noopener">Sjónabókarstafróf</a>`
            : `${p.font_note}. Fonts from the other sheets: <a href="${p.font_repo}" target="_blank" rel="noopener">Sjónabókarstafróf</a>`)
        : "") +
      (p.colours && p.colours.length > 1
        ? fact("Marks", `${p.colours.length} kinds of mark in the book, shown as ${p.colours.length} colours (digits ${p.colours.join(", ")} in the .txt)`) +
          fact("Colours in a row", `up to ${p.row_colours}, background included`)
        : "") +
      (p.unit
        ? fact("Repeat unit", `${p.width} × ${p.height} cells (the file holds one repeat)`)
        : fact("Pattern size", `${p.trim_width} × ${p.trim_height} cells`) +
          (isMotif(p)
            ? fact("Chart size", `${p.trim_width + 2 * SPACER} × ${p.trim_height + 2 * SPACER} cells (${SPACER}-cell margin all round)`) +
              (p.lattice
                ? fact("Repeat", `all-over: copies every ${p.lattice[0]} cells across, each next row of copies ${p.lattice[1]} across and ${p.lattice[2]} down; edge stitches shared where copies meet`)
                : fact("Repeat tile", `${p.trim_width + SPACER} × ${p.trim_height + SPACER} cells (${SPACER}-cell spacer right and below)`))
            : p.width !== p.trim_width || p.height !== p.trim_height
              ? fact("Chart size", `${p.width} × ${p.height} cells (with empty margin)`) : "")) +
      fact("Repeat", p.period ? `every ${p.period} cells` + (p.unit ? "" : p.repeat_status
        ? ` (${p.repeat_status === "ok" ? "checked" : "check"}: ${(p.repeat_mismatch * 100).toFixed(1)}% of cells differ)` : "") : null) +
      fact("Filled cells", `${p.ones} (${pct(p.density)})`) +
      fact("Symmetry", syms) +
      fact("Symmetry group", `${grp} <a class="what" href="about.html#symmetry" title="What the symmetry codes mean">what is this?</a>`) +
      fact("Separate pieces", p.pieces) +
      fact("Longest float", `${p.float_fg} filled, ${p.float_bg} empty cells in a row`);
    $("d-txt").href = `${BASE}txt/${p.id}.txt`;
    $("d-png").href = `${BASE}png/${p.id}.png`;
    $("d-link").href = `#${p.id}`;
    $("d-similar").innerHTML = p.similar.filter((s) => byId[s] && (state.wip || !isWip(byId[s])))
      .map((s) => `<a href="#${s}" title="${s}"><img loading="lazy" src="${BASE}thumb/${s}.png" alt="${s}"></a>`)
      .join("");
    view.turn = !!p.turned;
    $("d-turn").checked = view.turn;
    $("d-turn-wrap").hidden = !p.turned;
    let cw = isMotif(p) ? p.trim_width + 2 * SPACER : p.width;    // drawn chart size
    let ch = isMotif(p) ? p.trim_height + 2 * SPACER : p.height;
    if (view.turn) [cw, ch] = [ch, cw];
    const room = Math.min(560, $("detail").clientWidth ? $("detail").clientWidth - 70 : innerWidth - 70);
    view.zoom = Math.max(2, Math.min(24, Math.floor(Math.max(room, 200) / cw), Math.floor(560 / ch)));
    $("d-zoom").value = view.zoom;
    view.matrix = null;
    if (!$("detail").open) {
      $("detail").showModal();
      const fit = $("detail").clientWidth - 70;  // re-fit now the dialog has its real size
      view.zoom = Math.max(2, Math.min(24, Math.floor(Math.min(fit, 560) / cw), Math.floor(560 / ch)));
    }
    $("d-zoom").value = view.zoom;
    $("detail").scrollTop = 0;
    const txt = await fetch(`${BASE}txt/${p.id}.txt`).then((r) => r.text());
    if (current !== p) return;
    view.matrix = txt.split(/\r?\n/).filter((r) => r.trim());
    draw();
    window.SjonabokOriginal?.view?.show(p, view.matrix);   // "Original" view (original.js)
  }

  function setupDetail() {
    $("d-link").addEventListener("click", async (e) => {
      e.preventDefault();
      const status = $("d-link-status");
      const link = new URL(location.href);
      link.hash = current.id;
      try {
        await navigator.clipboard.writeText(link.href);
        status.textContent = "Copied!";
      } catch (error) {
        const field = document.createElement("textarea");
        field.value = link.href;
        field.setAttribute("readonly", "");
        field.style.position = "fixed";
        field.style.opacity = "0";
        document.body.appendChild(field);
        field.select();
        const copied = document.execCommand("copy");
        field.remove();
        status.textContent = copied ? "Copied!" : "Could not copy link.";
      }
      window.setTimeout(() => { status.textContent = ""; }, 2000);
    });
    const sw = $("d-colours");
    COLOURS.forEach(([label, fg, bg], i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "swatch";
      b.title = label;
      b.setAttribute("aria-label", label);
      b.style.background = `linear-gradient(135deg, ${fg} 50%, ${bg} 50%)`;
      b.addEventListener("click", () => {
        view.colour = i;
        sw.querySelectorAll(".swatch").forEach((s, j) => s.setAttribute("aria-pressed", i === j));
        draw();
      });
      b.setAttribute("aria-pressed", i === 0);
      sw.appendChild(b);
    });
    $("d-zoom").addEventListener("input", (e) => { view.zoom = +e.target.value; draw(); });
    $("d-grid").addEventListener("change", (e) => { view.grid = e.target.checked; draw(); });
    $("d-tile").addEventListener("change", (e) => { view.tile = e.target.checked; draw(); });
    $("d-turn").addEventListener("change", (e) => { view.turn = e.target.checked; draw(); });
    const cellAt = (e) => {
      if (!view.matrix) return;
      const r = e.target.getBoundingClientRect();
      const scale = e.target.width / r.width;
      const h = view.matrix.length, w = view.matrix[0].length;
      const vx = Math.floor(((e.clientX - r.left) * scale) / view.zoom);
      const vy = Math.floor(((e.clientY - r.top) * scale) / view.zoom);
      if (!view.layout || vx >= view.layout.W || vy >= view.layout.H) return;
      const c = view.layout.src(vx, vy);
      if (!c) { $("d-cell").textContent = "Margin or spacer: empty"; return; }
      const [x, y] = c;
      if (view.matrix[y]) $("d-cell").textContent = `Row ${y + 1} of ${h}, column ${x + 1} of ${w}: ${view.matrix[y][x] === "1" ? "filled" : "empty"}`;
    };
    $("d-canvas").addEventListener("pointermove", cellAt);
    $("d-canvas").addEventListener("pointerdown", cellAt);
    // tap the chart to switch the repeat on or off (knots and stars often show only repeated)
    $("d-canvas").addEventListener("click", () => {
      view.tile = !view.tile;
      $("d-tile").checked = view.tile;
      draw();
    });
    $("detail").addEventListener("close", () => {
      current = null;
      history.replaceState(null, "", location.pathname + location.search);
    });
    $("detail").addEventListener("click", (e) => { if (e.target === $("detail")) $("detail").close(); });
    window.addEventListener("hashchange", () => openDetail(decodeURIComponent(location.hash.slice(1))));
  }

  // ── start ──────────────────────────────────────────────────────────────
  async function init() {
    const json = await fetch(`${BASE}patterns.json`).then((r) => r.json());
    all = json.patterns;
    // how many motifs share a page (same source and page number)
    const perPage = {};
    for (const p of all) { const k = p.source + "_" + p.number; perPage[k] = (perPage[k] || 0) + 1; }
    for (const p of all) p.on_page = perPage[p.source + "_" + p.number];
    for (const p of all) { byId[p.id] = p; p.card = card(p); }
    $("wip-n").textContent = all.filter(isWip).length;
    if (!all.some(isWip)) $("wip-row").hidden = true;
    loadUrl();
    data = state.wip ? all : all.filter((p) => !isWip(p));
    const kinds = Object.keys(KIND_LABELS).filter((k) => json.kinds[k]);
    chips($("f-kind"), "kind", kinds.map((k) => [k, KIND_LABELS[k]]));
    chips($("f-colours"), "colours", ["2", "3", "4", "5", "6+"].map((count) => [count, count]));
    chips($("f-sym"), "sym", SYM_FILTERS.map(([k, l, t]) => [k, l, null, t]));
    THEMES = json.themes || {};
    if (Object.keys(THEMES).length) {
      chips($("f-theme"), "theme", [...Object.entries(THEMES), ["unclear", "Not sure"], ["unsorted", "Not yet sorted"]]);
      $("f-theme-box").hidden = false;
    }
    SUBJECTS = json.subjects || {};
    if (Object.keys(SUBJECTS).length) {
      chips($("f-subject"), "subject", [...Object.entries(SUBJECTS), ["unsorted", "Not yet sorted"]]);
      $("f-subject-box").hidden = false;
    }
    FACET_LABELS = json.facets || {};
    FAMILIES = json.families || {};
    for (const [k] of FACETS) {
      const box = $("f-" + k + "-box");
      if (!box) continue;
      const entries = k === "family"
        ? Object.entries(FAMILIES).map(([f, v]) => [f, `${f}`, v.example, v.label])
        : Object.entries(FACET_LABELS[k] || {});
      if (!entries.length) continue;
      chips($("f-" + k), k, entries);
      box.hidden = false;
    }
    if (!Object.keys(FAMILIES).length) $("sort").querySelector('option[value="alike"]')?.remove();
    const groups = [...new Set(all.map(group))].sort();
    chips($("f-group"), "group", groups.map((g) => [g, g, null, GROUP_INFO[g]]));
    // source and collection chips follow the charts in play
    const regions = json.regions || [{ region: "iceland", short: "Icelandic manuscripts" }, { region: "europe", short: "European printed books" }];
    const poolChips = () => {
      const sources = [...new Map(data.map((p) => [p.source, p.source_label]))].sort((a, b) => a[1].localeCompare(b[1], "is"));
      chips($("f-source"), "source", sources);
      // tabs by country from gallery/regions.csv (via patterns.json)
      const colls = regions.map((r) => [r.region, r.short || r.label, null, r.note])
        .filter(([c]) => data.some((p) => (p.collection || "iceland") === c));
      chips($("f-coll"), "coll", colls);
      const holders = [...new Set(all.map(holdingInstitution))].sort((a, b) => a.localeCompare(b, "is"));
      chips($("f-holder"), "holder", holders.map((holder) => [holder, holder]));
      $("f-coll").closest("details").hidden = colls.length < 2;
      const inPool = new Set(data.map((p) => p.source));
      for (const v of [...state.source]) if (!inPool.has(v)) state.source.delete(v);
      for (const v of [...state.coll]) if (!colls.some(([c]) => c === v)) state.coll.delete(v);
    };
    poolChips();
    ranges($("f-range"));
    // drop filter values from an old link that no chip offers any more
    for (const k of FILTER_KEYS) {
      const el = $("f-" + k);
      if (!el) { state[k].clear(); continue; }
      const offered = new Set([...el.querySelectorAll(".chip")].map((b) => b.dataset.value));
      for (const v of [...state[k]]) if (!offered.has(v)) state[k].delete(v);
    }
    if (![...$("sort").options].some((o) => o.value === state.sort)) { state.sort = "name"; $("sort").value = "name"; }
    $("wip").addEventListener("change", (e) => {
      state.wip = e.target.checked;
      data = state.wip ? all : all.filter((p) => !isWip(p));
      poolChips();
      update();
    });
    $("q").addEventListener("input", (e) => { state.q = e.target.value.trim().toLowerCase(); update(); });
    $("sort").addEventListener("change", (e) => { state.sort = e.target.value; update(); });
    $("reset").addEventListener("click", () => {
      for (const k of FILTER_KEYS) state[k].clear();
      state.q = ""; $("q").value = "";
      document.querySelectorAll(".range").forEach((r) => r.reset());
      update();
    });
    $("toggle-filters").addEventListener("click", (e) => {
      const open = document.querySelector(".filters").classList.toggle("open");
      e.currentTarget.setAttribute("aria-expanded", open);
    });
    setupDetail();
    update();
    if (location.hash.length > 1) openDetail(decodeURIComponent(location.hash.slice(1)));
  }

  // inside an iframe (e.g. on hideftextiles.github.io) drop the site chrome
  try { if (window.self !== window.top) document.documentElement.classList.add("embedded"); }
  catch (e) { document.documentElement.classList.add("embedded"); }

  // the footer is fixed on this page (styles/footer.css): keep --footer-h at
  // its height so the page and the filter panel leave room for it
  function trackFooter() {
    const f = document.querySelector("footer.footer");
    if (!f || !window.ResizeObserver) return;
    new ResizeObserver(() =>
      document.documentElement.style.setProperty("--footer-h", f.offsetHeight + "px")).observe(f);
  }

  document.addEventListener("DOMContentLoaded", init);
  document.addEventListener("DOMContentLoaded", trackFooter);
})();
