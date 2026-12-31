"""Find-and-replace patches for the site's text assets (JS, HTML, CSS).

They are applied each time a file is served (utils/assets.py).
"""
import html
import json
import re
from dataclasses import dataclass
from functools import cache

from config import ACCOUNT_PAGE, SUPPORTED_LANGUAGES
from utils.display import texts as display_texts
from utils.language import current_language


@dataclass(frozen=True)
class Substitution:
    """A simple find-and-replace patch for text assets."""

    old: bytes
    new: bytes


def _swf_embed_patch(lang: str) -> Substitution:
    """Point the SWF embed at the language's host instead of window.location."""
    return Substitution(b"lang:window.location", f"lang:'http://{lang}.pokemon-gl.com/'".encode())


# patch for Ruffle breaking the volume slider
_VOLUME_SLIDER_PATCHES = Substitution(
        b"return document[movieName];",
        b"return document.getElementById(movieName);",
    )


# The Dream Island's home button asks this popup first (utils/patching/return_home.py). The page calls it from
# the SWF; true means "popup is up, stay for now", and "Yes" tells the SWF to go home. Escape means No.
_RETURN_HOME_POPUP = """
window.dsdAskReturnHome = function () {
  var d = document.getElementById('dsd-home');
  if (!d) {
    var css = document.createElement('style');
    css.textContent = '#dsd-home{box-sizing:border-box;width:min(360px,calc(100% - 2em));margin:auto;padding:6px;'
      + 'border:3px solid #6b4a2b;border-radius:14px;background:#c9a978;color:#4a3220;text-align:center;'
      + 'font:700 16px/1.5 Verdana,Arial,sans-serif;box-shadow:0 8px 24px rgba(40,25,10,.45)}'
      + '#dsd-home::backdrop{background:rgba(40,28,16,.55)}'
      + '#dsd-home form{margin:0;padding:22px 16px 18px;border-radius:8px;background:#f6edd5}'
      + '#dsd-home p{margin:0 0 20px}'
      + '#dsd-home button{min-width:112px;margin:0 7px;padding:8px 14px;border:2px solid #6b4a2b;border-radius:20px;'
      + 'background:#fffaf0;color:#4a3220;font:inherit;cursor:pointer}'
      + '#dsd-home button[value=yes]{background:#8a5f35;color:#fffaf0}'
      + '#dsd-home button:hover{filter:brightness(1.1)}'
      + '#dsd-home button:focus-visible{outline:3px solid #2f6fb0;outline-offset:2px}';
    document.head.appendChild(css);
    d = document.createElement('dialog');
    d.id = 'dsd-home';
    d.setAttribute('aria-labelledby', 'dsd-home-q');
    d.innerHTML = '<form method="dialog"><p id="dsd-home-q">Do you really wish to return home?</p>'
      + '<button value="yes">Yes</button><button value="no" autofocus>No</button></form>';
    d.addEventListener('close', function () {
      var game = document.getElementById('flashcontent');
      if (d.returnValue !== 'yes' || !game || !game.dsdReturnHome) return;
      var goHome = function () { game.dsdReturnHome(true); };
      if (window.dsdGoHome) window.dsdGoHome(goHome); else goHome();
    });
    document.body.appendChild(d);
  }
  if (!d.showModal) return false;
  d.returnValue = 'no';
  if (!d.open) d.showModal();
  return true;
};
"""
_GAME_ATTRIBUTES = b'var attributes = { id:"flashcontent" };'
_RETURN_HOME_PATCH = Substitution(_GAME_ATTRIBUTES, _GAME_ATTRIBUTES + _RETURN_HOME_POPUP.encode())


# The Privacy Settings dialog of the profile page says the settings live on Pokemon.com. They live on our account
# page (ACCOUNT_PAGE) now, so the text and the link say so. Other languages keep their text.
_PRIVACY_DIALOG_TEXT = {
    "en": (
        'Your PGL privacy settings are managed on your Pokemon.com Profile page. To view and change your settings, please visit Pokemon.com.<br />'
        'Visit Pokemon.com now: <a href="http://www.pokemon.com">http://www.pokemon.com</a><br />',
        'Your privacy settings are managed on your Dream World account page. You can change them there at any time.<br />'
        'Open it now: <a href="{page}">Account page</a><br />',
    ),
    "de": (
        'Du kannst deine PGL-Privateinstellungen auf deiner pokemon.de Profilseite kontrollieren. Besuche <a href="http://www.pokemon.de.">http://www.pokemon.de.</a> '
        'Dort kannst du je eine Spielsynchro ID pro Spielesoftware Pokémon Schwarze Edition und Weiße Edition registrieren.',
        'Deine Privateinstellungen verwaltest du auf deiner Dream-World-Kontoseite. Du kannst sie dort jederzeit ändern.<br />'
        'Jetzt öffnen: <a href="{page}">Kontoseite</a>',
    ),
    "es": (
        'La configuración de tu nivel de privacidad de PGL está definida en tu página de perfil de pokemon.es. Para ver y modificar tu configuración, dirígete a pokemon.es.<br />'
        'Visita pokemon.es ahora:<br /><a href="http://www.pokemon.es">http://www.pokemon.es</a>',
        'Tu configuración de privacidad se gestiona en la página de tu cuenta de Dream World. Puedes cambiarla allí en cualquier momento.<br />'
        'Abrirla ahora: <a href="{page}">Página de la cuenta</a>',
    ),
    "fr": (
        'Vos paramètres de confidentialité pour le PGL sont définis dans votre profil sur pokemon.fr. Pour voir ou changer vos paramètres, veuilez vous rendre sur pokemon.fr.<br />'
        'Visitez pokemon.fr maintenant : <a href="http://www.pokemon.fr">http://www.pokemon.fr</a>',
        'Vos paramètres de confidentialité se gèrent sur la page de votre compte Dream World. Vous pouvez les modifier à tout moment.<br />'
        'Ouvrir maintenant : <a href="{page}">Page du compte</a>',
    ),
    "it": (
        'Per controllare o modificare le impostazioni del livello di privacy del tuo account, vai al tuo profilo in <a href="http://www.pokemon.it.">http://www.pokemon.it.</a>',
        'Le impostazioni della privacy si gestiscono nella pagina del tuo account Dream World. Puoi cambiarle lì in qualsiasi momento.<br />'
        'Aprila ora: <a href="{page}">Pagina dell\'account</a>',
    ),
}


def _privacy_dialog_subs(lang: str) -> tuple[Substitution, ...]:
    """Point the Privacy Settings dialog of the profile page at the account page."""
    if not ACCOUNT_PAGE or lang not in _PRIVACY_DIALOG_TEXT:
        return ()
    old, new = _PRIVACY_DIALOG_TEXT[lang]
    return (Substitution(old.encode(), new.format(page=html.escape(ACCOUNT_PAGE, quote=True)).encode()),)


