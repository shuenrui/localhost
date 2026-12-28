/* Folder-tree front page (SR-629 part 1). Behaviour ported from the
   owner-approved reference ~/work/wiki-ui-mockups/src/tree.html: eight
   chapter folders on a bus line, click to open, indented sub-folders with
   elbow lines, numbered items, "+ N more" collapse, ArrowLeft/Right/Escape.
   The reference is a fixed 1920x1080 slide; here it scales to fit the
   viewport under the site masthead, and below 1200px the same tree renders
   as a vertical outline (tap to open) so a 390px phone never scrolls
   sideways. Leaf links are the real routes of whichever build loads this
   file. The theme control is the site's named dark -> light -> system
   cycle, remembered in localStorage (qlr.theme) exactly like app.js.

   Two builds load this one file (SR-629 part 1b):
     * multi-page (site_pages/index.html, data-mp="1"): this file owns the
       page -- it redirects old #/ links to their path and mounts itself;
     * single file (site/index.html): app.js owns the router, the theme
       button and #main, so this file only exposes window.TreeView.mount()
       and the router calls it for the "#/" route. Same tree, same assets,
       hash routes instead of path routes. */
(function () {
"use strict";

var MP = document.documentElement.getAttribute("data-mp") === "1";
var BLOB_EL = document.getElementById("tree-data");
if (!BLOB_EL) return;
var BLOB = JSON.parse(BLOB_EL.textContent);
var ROOT = BLOB.tree;
var CH = ROOT.children;

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
  });
}
var TAGW = { we: "we tested", docs: "their docs", user: "user report", untested: "untested",
  broke: "broke", planned: "planned", draft: "draft", live: "live" };
function FOLDER(w, h) {
  return '<svg class="fd" width="' + w + '" height="' + h + '" viewBox="0 0 60 46" aria-hidden="true">' +
    '<path class="back" d="M3 8 Q3 4 7 4 H22 L27 10 H53 Q57 10 57 14 V40 Q57 43 54 43 H6 Q3 43 3 40 Z"/>' +
    '<path class="front" d="M3 18 Q3 15 6 15 H54 Q57 15 57 18 V40 Q57 43 54 43 H6 Q3 43 3 40 Z"/></svg>';
}
function PAGE(w, h) {
  return '<svg class="fd" width="' + w + '" height="' + h + '" viewBox="0 0 46 46" aria-hidden="true">' +
    '<path d="M10 4 H28 L38 14 V42 H10 Z"/><path d="M28 4 V14 H38" style="fill:none"/></svg>';
}

