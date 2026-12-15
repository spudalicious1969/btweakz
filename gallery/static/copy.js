// Copy buttons: <button data-copy="ID"> puts the text of #ID on the clipboard.
// External on purpose: the site's Content-Security-Policy allows no inline script.
document.addEventListener("click", function (ev) {
  var btn = ev.target.closest("[data-copy]");
  if (!btn) return;
  var src = document.getElementById(btn.getAttribute("data-copy"));
  if (!src) return;
  var label = btn.getAttribute("data-label") || btn.textContent;
  btn.setAttribute("data-label", label);
  function done(ok) {
    btn.textContent = ok ? "Copied" : "Couldn't copy";
    setTimeout(function () { btn.textContent = label; }, 1800);
  }
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(src.textContent).then(function () { done(true); }, function () { done(false); });
  } else {
    done(false);
  }
});
