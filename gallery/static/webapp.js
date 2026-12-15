// The Web apps card: a userscript for an app the reader runs at their own address.
// Install links to the gallery server (/api/webapp/…/name.user.js, the address base64url in the
// path), which fills the address in; Tampermonkey takes over any link ending .user.js and shows
// its own Install page. The server keeps nothing and Apache doesn't log that path.
// Download and Copy do it all here in the browser instead (the page fetches this theme's baked
// script, its @match line a blank), for a computer where Install can't work. Nothing is sent.
// External on purpose: the site's Content-Security-Policy allows no inline script.
// The address rules match btweakz/webapps.py's normalise().
(function () {
  var BLANK = /^\/\/\s*@match\s+__BTWEAKZ_MATCH__\s*$/m;
  var cache = {};

  function normalise(raw) {
    var a = raw.trim();
    if (!a) throw new Error("Type its address first.");
    if (a.indexOf("://") < 0) a = "https://" + a;
    // `*.example.com` covers every subdomain (Tampermonkey's own wildcard); nothing wider.
    var wild = /^https?:\/\/\*\./.test(a), u;
    if (wild) a = a.replace("*.", "");
    // Checked as typed: the URL parser would quietly percent-encode a stray "*" into the host.
    if (/[*%\s"'<>\\]/.test(a)) throw new Error("“" + raw + "” doesn't look like a web address.");
    try { u = new URL(a); } catch (e) { throw new Error("“" + raw + "” doesn't look like a web address."); }
    var host = u.hostname;
    if (wild && host.indexOf(".") < 0)
      throw new Error("“" + raw + "”: a wildcard goes first, before a real domain (*.example.com).");
    if ((u.protocol !== "http:" && u.protocol !== "https:") || !host || host.indexOf("*") >= 0 ||
        !(host.indexOf(".") >= 0 || host.indexOf(":") >= 0 || u.port || host === "localhost"))
      throw new Error("“" + raw + "” doesn't look like a web address.");
    return u.protocol + "//" + (wild ? "*." : "") + u.host + u.pathname.replace(/\/+$/, "");
  }

  function addresses(text) {
    var out = [];
    text.split(/[\s,]+/).forEach(function (piece) {
      if (!piece) return;
      var n = normalise(piece);
      if (out.indexOf(n) < 0) out.push(n);
    });
    if (!out.length) throw new Error("Type its address first.");
    return out;
  }

  function template(src) {
    if (!cache[src]) cache[src] = fetch(src, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error("Couldn't fetch the script (" + r.status + ").");
      return r.text();
    });
    return cache[src];
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest("[data-webapp]");
    if (!btn) return;
    var panel = btn.closest(".panel"), box = panel.querySelector(".webapp");
    var pick = box.querySelector("[data-webapp-app]"), opt = pick.options[pick.selectedIndex];
    var input = box.querySelector("[data-webapp-address]"), msg = box.querySelector("[data-webapp-msg]");
    var where;
    msg.textContent = "";
    try { where = addresses(input.value); } catch (e) { msg.textContent = e.message; input.focus(); return; }
    var slug = box.getAttribute("data-slug"), file = "btweakz-" + slug + "-" + opt.value + ".user.js";
    if (btn.getAttribute("data-webapp") === "install") {
      var blob = btoa(where.join("\n")).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
      window.open("/api/webapp/" + slug + "/" + opt.value + "/" + blob + "/" + file, "_blank", "noopener");
      msg.textContent = "Tampermonkey opens its Install page in a new tab. No Tampermonkey? Install it first, then try again.";
      return;
    }
    var lines = where.map(function (a) { return "// @match        " + a + "/*"; }).join("\n");
    template(opt.getAttribute("data-src")).then(function (text) {
      var script = text.replace(BLANK, function () { return lines; });
      if (btn.getAttribute("data-webapp") === "copy") {
        return navigator.clipboard.writeText(script).then(function () {
          msg.textContent = "Copied. In Tampermonkey: Create a new script, select everything, paste, Save.";
        }, function () { msg.textContent = "Couldn't copy: try Download."; });
      }
      var url = URL.createObjectURL(new Blob([script], { type: "text/javascript" }));
      var a = document.createElement("a");
      a.href = url; a.download = file;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      msg.textContent = "Downloaded " + file + " for " + where.join(", ") + ".";
    }).catch(function (e) { msg.textContent = e.message; });
  });

  // Enter in the address box installs.
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Enter" || !ev.target.matches("[data-webapp-address]")) return;
    var b = ev.target.closest(".panel").querySelector('[data-webapp="install"]');
    if (b) b.click();
  });
})();
