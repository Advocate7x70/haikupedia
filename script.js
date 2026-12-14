/* Haikupedia: tiny vanilla JS enhancements. The haiku markup in index.html is the data. */
(function () {
  "use strict";
  var SITE = "https://haikupedia.net/";

  function text(el) { return el ? el.textContent.trim() : ""; }

  var toastEl = document.getElementById("toast"), toastTimer;
  function toast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.classList.remove("show"); }, 1800);
  }
  function copy(str) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(str).then(function () { toast("Link copied. Go forth and cite."); });
    }
    var ta = document.createElement("textarea");
    ta.value = str; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); toast("Link copied. Go forth and cite."); }
    catch (e) { window.prompt("Copy this link:", str); }
    document.body.removeChild(ta);
    return Promise.resolve();
  }

  var le = document.getElementById("last-edited");
  if (le) {
    var d = new Date();
    le.textContent = d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) +
      ", at " + d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) +
      " (probably by Dale, counting on his fingers)";
  }

  var toggle = document.getElementById("menu-toggle");
  var closeBtn = document.getElementById("menu-close");
  function closeMenu() { document.body.classList.remove("menu-open"); if (toggle) toggle.setAttribute("aria-expanded", "false"); }
  function openMenu() { document.body.classList.add("menu-open"); if (toggle) toggle.setAttribute("aria-expanded", "true"); }
  if (toggle) {
    toggle.addEventListener("click", function (e) {
      e.stopPropagation();
      if (document.body.classList.contains("menu-open")) closeMenu();
      else openMenu();
    });
  }
  if (closeBtn) closeBtn.addEventListener("click", function (e) { e.stopPropagation(); closeMenu(); });
  var backdrop = document.getElementById("menu-backdrop");
  if (backdrop) backdrop.addEventListener("click", function (e) { e.preventDefault(); closeMenu(); });
  document.addEventListener("click", function (e) {
    if (document.body.classList.contains("menu-open") && !e.target.closest("#sidebar") && !e.target.closest("#menu-toggle")) closeMenu();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeMenu();
  });
  document.querySelectorAll("#sidebar a").forEach(function (a) {
    a.addEventListener("click", closeMenu);
  });

  var copyPage = document.getElementById("copy-page-link");
  if (copyPage) copyPage.addEventListener("click", function (e) {
    e.preventDefault();
    copy(location.href.split("#")[0]);
  });
  var donate = document.getElementById("donate-link");
  if (donate) donate.addEventListener("click", function () { toast("Thank you! Your 3 syllables have been received."); closeMenu(); });

  // ---- submit form: POST to Google Forms via hidden iframe, then show thanks ----
  var form = document.getElementById("submit-form");
  var thanks = document.getElementById("thanks-box");
  var iframe = document.getElementById("hidden_iframe");
  var submitBtn = document.getElementById("submit-btn");
  if (form && thanks) {
    var awaiting = false;
    function showThanks() {
      if (!awaiting) return;
      awaiting = false;
      document.body.classList.add("submitted");
      thanks.classList.add("show");
      thanks.scrollIntoView({ behavior: "smooth", block: "center" });
      if (submitBtn) submitBtn.disabled = false;
    }
    form.addEventListener("submit", function () {
      if (!form.checkValidity()) return;
      awaiting = true;
      if (submitBtn) submitBtn.disabled = true;
      setTimeout(showThanks, 900);
    });
    if (iframe) iframe.addEventListener("load", function () {
      if (awaiting) showThanks();
    });
  }

  // per-haiku pages: "Copy link" button (static pages from scripts/build_pages.py)
  document.querySelectorAll("[data-copy-url]").forEach(function (b) {
    b.addEventListener("click", function () { copy(b.getAttribute("data-copy-url")); });
  });

  var list = document.getElementById("haiku-list");
  if (!list) return;
  // the main list first (its first card is the featured article), then the original-2011 archive list
  var cards = Array.prototype.slice.call(document.querySelectorAll("#haiku-list .haiku, #archive-list .haiku"));

  function slugify(s) {
    return s.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
      .replace(/&/g, " and ").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "haiku";
  }
  function pageUrl(id) { return SITE + "#" + id; }
  // Per-haiku page path. Must match page_slug() in scripts/build_pages.py.
  function pageSlug(card, title) {
    var o = card.getAttribute("data-page");
    return o ? slugify(o) : slugify(title.replace(/['\u2018\u2019\u02bc]/g, ""));
  }

  // ---- enhance every card: id anchor, linked title, share buttons ----
  var used = {};
  cards.forEach(function (card) {
    var titleEl = card.querySelector(".title");
    var linesEl = card.querySelector(".lines");
    var title = text(titleEl);
    var id = card.getAttribute("data-slug") || slugify(title), base = id, n = 2;
    while (used[id] || (document.getElementById(id) && document.getElementById(id) !== card)) { id = base + "-" + n++; }
    used[id] = true;
    card.id = id;
    card.setAttribute("data-title", title.toLowerCase());
    // current haiku (not the 2011 archive) -> links and shares point at /haiku/<slug>/
    var pageHref = card.closest("#haiku-list") ? "haiku/" + pageSlug(card, title) + "/" : "";
    card.setAttribute("data-page-href", pageHref);
    var shareUrl = pageHref ? SITE + pageHref : pageUrl(id);

    if (titleEl && !titleEl.querySelector("a")) {
      var a = document.createElement("a");
      a.href = pageHref || "#" + id; a.textContent = title; a.title = "Permalink to " + title;
      titleEl.textContent = ""; titleEl.appendChild(a);
    }
    var otd = card.getAttribute("data-onthisday");
    if (otd && titleEl) {
      var otdEl = document.createElement("div");
      otdEl.className = "onthisday";
      var otdB = document.createElement("b"); otdB.textContent = "On this day:";
      otdEl.appendChild(otdB); otdEl.appendChild(document.createTextNode(" " + otd));
      titleEl.parentNode.insertBefore(otdEl, titleEl.nextSibling);
    }
    var lines = text(linesEl);
    card.setAttribute("data-lines", lines);

    var actions = document.createElement("div");
    actions.className = "actions";
    var copyBtn = document.createElement("button");
    copyBtn.type = "button"; copyBtn.textContent = "\uD83D\uDD17 Copy link";
    copyBtn.setAttribute("aria-label", "Copy link to " + title);
    copyBtn.addEventListener("click", function () {
      if (!pageHref) history.replaceState(null, "", "#" + id);
      copy(shareUrl);
    });
    var x = document.createElement("a");
    x.textContent = "Share on X";
    x.target = "_blank"; x.rel = "noopener";
    x.setAttribute("aria-label", "Share " + title + " on X");
    x.href = "https://x.com/intent/post?text=" + encodeURIComponent(title + "\n\n" + lines + "\n\n") +
      "&url=" + encodeURIComponent(shareUrl) + "&via=haikupedia";
    actions.appendChild(copyBtn); actions.appendChild(x);
    card.appendChild(actions);
  });

  // ---- article count + reading time ----
  var countEl = document.getElementById("article-count");
  if (countEl) countEl.textContent = cards.length.toLocaleString();
  var rt = document.getElementById("read-time");
  if (rt) rt.textContent = Math.max(1, Math.round(cards.length * 4)).toLocaleString();

  // ---- today's featured article = newest (first) haiku ----
  var slot = document.getElementById("featured-slot");
  if (slot && cards[0]) {
    var f = cards[0];
    var fTitle = text(f.querySelector(".title"));
    var fLines = f.getAttribute("data-lines") || "";
    var srcA = f.querySelector(".source a");
    slot.innerHTML = "";
    var h = document.createElement("h3"); h.className = "tfa-title";
    var ha = document.createElement("a"); ha.href = f.getAttribute("data-page-href") || "#" + f.id; ha.textContent = fTitle; h.appendChild(ha);
    var p = document.createElement("p"); p.className = "tfa-lines"; p.textContent = fLines;
    var meta = document.createElement("p"); meta.className = "tfa-meta";
    meta.innerHTML = "Freshly condensed from the full-length article on " +
      (srcA ? '<a href="' + srcA.href + '" target="_blank" rel="noopener">Wikipedia</a>' : "Wikipedia") +
      ', which is roughly 9,000 syllables too long. (<a href="' + (f.getAttribute("data-page-href") || "#" + f.id) + '">Full article\u2026</a>)';
    slot.appendChild(h); slot.appendChild(p); slot.appendChild(meta);
  }

  // ---- highlight + scroll helper ----
  function highlight(card) {
    cards.forEach(function (c) { c.classList.remove("highlight"); });
    card.hidden = false;
    card.classList.add("highlight");
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(function () { card.classList.remove("highlight"); }, 2600);
  }
  function fromHash() {
    var id = decodeURIComponent(location.hash.slice(1));
    if (!id) return;
    var el = document.getElementById(id);
    if (el && el.classList.contains("haiku")) highlight(el);
  }
  window.addEventListener("hashchange", fromHash);
  if (location.hash) setTimeout(fromHash, 150);

  function pickRandom() {
    var pick = cards[Math.floor(Math.random() * cards.length)];
    if (!pick) return;
    history.replaceState(null, "", "#" + pick.id);
    highlight(pick);
  }

  // ---- random haiku ----
  var rand = document.getElementById("random-link");
  if (rand) rand.addEventListener("click", function (e) {
    e.preventDefault();
    closeMenu();
    pickRandom();
  });
  try {
    if (new URLSearchParams(location.search).get("random") === "1") {
      setTimeout(pickRandom, 200);
    }
  } catch (e) {}

  // ---- search filters by title ----
  var input = document.getElementById("search-input");
  var noRes = document.getElementById("no-results");
  function applySearch(q) {
    q = (q || "").trim().toLowerCase();
    var shown = 0;
    cards.forEach(function (c) {
      var match = !q || c.getAttribute("data-title").indexOf(q) !== -1;
      c.hidden = !match; if (match) shown++;
    });
    if (noRes) noRes.hidden = shown !== 0;
    var arch = document.getElementById("archive");
    if (arch) arch.hidden = !!q && !arch.querySelector(".haiku:not([hidden])");
    if (q && document.getElementById("articles") && window.scrollY < document.getElementById("articles").offsetTop - 200) {
      document.getElementById("articles").scrollIntoView({ behavior: "smooth" });
    }
  }
  if (input) {
    try {
      var preset = new URLSearchParams(location.search).get("q");
      if (preset) { input.value = preset; applySearch(preset); }
    } catch (e) {}
    input.addEventListener("input", function () { applySearch(input.value); });
    input.form && input.form.addEventListener("submit", function () {
      var first = cards.filter(function (c) { return !c.hidden; })[0];
      if (first && input.value.trim()) highlight(first);
    });
  }
})();
