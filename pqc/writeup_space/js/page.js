// Page chrome, as on zlaabsi.github.io: theme toggle (remembered), the
// floating toggle and the back-to-top link once the header has scrolled away,
// heading anchors, and the share menu. No dependency, no network.

(function () {
  var root = document.documentElement;
  var toggle = document.getElementById("theme-toggle");
  var float = document.getElementById("theme-toggle-float");
  var top = document.getElementById("top-link");

  function flip() {
    var dark = root.dataset.theme === "dark";
    root.dataset.theme = dark ? "light" : "dark";
    try {
      localStorage.setItem("pref-theme", dark ? "light" : "dark");
    } catch (e) {}
  }
  if (toggle) toggle.addEventListener("click", flip);
  if (float) float.addEventListener("click", flip);

  if (float && toggle && "IntersectionObserver" in window) {
    new IntersectionObserver(function (entries) {
      float.classList.toggle("is-visible", !entries[0].isIntersecting);
    }).observe(toggle);
  }

  // On a narrow screen the two floating buttons sit on top of the text. They
  // step aside while the reader scrolls down and come back on the way up.
  var lastY = window.scrollY;
  window.addEventListener(
    "scroll",
    function () {
      var y = window.scrollY;
      if (Math.abs(y - lastY) > 6) {
        document.body.classList.toggle("is-reading", y > lastY && y > 200);
        lastY = y;
      }
    },
    { passive: true }
  );

  window.addEventListener(
    "scroll",
    function () {
      if (!top) return;
      var on = root.scrollTop > 800 || document.body.scrollTop > 800;
      top.style.visibility = on ? "visible" : "hidden";
      top.style.opacity = on ? "1" : "0";
    },
    { passive: true }
  );

  document.querySelectorAll(".post-content h2[id], .post-content h3[id]").forEach(function (hd) {
    var a = document.createElement("a");
    a.hidden = true;
    a.className = "anchor";
    a.setAttribute("aria-hidden", "true");
    a.href = "#" + hd.id;
    a.textContent = "#";
    hd.appendChild(a);
  });

  document.querySelectorAll(".share-top").forEach(function (box) {
    var url = location.href.split("#")[0];
    var title = document.title;
    box.querySelectorAll("a[data-share]").forEach(function (a) {
      var kind = a.dataset.share;
      if (kind === "x") a.href = "https://x.com/intent/post?text=" + encodeURIComponent(title) + "&url=" + encodeURIComponent(url);
      if (kind === "linkedin") a.href = "https://www.linkedin.com/sharing/share-offsite/?url=" + encodeURIComponent(url);
      if (kind === "email") a.href = "mailto:?subject=" + encodeURIComponent(title) + "&body=" + encodeURIComponent(url);
    });
    var copy = box.querySelector("button[data-share=copy]");
    if (copy && navigator.clipboard) {
      copy.hidden = false;
      copy.addEventListener("click", function () {
        navigator.clipboard.writeText(url).then(function () {
          copy.classList.add("is-copied");
          setTimeout(function () {
            copy.classList.remove("is-copied");
          }, 1400);
        });
      });
    }
  });
})();