# An account without a game: the 2012 site had a demo with Fennel's Munna for it, this server has none. The front page answered a click
# on the Dream World with "Next access available: in NaN hours", and the pages that need a game sent the player to "New user? Sign up
# here". With ACCOUNT_PAGE both lead to the page where the game is added.
_NO_GAME_PAGES = (
    Substitution(
        b"      if (that.level == PGL.NOT_SIGNED_UP && ",
        f"      if (that.level == PGL.TRIAL && /^\\/(pdw|customize|mailer)\\//.test(location.pathname)) {{\n"
        f"        location.replace({json.dumps(ACCOUNT_PAGE)});\n"
        "      }\n".encode() + b"      if (that.level == PGL.NOT_SIGNED_UP && "),
) if ACCOUNT_PAGE else ()
_NO_GAME_CLICK = (
    Substitution(
        b"  onPDWClick: function(event) {\n",
        b"  onPDWClick: function(event) {\n"
        + f"    if (this.level == PGL.TRIAL) {{ location = {json.dumps(ACCOUNT_PAGE)}; return false; }}\n".encode()),
) if ACCOUNT_PAGE else ()
# The sentence that offers the demo. The next one says that a game has to be registered, and stays.
_DEMO_OFFER = {
    "ja": "ポケモンドリームワールドを体験版でお楽しみいただけます。<br />",
    "en": "You can play the demo version in the Pok\u00e9mon Dream World.<br />",
    "fr": "Vous pouvez jouer \u00e0 la version d'essai du Pok\u00e9mon Dream World.<br />",
    "it": "Divertiti a giocare con<br />la modalit\u00e0 demo!<br />",
    "de": "Du kannst eine Demoversion der Pok\u00e9mon Dream World spielen. ",
    "es": "Puedes divertirte con la versi\u00f3n de prueba de Pok\u00e9mon Dream World.<br />",
    "ko": "PDW를 체험판으로 즐길 수 있습니다.<br />",
}


def _no_demo_offer(lang: str) -> Substitution:
    prompt = b'<div class="signup-prompt">'
    return Substitution(prompt + _DEMO_OFFER[lang].encode(), prompt)


_RUFFLE_CONFIG_JS = b"""\
window.RufflePlayer = window.RufflePlayer || {};
(function() {
  var choices = { rq: ['low', 'medium', 'high', 'best'] };
  // The other renderers of Ruffle ('webgl', 'canvas') have no BitmapData.draw(), which the change from the intro to the home
  // needs: the game stops there for good. Set here, it also wins over a setting in the browser extension.
  var config = { autoplay: 'on', unmuteOverlay: 'hidden', quality: window.devicePixelRatio > 1 ? 'low' : 'high', preferredRenderer: 'wgpu-webgl' };
  var keys = { rq: 'quality' };
  var store = null;
  try { store = window.localStorage; } catch (e) {}
  for (var name in choices) {
    var asked = (location.search.match(new RegExp('[?&]' + name + '=([\\\\w-]+)')) || [])[1];
    try {
      if (asked === 'reset') { store.removeItem('dw_' + name); asked = null; }
      else if (asked && choices[name].indexOf(asked) >= 0) { store.setItem('dw_' + name, asked); }
      else { asked = store.getItem('dw_' + name); }
    } catch (e) {}
    if (asked && choices[name].indexOf(asked) >= 0) { config[keys[name]] = asked; }
  }
  // Holding a finger on the game for a moment would open the player's own menu over it.
  if (/Android|iPhone|iPad|Mobile/.test(navigator.userAgent)) { config.contextMenu = 'rightClickOnly'; }
  window.RufflePlayer.config = $.extend({}, window.RufflePlayer.config, config);
  // Safari's engine divides offsetX/Y by the zoom of the page, and phones show the 1024 px page zoomed out: a tap lands beside the
  // finger. Seen in WebKit on Windows only, a real iPhone may be right already; measured from the canvas it is right in both cases.
  if (/iPhone|iPad|iPod/.test(navigator.userAgent)) {
    [['offsetX', 'clientX', 'left'], ['offsetY', 'clientY', 'top']].forEach(function(names) {
      var own = Object.getOwnPropertyDescriptor(MouseEvent.prototype, names[0]);
      if (!own || !own.get) { return; }
      Object.defineProperty(MouseEvent.prototype, names[0], { configurable: true, enumerable: true, get: function() {
        var at = this.target;
        return at && at.tagName === 'CANVAS' ? this[names[1]] - at.getBoundingClientRect()[names[2]] : own.get.call(this);
      } });
    });
  }
  // Where the switch is, as the menus were called in December 2026 (Chrome and Edge 159, Firefox 162). In Firefox it only shows
  // after the recommended settings are off, and its page has moved, so the search field finds it in every version. Phones,
  // Safari and other browsers have no such switch or call it differently. Only read here, never stored or sent.
  function graphicsSteps(nav) {
    var agent = nav.userAgent;
    if (/Mobi|Android/.test(agent) || nav.brave || /OPR\\/|Vivaldi|YaBrowser|DuckDuckGo/.test(agent)) { return null; }
    if (/Edg\\//.test(agent)) { return 'Settings \\u203a System and performance \\u203a System'; }
    if (/Chrome\\//.test(agent)) { return 'Settings \\u203a System'; }
    if (/Firefox\\//.test(agent)) { return 'Settings \\u203a search "performance" \\u203a turn off the recommended settings'; }
    return null;
  }
  // Without graphics acceleration Ruffle falls back to 'canvas'. Say so before the game starts, because a start that ends in
  // the intro still uses up the hour of play. Never when the game could run: with WebGPU it does without WebGL 2, and if the
  // browser gives no clear answer, nothing is shown.
  function noWebgl2() { return !document.createElement('canvas').getContext('webgl2'); }
  function showGraphicsNote() {
    var steps = graphicsSteps(navigator), phone = /Mobi/.test(navigator.userAgent);
    var note = $('<dialog id="dsd-graphics" aria-labelledby="dsd-graphics-title"><b id="dsd-graphics-title">Turn on ' + (/Firefox/.test(navigator.userAgent) ? 'hardware' : 'graphics') + ' acceleration</b>' +
      '<p>' + (steps ? steps + '<br>Then restart the browser.' : 'Check your browser settings or try another browser.') + '</p>' +
      '<button type="button">Retry</button> <a href="/">Back</a></dialog>').appendTo(document.body);
    note.css({ boxSizing: 'border-box', width: phone ? '600px' : '330px', maxWidth: '92%', margin: 'auto', padding: '1em 1.2em', border: 0, borderTop: '4px solid #f15a24',
      background: '#1d1b1a', color: '#f4efe9', font: (phone ? 28 : 14) + 'px/1.45 Arial, sans-serif', textAlign: 'left' });
    note.find('p').css({ margin: '.4em 0 .9em' });
    note.find('button').css({ padding: '.4em 1em', border: 0, background: '#f15a24', color: '#1d1b1a', font: 'inherit', fontWeight: 'bold', cursor: 'pointer' }).click(function() { location.reload(); });
    note.find('a').css({ marginLeft: '1em', color: '#f4efe9' });
    if (note[0].showModal) {
      note[0].addEventListener('cancel', function(e) { e.preventDefault(); });
      note[0].showModal();
      if (!phone) { besideProfessor(note); }
    }
  }
  // On a computer the notice stands to the left of the professor on the welcome screen, in place of her text (in pixels of the
  // 1003 x 528 game). The game may load after the notice. Without Ruffle there is no game (#flashcontent stays a div) and no
  // professor, and the notice stays in the middle.
  function besideProfessor(note) {
    function place() {
      var game = document.getElementById('flashcontent');
      if (!game || game.tagName === 'DIV') { return false; }
      var at = game.getBoundingClientRect(), scale = at.width / 1003;
      note.css({ position: 'absolute', margin: 0, right: 'auto', bottom: 'auto', maxWidth: 'none', width: Math.round(395 * scale) + 'px', minHeight: Math.round(150 * scale) + 'px',
        left: Math.round(at.left + window.pageXOffset + 200 * scale) + 'px', top: Math.round(at.top + window.pageYOffset + 155 * scale) + 'px' });
      return true;
    }
    var tries = 0, timer = setInterval(function() { if (place() || ++tries > 60) { clearInterval(timer); } }, 250);
    $(window).resize(place);
    place();
  }
  $(function() {
    if (!/^\\/pdw\\//.test(location.pathname) || !noWebgl2()) { return; }
    if (!navigator.gpu) { showGraphicsNote(); return; }
    navigator.gpu.requestAdapter().then(function(adapter) { if (!adapter && noWebgl2()) { showGraphicsNote(); } }, function() {});
  });
  // Ruffle never frees a SWF it unloaded (ruffle-rs/ruffle#24864, #24918), only a reload does. swf_patches.py keeps the
  // rest small, so this is needed after about ten adventures only: when the player confirms "return home" and
  // Ruffle has taken more memory than MEMORY_LIMIT. If its memory can't be read, every 8th return stands for that.
  // ?rl=N reloads on every Nth return instead, ?rl=0 never does, ?rl=reset goes back.
  // Up to 976 MB the island keeps its speed on a PC slowed down to a quarter; above that it has not been measured.
  var MEMORY_LIMIT = (/Android|iPhone|iPad|Mobile/.test(navigator.userAgent) ? 700 : 1000) * 1048576;
  var memory = null;
  if (window.WebAssembly) {
    ['instantiate', 'instantiateStreaming'].forEach(function(name) {
      var original = WebAssembly[name];
      if (!original) { return; }
      WebAssembly[name] = function() {
        return original.apply(WebAssembly, arguments).then(function(result) {
          var exported = (result.instance || result).exports;
          if (exported && exported.memory) { memory = exported.memory; }
          return result;
        });
      };
    });
  }
  var valid = /^(1?\\d|20)$/;
  var asked = (location.search.match(/[?&]rl=(\\w+)/) || [])[1];
  try {
    if (asked === 'reset') { store.removeItem('dw_rl'); asked = null; }
    else if (valid.test(asked || '')) { store.setItem('dw_rl', asked); }
    else { asked = store.getItem('dw_rl'); }
  } catch (e) {}
  var reloadAfter = valid.test(asked || '') ? parseInt(asked, 10) : null;
  var returns = 0, tried = false;
  function memoryIsFull() {
    returns++;
    if (reloadAfter !== null) { return reloadAfter > 0 && returns >= reloadAfter; }
    return memory ? memory.buffer.byteLength > MEMORY_LIMIT : returns >= 8;
  }
  // pdw_main.swf asks this before it plays the intro: not again after a reload of our own
  window.dsdSkipOpening = function() {
    try {
      var skip = sessionStorage.getItem('dw_skip_opening') === '1';
      sessionStorage.removeItem('dw_skip_opening');
      return skip;
    } catch (e) { return false; }
  };
  // The home popup calls this on "Yes"; goHome is the island's own way home.
  window.dsdGoHome = function(goHome) {
    if (tried || !memoryIsFull()) { goHome(); return; }
    var reload = function() {
      tried = true;  // one attempt: if the reload fails, the next "Yes" just goes home
      // the site asks "leave this page?" while the game runs (pdw_alert.js); this reload is ours
      window.onbeforeunload = null;
      try { sessionStorage.setItem('dw_skip_opening', '1'); } catch (e) {}
      location.reload();
    };
    // after the 1 hour play window a reload would lock the player out for the rest of the 20 hours
    $.ajax({ url: '/api/?p=pgl.top.init', dataType: 'json', cache: false,
      success: function(data) {
        var remains = data && data.member ? Number(data.member.nextstart_remaintime) : NaN;
        if (!(remains <= 0 || remains > 19 * 3600 + 300)) { goHome(); return; }
        // without this the next start would re-roll the visits left; reload only if the server took it
        $.ajax({ type: 'POST', url: '/api/', data: { p: 'pdw.home.dsd_keep' }, success: reload, error: goHome });
      },
      error: goHome
    });
  };
  // The Tree of Dreams calls this on its way home (swf_patches.py); true means the page takes care of it.
  window.dsdLeaveTree = function() {
    var game = document.getElementById('flashcontent');
    if (!game || !game.dsdTreeHome) return false;
    window.dsdGoHome(function() { game.dsdTreeHome(); });
    return true;
  };
  if (/[?&]fps=1/.test(location.search)) {
    var box = document.createElement('div');
    box.style.cssText = 'position:fixed;top:0;left:0;z-index:99999;background:#000;color:#0f0;font:12px monospace;padding:2px 6px';
    var frames = 0, last = Date.now();
    var tick = function() {
      frames++;
      var now = Date.now();
      if (now - last >= 1000) {
        box.textContent = Math.round(frames * 1000 / (now - last)) + ' fps | q=' + config.quality + ' r=' + (config.preferredRenderer || 'auto') + ' dpr=' + window.devicePixelRatio + ' reload=' + (reloadAfter === null ? 'auto' : reloadAfter || 'off') + (memory ? ' ' + Math.round(memory.buffer.byteLength / 1048576) + ' MB' : '');
        frames = 0; last = now;
      }
      window.requestAnimationFrame(tick);
    };
    window.addEventListener('load', function() { document.body.appendChild(box); tick(); });
  }
})();
"""

