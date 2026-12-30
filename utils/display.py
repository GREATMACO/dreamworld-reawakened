"""Optional extras on top of the original Dream World (ours): a settings page and the script that applies them.

Everything is off unless a player turns it on, and the choice stays in that browser (localStorage). Nothing is stored here.
"""

STORAGE_KEY = "dsd-display"

# Colour matrices that move the difference a colour blind player misses into channels they see.
_DEUTAN = "1 0 0 0 0  -.4375 1.4375 0 0 0  .2625 -.5625 1.3 0 0  0 0 0 1 0"
_TRITAN = "1.05 -.3825 .3325 0 0  0 1.2345 -.2345 0 0  0 0 1 0 0  0 0 0 1 0"

# On every page. It only acts on what is stored, so with no choice made the page is the same as before. The filter sits on the
# root element, the one place where it does not move fixed elements (the game on a phone held sideways is one).
DISPLAY_JS = """\
(function () {
  "use strict";
  var s;
  try { s = JSON.parse(localStorage.getItem("%(key)s")) || {}; } catch (e) { return; }
  var css = "", filters = [];
  if (s.colour === "redgreen" || s.colour === "blueyellow") filters.push("url(#dsd-cf)");
  if (s.colour === "grey") filters.push("grayscale(1)");
  if (s.contrast) filters.push("contrast(1.3)");
  if (filters.length) css += "html{filter:" + filters.join(" ") + "}";
  if (s.motion) css += "*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}";
  if (s.text) css += "body,body *{font-family:Verdana,Tahoma,sans-serif!important;letter-spacing:.04em!important;word-spacing:.12em!important}" +
    "p,li{line-height:1.6!important}";
  if (css) {
    var style = document.createElement("style");
    style.textContent = css;
    (document.head || document.documentElement).appendChild(style);
  }
  function ready() {
    if (s.colour === "redgreen" || s.colour === "blueyellow") {
      document.body.insertAdjacentHTML("beforeend", '<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" style="position:absolute" aria-hidden="true">' +
        '<filter id="dsd-cf" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="' +
        (s.colour === "redgreen" ? "%(deutan)s" : "%(tritan)s") + '"/></filter></svg>');
    }
    if (s.time) clock();
  }
  function clock() {
    var box = document.createElement("div"), end = 0;
    box.id = "dsd-time";
    box.setAttribute("role", "timer");
    box.style.cssText = "position:fixed;top:6px;right:6px;z-index:2147482000;padding:4px 10px;background:#1d1b1a;color:#f4efe9;font:700 16px/1.4 Arial,sans-serif;display:none";
    document.body.appendChild(box);
    function ask() {
      fetch("/api/?p=pdw.home.dsd_time", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (v) {
        end = v && v.left > 0 ? Date.now() + v.left * 1000 : 0;
      }, function () {});
    }
    ask();
    setInterval(ask, 60000);
    setInterval(function () {
      var left = Math.round((end - Date.now()) / 1000);
      box.style.display = left > 0 ? "block" : "none";
      if (left > 0) box.textContent = Math.floor(left / 60) + ":" + ("0" + left %% 60).slice(-2) + " left";
    }, 1000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready); else ready();
})();
""" % {"key": STORAGE_KEY, "deutan": _DEUTAN, "tritan": _TRITAN}

_SWITCHES = (
    ("motion", "Less movement", "Menus and pages. The game itself keeps moving."),
    ("contrast", "Stronger contrast", "Pages and game."),
    ("text", "Easier text", "Wider letters on pages, not inside the game."),
    ("time", "Time left", "A small clock for your hour in the Dream World."),
)

_ROWS = "".join(
    f'<label class="row"><input type="checkbox" name="{name}"><span><b>{title}</b><small>{hint}</small></span></label>'
    for name, title, hint in _SWITCHES)

OPTIONS_PAGE = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Display options | Dream World fan server</title>
<script src="/dsd-display.js"></script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#3a3634;font:15px/1.4 Arial,Helvetica,sans-serif;color:#1d1b1a;padding:16px}}
main{{max-width:520px;margin:0 auto;background:#fff;border-top:6px solid #f15a24;padding:20px}}
h1{{font-size:24px;line-height:1.15;margin-bottom:14px}}
.presets{{display:flex;gap:8px;margin-bottom:8px}}
button{{flex:1;min-height:48px;border:2px solid #1d1b1a;background:#fff;color:#1d1b1a;font:700 15px Arial,sans-serif;cursor:pointer}}
button[aria-pressed=true]{{background:#1d1b1a;color:#fff}}
.row{{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid #ddd;cursor:pointer}}
input[type=checkbox]{{width:22px;height:22px;flex:none;accent-color:#c2410c}}
b,small{{display:block}}small{{color:#555;font-size:13px}}
select{{display:block;width:100%;min-height:44px;margin-top:6px;font:16px Arial,sans-serif}}
.colour{{display:block;padding:12px 0;border-bottom:1px solid #ddd}}
p{{margin-top:12px;font-size:13px;color:#555}}a{{color:#a3360a;font-weight:700}}
:focus-visible{{outline:3px solid #005fcc;outline-offset:2px}}
</style></head><body><main>
<h1>How should your Dream World look?</h1>
<div class="presets"><button type="button" data-preset="original">Original</button><button type="button" data-preset="extras">With extras</button></div>
<form>{_ROWS}
<label class="colour"><b>Colours</b><select name="colour"><option value="">As in the original</option><option value="redgreen">Red and green easier to tell apart</option><option value="blueyellow">Blue and yellow easier to tell apart</option><option value="grey">Grey</option></select></label>
</form>
<p role="status" id="state">Saved in this browser only.</p>
<p><a href="/">Back to the Dream World</a></p>
</main>
<noscript><p>This page needs JavaScript.</p></noscript>
<script>
(function () {{
  var form = document.querySelector("form"), key = "{STORAGE_KEY}", names = ["motion", "contrast", "text", "time"];
  var extras = {{ motion: true, contrast: true, text: true, time: true, colour: "" }};
  if (window.parent !== window) window.parent.postMessage("dsd-dw-narrow", "*"); // our website's frame: this page fits a phone
  function read() {{ try {{ return JSON.parse(localStorage.getItem(key)) || {{}}; }} catch (e) {{ return {{}}; }} }}
  function show(s) {{
    names.forEach(function (n) {{ form.elements[n].checked = !!s[n]; }});
    form.elements.colour.value = s.colour || "";
    var on = names.filter(function (n) {{ return s[n]; }}).length;
    document.querySelector("[data-preset=original]").setAttribute("aria-pressed", !on && !s.colour);
    document.querySelector("[data-preset=extras]").setAttribute("aria-pressed", on === names.length);
  }}
  function save(s) {{
    try {{ localStorage.setItem(key, JSON.stringify(s)); }} catch (e) {{
      document.getElementById("state").textContent = "This browser does not allow saving here.";
      return;
    }}
    location.reload(); // the script in the head applies the new choice
  }}
  form.addEventListener("change", function () {{
    var s = {{ colour: form.elements.colour.value }};
    names.forEach(function (n) {{ s[n] = form.elements[n].checked; }});
    save(s);
  }});
  document.querySelectorAll("[data-preset]").forEach(function (b) {{
    b.addEventListener("click", function () {{ save(b.dataset.preset === "extras" ? extras : {{}}); }});
  }});
  show(read());
}})();
</script></body></html>
"""
