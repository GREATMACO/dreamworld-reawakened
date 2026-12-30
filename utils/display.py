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
      if (left > 0) box.textContent = "__BEFORE__" + Math.floor(left / 60) + ":" + ("0" + left %% 60).slice(-2) + "__AFTER__";
    }, 1000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready); else ready();
})();
""" % {"key": STORAGE_KEY, "deutan": _DEUTAN, "tritan": _TRITAN}

# The words of the page, the footer link and the clock, per site language.
# Order: link, title, original, extras, then title and hint of each switch, colours, its four choices, saved, not saved, back,
# needs JavaScript, clock.
_KEYS = ("link", "title", "original", "extras", "motion", "motion_hint", "contrast", "contrast_hint", "text", "text_hint",
         "time", "time_hint", "colours", "c_none", "c_redgreen", "c_blueyellow", "c_grey", "saved", "blocked", "back", "noscript",
         "left")
_TEXTS = {
    "en": ("Display options", "How should your Dream World look?", "Original", "With extras",
           "Less movement", "Menus and pages. The game itself keeps moving.", "Stronger contrast", "Pages and game.",
           "Easier text", "Wider letters on pages, not inside the game.", "Time left", "A small clock for your hour in the Dream World.",
           "Colours", "As in the original", "Red and green easier to tell apart", "Blue and yellow easier to tell apart", "Grey",
           "Saved in this browser only.", "This browser does not allow saving here.", "Back to the Dream World",
           "This page needs JavaScript.", "{t} left"),
    "de": ("Anzeige", "Wie soll deine Traumwelt aussehen?", "Original", "Mit Extras",
           "Weniger Bewegung", "Menüs und Seiten. Das Spiel selbst bewegt sich weiter.", "Mehr Kontrast", "Seiten und Spiel.",
           "Leichter lesen", "Breitere Schrift auf Seiten, nicht im Spiel.", "Restzeit", "Eine kleine Uhr für deine Stunde in der Traumwelt.",
           "Farben", "Wie im Original", "Rot und Grün besser unterscheiden", "Blau und Gelb besser unterscheiden", "Grau",
           "Wird nur in diesem Browser gespeichert.", "Dieser Browser kann hier nichts speichern.", "Zurück zur Traumwelt",
           "Diese Seite braucht JavaScript.", "noch {t}"),
    "fr": ("Affichage", "À quoi doit ressembler ton Monde des Rêves ?", "Original", "Avec les extras",
           "Moins de mouvement", "Menus et pages. Le jeu, lui, continue de bouger.", "Plus de contraste", "Pages et jeu.",
           "Texte plus lisible", "Lettres plus larges sur les pages, pas dans le jeu.", "Temps restant", "Une petite horloge pour ton heure dans le Monde des Rêves.",
           "Couleurs", "Comme dans l'original", "Mieux distinguer le rouge et le vert", "Mieux distinguer le bleu et le jaune", "Gris",
           "Enregistré dans ce navigateur seulement.", "Ce navigateur ne permet pas d'enregistrer ici.", "Retour au Monde des Rêves",
           "Cette page a besoin de JavaScript.", "encore {t}"),
    "it": ("Visualizzazione", "Come vuoi il tuo Mondo dei sogni?", "Originale", "Con gli extra",
           "Meno movimento", "Menu e pagine. Il gioco continua a muoversi.", "Più contrasto", "Pagine e gioco.",
           "Testo più leggibile", "Lettere più larghe nelle pagine, non nel gioco.", "Tempo rimasto", "Un piccolo orologio per la tua ora nel Mondo dei sogni.",
           "Colori", "Come nell'originale", "Distinguere meglio rosso e verde", "Distinguere meglio blu e giallo", "Grigio",
           "Salvato solo in questo browser.", "Questo browser non permette di salvare qui.", "Torna al Mondo dei sogni",
           "Questa pagina richiede JavaScript.", "ancora {t}"),
    "es": ("Pantalla", "¿Cómo quieres tu Mundo de los Sueños?", "Original", "Con extras",
           "Menos movimiento", "Menús y páginas. El juego sigue moviéndose.", "Más contraste", "Páginas y juego.",
           "Texto más fácil", "Letras más anchas en las páginas, no en el juego.", "Tiempo restante", "Un pequeño reloj para tu hora en el Mundo de los Sueños.",
           "Colores", "Como en el original", "Distinguir mejor rojo y verde", "Distinguir mejor azul y amarillo", "Gris",
           "Se guarda solo en este navegador.", "Este navegador no permite guardar aquí.", "Volver al Mundo de los Sueños",
           "Esta página necesita JavaScript.", "quedan {t}"),
    "ja": ("表示設定", "ゆめのせかいの見た目をえらぼう", "オリジナル", "べんり機能あり",
           "うごきを少なく", "メニューとページ。ゲームの中はそのままうごきます。", "コントラストを強く", "ページとゲーム。",
           "文字を読みやすく", "ページの文字の間をひろげます。ゲームの中は変わりません。", "のこり時間", "ゆめのせかいにいられる1時間の時計です。",
           "色", "オリジナルのまま", "赤と緑を見分けやすく", "青と黄を見分けやすく", "グレー",
           "このブラウザーだけに保存されます。", "このブラウザーでは保存できません。", "ゆめのせかいにもどる",
           "このページには JavaScript が必要です。", "のこり {t}"),
    "ko": ("화면 설정", "꿈의 세계를 어떻게 볼까요?", "오리지널", "추가 기능 켜기",
           "움직임 줄이기", "메뉴와 페이지에만 적용돼요. 게임은 그대로 움직여요.", "대비 높이기", "페이지와 게임.",
           "읽기 쉬운 글자", "페이지 글자를 넓게 보여요. 게임 안은 그대로예요.", "남은 시간", "꿈의 세계에서 보내는 1시간을 알려 주는 작은 시계예요.",
           "색", "오리지널 그대로", "빨강과 초록을 더 잘 구분", "파랑과 노랑을 더 잘 구분", "회색",
           "이 브라우저에만 저장돼요.", "이 브라우저에서는 저장할 수 없어요.", "꿈의 세계로 돌아가기",
           "이 페이지는 JavaScript가 필요해요.", "{t} 남음"),
}


def texts(lang: str) -> dict[str, str]:
    return dict(zip(_KEYS, _TEXTS.get(lang, _TEXTS["en"]), strict=True))


def display_js(lang: str) -> str:
    """DISPLAY_JS with the clock's words in the visitor's language."""
    before, after = texts(lang)["left"].split("{t}")
    return DISPLAY_JS.replace("__BEFORE__", before).replace("__AFTER__", after)


def options_page(lang: str) -> str:
    """The settings page in the visitor's language."""
    t = texts(lang)
    rows = "".join(
        f'<label class="row"><input type="checkbox" name="{name}"><span><b>{t[name]}</b><small>{t[name + "_hint"]}</small></span></label>'
        for name in ("motion", "contrast", "text", "time"))
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>{t["link"]} | Dream World fan server</title>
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
<h1>{t["title"]}</h1>
<div class="presets"><button type="button" data-preset="original">{t["original"]}</button><button type="button" data-preset="extras">{t["extras"]}</button></div>
<form>{rows}
<label class="colour"><b>{t["colours"]}</b><select name="colour"><option value="">{t["c_none"]}</option><option value="redgreen">{t["c_redgreen"]}</option><option value="blueyellow">{t["c_blueyellow"]}</option><option value="grey">{t["c_grey"]}</option></select></label>
</form>
<p role="status" id="state">{t["saved"]}</p>
<p><a href="/">{t["back"]}</a></p>
</main>
<noscript><p>{t["noscript"]}</p></noscript>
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
      document.getElementById("state").textContent = "{t["blocked"]}";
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