# Some of the Dream World's SWFs ignore a failed call and show the loading wheel forever. Ruffle loads through fetch(), so
# the page steps in: it repeats a read while the server restarts, and otherwise opens the site's own error pages.
_CONNECTION_GUARD_JS = b"""\
(function() {
  var send = window.fetch, TRIES = 8, PAUSE = 2000;
  if (!send || !/^\\/pdw\\//.test(location.pathname)) { return; }
  function leave(page) {
    window.onbeforeunload = null;  // the site asks "leave this page?" while the game runs
    location.href = page;
    return new Promise(function() {});
  }
  window.fetch = function(resource, options) {
    var url = String((resource && resource.url) || resource);
    var reads = ((options && options.method) || (resource && resource.method) || 'GET').toUpperCase() === 'GET';
    var call = url.indexOf('/api/') >= 0, tries = 0;  // else a file: waited for as well, but no error page for it
    if (!call && url.indexOf('/src/') < 0) { return send.call(window, resource, options); }
    function again() { return new Promise(function(done) { setTimeout(done, PAUSE); }).then(attempt); }
    function attempt() {
      tries++;
      return send.call(window, resource, options).then(function(response) {
        if (response.headers.get('X-Logged-Out')) { return leave('/error/logout_error/'); }
        if (response.headers.get('X-Time-Over')) { return leave('/'); }  // the start page says when the next visit is
        if (response.status >= 502 && response.status <= 504) {
          if (reads && tries < TRIES) { return again(); }
          return call ? leave('/error.php?code=' + response.status) : response;
        }
        // the Treasure Chest has no answer to a server error either
        if ((response.status === 500 || response.status === 400) && /item_list/.test(decodeURIComponent(url))) { return leave('/error.php?code=500'); }
        return response;
      }, function(error) {
        if (reads && tries < TRIES) { return again(); }
        throw error;
      });
    }
    return attempt();
  };
})();
"""

