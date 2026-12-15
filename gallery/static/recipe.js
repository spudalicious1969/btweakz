// The Recipes card on a theme page: pick an app, see its text in this theme's colours, Copy or
// Download it. Every recipe's text is already on the page; this only shows the chosen one.
// External on purpose: the site's Content-Security-Policy allows no inline script.
document.addEventListener("change", function (ev) {
  var sel = ev.target.closest("[data-recipe-pick]");
  if (!sel) return;
  var box = sel.closest(".panel"), opt = sel.selectedOptions[0];
  box.querySelectorAll("[data-recipe]").forEach(function (pre) {
    pre.hidden = pre.getAttribute("data-recipe") !== sel.value;
  });
  box.querySelector("[data-recipe-copy]").setAttribute("data-copy", "recipe-" + sel.value);
  var dl = box.querySelector("[data-recipe-dl]");
  dl.setAttribute("href", opt.getAttribute("data-file"));
  dl.setAttribute("download", opt.getAttribute("data-name"));
  box.querySelector("[data-recipe-page]").setAttribute("href", "../../r/" + sel.value + "/");
  box.querySelector("[data-recipe-how]").textContent = opt.getAttribute("data-how");
});
