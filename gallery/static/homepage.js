// Homepage previews: each one is the page at a desktop size (1440×900) in a frame, scaled down
// to fit its box; and on a homepage's own page, the theme picker swaps which theme it wears.
// External on purpose: the site's Content-Security-Policy allows no inline script.
(function () {
  function fit() {
    document.querySelectorAll(".hp-scale").forEach(function (box) {
      var f = box.querySelector("iframe");
      if (f) f.style.transform = "scale(" + box.clientWidth / 1440 + ")";
    });
  }
  window.addEventListener("resize", fit);
  document.addEventListener("DOMContentLoaded", fit);
  if (document.readyState !== "loading") fit();
  document.addEventListener("change", function (ev) {
    var sel = ev.target.closest("[data-hp-theme]");
    if (!sel) return;
    var f = document.querySelector("[data-hp-frame]");
    if (f) f.src = "in/" + sel.value + ".html";
  });
})();