# The 2012 site has no sound on phones: it hides the volume slider there and loads mute.swf, which stores volume 0 for
# good. Ruffle plays sound on phones, so they get the slider too, and a volume that mute.swf stored is forgotten once.
_PHONE_SOUND_PATCHES = (
    Substitution(b"this.pageHasSound = this.pageHasSound && !isIOS && !isAndroid;",
                 b"// phones have sound as well"),
    Substitution(
        b"if (isIOS || isAndroid) {\n"
        b"      $('<div id=\"sound-mute\"></div>').appendTo(document.body);\n"
        b"      swfobject.embedSWF('/src/swf/assets/global/swf/mute.swf', 'sound-mute', '1', '1', '10.0.0');\n"
        b"    } else if (this.pageHasSound) {",
        b"if (isIOS || isAndroid) {\n"
        b"      try {\n"
        b"        if (!localStorage.getItem('dw_phone_sound')) {\n"
        b"          Object.keys(localStorage).forEach(function (key) {\n"
        b"            if (/\\/defaultVolume$/.test(key)) localStorage.removeItem(key);\n"
        b"          });\n"
        b"          localStorage.setItem('dw_phone_sound', '1');\n"
        b"        }\n"
        b"      } catch (e) {}\n"
        b"    }\n"
        b"    if (this.pageHasSound) {",
    ),
)

# The footer had a fixed height for the row of logos that is gone, white for players who are logged in. Now it is as high as
# its three rows and dark for everybody, with the line of the fan project in a quiet grey.
_FOOTER_CSS = b"""\
body[class] #footer { height: auto; color: #8c8c8c; background-color: #000; }
body[class] #footer a { color: #ccc; }
"""

# On a phone the 1024 px wide page ends halfway down the screen. Held upright, the game now sits in the middle of the
# free space and the footer at the bottom. The volume slider is bigger there, to be hit with a finger, and so is the line
# that says whose site this is.
# Held sideways, header and game are higher than the screen, and a swipe on the game does not scroll (Ruffle keeps the
# touches), so there the game alone fills the screen. The max-height leaves tablets out, where everything fits.
_PHONE_LAYOUT_CSS = b"""\
@media (max-device-width: 900px) {
  #header-volume-swf { transform: scale(1.6); transform-origin: right center; }
  #footer #copyright p { font-size: 13px !important; }
}
@media (max-device-width: 900px) and (orientation: portrait) {
  #container:has(#flashcontent) {
    display: flex; flex-direction: column;
    min-height: calc(100vh - 56px); min-height: calc(100svh - 56px);
  }
  #container:has(#flashcontent) #main {
    flex: 1; display: flex; flex-direction: column; justify-content: center; background: #fff;
  }
}
@media (max-device-width: 1000px) and (orientation: landscape) and (max-height: 640px) {
  body:has(#flashcontent) { overflow: hidden; }
  body:has(#flashcontent) #gus, body:has(#flashcontent) #header, body:has(#flashcontent) #footer { display: none; }
  #flashcontent {
    position: fixed; inset: 0; margin: auto; aspect-ratio: 1003 / 528;
    width: min(100vw, 100vh * 1003 / 528) !important; width: min(100vw, 100svh * 1003 / 528) !important; height: auto !important; box-shadow: 0 0 0 100vw #fff;
  }
}
"""


# German visitors get the English Wi-Fi script (utils/assets.py, the German copy is Korean). No competition can exist, so its
# three "none" lines are all they meet: those are put into German here.
_GERMAN_WIFI = (
    Substitution(b"There are no competitions currently available for sign-up.", "Zurzeit kannst du dich f\u00fcr kein Turnier anmelden.".encode()),
    Substitution(b"There are no competitions underway at this time.", "Zurzeit l\u00e4uft kein Turnier.".encode()),
    Substitution(b"There are no recently ended competitions.", "Zuletzt ist kein Turnier zu Ende gegangen.".encode()),
)

# The OK and Back buttons of the dialogs are pictures without a name, out of reach of the keyboard and of screen readers.
_DIALOG_BACK = {"ja": "\u3082\u3069\u308b", "en": "Back", "fr": "Retour", "it": "Indietro", "de": "Zur\u00fcck", "es": "Atr\u00e1s", "ko": "\ub4a4\ub85c"}
_DIALOG_OK_HANDLER = b"$('.dialog-buttons-ok', dialog).unbind().click(function () {"


def _named_dialog_buttons(lang: str) -> Substitution:
    named = (
        "$('.dialog-buttons-ok, .dialog-buttons-back', dialog).attr({ tabindex: 0, role: 'button' }).each(function () {\n"
        "      $(this).attr('aria-label', $(this).hasClass('dialog-buttons-ok') ? 'OK' : '" + _DIALOG_BACK[lang] + "');\n"
        "    }).unbind('keydown').keydown(function (e) {\n"
        "      if (e.which === 13 || e.which === 32) { e.preventDefault(); $(this).click(); }\n"
        "    });\n    "
    )
    return Substitution(_DIALOG_OK_HANDLER, named.encode() + _DIALOG_OK_HANDLER)