/* "#/recipes/x?y=1" -> "/recipes/x/?y=1" — same mapper as app.js. */
function hashToPath(h) {
  var s = String(h || "").replace(/^#/, "");
  var qi = s.indexOf("?");
  var p = qi < 0 ? s : s.slice(0, qi);
  var q = qi < 0 ? "" : s.slice(qi);
  var parts = p.replace(/^\/+|\/+$/g, "").split("/").filter(Boolean);
  return "/" + (parts.length ? parts.join("/") + "/" : "") + q;
}
/* Multi-page only: the single file routes hashes itself (app.js route()).
   Runs at load AND on every hashchange, so a "#/..." address arriving on the
   home page -- a fresh visit or an in-place hash edit -- always lands on its
   real path. Returns true when it navigated. */
function mpRedirect() {
  if (!MP || location.hash.indexOf("#/") !== 0) return false;
  var raw = location.hash.replace(/^#/, "");
  var qi = raw.indexOf("?");
  var hashPath = (qi < 0 ? raw : raw.slice(0, qi)).replace(/^\/+|\/+$/g, "");
  var hashQuery = qi < 0 ? "" : raw.slice(qi + 1);
  /* Old shared link (SR-629 part 1c): "#/?model=<id>" was the v2 address for
     a selected model and "/" is the tree now, so a bare path carrying a query
     must land on "/models/?<query>" with the query kept. "#/" with no query
     stays the tree. */
  var dest = (!hashPath && hashQuery) ? "/models/?" + hashQuery : hashToPath(location.hash);
  if (location.search) {
    var extra = location.search.replace(/^\?/, "").split("&").filter(function (kv) {
      return kv && dest.indexOf(kv.split("=")[0] + "=") < 0;
    });
    if (extra.length) dest += (dest.indexOf("?") < 0 ? "?" : "&") + extra.join("&");
  }
  location.replace(dest);
  return true;
}
if (mpRedirect()) return;

/* ------------------------------------------------------------- theme */
function store(k, v) {
  try {
    if (v === undefined) return JSON.parse(localStorage.getItem(k));
    localStorage.setItem(k, JSON.stringify(v));
  } catch (e) { return null; }
}
function syncThemeLabel() {
  var b = document.getElementById("theme"), l = document.getElementById("theme-label");
  if (!b || !l) return;
  var cur = document.documentElement.getAttribute("data-theme");
  var next = cur === "dark" ? "light" : cur === "light" ? "" : "dark";
  l.textContent = next === "dark" ? "Dark" : next === "light" ? "Light" : "System";
  b.setAttribute("aria-label", "Switch colour theme, currently " +
    (cur || "following the system") + ". Next: " + (next || "system"));
}
/* Multi-page only: in the single file app.js owns #theme and the stored
   choice, and a second listener here would toggle it twice per press. */
if (MP) {
  var th = store("qlr.theme");
  if (th) document.documentElement.setAttribute("data-theme", th);
  syncThemeLabel();
  var themeBtn = document.getElementById("theme");
  if (themeBtn) themeBtn.addEventListener("click", function () {
    var cur = document.documentElement.getAttribute("data-theme");
    var next = cur === "dark" ? "light" : cur === "light" ? "" : "dark";
    if (next) document.documentElement.setAttribute("data-theme", next);
    else document.documentElement.removeAttribute("data-theme");
    store("qlr.theme", next);
    syncThemeLabel();
  });
}

/* ------------------------------------------------------------- state */
var XS = [], BS = [], S = { c: null, l2: null, l3: null, all2: false, all3: false };
var MAX2 = 5, MAX3 = 7;
var MQ = window.matchMedia("(min-width: 1200px)");
var chapsEl = null, wired = false;

function rowHTML(n, idx, lvl) {
  var has = n.children && n.children.length;
  var icon = has ? FOLDER(lvl === 2 ? 46 : 38, lvl === 2 ? 36 : 30)
                 : PAGE(lvl === 4 ? 30 : 34, lvl === 4 ? 30 : 34);
  var num = lvl === 3 ? '<span class="n">' + String(idx + 1).padStart(2, "0") + "</span>" : "";
  var tag = n.tag ? '<span class="tg ' + n.tag + '">' + TAGW[n.tag] + "</span>" : "";
  var meta = n.meta && !(n.tag && TAGW[n.tag] === n.meta) ? "<em>" + esc(n.meta) + "</em>" : "";
  var inner = icon + num + '<b title="' + esc(n.name) + '">' + esc(n.name) + "</b>" + tag + meta;
  if (!has && n.url) return '<a class="row" href="' + esc(n.url) + '">' + inner + "</a>";
  return '<button type="button" class="row" data-l="' + lvl + '" data-n="' + esc(n.name) + '">' + inner + "</button>";
}
function moreRow(extra, lvl) {
  return rowHTML({ name: "+ " + extra + " more", children: [1] }, 0, lvl)
    .replace('data-l="' + lvl + '"', 'data-l="m' + lvl + '"')
    .replace(/<span class="n">..<\/span>/, "");
}
/* hometrim (plan-20261228-05): a recipe list capped in the DATA, not on screen.
   The builder marks it with {n, url}; this row is a LINK to the index page that
   holds the whole list, never an expander -- the rows it points at are not in
   this page. No url (single-file build with no such route) renders as plain
   text, so a dead link can never ship. */
function moreLink(mo) {
  if (!mo || !mo.n) return "";
  var inner = PAGE(30, 30) + "<b>+" + mo.n + " more recipes</b>" +
    (mo.url ? "<em>full list</em>" : "");
  return '<li class="more"><' + (mo.url ? 'a class="row mo" href="' + esc(mo.url) + '"'
    : 'span class="row mo"') + ">" + inner + "</" + (mo.url ? "a" : "span") + "></li>";
}
/* The reference's collapse rules: show MAX-1 plus a "+ N more" row, but keep
   the open folder visible even when it sits past the cut. */
function collapse2(kids) {
  var extra = kids.length > MAX2 && !S.all2 ? kids.length - (MAX2 - 1) : 0;
  var shown = extra ? kids.slice(0, MAX2 - 1) : kids;
  if (extra && S.l2 && !shown.some(function (k) { return k.name === S.l2; }))
    shown = shown.slice(0, -1).concat(kids.filter(function (k) { return k.name === S.l2; }));
  if (!S.all2 && S.l2) {
    var sel = null;
    kids.forEach(function (k) { if (k.name === S.l2) sel = k; });
    if (sel && sel.children && sel.children.length) {
      var oi = -1;
      shown.forEach(function (k, j) { if (k.name === S.l2) oi = j; });
      var keep = shown.slice(0, oi + 1);
      extra = kids.length - keep.length; shown = keep;
      if (extra === 1) { shown = kids.slice(0, oi + 2); extra = 0; }
    }
  }
  return { shown: shown, extra: extra };
}
function collapse3(k3) {
  var ex = k3.length > MAX3 && !S.all3 ? k3.length - (MAX3 - 1) : 0;
  return { shown: ex ? k3.slice(0, MAX3 - 1) : k3, extra: ex };
}
function bindRows(rootEl) {
  rootEl.querySelectorAll(".row[data-l]").forEach(function (r) {
    r.addEventListener("click", function () {
      var l = r.getAttribute("data-l"), n = r.getAttribute("data-n");
      if (l === "2") { S.l2 = S.l2 === n ? null : n; S.l3 = null; S.all3 = false; }
      else if (l === "3") { S.l3 = S.l3 === n ? null : n; }
      else if (l === "m2") { S.all2 = true; }
      else if (l === "m3") { S.all3 = true; }
      render();
    });
  });
}

/* ------------------------------------------------------------- slide */
function layoutBus() {
  var st = document.getElementById("tw-stage").getBoundingClientRect(), k = st.width / 1920;
  var xs = [];
  BS = [];
  chapsEl.querySelectorAll(".chap").forEach(function (e) {
    var r = e.getBoundingClientRect();
    xs.push((r.left + r.width / 2 - st.left) / k);
    /* Content bottom, not the chapter box: the grid stretches every .chap to
       the tallest one, but the trunk only has to clear what is actually drawn
       (the "Open page" pill when the chapter has a url, else the button). */
    var last = e.querySelector(".chap-link") || e.querySelector(".chap-btn");
    BS.push((last.getBoundingClientRect().bottom - st.top) / k);
  });
  var b1 = document.getElementById("tw-bus1"), b2 = document.getElementById("tw-bus2");
  b1.style.left = "959px"; b1.style.top = "180px"; b1.style.height = "36px"; b1.style.borderLeftWidth = "2px";
  b2.style.left = xs[0] + "px"; b2.style.width = (xs[xs.length - 1] - xs[0]) + "px";
  b2.style.top = "216px"; b2.style.borderTopWidth = "2px";
  return xs;
}
function renderSlide() {
  var br = document.getElementById("tw-br"); br.innerHTML = "";
  chapsEl.querySelectorAll(".chap").forEach(function (e) {
    e.classList.toggle("on", CH[+e.getAttribute("data-i")].name === S.c);
  });
  var ci = -1;
  CH.forEach(function (c, j) { if (c.name === S.c) ci = j; });
  if (ci < 0) {
    br.innerHTML = '<div class="hint">Pick a folder. Every folder opens into the pages inside it.</div>';
    return;
  }
  var c = CH[ci], x = XS[ci];
  /* branch geometry: trunk under the chapter, panel shifted left when the
     chapter sits on the right (reference render()) */
  var panelW = 1060, left = Math.max(90, Math.min(x - 30, 1920 - 90 - panelW));
  var r2 = collapse2(c.children), shown2 = r2.shown, extra2 = r2.extra;
  /* SR-631 review: a chapter whose count wraps carries its "Open page" pill
     below the reference's fixed trunk start (420px), and the line crossed the
     pill. Start the trunk 8px under the chapter's actual content instead;
     chapters ending above 412px keep the reference geometry exactly. */
  var dropTop = Math.max(420, Math.ceil(BS[ci] || 0) + 8);
  var joinY = Math.max(442, dropTop + 12);
  var h = '<div class="drop" style="left:' + x + "px;top:" + dropTop + "px;height:" +
    (left + 30 === x ? 466 - dropTop : joinY - dropTop) + 'px"></div>';
  if (left + 30 !== x) h += '<div class="hjoin" style="left:' + Math.min(x, left + 30) + "px;width:" +
    Math.abs(x - left - 30) + 'px;top:' + joinY + 'px"></div><div class="drop" style="left:' + (left + 30) +
    'px;top:' + joinY + 'px;height:' + (466 - joinY) + 'px"></div>';
  h += '<div class="branch k-' + c.color + '" style="left:' + (left + 30) + 'px"><ul class="tr t2">';
  shown2.forEach(function (n, i) {
    var on = n.name === S.l2;
    h += '<li class="' + (on ? "on" : "") + '">' + rowHTML(n, i, 2);
    if (on && n.children && n.children.length) {
      var r3 = collapse3(n.children), s3 = r3.shown, ex3 = r3.extra;
      var sel = null;
      n.children.forEach(function (m) { if (m.name === S.l3) sel = m; });
      var wide = !(sel && sel.children && sel.children.length);
      h += '<div class="sub fade-in"><ul class="tr t3' + (wide ? " wide" : "") + (S.all3 ? " scroll" : "") + '" style="--mh:300px">' +
        s3.map(function (m, j) {
          var on3 = m.name === S.l3;
          var li = '<li class="' + (on3 ? "on" : "") + '">' + rowHTML(m, j, 3);
          if (on3 && m.children && m.children.length) {
            var off = s3.indexOf(sel) * 42;
            li += '<div class="c4 fade-in" style="margin-top:' + Math.max(0, off) + 'px"><ul class="tr t4 scroll" style="--mh:' +
              Math.floor(Math.max(160, 470 - i * 48 - off) / 38) * 38 + 'px">' +
              m.children.map(function (q, qi) { return "<li>" + rowHTML(q, qi, 4) + "</li>"; }).join("") +
              moreLink(m.more) + "</ul></div>";
          }
          return li + "</li>";
        }).join("") +
        (ex3 ? '<li class="more">' + moreRow(ex3, 3) + "</li>" : "") + "</ul></div>";
    }
    h += "</li>";
  });
  if (extra2) h += '<li class="more">' + moreRow(extra2, 2) + "</li>";
  h += "</ul></div>";
  br.innerHTML = h;
  var c4 = br.querySelector(".c4"), onr = br.querySelector(".t3 > li.on > .row");
  if (c4 && onr) {
    var k = document.getElementById("tw-stage").getBoundingClientRect().width / 1920;
    var end = Math.max.apply(null, Array.prototype.map.call(onr.children, function (e) {
      return e.getBoundingClientRect().right;
    }));
    c4.style.setProperty("--bx", Math.round((c4.getBoundingClientRect().left - end) / k - 14) + "px");
  }
  bindRows(br);
}

/* ------------------------------------------------------------- outline */
function renderOutline() {
  var el = document.getElementById("tw-outline");
  var h = '<div class="o-root">' + FOLDER(56, 43) +
    '<div><h1 class="t">localhost wiki</h1><div class="m">' + esc(ROOT.meta) + " · local.innstance.app</div></div></div>";
  CH.forEach(function (c, i) {
    var on = c.name === S.c;
    h += '<div class="o-chap k-' + c.color + (on ? " on" : "") + '">' +
      '<button type="button" class="o-row" data-i="' + i + '">' + FOLDER(44, 34) +
      "<b>" + esc(c.name) + "</b><i>" + esc(c.level) + "</i><span>" + esc(c.count) + "</span></button>" +
      (c.url ? '<a class="o-link" href="' + esc(c.url) + '">Open page</a>' : "") + "</div>";
    if (on) {
      var r2 = collapse2(c.children);
      h += '<div class="o-branch"><ul class="tr t2">';
      r2.shown.forEach(function (n, idx) {
        var on2 = n.name === S.l2;
        h += '<li class="' + (on2 ? "on" : "") + '">' + rowHTML(n, idx, 2);
        if (on2 && n.children && n.children.length) {
          var r3 = collapse3(n.children);
          h += '<div class="sub"><ul class="tr t3">';
          r3.shown.forEach(function (m, j) {
            var on3 = m.name === S.l3;
            h += '<li class="' + (on3 ? "on" : "") + '">' + rowHTML(m, j, 3);
            if (on3 && m.children && m.children.length) {
              h += '<div class="c4"><ul class="tr t4">' +
                m.children.map(function (q, qi) { return "<li>" + rowHTML(q, qi, 4) + "</li>"; }).join("") +
                moreLink(m.more) + "</ul></div>";
            }
            h += "</li>";
          });
          if (r3.extra) h += '<li class="more">' + moreRow(r3.extra, 3) + "</li>";
          h += "</ul></div>";
        }
        h += "</li>";
      });
      if (r2.extra) h += '<li class="more">' + moreRow(r2.extra, 2) + "</li>";
      h += "</ul></div>";
    }
    h += "</div>";
  });
  h += '<div class="o-hint">Tap a folder to open it. Every folder opens into the pages inside it.</div>';
  el.innerHTML = h;
  el.querySelectorAll(".o-row[data-i]").forEach(function (b) {
    b.addEventListener("click", function () { open(CH[+b.getAttribute("data-i")].name); });
  });
  bindRows(el);
}

function render() { if (MQ.matches) renderSlide(); else renderOutline(); }
function open(name) {
  S = { c: name, l2: null, l3: null, all2: false, all3: false };
  var c = null;
  CH.forEach(function (k) { if (k.name === name) c = k; });
  if (c) {
    var f = null;
    c.children.forEach(function (k) { if (!f && k.children && k.children.length) f = k; });
    if (f) S.l2 = f.name;
  }
  render();
}
/* Scale the 1920x1080 slide to the viewport width, keeping room for the
   masthead so the whole tree is visible without scrolling (reference fit()). */
function fit() {
  var wrap = document.getElementById("tw-wrap");
  var mast = document.querySelector(".mast");
  var headH = mast ? mast.offsetHeight : 0;
  var k = Math.min(window.innerWidth / 1920, Math.max(320, window.innerHeight - headH) / 1080);
  wrap.style.height = Math.round(1080 * k) + "px";
  document.getElementById("tw-stage").style.transform =
    "translate(" + (-960 * k) + "px,0) scale(" + k + ")";
}
function onMode() {
  if (!document.getElementById("tw-stage")) return;
  if (MQ.matches) { fit(); XS = layoutBus(); }
  render();
}
/* Window listeners are attached once per page, never once per mount. */
function wire() {
  if (wired) return;
  wired = true;
  window.addEventListener("resize", function () {
    if (MQ.matches && document.getElementById("tw-stage")) { fit(); XS = layoutBus(); renderSlide(); }
  });
  if (MQ.addEventListener) MQ.addEventListener("change", onMode);
  else MQ.addListener(onMode);
  document.addEventListener("keydown", function (e) {
    if (!MQ.matches || !document.getElementById("tw-stage")) return;
    var i = -1;
    CH.forEach(function (c, j) { if (c.name === S.c) i = j; });
    if (e.key === "ArrowRight") open(CH[(i + 1) % CH.length].name);
    if (e.key === "ArrowLeft") open(CH[(i - 1 + CH.length) % CH.length].name);
    if (e.key === "Escape") open(null);
  });
}

/* ------------------------------------------------------------- skeleton */
function mount(main) {
  main.innerHTML =
    '<div class="tw" id="tw">' +
      '<div class="tw-stage-wrap" id="tw-wrap">' +
        '<div class="stage" id="tw-stage">' +
          '<div class="frame"></div>' +
          '<div class="root">' + FOLDER(76, 58) +
            '<h1 class="t">localhost wiki</h1><div class="m" id="tw-rm"></div></div>' +
          '<div class="bus" id="tw-bus1"></div><div class="bus" id="tw-bus2"></div>' +
          '<div class="chaps" id="tw-chaps"></div>' +
          '<div id="tw-br"></div>' +
          '<div class="tw-help">click a folder · ← → chapters</div>' +
        '</div>' +
      '</div>' +
      '<div class="tw-outline" id="tw-outline"></div>' +
    '</div>';
  document.getElementById("tw-rm").textContent = ROOT.meta + " · local.innstance.app";

  chapsEl = document.getElementById("tw-chaps");
  chapsEl.innerHTML = CH.map(function (c, i) {
    /* SR-631: a chapter that has a page of its own (Start here -> /start/,
       Machines -> /hardware/, Builds & people -> /builds/) stays a folder --
       clicking it opens its children -- and carries a second, real link to
       that page. The link sits OUTSIDE the button (a link inside a button is
       invalid HTML) and stops the click, so following it never toggles the
       folder on the way out. */
    return '<div class="chap k-' + c.color + '" data-i="' + i + '">' +
      '<button type="button" class="chap-btn" data-i="' + i + '">' + FOLDER(66, 51) +
      "<b>" + esc(c.name) + "</b><i>" + esc(c.level) + "</i><span>" + esc(c.count) + "</span></button>" +
      (c.url ? '<a class="chap-link" href="' + esc(c.url) + '">Open page</a>' : "") + "</div>";
  }).join("");
  chapsEl.querySelectorAll(".chap").forEach(function (b) {
    b.addEventListener("click", function () { open(CH[+b.getAttribute("data-i")].name); });
  });
  chapsEl.querySelectorAll(".chap-link").forEach(function (a) {
    a.addEventListener("click", function (e) { e.stopPropagation(); });
  });
  wire();

  /* Both modes keep their own h1 in the DOM (CSS shows the active one), so the
     page always has exactly one visible "localhost wiki" heading. Every mount
     starts from the reference's page-load state: Models open on the slide. */
  S = { c: null, l2: null, l3: null, all2: false, all3: false };
  renderOutline();
  if (MQ.matches) { fit(); XS = layoutBus(); open("Models"); }
}

/* ------------------------------------------------------------- boot */
if (MP) {
  document.body.classList.add("tree-home");
  /* The tree front page IS the wiki's home, so the Wiki tab is the active
     one here. app.js marks the tabs on every other page; "/" never loads
     app.js, so this file owns that mark on the front page. */
  var wikiTab = document.querySelector('.tab[data-route="wiki"]');
  if (wikiTab) wikiTab.setAttribute("aria-current", "page");
  window.addEventListener("hashchange", mpRedirect);
  var modeCtl = document.querySelector(".mode-ctl");
  if (modeCtl) modeCtl.hidden = true;
  var routeLine = document.getElementById("mast-route");
  /* The front page carries no breadcrumb: the raw address ("/") under the
     masthead is noise on the tree (owner note 2026-12-10). */
  if (routeLine) { routeLine.textContent = location.pathname + location.search; routeLine.hidden = true; }
  var gen = document.getElementById("gen");
  if (gen) gen.textContent = BLOB.generated;
  mount(document.getElementById("main"));
} else {
  /* Single file: app.js route() calls this for "#/". */
  window.TreeView = { mount: mount };
}
})();
