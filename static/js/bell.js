/* The small notifications bell in the top bar: opens a dropdown with the player's latest level-ups. */
(function () {
  "use strict";
  var toggle = document.getElementById("bell-toggle");
  var panel = document.getElementById("bell-panel");
  if (!toggle || !panel) return;

  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    if (open) document.dispatchEvent(new CustomEvent("menu-open", { detail: "bell" }));
  }
  toggle.addEventListener("click", function () { setOpen(panel.hidden); });
  document.addEventListener("menu-open", function (e) { if (e.detail !== "bell") setOpen(false); });
  document.addEventListener("click", function (e) { if (!panel.hidden && !panel.contains(e.target) && !toggle.contains(e.target)) setOpen(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) { setOpen(false); toggle.focus(); } });
})();
