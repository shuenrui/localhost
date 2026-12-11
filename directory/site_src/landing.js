/* Landing-page behaviour (SR-629 part 2c, job B2a). Self-contained: reads the
   #landing-data JSON island next to the body, makes NO network request, and
   only touches its own elements. The static HTML already carries the full end
   state, so with JavaScript off (or prefers-reduced-motion) everything is
   readable and every number is present. app.js owns the shared shell. */
(function () {
  "use strict";
  var island = document.getElementById("landing-data");
  if (!island) return;
  var D;
  try { D = JSON.parse(island.textContent); } catch (e) { return; }
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function $(id) { return document.getElementById(id); }
  function txt(node, s) { if (node) node.textContent = s; }
  function fmt(n, d) { return Number(n).toFixed(d); }
  function commas(n) { return Number(n).toLocaleString("en-US"); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function easeOut(p) { return 1 - Math.pow(1 - p, 3); }

  if (D.page === "start") initStart();
  else if (D.page === "machines") initMachines();
  else if (D.page === "builds") initBuilds();

  /* ---------------- start: scrolly, memory check, token race ---------------- */
  function initStart() {
    var scrolly = document.querySelector(".ld-scrolly");
    var stage = document.querySelector(".ld-stage");
    var steps = [].slice.call(document.querySelectorAll(".ld-step"));
    var links = [].slice.call(document.querySelectorAll(".ld-stepper a"));
    /* Same breakpoint as landing.css's max-width:980px block. */
    var mq = window.matchMedia && window.matchMedia("(min-width: 981px)");
    var scenes = [], io = null, live = false;

    function setActive(i) {
      scenes.forEach(function (s, j) { s.classList.toggle("on", j === i); });
      links.forEach(function (a, j) { a.classList.toggle("on", j === i); });
      steps.forEach(function (s, j) { s.classList.toggle("on", j === i); });
    }
    /* Desktop: each step's figure moves into the sticky stage and the step
       scrolls past it. The figure keeps its own step in data so it can go back. */
    function goLive() {
      if (!scrolly || !stage || !steps.length || live) return;
      live = true;
      steps.forEach(function (step, i) {
        var fig = step.querySelector(".ld-fig");
        if (!fig) return;
        fig.classList.add("ld-scene");
        fig.setAttribute("data-step", i);
        fig.setAttribute("data-from", i);
        stage.appendChild(fig);
        scenes.push(fig);
      });
      scrolly.classList.add("js-live");
      setActive(0);
      /* The stepper scrolls itself: app.js listens for hashchange and re-routes
         (ending in window.scrollTo(0,0)), so a plain "#step-N" link would bounce
         the reader back to the top instead of to the step. */
      links.forEach(function (a) {
        a.addEventListener("click", function (e) {
          e.preventDefault();
          var i = +a.getAttribute("data-step");
          var step = steps[i];
          if (!step) return;
          window.scrollTo(0, Math.max(0, step.getBoundingClientRect().top + window.scrollY - 90));
          setActive(i);
        });
      });
      if ("IntersectionObserver" in window) {
        io = new IntersectionObserver(function (entries) {
          entries.forEach(function (en) {
            if (en.isIntersecting) setActive(+en.target.getAttribute("data-step"));
          });
        }, { rootMargin: "-45% 0px -45% 0px" });
        steps.forEach(function (s) { io.observe(s); });
      }
    }
    /* Narrow (or a resize back down): every figure returns to the step the
       static HTML put it in, so nothing is left hidden inside the stage. */
    function goStatic() {
      if (!live) return;
      live = false;
      if (io) { io.disconnect(); io = null; }
      scenes.forEach(function (fig) {
        var step = steps[+fig.getAttribute("data-from")];
        fig.classList.remove("ld-scene", "on");
        fig.removeAttribute("data-step");
        fig.removeAttribute("data-from");
        if (step) step.appendChild(fig);
      });
      scenes = [];
      scrolly.classList.remove("js-live");
    }
    function onMode() { if (mq && mq.matches) goLive(); else goStatic(); }
    onMode();
    if (mq && mq.addEventListener) mq.addEventListener("change", onMode);
    initMemory();
    initRace();
  }

  function initMemory() {
    var m = D.mem; if (!m) return;
    var chips = [].slice.call(document.querySelectorAll(".ld-chip"));
    var cap = $("mem-cap"), capL = $("mem-cap-l"), verdict = $("mem-verdict");
    var byId = {}; m.machines.forEach(function (x) { byId[x.id] = x; });
    function select(id) {
      var mc = byId[id]; if (!mc) return;
      chips.forEach(function (c) { c.setAttribute("aria-pressed", c.getAttribute("data-h") === id ? "true" : "false"); });
      var capx = 40 + 560 * mc.usable / m.maxu;
      if (cap) { cap.setAttribute("x1", capx); cap.setAttribute("x2", capx); }
      if (capL) { capL.setAttribute("x", capx); txt(capL, "usable " + fmt(mc.usable, 1) + " GB"); }
      var fits = m.need <= mc.usable;
      txt(verdict, fits
        ? "Fits on " + mc.name + " — " + fmt(mc.usable - m.need, 1) + " GB to spare."
        : "Too big for " + mc.name + " — short by " + fmt(m.need - mc.usable, 1) + " GB.");
    }
    chips.forEach(function (c) { c.addEventListener("click", function () { select(c.getAttribute("data-h")); }); });
  }

  function initRace() {
    var r = D.race; if (!r) return;
    var bars = [].slice.call(document.querySelectorAll(".race-bar"));
    var vals = [].slice.call(document.querySelectorAll(".race-val"));
    if (!bars.length) return;
    var finals = bars.map(function (b) { return parseFloat(b.getAttribute("width")) || 0; });
    var rates = [r.dense.rate, r.moe.rate];
    var played = false, raf = null;
    function play() {
      if (reduce) return;                 // static end state already shown
      if (raf) cancelAnimationFrame(raf);
      var t0 = null, dur = 2200;
      bars.forEach(function (b) { b.setAttribute("width", 0); });
      vals.forEach(function (v) { txt(v, "0.00 tok/s"); });
      function frame(ts) {
        if (t0 === null) t0 = ts;
        var p = easeOut(Math.min(1, (ts - t0) / dur));
        bars.forEach(function (b, i) { b.setAttribute("width", finals[i] * p); });
        vals.forEach(function (v, i) { txt(v, fmt(rates[i] * p, 2) + " tok/s"); });
        if (p < 1) raf = requestAnimationFrame(frame);
      }
      raf = requestAnimationFrame(frame);
    }
    var replay = $("race-replay");
    if (replay) replay.addEventListener("click", play);
    var fig = document.querySelector(".ld-race");
    if (fig && "IntersectionObserver" in window && !reduce) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting && !played) { played = true; play(); io.disconnect(); }
        });
      }, { threshold: 0.4 });
      io.observe(fig);
    }
  }

  /* ---------------- machines: click a node for its counts ---------------- */
  function initMachines() {
    var nodes = [].slice.call(document.querySelectorAll(".ld-node"));
    var ribbons = [].slice.call(document.querySelectorAll(".ld-ribbon"));
    var panel = $("ld-panel");
    function select(id) {
      var m = D.machines[id]; if (!m || !panel) return;
      nodes.forEach(function (n) { n.classList.toggle("sel", n.getAttribute("data-hw") === id); });
      ribbons.forEach(function (p) { p.classList.toggle("sel", p.getAttribute("data-hw") === id); });
      txt($("ld-panel-name"), m.name);
      txt($("ld-p-recipes"), m.recipes); txt($("ld-p-measured"), m.measured);
      txt($("ld-p-broke"), m.broke); txt($("ld-p-models"), m.models);
      var bars = $("ld-p-engines");
      if (bars) {
        bars.textContent = "";
        var top = Object.keys(m.engines).map(function (e) { return [e, m.engines[e]]; })
          .sort(function (a, b) { return b[1] - a[1]; }).slice(0, 5);
        var maxe = top.length ? top[0][1] : 1;
        top.forEach(function (t) {
          var row = document.createElement("div"); row.className = "ld-bar";
          var n = document.createElement("span"); n.className = "ld-bar-n"; n.textContent = D.engines[t[0]] || t[0];
          var track = document.createElement("span"); track.className = "ld-bar-t";
          var fill = document.createElement("span"); fill.style.width = (100 * t[1] / maxe) + "%";
          track.appendChild(fill);
          var v = document.createElement("span"); v.className = "ld-bar-v"; v.textContent = t[1];
          row.appendChild(n); row.appendChild(track); row.appendChild(v); bars.appendChild(row);
        });
      }
      var rl = $("ld-p-recipes-link"); if (rl) { rl.setAttribute("href", "/recipes/?hw=" + id); txt(rl, "Open " + m.recipes + " recipes"); }
      var pl = $("ld-p-link"); if (pl) pl.setAttribute("href", "/hardware/" + id + "/");
    }
    nodes.forEach(function (n) {
      n.addEventListener("click", function (e) { e.preventDefault(); select(n.getAttribute("data-hw")); });
    });
    select(D.default);
  }

  /* ---------------- builds: click a tower for its facts ---------------- */
  function initBuilds() {
    var towers = [].slice.call(document.querySelectorAll(".ld-tower"));
    var panel = $("ld-bpanel");
    var TAGWORD = { we: "we tested", docs: "their docs", user: "user report", broke: "broke", untested: "untested", derived: "derived" };
    function select(id) {
      var b = D.builds[id]; if (!b || !panel) return;
      towers.forEach(function (t) { t.classList.toggle("sel", t.getAttribute("data-build") === id); });
      var stars = b.stars != null
        ? '<b class="ld-stars">' + commas(b.stars) + '</b> <span class="wp-tag t-' + esc(b.tag) + '">' +
          esc(TAGWORD[b.tag] || b.tag) + '</span> <span class="ld-meta">GitHub stars · checked ' + esc(b.date) + '</span>'
        : '<span class="ld-meta">No GitHub star count recorded.</span>';
      var repo = b.url ? '<a class="wp-btn" href="' + esc(b.url) + '" rel="noopener">Repository</a>' : "";
      panel.innerHTML =
        '<h2 id="ld-b-name">' + esc(b.name) + '</h2>' +
        '<p class="ld-kind"><span class="wp-pill p-ink">' + esc(b.kind) + '</span></p>' +
        '<p class="ld-b-stars">' + stars + '</p>' +
        '<p class="ld-summary">' + esc(b.summary) + '</p>' +
        '<div class="ld-panel-links">' + repo + '<a class="wp-btn" id="ld-b-link" href="/builds/' + esc(id) + '/">Build page</a></div>';
    }
    towers.forEach(function (t) {
      t.addEventListener("click", function (e) { e.preventDefault(); select(t.getAttribute("data-build")); });
    });
    select(D.default);
  }
})();