/* The X360 tree: the X360 map's folders and translation units as rows, like a disk-usage
   tree, each with the share of its code that byte-matches ARTIST. The grouping is the map's
   own (progress-map.js buildTree), totalled per folder.

   services/page.py writes the first rows into the page it sends (x360_tree_rows), in
   rowMarkup()'s markup: change one, change the other. tests/test_page.py runs this file in
   Node and compares. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory(require("./progress-map.js"));
  } else {
    root.BPX360Tree = factory(root.BPProgressMap);
  }
})(globalThis, function (progressMap) {
  "use strict";

  const number = (n) => Number(n || 0).toLocaleString();
  // app.js fmtBytes
  function fmtBytes(n) {
    if (n == null) return "";
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
    return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
  }
  const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" };
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
  const share = (part, whole) => (whole ? (100 * part) / whole : 0);
  const width = (value) => `${Math.max(0, Math.min(100, value)).toFixed(2)}%`;

  // A function's state in the last column, as the function list names it.
  const FUNCTION_STATES = {
    exact: "exact", sdk: "SDK library", missing: "no compiled body", unnamed: "not yet named",
  };

  // Each row's figures: code bytes, the bytes that byte-match (exact from our source, or
  // linked from an SDK library), the exact ones alone, how alike by fuzzy match (exact
  // counted whole), functions, and the functions that match.
  function unitFigures(unit) {
    return {
      bytes: Number(unit.bytes || 0), matched: Number(unit.matched_bytes || 0), exact: Number(unit.exact_bytes || 0),
      fuzzy: Number(unit.fuzzy_bytes ?? unit.exact_bytes ?? 0), functions: Number(unit.function_count || 0),
      matchedFuncs: Number(unit.recorded_funcs || 0), exactFuncs: Number(unit.exact_funcs || 0),
      sdkFuncs: Number(unit.sdk_funcs || 0), units: 1,
    };
  }

  const FIGURES = ["bytes", "matched", "exact", "fuzzy", "functions", "matchedFuncs", "exactFuncs", "sdkFuncs", "units"];

  /* The map's tree of folders and units, each with its figures summed. Unnamed functions
     stay out, as on the map's unit view. */
  function buildFileTree(snapshot, filters = {}) {
    const { root } = progressMap.buildTree(snapshot, "x360tus", filters);
    const visit = (node, depth, parent) => {
      const out = { id: node.id, name: node.name, kind: node.kind, depth, parent, tuId: node.tuId || null, children: null };
      if (node.kind === "unit") return Object.assign(out, unitFigures(node.unit));
      for (const key of FIGURES) out[key] = 0;
      out.children = node.children.map((child) => visit(child, depth + 1, out));
      for (const child of out.children) for (const key of FIGURES) out[key] += child[key];
      return out;
    };
    return visit(root, 0, null);
  }

  /* A unit's functions (/api/bytematch/functions items) as rows under it. */
  function functionNodes(unitNode, items) {
    return items.map((fn) => {
      const size = Number(fn.size || 0);
      const exact = fn.status === "exact" ? size : 0;
      return {
        id: `fn:${unitNode.tuId}:${fn.artist}`, name: fn.name || fn.artist, kind: "function", depth: unitNode.depth + 1,
        parent: unitNode, fn, bytes: size, exact, matched: fn.status === "sdk" ? size : exact,
        fuzzy: fn.status === "nonmatching" ? (size * Number(fn.score || 0)) / 100 : exact,
        functions: 1, matchedFuncs: exact || fn.status === "sdk" ? 1 : 0,
      };
    });
  }

  const SORTS = {
    name: { order: "asc" },
    match: { order: "desc", value: (node) => share(node.matched, node.bytes) },
    matched: { order: "desc", value: (node) => node.matched },
    bytes: { order: "desc", value: (node) => node.bytes },
    functions: { order: "desc", value: (node) => node.functions },
  };

  /* Folders and units together, as a disk-usage tree sorts them; the name breaks ties. */
  function sortNodes(nodes, key = "bytes", order = SORTS[key]?.order || "desc") {
    const value = SORTS[key]?.value;
    const sign = order === "asc" ? 1 : -1;
    return [...nodes].sort((a, b) => (value ? sign * (value(a) - value(b)) : sign * a.name.localeCompare(b.name)) ||
      a.name.localeCompare(b.name) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  }

  function describe(node) {
    if (node.kind === "function") {
      const fn = node.fn;
      const state = fn.status === "nonmatching" ? `not matching, ${Number(fn.score || 0).toFixed(1)}% alike`
        : FUNCTION_STATES[fn.status] || fn.status;
      return `${node.name} · ${state} · Address ${fn.artist} · ${number(fn.size)} bytes`;
    }
    const label = node.kind === "unit" ? node.tuId : node.name;
    const sdk = node.matched - node.exact;
    return `${label} · ${number(node.matchedFuncs)} of ${number(node.functions)} functions match ` +
      `(${number(node.exactFuncs)} exact, ${number(node.sdkFuncs)} SDK library) · ${fmtBytes(node.matched)} of ` +
      `${fmtBytes(node.bytes)} of code matches (${fmtBytes(node.exact)} exact, ${fmtBytes(sdk)} SDK library) · ` +
      `${share(node.fuzzy + sdk, node.bytes).toFixed(1)}% alike, counting fuzzy matches`;
  }

  /* One row. A folder and a unit open (a unit on its functions); `focus` is the row the
     tree's Tab stop is on. */
  function rowMarkup(node, { expanded = false, focus = false } = {}) {
    const fn = node.kind === "function";
    const opens = !fn;
    const exact = share(node.exact, node.bytes);
    const sdk = share(node.matched - node.exact, node.bytes);
    const alike = share(node.fuzzy - node.exact, node.bytes);
    const icon = fn ? `<i class="bm-tree-dot" data-state="${esc(node.fn.status)}" aria-hidden="true"></i>`
      : `<span class="icon" aria-hidden="true">${node.kind === "unit" ? "📄" : "📁"}</span>`;
    const last = fn ? (node.fn.status === "nonmatching" ? `${Number(node.fn.score || 0).toFixed(1)}% alike`
      : FUNCTION_STATES[node.fn.status] || node.fn.status) : `${number(node.matchedFuncs)} / ${number(node.functions)}`;
    return `<div class="bm-tree-row${fn ? " is-function" : node.kind === "unit" ? " is-unit" : ""}" role="row" ` +
      `aria-level="${node.depth + 1}"${opens ? ` aria-expanded="${expanded}"` : ""} data-id="${esc(node.id)}" ` +
      `tabindex="${focus ? 0 : -1}" title="${esc(describe(node))}">` +
      `<span class="bm-tree-cell bm-tree-name" role="gridcell" style="--depth: ${node.depth};">` +
      `<span class="twist" aria-hidden="true">${opens ? (expanded ? "▼" : "▶") : ""}</span>${icon}` +
      `<span class="name">${esc(node.name)}</span></span>` +
      `<span class="bm-tree-cell bm-tree-match" role="gridcell"><span class="bm-tree-bar" aria-hidden="true">` +
      `<i class="bm-tree-exact" style="width: ${width(exact)};"></i><i class="bm-tree-sdk" style="width: ${width(sdk)};"></i>` +
      `<i class="bm-tree-alike" style="width: ${width(alike)};"></i></span>` +
      `<span class="bm-tree-pct">${share(node.matched, node.bytes).toFixed(1)}%</span></span>` +
      `<span class="bm-tree-cell bm-tree-num bm-tree-matched" role="gridcell">${fmtBytes(node.matched)}</span>` +
      `<span class="bm-tree-cell bm-tree-num" role="gridcell">${fmtBytes(node.bytes)}</span>` +
      `<span class="bm-tree-cell bm-tree-num bm-tree-funcs" role="gridcell">${esc(last)}</span></div>`;
  }

  /* A line inside the tree that is no folder, unit or function: a loading or failure note,
     or the button that shows more of a long folder. */
  function noteMarkup(depth, content, id, focus = false) {
    return `<div class="bm-tree-row is-note" role="row" aria-level="${depth + 1}" data-note="${esc(id)}" ` +
      `tabindex="${focus ? 0 : -1}">` +
      `<span class="bm-tree-cell bm-tree-name" role="gridcell" style="--depth: ${depth};">` +
      `<span class="twist" aria-hidden="true"></span>${content}</span></div>`;
  }

  /* The first draw, which the page is sent with: the whole program open on its top level. */
  function firstRows(tree) {
    return rowMarkup(tree, { expanded: true, focus: true }) +
      sortNodes(tree.children).map((node) => rowMarkup(node)).join("");
  }

  const SORT_KEY = "bp-x360-tree-v1";

  class TreeController {
    /* options: chunk (rows of a folder before "Show more"), loadFunctions(tuId) -> a
       promise of /api/bytematch/functions, onOpen(data) for a function or a unit's list,
       onSummary(tree). Element ids: x360TreeRows, x360TreeHead, x360TreeEmpty. */
    constructor(options) {
      this.options = options;
      this.rows = document.getElementById("x360TreeRows");
      this.head = document.getElementById("x360TreeHead");
      this.empty = document.getElementById("x360TreeEmpty");
      this.expanded = new Set(["root"]);
      this.shown = new Map();
      this.functions = new Map();
      this.sort = { key: "bytes", order: "desc" };
      this.focusId = "root";
      this.tree = null;
      // the rows the page was sent with answer nothing until the snapshot comes
      this.nodes = new Map();
      try {
        const saved = JSON.parse(localStorage.getItem(SORT_KEY) || "null");
        if (SORTS[saved?.sort]) this.sort = { key: saved.sort, order: saved.order === "asc" ? "asc" : "desc" };
      } catch (_) { /* the default sort */ }
      this.head.addEventListener("click", (event) => {
        const button = event.target.closest("[data-sort]");
        if (!button) return;
        const key = button.dataset.sort;
        this.sort = this.sort.key === key ? { key, order: this.sort.order === "asc" ? "desc" : "asc" }
          : { key, order: SORTS[key].order };
        try { localStorage.setItem(SORT_KEY, JSON.stringify({ sort: this.sort.key, order: this.sort.order })); }
        catch (_) { /* storage off: the sort lasts the visit */ }
        this.render();
      });
      this.rows.addEventListener("click", (event) => {
        const more = event.target.closest("[data-more]");
        if (more) {
          // the first of the rows it shows takes the button's place, and the focus
          const id = more.dataset.more;
          const at = [...this.rows.children].indexOf(more.closest(".bm-tree-row"));
          this.shown.set(id, (this.shown.get(id) || this.options.chunk) + this.options.chunk);
          this.focusId = id;
          this.render();
          const next = this.rows.children[at];
          if (next) this.focusRow(next.dataset.id ?? next.dataset.note);
          return;
        }
        const list = event.target.closest("[data-list]");
        if (list) {
          this.options.onOpen({ kind: "unit", tuId: list.dataset.list });
          return;
        }
        const row = event.target.closest(".bm-tree-row[data-id]");
        if (!row) return;
        this.focusId = row.dataset.id;
        this.activate(this.nodes.get(row.dataset.id));
      });
      this.rows.addEventListener("keydown", (event) => this.keydown(event));
    }

    update(snapshot, filters = {}) {
      const key = JSON.stringify(filters);
      if (snapshot === this.snapshot && key === this.filtersKey) {
        this.options.onSummary?.(this.tree);
        return;
      }
      const meta = JSON.stringify(snapshot.meta || {});
      if (meta !== this.meta) this.functions.clear();
      const searched = (filters.q || "") !== (this.lastQuery || "");
      this.snapshot = snapshot;
      this.filtersKey = key;
      this.meta = meta;
      this.tree = buildFileTree(snapshot, filters);
      this.nodes = new Map();
      const index = (node) => {
        this.nodes.set(node.id, node);
        node.children?.forEach(index);
      };
      index(this.tree);
      if (searched) {
        // A search opens every folder when what it leaves is short; clearing it brings back
        // the folders that were open before.
        if (filters.q && !this.lastQuery) this.beforeSearch = new Set(this.expanded);
        if (filters.q && this.tree.units <= 200) {
          for (const node of this.nodes.values()) if (node.kind === "directory") this.expanded.add(node.id);
        } else if (!filters.q && this.beforeSearch) {
          this.expanded = this.beforeSearch;
          this.beforeSearch = null;
        }
        this.lastQuery = filters.q || "";
      }
      this.options.onSummary?.(this.tree);
      this.render();
    }

    // The rows on show, in order: each open folder's children, a long folder's first
    // `chunk` and a button for more, an open unit's functions once they have come.
    visible() {
      const out = [];
      const page = (parent, nodes) => {
        const limit = this.shown.get(parent.id) || this.options.chunk;
        nodes.slice(0, limit).forEach(walk);
        if (nodes.length > limit) {
          const more = Math.min(this.options.chunk, nodes.length - limit);
          out.push({ note: `more:${parent.id}`, depth: parent.depth + 1,
            html: `<button type="button" class="bm-tree-more" data-more="${esc(parent.id)}">Show ${number(more)} more ` +
              `of ${number(nodes.length - limit)}</button>` });
        }
      };
      const walk = (node) => {
        out.push({ node });
        if (!this.expanded.has(node.id) || node.kind === "function") return;
        if (node.kind === "directory") return page(node, sortNodes(node.children, this.sort.key, this.sort.order));
        const loaded = this.functions.get(node.tuId);
        if (!loaded || loaded.state === "loading") {
          out.push({ note: `load:${node.id}`, depth: node.depth + 1, html: '<span class="bm-tree-status">Loading functions…</span>' });
          if (!loaded) this.loadFunctions(node);
        } else if (loaded.state === "error") {
          out.push({ note: `load:${node.id}`, depth: node.depth + 1,
            html: `<span class="bm-tree-status">Functions unavailable: ${esc(loaded.error)}</span>` });
        } else {
          const kids = loaded.nodes || (loaded.nodes = functionNodes(node, loaded.items));
          for (const kid of kids) this.nodes.set(kid.id, kid);
          if (!kids.length) out.push({ note: `load:${node.id}`, depth: node.depth + 1, html: '<span class="bm-tree-status">No functions.</span>' });
          page(node, sortNodes(kids, this.sort.key, this.sort.order));
          if (loaded.total > loaded.items.length) {
            out.push({ note: `list:${node.id}`, depth: node.depth + 1,
              html: `<button type="button" class="bm-tree-more" data-list="${esc(node.tuId)}">${number(loaded.total - loaded.items.length)} ` +
                "more functions: list them below</button>" });
          }
        }
      };
      walk(this.tree);
      return out;
    }

    async loadFunctions(node) {
      const entry = { state: "loading" };
      this.functions.set(node.tuId, entry);
      try {
        const page = await this.options.loadFunctions(node.tuId);
        Object.assign(entry, { state: "done", items: page.items || [], total: Number(page.total || 0) });
      } catch (error) {
        Object.assign(entry, { state: "error", error: error.message });
      }
      if (this.functions.get(node.tuId) === entry) this.render();
    }

    render() {
      if (!this.tree) return;
      for (const cell of this.head.querySelectorAll("[data-sort]")) {
        const on = cell.dataset.sort === this.sort.key;
        cell.closest("[role=columnheader]").setAttribute("aria-sort", on ? (this.sort.order === "asc" ? "ascending" : "descending") : "none");
      }
      const rows = this.visible();
      // a row that went (a search, a refresh) gives the Tab stop back to the whole program,
      // without pulling the reader there
      const kept = rows.some((row) => (row.node?.id ?? row.note) === this.focusId);
      if (!kept) this.focusId = "root";
      const hadFocus = kept && this.rows.contains(document.activeElement);
      this.rows.innerHTML = rows.map((row) => row.node
        ? rowMarkup(row.node, { expanded: this.expanded.has(row.node.id), focus: row.node.id === this.focusId })
        : noteMarkup(row.depth, row.html, row.note, row.note === this.focusId)).join("");
      this.empty.hidden = this.tree.units > 0;
      if (hadFocus) this.focusRow(this.focusId);
    }

    rowElement(id) {
      return [...this.rows.children].find((row) => (row.dataset.id ?? row.dataset.note) === id);
    }

    focusRow(id) {
      const row = this.rowElement(id);
      if (!row) return;
      for (const other of this.rows.querySelectorAll('[tabindex="0"]')) other.tabIndex = -1;
      row.tabIndex = 0;
      this.focusId = id;
      row.focus({ preventScroll: true });
      row.scrollIntoView({ block: "nearest" });
    }

    toggle(node, open = !this.expanded.has(node.id)) {
      // opening a unit again asks again for functions that failed to come
      if (open && this.functions.get(node.tuId)?.state === "error") this.functions.delete(node.tuId);
      if (open) this.expanded.add(node.id);
      else this.expanded.delete(node.id);
      this.render();
    }

    activate(node) {
      if (!node) return;
      if (node.kind === "function") this.options.onOpen({ kind: "function", artist: node.fn.artist, name: node.name });
      else this.toggle(node);
    }

    keydown(event) {
      const row = event.target.closest(".bm-tree-row");
      if (!row) return;
      const rows = [...this.rows.children];
      const index = rows.indexOf(row);
      const node = row.dataset.id ? this.nodes.get(row.dataset.id) : null;
      if (row.dataset.id && !node) return;
      const go = (target) => {
        if (!target) return;
        event.preventDefault();
        this.focusRow(target.dataset.id ?? target.dataset.note);
      };
      switch (event.key) {
        case "ArrowDown": return go(rows[index + 1]);
        case "ArrowUp": return go(rows[index - 1]);
        case "Home": return go(rows[0]);
        case "End": return go(rows.at(-1));
        case "ArrowRight":
          if (!node || node.kind === "function") return;
          event.preventDefault();
          if (!this.expanded.has(node.id)) this.toggle(node, true);
          else go(rows[index + 1]);
          return;
        case "ArrowLeft":
          event.preventDefault();
          if (node && node.kind !== "function" && this.expanded.has(node.id)) this.toggle(node, false);
          else {
            const note = row.dataset.note;
            const parentId = node ? node.parent?.id : note?.slice(note.indexOf(":") + 1);
            if (parentId) this.focusRow(parentId);
          }
          return;
        case "Enter":
        case " ":
          event.preventDefault();
          if (node) this.activate(node);
          else row.querySelector("button")?.click();
          return;
        default:
      }
    }
  }

  return { buildFileTree, functionNodes, sortNodes, rowMarkup, noteMarkup, firstRows, describe, fmtBytes, TreeController };
});
