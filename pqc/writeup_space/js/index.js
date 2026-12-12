// Lazy loader for Crypto-Frontier V4 interactive figures.
// Each figure lives in its own ES module (`js/fig-*.js`) exporting `default function mount(root, data)`
// so both humans and coding agents (e.g. Claude Code) can edit any figure independently.

const MODULES = {
  suites: () => import("./fig-suites.js"),
  "moe-soup": () => import("./fig-moe-soup.js"),
  "ab-hacking": () => import("./fig-ab-hacking.js"),
  pipeline: () => import("./fig-pipeline.js"),
  "blind-ctf": () => import("./fig-blind-ctf.js"),
};

let dataPromise = null;
function getData() {
  if (!dataPromise) {
    dataPromise = fetch("./data/benchmarks.json").then((r) => {
      if (!r.ok) throw new Error(`Failed to load benchmarks.json (${r.status})`);
      return r.json();
    });
  }
  return dataPromise;
}

async function mountOne(stage) {
  if (stage.dataset.mounted) return;
  stage.dataset.mounted = "1";
  const key = stage.dataset.fig;
  const loader = MODULES[key];
  if (!loader) return;
  try {
    const [mod, data] = await Promise.all([loader(), getData()]);
    stage.classList.remove("is-loading");
    mod.default(stage, data);
  } catch (err) {
    stage.classList.remove("is-loading");
    stage.innerHTML = `<div style="padding:1.5rem;color:var(--ol-ink2)">Figure "${key}" failed to load: ${err.message}</div>`;
    console.error(err);
  }
}

const stages = document.querySelectorAll(".ol-stage[data-fig]");
if ("IntersectionObserver" in window) {
  const io = new IntersectionObserver(
    (entries) => {
      for (const e of entries) {
        if (e.isIntersecting) {
          io.unobserve(e.target);
          mountOne(e.target);
        }
      }
    },
    { rootMargin: "220px" }
  );
  stages.forEach((el) => io.observe(el));
} else {
  stages.forEach(mountOne);
}