@cache
def _file_subs(lang: str) -> dict[str, tuple[Substitution, ...]]:
    """File name -> substitutions for that file, for a site language."""
    return {
        "worldbattle.js": _GERMAN_WIFI if lang == "de" else (),
        "pgl.js": (
            _named_dialog_buttons(lang),
            # Ruffle only starts a SWF once the browser allows sound, and otherwise shows a play
            # button, which is invisible on the 1x1 music player and covers the volume slider.
            # Mini games crawl on high-DPI screens (M1 Mac); 'low' drops anti-aliasing there only.
            # The ?rq= (quality) and ?rr= (renderer) switches and ?fps=1 let a tester try other
            # settings on the live site; they are remembered in localStorage (?rq=reset clears).
            Substitution(
                b"var PGL = function() {\n",
                _RUFFLE_CONFIG_JS + b"\n" + _CONNECTION_GUARD_JS + b"\n"
                b"var PGL = function() {\n",
            ),
            Substitution(
                b"(location.href.match(/\\W(ja|en|fr|it|de|es|ko)\\./) || [null, 'ja'])[1];",
                f"'{lang}';".encode(),
            ),
            # The language links go to /language/<lang>.
            Substitution(
                b"    $('#select-language a').each(function () {\n"
                b"      var lang = $(this).attr('href').match(/(\\w\\w)\\./)[1];\n"
                b'      $(this).click(function () {\n'
                b"        var cookie = 'selected-language=' + lang + ';';\n"
                b"        cookie += 'path=/;'\n"
                b"        var domain = location.hostname.replace(/^[-\\w]+\\.([-\\w]+\\.[-\\w]+)$/, '$1');\n"
                b'        if (domain != location.hostname) {\n'
                b"          cookie += 'domain=' + domain + ';';\n"
                b'        }\n'
                b'        var expires = new Date(); expires.setTime(expires.getTime() + 365 * 24 * 60 * 60 * 1000);\n'
                b"        cookie += 'expires=' + expires.toGMTString() + ';';\n"
                b'        document.cookie = cookie;\n'
                b"      }).attr({ href:'http://' + location.hostname.replace(/\\w\\w\\./, lang + '.') });\n"
                b'    });\n',
                b"    // the language links are handled by the server (/language/<lang>)\n"
            ),
            Substitution(
                b"var result = { check: 'https://' + this.getComDomain() + '/pglcheck' };",
                b"return { check: '/pglcheck', form: '/login/pgl.html' };"
            ),
            *_PHONE_SOUND_PATCHES,
            *_NO_GAME_PAGES,
            # The Dream World status of such an account: "No Pokémon is asleep. Tuck in your Pokémon with Game Sync."
            Substitution(b"    if (this.level == PGL.TRIAL) {\n      r.wakeup_visibility = \n",
                         b"    if (false) {\n      r.wakeup_visibility = \n"),
            # The site turned iPhones and iPads away because they have no Flash. Ruffle runs there; it only needs WebAssembly.
            Substitution(b"if (this.pageHasFlash && navigator.userAgent.match(/iPad|iPhone|iPod/)) {",
                         b"if (this.pageHasFlash && !window.WebAssembly) {"),
        ),
        "theme.css": (Substitution(b"#wrapper {\n", _PHONE_LAYOUT_CSS + _FOOTER_CSS + b"#wrapper {\n"),),
        "register.js": (
            Substitution(
                b"var src = '../../src/swf/top/assets/' + PGL.language + '/images/rom-image-'",
                b"var src = '/src/swf/top/' + PGL.language + '/images/rom-image-'"
            ),
            # Enforce that the PGL nickname is the same as the Trainer Club name.
            Substitution(
                b"  $('#header-back-to-top').hide();\n",
                b"  $('#header-back-to-top').hide();\n"
                b"  $('input[name=pgl_name]').val(this.data.username).prop('readonly', true);\n",
            ),
        ),
        "swfembed.js": (_RETURN_HOME_PATCH,),
        "swfembed2.js": (_swf_embed_patch(lang), _VOLUME_SLIDER_PATCHES, _RETURN_HOME_PATCH),
        "swfembed3.js": (_swf_embed_patch(lang), _VOLUME_SLIDER_PATCHES, _RETURN_HOME_PATCH),
        "top.js": (
            *_NO_GAME_CLICK,
            # For now we force JA/KO to use the same login flow as the EU languages.
            Substitution(
                b"      if (PGL.language == 'ja') {\n"
                b"        loginUrl = this.host.getPdcLoginUrl();\n"
                b"      } else if (PGL.language == 'ko') {\n"
                b"        loginUrl = this.host.getPkiLoginUrl();\n"
                b"      } else {\n"
                b"        loginUrl= this.host.getComLoginUrl();\n"
                b"      }\n",
                b"      loginUrl = this.host.getComLoginUrl();\n"
            ),
            # Browsers only allow sound once the visitor has interacted with the page, so if that
            # hasn't happened yet, the front page music starts on their first click or key press.
            Substitution(
                b"    $('<div id=\"sound\"></div>').appendTo(document.body);\n"
                b"    swfobject.embedSWF('/top/assets/swf/sound.swf', 'sound', '1', '1', '9.0.0');\n",
                b"    var startMusic = function () {\n"
                b"      $(document).off('mousedown keydown touchend', startMusic);\n"
                b"      $('<div id=\"sound\"></div>').appendTo(document.body);\n"
                b"      swfobject.embedSWF('/top/assets/swf/sound.swf', 'sound', '1', '1', '9.0.0');\n"
                b"    };\n"
                b"    var soundCheck = new AudioContext();\n"
                b"    if (soundCheck.state === 'running') {\n"
                b"      startMusic();\n"
                b"    } else {\n"
                b"      $(document).on('mousedown keydown touchend', startMusic);\n"
                b"    }\n"
                b"    soundCheck.close();\n",
            ),
            # use Intl.DateTimeFormat so the time respects DST
            Substitution(
                b"d.setTime(d.getTime() + area.tz.offset * 60 * 60 * 1000);\r\n"
                b"        $('#report-records .area .tzname').text(area.tz.name);\r\n"
                b"        $('#report-records .area .time').text(PGL.Utils.zerofill(d.getUTCHours(), 2) + ':' + PGL.Utils.zerofill(d.getUTCMinutes(), 2));",

                b"var _tz_adj = new Intl.DateTimeFormat('en-GB', { timeZone: area.tz.name, hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(new Date());\r\n"
                b"        $('#report-records .area .tzname').text(area.tz.name);\r\n"
                b"        $('#report-records .area .time').text(_tz_adj.find(function(p){return p.type==='hour';}).value + ':' + _tz_adj.find(function(p){return p.type==='minute';}).value);",
            ),
            Substitution(
                b"checkUrl = $.makeArray(checkUrl);",
                b"return $.Deferred().resolve().promise();"
            ),
            # show the Last Tucked-in Time in the player's time zone
            Substitution(
                b"$('#login-control .member-info-pdw-slepttime').text(data.member.last_up_time);",
                b"$('#login-control .member-info-pdw-slepttime').text(data.member.last_up_time_strict ? "
                b"PGL.Utils.formatTime(Date.parse(data.member.last_up_time_strict.replace(' ', 'T') + '+09:00') / 1000, "
                b"{ format:'SHORT' }) : data.member.last_up_time);",
            ),
        ),
        # Certain levels of Windows scaling has issues where lines break when selected.
        "dialog.css": (
            Substitution(
                b"#dialog-avatar #dialog-avatar-list ul {\n"
                b"  overflow: hidden;\n"
                b"  list-style-type: none;\n"
                b"}",
                b"#dialog-avatar #dialog-avatar-list ul {\n"
                b"  overflow: hidden;\n"
                b"  list-style-type: none;\n"
                b"  display: grid;\n"
                b"  grid-template-columns: repeat(8, auto);\n"
                b"  justify-content: start;\n"
                b"}",
            ),
            Substitution(
                b"#dialog-avatar #dialog-avatar-list li.selected {\n"
                b"  border: 1px solid red;\n"
                b"  padding: 0;\n",
                b"#dialog-avatar #dialog-avatar-list li.selected {\n"
                b"  outline: 1px solid red;\n"
                b"  outline-offset: -1px;\n",
            ),
        ),
        "theme.js": (
            Substitution(
                b"(location.href.match(/\\W(ja|en|fr|it|de|es|ko)\\./) || [null, 'ja'])[1];",
                f"'{lang}';".encode(),
            ),
        ),
        "profile.js": (
            Substitution(
                b"var src = '/top/assets/' + PGL.language + '/images/rom-image-'",
                b"var src = '/src/swf/top/' + PGL.language + '/images/rom-image-'"
            ),
            Substitution(
                b"src:'/top/assets/' + PGL.language + '/images/' + logo",
                b"src:'/src/swf/top/' + PGL.language + '/images/' + logo"
            ),
            # show the Last Tucked-in Time in the player's time zone
            Substitution(
                b"$('#soft-synctime .value').text(this.data.member.last_up_time);",
                b"$('#soft-synctime .value').text(this.data.member.last_up_time_strict ? "
                b"PGL.Utils.formatTime(Date.parse(this.data.member.last_up_time_strict.replace(' ', 'T') + '+09:00') / 1000, "
                b"{ format:'SHORT' }) : this.data.member.last_up_time);",
            ),
            # Bizarrely, the original site hid Badges/Medals on B2W2 profiles if the
            # player viewing them was using a BW game.
            Substitution(
                b"if (!this.isMyProfile \n"
                b"    && (data.rom_id == 22 || data.rom_id == 23) \n"
                b"    && (this.data.member.rom_id != 22 && this.data.member.rom_id != 23)) {",
                b"if (false) {",
            ),
            Substitution(
                b"if ((this.data.member.rom_id == 22 || this.data.member.rom_id == 23) \n"
                b"    && (data.rom_id == 22 || data.rom_id == 23)) {",
                b"if (data.rom_id == 22 || data.rom_id == 23) {",
            ),
        ),
        # the GTS tab's map draws single trades with trainer names, which this server does not publish: no trade, no drawing
        "report.js": (
            Substitution(
                b"var tradeIndex = Math.floor(Math.random() * data.trade_list.length);",
                b"if (!data.trade_list.length) { return; }\r\n        var tradeIndex = Math.floor(Math.random() * data.trade_list.length);",
            ),
        ),
        "index.html": (*_privacy_dialog_subs(lang), _no_demo_offer(lang)),
        # fonts of Google's servers, which would learn who visits us; Verdana is next in line
        "top.css": (Substitution(b"@import url(http://fonts.googleapis.com/css?family=Lato:700);", b""),),
        "report.css": (Substitution(b"@import url(http://fonts.googleapis.com/css?family=Lato:400,700,900|Nova+Mono);", b""),),
    }

