// Glossary, three ways, from the one list that is in the page (#glossary-list).
//
// 1. A term marked in the text (a.gl) shows its definition in a small card
//    when it is pointed at, focused or tapped. A tap or a click pins the card.
// 2. On a wide screen, the article has a column in its left margin that lists
//    the definitions of the marked terms currently on screen, in reading
//    order: the reader does not have to ask.
// 3. Without JavaScript none of this runs, and each term is a plain link to
//    its entry in the Glossary section.

(function () {
  var list = document.getElementById("glossary-list");
  var marks = [].slice.call(document.querySelectorAll("a.gl[data-gl]"));
  if (!list || !marks.length) return;

  var defs = {};
  [].forEach.call(list.querySelectorAll("dt[id]"), function (dt) {
    var dd = dt.nextElementSibling;
    if (dd) defs[dt.id.replace(/^gl-/, "")] = { term: dt.textContent, text: dd.textContent };
  });

  /* ---------- the folded section ---------- */

  // The Glossary section is folded by default. A link to it, or to one of its
  // entries, opens it first, so that the target exists on the page.
  var fold = document.getElementById("glossary-fold");
  function openForHash() {
    var h = location.hash;
    if (!fold || !(h === "#glossary" || h.indexOf("#gl-") === 0)) return;
    fold.open = true;
    var target = document.getElementById(h.slice(1));
    if (target) target.scrollIntoView({ block: "start" });
  }
  window.addEventListener("hashchange", openForHash);
  openForHash();

  /* ---------- the card ---------- */

  var card = document.createElement("div");
  card.className = "gl-pop";
  card.setAttribute("role", "tooltip");
  card.id = "gl-pop";
  card.hidden = true;
  document.body.appendChild(card);
  var shown = null;
  var pinned = false;

  function place(a) {
    var r = a.getBoundingClientRect();
    var w = Math.min(340, document.documentElement.clientWidth - 24);
    card.style.width = w + "px";
    var left = Math.max(12, Math.min(r.left, document.documentElement.clientWidth - w - 12));
    card.style.left = left + window.scrollX + "px";
    card.style.top = "0px";
    var h = card.offsetHeight;
    var below = r.bottom + 8 + h < window.innerHeight;
    card.style.top = (below ? r.bottom + 8 : Math.max(8, r.top - h - 8)) + window.scrollY + "px";
  }

  function show(a, pin) {
    var d = defs[a.dataset.gl];
    if (!d) return;
    if (shown && shown !== a) shown.removeAttribute("aria-describedby");
    shown = a;
    pinned = !!pin;
    card.innerHTML = "";
    var b = document.createElement("b");
    b.textContent = d.term;
    var p = document.createElement("span");
    p.textContent = d.text;
    card.appendChild(b);
    card.appendChild(p);
    card.hidden = false;
    card.classList.toggle("is-pinned", pinned);
    a.setAttribute("aria-describedby", "gl-pop");
    place(a);
  }

  function hide() {
    if (shown) shown.removeAttribute("aria-describedby");
    shown = null;
    pinned = false;
    card.hidden = true;
  }

  marks.forEach(function (a) {
    a.addEventListener("pointerenter", function (ev) {
      if (ev.pointerType === "mouse" && !pinned) show(a, false);
    });
    a.addEventListener("pointerleave", function (ev) {
      if (ev.pointerType === "mouse" && !pinned) hide();
    });
    a.addEventListener("focus", function () {
      if (!pinned) show(a, false);
    });
    a.addEventListener("blur", function () {
      if (!pinned) hide();
    });
    // A click does not leave the sentence: it pins the card, or lets go of it.
    a.addEventListener("click", function (ev) {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
      ev.preventDefault();
      if (pinned && shown === a) hide();
      else show(a, true);
    });
  });
  document.addEventListener("click", function (ev) {
    if (pinned && !card.contains(ev.target) && !(ev.target.closest && ev.target.closest("a.gl"))) hide();
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && shown) hide();
  });
  window.addEventListener("resize", hide);

  /* ---------- the margin column ---------- */

  var column = document.querySelector(".gl-margin");
  if (!column || !("IntersectionObserver" in window)) return;
  var box = column.querySelector("dl");
  var wide = window.matchMedia("(min-width: 1280px)");
  var visible = new Set();
  var current = "";
  var MAX = 5;

  function render() {
    if (!wide.matches) return;
    // Reading order, each term once, the first few only.
    var ids = [];
    marks.forEach(function (a) {
      if (visible.has(a) && ids.indexOf(a.dataset.gl) < 0 && ids.length < MAX) ids.push(a.dataset.gl);
    });
    // Between two passages with marked terms, the last definitions stay.
    if (!ids.length) return;
    var key = ids.join(",");
    if (key === current) return;
    current = key;
    box.innerHTML = "";
    ids.forEach(function (id) {
      var d = defs[id];
      if (!d) return;
      var dt = document.createElement("dt");
      dt.textContent = d.term;
      var dd = document.createElement("dd");
      dd.textContent = d.text;
      box.appendChild(dt);
      box.appendChild(dd);
    });
    // Never cut a definition in half: drop the last entries until what is left fits.
    while (column.scrollHeight > column.clientHeight + 1 && box.children.length > 2) {
      box.removeChild(box.lastChild);
      box.removeChild(box.lastChild);
    }
    column.classList.add("is-on");
  }

  // A term counts as on screen while it is in the upper two thirds of the window.
  var io = new IntersectionObserver(
    function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) visible.add(e.target);
        else visible.delete(e.target);
      });
      render();
    },
    { rootMargin: "-8% 0px -30% 0px" }
  );
  marks.forEach(function (a) {
    if (a.closest(".post-content")) io.observe(a);
  });
  // Next to the open Glossary section the column would only repeat it.
  new IntersectionObserver(function (entries) {
    column.classList.toggle("is-away", entries[0].isIntersecting);
  }).observe(fold || list);
  wide.addEventListener("change", render);
})();
