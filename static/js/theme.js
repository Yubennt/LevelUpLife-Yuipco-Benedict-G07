/* Appearance picker: light or dark mode plus one solid accent colour.
   The choice is stored in this browser only (localStorage). The saved value is applied before first paint by the
   small script in base.html; this file wires up the panel and animates the switch. */
(function () {
  "use strict";
  var KEY = "lul-theme";
  var root = document.documentElement;
  var toggle = document.getElementById("theme-toggle");
  var panel = document.getElementById("theme-panel");
  if (!toggle || !panel) return;

  function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function save(s) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private mode: keep it for this page only */ } }

  var state = { mode: root.getAttribute("data-theme"), accent: root.getAttribute("data-accent") || "blue" };
  var fadeTimer;

  function mark() {
    panel.querySelectorAll("[data-mode]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode)); });
    panel.querySelectorAll("[data-accent]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.accent === state.accent)); });
  }
  function apply() {
    root.classList.add("theme-fade");                       // colours glide to the new theme instead of snapping
    clearTimeout(fadeTimer);
    fadeTimer = setTimeout(function () { root.classList.remove("theme-fade"); }, 450);
    root.setAttribute("data-theme", state.mode);
    root.setAttribute("data-accent", state.accent);
    mark(); save(state);
  }

  panel.addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return;
    if (b.dataset.mode) state.mode = b.dataset.mode;
    else if (b.dataset.accent) state.accent = b.dataset.accent;
    apply();
  });

  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    if (open) document.dispatchEvent(new CustomEvent("menu-open", { detail: "theme" }));
  }
  document.addEventListener("menu-open", function (e) { if (e.detail !== "theme") setOpen(false); });
  toggle.addEventListener("click", function () { setOpen(panel.hidden); });
  document.addEventListener("click", function (e) { if (!panel.hidden && !panel.contains(e.target) && !toggle.contains(e.target)) setOpen(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) { setOpen(false); toggle.focus(); } });

  mark();
})();