# The start page asks for a password and looks like the 2012 original, so a popup says whose it is until it is closed once
# (the account pages use the same localStorage key). Only the start page has this body tag. Its viewport is fixed at
# 1024 px, so phones need the larger type.
_START_BODY = b'<body oncontextmenu="return false" ondragstart="return false" onselectstart="return false">'
_FAN_NOTICE = (
    '<style>'
    '#dsd-note{box-sizing:border-box;width:min(26em,calc(100% - 2em));margin:auto;padding:1.7em 1.7em 1em;border:0;border-top:.45em solid #f15a24;background:#1d1b1a;color:#f4efe9;font:14px/1.45 Arial,Helvetica,sans-serif;text-align:left;clip-path:polygon(0 0,calc(100% - 2.4em) 0,100% 2.4em,100% 100%,0 100%)}'
    '#dsd-note::backdrop{background:rgba(12,10,9,.72)}#dsd-note p{margin:0 0 .9em}#dsd-note .k{margin:0;color:#ff8a4c;font-weight:700}#dsd-note .t{font-size:1.55em;font-weight:700;line-height:1.2}'
    '#dsd-note .w{padding:.7em .9em;border-left:.3em solid #f15a24;background:#2d2826;font-weight:700}#dsd-note form{margin:1.2em 0 0;padding:0}'
    '#dsd-note button{display:block;width:100%;margin:0;padding:.85em;border:0;background:#f15a24;color:#1d1b1a;font:700 1.05em Arial,Helvetica,sans-serif;cursor:pointer;clip-path:polygon(0 0,calc(100% - .8em) 0,100% .8em,100% 100%,0 100%)}'
    '#dsd-note button:hover{background:#ff7a45}#dsd-note button:focus-visible{outline:2px solid #fff;outline-offset:-5px}'
    '#dsd-note a{display:block;padding:.8em 0 .2em;color:#f4efe9;text-align:center;text-decoration:underline}#dsd-note p a{display:inline;padding:0}#dsd-note a:focus-visible{outline:2px solid #ff8a4c;outline-offset:-2px}'
    '#fan-foot{position:fixed;z-index:9999;left:0;right:0;bottom:0;margin:0;padding:3px 8px;background:#1d1b1a;color:#f4efe9;font:11px/1.4 Arial,sans-serif;text-align:center}#fan-foot a{color:#ff8a4c}'
    # iPhones report the width of the upright screen when held sideways too, so the orientation has to be asked as well
    '@media (max-device-width:600px) and (orientation:portrait){#dsd-note{font-size:36px}#fan-foot{font-size:28px}}'
    '@media (pointer:coarse) and (orientation:landscape) and (max-height:540px){#dsd-note{width:min(45em,calc(100% - 2em));max-height:calc(100% - 12px);padding:1em 1.5em .5em;font-size:16px}#dsd-note p{margin-bottom:.6em}#dsd-note form{margin-top:.8em}#dsd-note button{padding:.7em}}</style>'
    '<dialog id="dsd-note" aria-labelledby="dsd-note-title" aria-describedby="dsd-note-text"><p class="k">Fan project</p><p class="t" id="dsd-note-title">Run by Dual Screen Duels</p><p><a href="https://github.com/minibug1021/dreamworld-reawakened" rel="noopener">Forked from the Dream World Reawakened project by minibug</a>. <a href="https://github.com/GREATMACO/dreamworld-reawakened/tree/dsd/befriending" rel="noopener">Source code of this version</a></p>'
    '<div id="dsd-note-text"><p>Not affiliated with Nintendo, Game Freak or The Pok\u00e9mon Company.</p><p class="w">Do not use your Nintendo or Pok\u00e9mon password here.</p></div>'
    '<form method="dialog"><button autofocus>Got it</button></form><a href="https://dualscreenduels.pages.dev/legal#privacy">Privacy</a></dialog>'
    '<script>(function(){var d=document.getElementById("dsd-note"),k="dsd-fan-notice",s="";'
    'try{s=localStorage.getItem(k)}catch(e){}if(!d.showModal||s==="closed")return;'
    'd.addEventListener("close",function(){try{localStorage.setItem(k,"closed")}catch(e){}});d.showModal()})();</script>'
    '<noscript><p id="fan-foot"><a href="https://github.com/minibug1021/dreamworld-reawakened" rel="noopener">Forked from the Dream World Reawakened project by minibug</a>. <a href="https://github.com/GREATMACO/dreamworld-reawakened/tree/dsd/befriending" rel="noopener">Source code of this version</a>. Run by Dual Screen Duels, not affiliated with Nintendo. <a href="https://dualscreenduels.pages.dev/legal#privacy">Privacy</a></p></noscript>'
).encode()


@cache
def _global_subs(lang: str) -> tuple[Substitution, ...]:
    """Substitutions applied to every patchable file, for a site language."""
    return (
        # the language links set the visitor's language (api/server.py), before the
        # en.pokemon-gl.com substitution below can change the English one
        *(Substitution(f'href="http://{link}.pokemon-gl.com"'.encode(), f'href="/language/{link}"'.encode())
          for link in SUPPORTED_LANGUAGES),
        Substitution(b"http://cdn2.pokemon-gl.com", b""),
        # the scripts ask for our own files over http, which the browser blocks for Flash movies
        *(Substitution(f"'http://' + {name}.get".encode(), f"'//' + {name}.get".encode())
          for name in ("host", "this.host", "that.host", "self.host", "PGL.Report.host")),
        Substitution(f"http://gus.pokemon.com/{lang}".encode(), f"/pgl-363/{lang}".encode()),
        Substitution(b"http://gus.pokemon.com/en", b"/pgl-363/en"),  # an English page that stands in for a missing one
        Substitution(b"https://assets.pokemon.com", b"/assets.pokemon.com"),
        Substitution(b"https://www.pokemon.com", b"/www.pokemon.com"),
        Substitution(f"https://edgecastcdn.net/002759/origin/gus.pokemon/{lang}/".encode(), f"/pgl-363/{lang}/".encode()),
        Substitution(b"src:gus_src", f"src:'/pgl-363/{lang}'".encode()),
        Substitution(b"en.pokemon-gl.com", f"{lang}.pokemon-gl.com".encode()),
        Substitution(_START_BODY, _START_BODY + _FAN_NOTICE),  # before the attributes are removed below
        Substitution(b'oncontextmenu="return false"', b""),
        Substitution(b'ondragstart="return false"',   b""),
        Substitution(b'onselectstart="return false"', b""),
        *([Substitution(b"that.showGsidcRegisterDialog()", f"location.replace({json.dumps(ACCOUNT_PAGE)})".encode())]
          if ACCOUNT_PAGE else []),
    )


