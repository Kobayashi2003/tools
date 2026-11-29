"use strict";

const indexTheme = (() => {
  const key = "audio-index:theme";
  const system = matchMedia("(prefers-color-scheme: light)");
  let choice = "system";

  try {
    const saved = localStorage.getItem(key);
    if (saved === "light" || saved === "dark") choice = saved;
  } catch {
    // A local file can be opened with browser storage disabled.
  }

  function apply() {
    document.documentElement.dataset.theme = choice === "system"
      ? (system.matches ? "light" : "dark")
      : choice;
  }

  apply();
  system.addEventListener("change", () => {
    if (choice === "system") apply();
  });

  return {
    bind(select) {
      select.value = choice;
      select.addEventListener("change", () => {
        choice = select.value;
        apply();
        try { localStorage.setItem(key, choice); } catch {}
      });
    }
  };
})();
