// Mounts every <figure data-fig="name"> on the page, lazily, the first
// time it approaches the viewport. One module per figure, loaded on demand.

// This loader is requested as index.js?v=…. The same version is passed on to
// each figure module, so that bumping it in the two pages refreshes them too.
const VERSION = new URL(import.meta.url).search;
const NAMES = ["pipeline", "suites", "trajectory", "ab", "moe", "dpo", "ctf", "mcq", "pqc", "anatomy", "cryptobench", "cab"];
const FIGURES = Object.fromEntries(NAMES.map((name) => [name, () => import(`./fig-${name}.js${VERSION}`)]));

async function mount(fig) {
  const stage = fig.querySelector(".ol-stage");
  const name = fig.dataset.fig;
  if (!stage || stage.dataset.mounted) return;
  stage.dataset.mounted = "1";
  try {
    if (!FIGURES[name]) throw new Error(`unknown figure "${name}"`);
    const mod = await FIGURES[name]();
    await mod.default(stage, { ...fig.dataset });
    stage.classList.remove("is-loading");
  } catch (err) {
    stage.classList.remove("is-loading");
    stage.innerHTML = `<div class="ol-error">This interactive figure could not be loaded (${String(err.message || err)}). The surrounding text describes what it shows.</div>`;
    console.error("[figure]", name, err);
  }
}

function init() {
  const figs = [...document.querySelectorAll("figure[data-fig]")];
  if (!("IntersectionObserver" in window)) return figs.forEach(mount);
  const io = new IntersectionObserver(
    (entries) => {
      for (const e of entries) {
        if (e.isIntersecting) {
          io.unobserve(e.target);
          mount(e.target);
        }
      }
    },
    { rootMargin: "600px 0px" }
  );
  figs.forEach((f) => io.observe(f));
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