# The footers of the 2012 pages carry the logos of the companies and the age ratings, and a copyright line in their name. On a
# fan server both look official, so the logos go and the line says whose site this is. There are two templates: the 2012/2013
# pages (#badges, #copyright) and the older help pages (#footer-badges-row, #footer-copy-row).
_FOOTER_LOGOS = re.compile(rb'<div\b[^>]*\bid="(?:badges|footer-badges-row)"[^>]*>.*?</div>', re.DOTALL)
_FOOTER_LINE = re.compile(rb'(<div\b[^>]*\bid="(?:copyright|footer-copy-row)"[^>]*>\s*)(?:<p>.*?</p>|<img[^>]*>(?:</img>)?)', re.DOTALL)
_FAN_LINE = (
    '<p lang="en" style="font-size: 11px">Unofficial fan project, not affiliated with or endorsed by Nintendo, Creatures, GAME FREAK or '
    'The Pok\u00e9mon Company. Pok\u00e9mon is their trademark. <a href="/options">Display options</a></p>'
).encode()


# Terms, requirements, privacy and legal info of the footers belong to the companies' own sites. Ours are on one page.
_LEGAL_PAGE = b"https://dualscreenduels.pages.dev/legal"
_FOOTER_LEGAL = re.compile(
    rb'href="(?:https?://www\.pokemon\.com/[a-z]{2}/(?:terms-of-use|privacy-policy|pgl/requirements|about/legal)/'
    rb'|https?://www\.pokemon\.jp/portal/toroku/pop/(?:privacy|copyright|browser)_pgl\.html'
    rb'|https?://pokemonkorea\.co\.kr/pgl/footer/(?:privacy|copyright|browser)\.asp'
    rb'|/(?:terms-of-use|privacy|copyright|browser)/)"'
)


def _legal_links(data: bytes) -> bytes:
    """Point the legal links of a page's footer to our legal page."""
    page, footer, rest = data.partition(b'id="footer')
    return page + footer + _FOOTER_LEGAL.sub(
        lambda m: b'href="' + _LEGAL_PAGE + (b"#privacy" if b"privacy" in m.group() else b"") + b'"', rest)


def _fan_footer(data: bytes) -> bytes:
    """Take the logos out of a page's footer and replace its copyright line."""
    # the older template has dark grey text on black
    readable = _FAN_LINE.replace(b"11px", b"11px; color: #999")
    return _FOOTER_LINE.sub(lambda m: m.group(1) + (readable if b"footer-copy-row" in m.group(1) else _FAN_LINE), _FOOTER_LOGOS.sub(b"", data))


# Every page of the 2012 site reports its visitors to the Google Analytics account of the companies.
_ANALYTICS = re.compile(rb"\(function\(\) \{\s*var ga = document\.createElement\('script'\);.*?google-analytics\.com/ga\.js';.*?\}\)\(\);", re.DOTALL)
# "Pokémon DW Usage Level": the page behind it was not archived.
# The Support pages load a second jQuery that was not archived; the site's own, loaded before it, does the work.
_MISSING_JQUERY = re.compile(rb'<script type="text/javascript" src="/support/assets/\w\w/js/jquery\.min\.js"></script>')
_USAGE_LINK = re.compile(rb'<li><a href="" class="trafficy">[^<]*</a></li>')


# Inside a frame on another website (dualscreenduels.pages.dev/dreamworld) a link to a third site would only show an error page,
# or with target="_top" replace that website, so there it opens a new tab.
_FRAME_LINKS = (
    b'<script>if(window.parent!==window)document.addEventListener("click",function(e){'
    b'var a=e.target.closest&&e.target.closest("a[href],area[href]");'
    b'if(a&&/^https?:$/.test(a.protocol)&&a.host!==location.host){a.target="_blank";a.rel="noopener"}},true);</script>'
)


# Phones have no browser extensions, so the pages bring Ruffle themselves (vendor/ruffle, served by api/server.py). Only without the
# extension: that one announces a Flash plugin before any script of the page runs. If it comes too late, both load and Ruffle's
# own rule picks the newer one. It has to stand before swfobject.js, which looks for the plugin once, when it loads.
RUFFLE_VERSION = "0.8.0"
_FIRST_SWFOBJECT = re.compile(rb'<script\b[^>]*\bswfobject\.js')
_RUFFLE_LOADER = (
    '<script>if(!window.RufflePlayer&&!navigator.plugins["Shockwave Flash"])'
    f'document.write(\'<script src="/ruffle/{RUFFLE_VERSION}/ruffle.js"><\\/script>\')</script>'
).encode()


# Upright, the game is as small as a stamp on a phone, so there the page only asks to turn it. The game starts
# when the phone is sideways for the first time, so neither the intro nor the hour of play runs unseen. From then on styles alone show
# and hide the message: the game keeps running and nothing is loaded again. Nothing of the page may show through or beside it,
# so the page is hidden as well and its background, which phones show behind their bars, is as dark. device-width is the screen, also inside a frame, so
# narrow windows on computers and tablets never match. The page is 1024 px wide on phones, hence the sizes in vw.
_GAME_START = re.compile(rb'login\( "[^"]*", "SITE_PDW", json \);')
_UPRIGHT_PHONE = "(max-device-width:600px) and (orientation:portrait)"
_START_SIDEWAYS = (
    f'(function(q,go){{if(!q.matches)return go();q.addEventListener("change",function f(){{if(!q.matches){{q.removeEventListener("change",f);go()}}}})}})'
    f'(matchMedia("{_UPRIGHT_PHONE}"),function(){{'
).encode()
_TURN_PHONE = (
    '<style>#dsd-turn{display:none}'
    f'@media {_UPRIGHT_PHONE}{{'
    'html,body{overflow:hidden!important;background:#1d1b1a!important}html{min-height:calc(100vh + 9px)}body>:not(#dsd-turn){visibility:hidden!important;opacity:0!important}'
    '#dsd-turn{position:fixed;inset:-2px;touch-action:none;z-index:2147483000;display:flex;flex-direction:column;align-items:center;justify-content:center;box-sizing:border-box;padding:0 9vw;'
    'overflow:hidden;background:#1d1b1a;box-shadow:0 0 0 100vmax #1d1b1a;color:#f4efe9;font:700 11.5vw/1.05 Arial,Helvetica,sans-serif;text-align:center}'
    '#dsd-turn svg{width:58vw;margin:0 0 13vw;overflow:visible}#dsd-turn p{margin:0}'
    '#dsd-turn g{transform-origin:50px 50px;transform:rotate(-90deg);animation:dsd-turn 1.1s cubic-bezier(.6,0,.2,1) .5s backwards}}'
    '@keyframes dsd-turn{from{transform:rotate(0)}}@media (prefers-reduced-motion:reduce){#dsd-turn g{animation:none!important}}</style>'
    '<div id="dsd-turn" lang="en"><svg viewBox="0 29 100 42" aria-hidden="true"><g><path fill="#f15a24" d="M29 0h34l8 8v92H29z"/>'
    '<path fill="#1d1b1a" d="M34 11h32v72H34z"/><path fill="#1d1b1a" d="M46 89h8v5h-8z"/></g></svg>'
    '<p>Turn your phone sideways</p></div>'
).encode()
_BODY_TAG = re.compile(rb"<body\b[^>]*>")

