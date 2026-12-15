  /* The last theme shown, painted before first paint. The inlined Kanagawa
     below only covers a visitor with nothing remembered; for anyone on a light
     scheme it was a dark flash, fading out while themes.json (~260KB) loaded.
     No fade on this first paint — html.first is cleared once loadThemes lands. */
  try {
    var c = JSON.parse(localStorage.getItem("dash.theme.last") || "null");
    if (c && c.bg) {
      var r = document.documentElement.style;
      ["bg","surface","line","dim","mid","fg","soft","accent"].forEach(function (k) {
        if (c[k]) r.setProperty("--" + k, c[k]);
      });
      if (c.overprint) r.setProperty("--overprint", c.overprint);
    }
  } catch (e) {}
  document.documentElement.classList.add("first");
