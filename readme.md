# Pokemon Dream World - Reawakened

This is the Dual Screen Duels fork of [minibug1021/dreamworld-reawakened](https://github.com/minibug1021/dreamworld-reawakened). The changes are listed under Modifications. Claude helps with the code.

## Tutorial

Both servers are run with [uv](https://docs.astral.sh/uv/), which also downloads a suitable version of Python if you don't have one.

### Windows

- Press the Windows key, type "PowerShell", and open a PowerShell window. Run the command `winget install --id astral-sh.uv -e` to install uv
- If you are on Windows 10, install the git command from the official download [here](https://github.com/git-for-windows/git/releases/download/v2.54.0.windows.1/Git-2.54.0-64-bit.exe)
- If you are on Windows 11, run the command `winget install --id Git.Git -e --source winget` in the PowerShell window
- Close the PowerShell window, so the next one can find the commands you just installed
- Navigate to the folder you want to install the server to
- Hold down shift and right-click in the folder (the empty space, not on a file/folder) and select "open PowerShell window here"
- Run the command `git clone --recursive https://github.com/minibug1021/dreamworld-reawakened.git`
- Navigate into the `dreamworld-reawakened` folder, open a PowerShell window there, and run the command `uv sync`. This installs everything both servers need.

For the Game Sync server (for connecting your DS to the Dream World server, must be done first):
- In a PowerShell window in the `dreamworld-reawakened` folder, run `uv run game_sync_server/server.py` to start the server
- The server will give you a DNS, which you can change from the "Nintendo WFC Settings" menu located on the save file select screen of the Gen5 game.
- Connect to the Game Sync in-game and tuck in a Pokémon.

For the Dream World server (the Pokémon Global Link site):
- Open a second PowerShell window in the `dreamworld-reawakened` folder
- Run `uv run main.py` to start the server. It always runs on port 8080.

### Linux

- Install uv with `curl -LsSf https://astral.sh/uv/install.sh | sh`.
- Install git with your distribution's package manager
- Run `git clone --recursive https://github.com/minibug1021/dreamworld-reawakened.git`, then `cd dreamworld-reawakened` and `uv sync`
- The Game Sync server must be run as root, because the ports it uses (53, 80, and 443) are privileged. Start it with `sudo .venv/bin/python game_sync_server/server.py` from the `dreamworld-reawakened` folder.
- Start the Dream World server as your normal user with `uv run main.py`

## Flash browser setup
Install the [Ruffle browser extension](https://ruffle.rs/), which will allow the Dream World to run on modern browsers such as Firefox and Chrome.

Be mindful that Ruffle is not perfect and will still have issues. Please report new issues as they come up so we can pass them on to the Ruffle team for further investigation.


### Windows

- Install [Basilisk](https://www.basilisk-browser.org/), a browser which still supports NPAPI based plugins.

- Download and install the archived version of [Flash Player 32.0.0.371](https://web.archive.org/web/20200609220527/https://fpdownload.macromedia.com/pub/flashplayer/installers/archive/fp_32.0.0.371_archive.zip) for Windows.

- Navigate to http://127.0.0.1:8080/ in Basilisk.

### Linux

- Install and extract [Basilisk](https://www.basilisk-browser.org/), a browser which still supports NPAPI based plugins.

- Download the archived version of [Flash Player 32.0.0.371](https://web.archive.org/web/20200530062840if_/https://fpdownload.adobe.com/get/flashplayer/pdc/32.0.0.371/flash_player_npapi_linux.x86_64.tar.gz) for Linux.

- Place `libflashplayer.so` into `/usr/lib64/mozilla/plugins`. You may have to create this directory.

- Place the contents of the `usr` folder into `/usr/`.

- Run Basilisk with proper environment variable like so: `MOZ_PLUGIN_PATH=/usr/lib64/mozilla/plugins ./basilisk`

- Navigate to http://127.0.0.1:8080/ in Basilisk.

## Standalone startup
- Load http://127.0.0.1:8080/DreamWorld_data/src/swf/theme/assets/common/main.swf with the standalone Adobe Flash Player (download: [Windows](https://archive.org/download/standaloneflashplayers/fp/fp_32/32.0.0.465/flashplayer32_0r0_465_win_sa.exe), [Mac](https://archive.org/download/standaloneflashplayers/fp/fp_32/32.0.0.465/flashplayer32_0r0_465_mac_sa.dmg), [Linux](https://archive.org/download/standaloneflashplayers/fp/fp_32/32.0.0.465/flashplayer32_0r0_465_linux_sa.x86_64.tar.gz))

# Modifications

Changed from upstream commit 832752b. Same license as upstream (AGPL, see LICENSE).

2026-12-14
- Befriended Pokémon are stored and can be wished for at the Tree of Dreams. The Friend Board shows and sends them (`utils/befriend.py`, `api/pdw_dreamland.py`, `api/pdw_home.py`).

2026-12-15
- A POST body can no longer select the login and Game Sync ID linking calls (`api/server.py`).
- No test accounts with a known password are created (`utils/account_manager.py`).

2026-12-17
- Names for the Black and White Kyurem C-Gear skins (`json_data/customize.json`).
- Minigame 11 (serving drinks) hangs while loading in Ruffle, so its slots are spread over several other minigames (`json_data/dream_islands.json`).
- `pgl.top.login` accepts a one time token from the `login_tokens` table (`api/pgl_top.py`, `utils/auth.py`).
- A session ends when the password changes or its Game Sync ID moves to another account (`api/server.py`, `utils/account_manager.py`).
- `DW_ACCOUNT_PAGE` replaces the site's dialog for linking a Game Sync ID with another page (`config.py`, `utils/patching/substitutions.py`). When it is set, the site also refuses password logins, linking calls and its own sign up, and the session cookie is Secure and SameSite=Lax (`api/server.py`, `api/signup.py`).
- Sparkles and rustling objects on the Dream Island can be clicked behind light beams and the transparent corners of other pictures, which Ruffle wrongly counts as clicked (`utils/patching/swf_patches.py`, `patches/pdw_island.patched.swf`).

2026-12-20
- The island's home button asks "Do you really wish to return home?" first. The island SWF is patched on the bytecode for it (`utils/patching/return_home.py`, `utils/patching/substitutions.py`, `patches/pdw_island.patched.swf`).
- A mini game's music stops when the game closes (`utils/patching/minigame_music.py`, `patches/pdw_island.patched.swf`).

# Tests

```
uv run pytest
```

Modified 2026-12-23 (changed on 2026-12-25): the page now reloads on every "return home" from the Dream Island, because Ruffle keeps
every unloaded screen in memory (`utils/patching/substitutions.py`).

Modified 2026-12-24: the mini games no longer call gotoAndStop() for the frame a clip already shows, which cost Ruffle most
of its time in Wailord and on its results screen, and a closed mini game stops running (`utils/patching/frame_guard.py`,
`utils/patching/swf_patches.py`, `utils/assets.py`, `patches/pdw_island.patched.swf`). Phones get the volume slider and
sound, and held upright the page fills the screen (`utils/patching/substitutions.py`). The way home from the Tree of Dreams
reloads the page as well (`patches/pdw_dreamtree.patched.swf`).

Also 2026-12-24: the server refuses requests that would create items, buy decor that is not for sale, or break the garden
(`api/pdw_item.py`, `api/pdw_croft.py`, `api/pdw_interior.py`, `api/pdw_dreamland.py`, `utils/managers.py`), and My Page no longer
lists the player as their own Game Pal (`api/pgl_member.py`). The bubbles at the Tree of Dreams
show the tucked-in Pokémon of other players instead of made-up ones (`api/pdw_dreamland.py`, `utils/visits.py`).

Also 2026-12-24: "Log Out" logs out (`api/server.py`). Pages without data on this server say so instead of failing: Promotions, E-Z Mail,
Wi-Fi Competitions, and the battle and trade tabs of My Page (`api/stubs.py`). My Page stores favorite Battle Video numbers
(`api/pgl_member.py`). The home page no longer shows made-up trades, and Reports opens on the Game Sync World Records
(`utils/patching/substitutions.py`). The English Support page has its hover pictures (`utils/assets.py`).
"Go to the special home." says that there is none, and wrapped texts no longer lose a letter to a Ruffle bug (`FontManager` in main.swf). "OK" on the Korean promise screen works (`pdw_opening.swf`).

Modified 2026-12-25: the Dream World no longer shows the loading wheel forever when a call fails. It waits out a server restart (files as well), and a browser
that was logged out elsewhere gets the site's "You are logged out" page (`utils/patching/substitutions.py`, `utils/assets.py`, `api/server.py`).
A second tab no longer takes the mini game reward from the first (`api/pdw_dreamland.py`). On a phone held sideways the game alone fills the screen, because a swipe on it does not scroll (`utils/patching/substitutions.py`).

Also 2026-12-25: the page no longer reloads on every "return home". Screens that were left are taken apart instead of running on in
Ruffle, Pokemon stop moving while nobody sees them, the home keeps its screens and the island its area pictures, and the page reloads (without the intro) only when Ruffle has
taken a lot of memory (`utils/patching/swf_patches.py`, `utils/patching/substitutions.py`, new `patches/pdw_main.patched.swf`).
The hour of play is measured with the clock, "time is up" replaces an open warning, and the server ends the visit after 1 hour
and 5 minutes as the original did (`api/server.py`, `utils/save_data.py`). The area of the Dream Island follows the preferences of the
2012 guidebook, without one area taking over (`api/pdw_dreamland.py`). The gem game hides what is far from the screen and
draws no bitmap caches (`utils/patching/frame_guard.py`, `utils/assets.py`). Ripe Berries are shown on wet soil, because they
can't be watered (`utils/managers.py`).

Modified 2026-12-26: the footers no longer show the company logos and age ratings, and their copyright line says that this is an
unofficial fan project. Their legal links go to our own legal page. They are smaller and dark for logged in players as well. Inside a frame, links to other sites open a new tab (`utils/patching/substitutions.py`).

Also 2026-12-26: players whose browser has neither WebGL 2 nor WebGPU are told to turn on graphics acceleration before the game starts, because Ruffle's
canvas renderer stops after the intro. The `?rr=` switch is gone, its other renderers stop there as well (`utils/patching/substitutions.py`).

Modified 2026-12-28: the treasure chest stays whole when the ice cream game closes. It was taken apart with the game, so nobody could choose a Berry at the
Tree of Dreams until the next page load (`utils/patching/swf_patches.py`, `patches/pdw_island.patched.swf`, `patches/pdw_home.patched.swf`,
`patches/pdw_main.patched.swf`). `pgl.top.login` takes `remember=1` for a login that lasts 30 days, and logging out ends the login on the server as
well (`utils/auth.py`, `utils/account_manager.py`, `api/pgl_top.py`, `api/server.py`).

Also 2026-12-28: the special homes are back. The Pokémon Café and the Pokémon Café Forest use the archive's files; the texts existed in Japanese only, the
other languages are our translations, and the odds are ours. In the Pokémon Movie home Victini's treasure box opens for Reshiram and Zekrom and unlocks their
C-Gear skins; its trailer is left out (`utils/special_home.py`, `special_home/`, `json_data/special_islands.json`, `api/pdw_home.py`, `api/pdw_dreamland.py`,
`patches/pdw.patched.swf`, `patches/pdw_main.patched.swf`). The Promotions page gives the event Pokémon of 2010 to 2013 with their original pictures, gift
scenes and passwords, once per account and without an end date (`utils/promotions.py`, `api/pdw_campaign.py`, `json_data/event_promotions.json`,
`utils/befriend.py`, `patches/campaign.patched.swf`). Pokémon Bistro (minigame 11) starts in Ruffle and has its places on the islands again
(`patches/game11.patched.swf`, `json_data/dream_islands.json`).

Modified 2026-12-29: taking a closed mini game or a left screen apart can no longer stop the Dream World. It ran into clips that were not built yet, and the
island stayed white after the game (`utils/patching/swf_patches.py`, `patches/pdw_island.patched.swf`, `patches/pdw_home.patched.swf`, `patches/pdw_main.patched.swf`).

Also 2026-12-29: the archived pages no longer load Google Analytics or Google Fonts (`utils/patching/substitutions.py`). An account without a linked game is led
to the account page instead of running into script errors, and a login learns of a game linked later (`utils/assets.py`, `utils/auth.py`, `api/server.py`,
`api/pgl_top.py`, `api/pgl_member.py`). Where the archive has no page in a language for an ended login, a server error, Reports or GBU, the English one is shown.
Links that led nowhere are gone.

Modified 2026-12-30: players can block each other (`utils/blocks.py`, `utils/visits.py`, `api/pgl_member.py`, `api/pdw_home.py`). Optional
display extras on `/options` (`utils/display.py`: less movement, contrast, colour help, easier text, time left), off by default and
stored in the browser only.

Also 2026-12-30: Game Pals by friend code (utils/pals.py) and E-Z Mail between Dream Pals (api/pgl_mail.py, utils/mail.py).

Also 2026-12-30: the GTS report pages show the server's own anonymous totals (api/pgl_gts.py); fixes to Block, mail and Share Shelf.

Also 2026-12-30: E-Z Mail words and the display options in every site language (utils/mail_texts.py, utils/display.py).

# Things that are not working

- GBU
- Reports