# Playing on a phone. Nothing here changes what the game shows; computers and tablets leave at the first line.
# - The first tap hides the browser's bars and keeps the screen sideways (Android). It does so even with rotation lock on, so the
#   message can be tapped as well. Whoever leaves full screen stays out of it until the phone is turned again. iPhones allow neither
#   for pages, only for pages opened from the home screen, hence the two meta tags.
# - No zooming, scrolling or selecting by accident.
# - The buttons of 2012 are 17 px high on a phone. A finger that lands up to 18 px beside one still hits it: Ruffle shows the hand
#   cursor for whatever can be clicked, and answers at once when it is asked with a pointermove.
# - Ruffle is loaded by the volume slider of the header, so the bar of the game would stay empty: it shows the other one's progress.
#   Ruffle counts the unpacked bytes against the packed size, which is 4.1 times smaller.
# - iPhones zoom into text fields with small type, and Ruffle's invisible one for the keyboard is one.
_DARK_BARS = b'<meta name="theme-color" media="(max-device-width:600px) and (orientation:portrait)" content="#1d1b1a">\n'
_PHONE_HEAD = _DARK_BARS + b"""\
<meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes">
<style>@media (pointer:coarse) and (max-device-width:600px),(pointer:coarse) and (max-device-height:600px){
html,body{overflow:hidden;overscroll-behavior:none;touch-action:none;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}}</style>
"""
_PHONE_PLAY = b"""\
<script>(function() {
  if (!matchMedia("(pointer:coarse) and (max-device-width:600px),(pointer:coarse) and (max-device-height:600px)").matches) return;
  var upright = matchMedia("(orientation:portrait)"), armed = true;
  upright.addEventListener("change", function() { armed = true; });
  function turn() {
    if (screen.orientation && screen.orientation.lock) screen.orientation.lock("landscape").catch(function() {});
  }
  function fill() {
    if (!document.fullscreenEnabled) return;
    if (document.fullscreenElement) { if (upright.matches) turn(); return; }
    if (!upright.matches && !(armed && game())) return;  // on the turn message every tap counts, or a phone with rotation lock is stuck there
    armed = false;
    document.documentElement.requestFullscreen({ navigationUI: "hide" }).then(turn, function() { armed = true; });
  }
  function game() { return document.getElementById("flashcontent"); }  // the start page has none: there only the turn message is new
  document.addEventListener("gesturestart", function(e) { if (game()) e.preventDefault(); });

  var from = null, shift = null;
  // A pixel of the phone in pixels of the page: the page is 1024 px wide, but not in full screen.
  function unit() { return innerWidth / Math.max(screen.width, screen.height); }
  function aim(e) {
    var canvas = e.composedPath()[0];
    if (e.target !== game() || canvas.tagName !== "CANVAS") return null;
    function send(type, x, y) {
      canvas.dispatchEvent(new PointerEvent(type, { clientX: e.clientX + x, clientY: e.clientY + y, pointerId: e.pointerId, pointerType: "touch", isPrimary: true }));
    }
    function hand(x, y) { send("pointermove", x, y); return canvas.style.cursor === "pointer"; }
    send("pointerenter", 0, 0);  // Ruffle shows no hand before it
    if (hand(0, 0)) return null;
    var px = unit();
    for (var ring = 9; ring <= 18; ring += 9) for (var i = 0; i < 8; i++) {
      var x = Math.cos(i * Math.PI / 4) * ring * px, y = Math.sin(i * Math.PI / 4) * ring * px;
      if (hand(x, y)) return [x, y];
    }
    hand(0, 0);
    return null;
  }
  function move(e) {
    var at = e.composedPath()[0].getBoundingClientRect();
    Object.defineProperty(e, "offsetX", { value: e.clientX + shift[0] - at.left });
    Object.defineProperty(e, "offsetY", { value: e.clientY + shift[1] - at.top });
  }
  window.addEventListener("pointerdown", function(e) {
    if (e.pointerType !== "touch" || !e.isPrimary) return;
    var keyboard = e.target.shadowRoot && e.target.shadowRoot.getElementById("virtual-keyboard");
    if (keyboard) keyboard.style.fontSize = "32px";
    from = [e.clientX, e.clientY];
    shift = aim(e);
    if (shift) move(e);
  }, true);
  window.addEventListener("pointermove", function(e) {
    if (!shift || !e.isTrusted || !e.isPrimary) return;
    if (Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 10 * unit()) shift = null; else move(e);  // a drag follows the finger
  }, true);
  window.addEventListener("pointerup", function(e) {
    if (e.pointerType !== "touch") return;
    if (shift && e.isPrimary) move(e);
    shift = null;
    fill();
  }, true);

  function bar(id) {
    var player = document.getElementById(id);
    return player && player.shadowRoot && player.shadowRoot.querySelector("#splash-screen:not(.hidden) .loadbar-inner");
  }
  var timer = setInterval(function() {
    var loading = bar("header-volume-swf"), shown = bar("flashcontent");
    if (loading && shown) shown.style.width = Math.min(parseFloat(loading.style.width) / 4.1 || 0, 100) + "%";
  }, 200);
  setTimeout(function() { clearInterval(timer); }, 180000);
})();</script>
"""


# The player's extras from /options. Without a choice the script does nothing.
_DISPLAY = b'<script src="/dsd-display.js"></script>'


def _patch_page(data: bytes) -> bytes:
    """Footer, links and Flash player of an HTML page."""
    data = _USAGE_LINK.sub(b"", _ANALYTICS.sub(b"", data))
    data = _MISSING_JQUERY.sub(b"", data)
    data, is_game = _GAME_START.subn(lambda m: _START_SIDEWAYS + m.group() + b"});", data, count=1)
    # The start page asks as well: that is where a phone opens the Dream World, also after a login or at the end of a game.
    is_start = b'id="dsd-note"' in data
    if is_game or is_start:
        data = _BODY_TAG.sub(lambda m: m.group() + _TURN_PHONE + _PHONE_PLAY, data, count=1)
        data = data.replace(b"</head>", (_PHONE_HEAD if is_game else _DARK_BARS) + b"</head>", 1)
    data = _FIRST_SWFOBJECT.sub(lambda m: _RUFFLE_LOADER + m.group(), data, count=1)
    lang = current_language()
    link = f'<a href="/options" lang="{lang}">{display_texts(lang)["link"]}</a>'.encode()
    footer = _fan_footer(data).replace(b'<a href="/options">Display options</a>', link)
    head, body_end, tail = _legal_links(footer).rpartition(b"</body>")
    return head + _FRAME_LINKS + _DISPLAY + body_end + tail if body_end else tail


def apply_substitutions(data: bytes, filename: str) -> bytes:
    """Apply global substitutions, then file-specific ones, for the visitor's language."""
    lang = current_language()
    for sub in (*_global_subs(lang), *_file_subs(lang).get(filename, ())):
        data = data.replace(sub.old, sub.new)
    return _patch_page(data) if filename.lower().endswith((".html", ".php")) else data
