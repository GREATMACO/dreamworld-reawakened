"""The ActionScript patches for each SWF.

The patch text constants are named after the ActionScript class they change.
"""
from dataclasses import dataclass
from textwrap import dedent

from config import ROOT_DIR


@dataclass(frozen=True)
class Insertion:
    """Replaces lines of a class in a SWF's decompiled ActionScript.

    `old` is the original line(s) to replace, compared without indentation. It must occur
    exactly `count` times (each occurrence is replaced). With block=True, `old` is the
    header of a brace block (a function, an if/else chain, a switch) and the whole block
    is replaced. The replacement is indented like the first replaced line.
    """

    class_path: str
    old: str
    replacement: str
    block: bool = False
    count: int = 1


# ---------------
# SWF patch content
# ---------------


_PokemonBridge_patch = dedent("""\
    PDW_API = "../api/";
    PDW_API_SSL = "../api/";

    Logger.log("PATH : " + PokemonBridge.PATH);
    Logger.log("API : " + PDW_API);
""")

# the original code checks to see if we are connecting from localhost and tries to load
# it from a different path if we are
_Garden_patch = "this._exteriorLoader.load(new URLRequest(path + \"../../theme/assets/global/parts/interior/\" + islandId + \".swf\" + cacheBuster + version));"

# not actually sure if this is needed but its pretty much the same as the above
_PDW_patch_2 = "PDWBridge.isLocal = false;"

# ffdec decompiles this part of the code incorrectly and leaves behind an empty switch
# statement we have to remove
_closeMoveAlert_fix = ""

# ---------------
# Ruffle compatibility patches
# ---------------

# according to Blupee:
# Ruffle probably needs to assign a default value to root.transform.perspectiveProjection in order to fix this properly
_PDW_patch = dedent("""\
    if(!root.transform.perspectiveProjection)
    {
        root.transform.perspectiveProjection = new flash.geom.PerspectiveProjection();
    }
    root.transform.perspectiveProjection.projectionCenter = new Point(int(stage.stageWidth / 2),int(stage.stageHeight / 2));
""")

_Alert_patch = dedent("""\
    if(!this.root.transform.perspectiveProjection)
    {
        this.root.transform.perspectiveProjection = new flash.geom.PerspectiveProjection();
    }
    this.root.transform.perspectiveProjection.projectionCenter = new Point(int(1003 / 2),int(528 / 2));
""")

# Ruffle throws a null reference error somewhere in setting the projection center on
# pdw_home's root, even when a new PerspectiveProjection is assigned first.
_Dialog_patch = dedent("""\
    try
    {
        this.root.transform.perspectiveProjection.projectionCenter = new Point(int(1003 / 2),int(528 / 2));
    }
    catch(error:Error)
    {
    }
""")

_Dialog_insertion = Insertion(
    "bfp.tpc.pdw.dialog.Dialog",
    "this.root.transform.perspectiveProjection.projectionCenter = new Point(int(1003 / 2),int(528 / 2));",
    _Dialog_patch)

# jp.feb19.utils.Tracer calls a shitton of text rendering functions that are really
# expensive in Ruffle and cause the game to freeze for several seconds during init.
# Its an invisible debug panel, so we can just gate that code against its visibility.
_Tracer_update_patch = dedent("""\
    if(!_isShow)
    {
        return;
    }
    tracermc.tf.text = "";
""")

# Every picture of a Dream Island scene is a rectangular bitmap with transparent corners, and
# a "hitarea" child makes itself the clip's hitArea: the real outline, or nothing at all for
# the light beams of the Sparkling Sea. Ruffle stores Sprite.hitArea but ignores it when it
# looks for what was clicked, so those invisible corners and the beams swallow the clicks
# meant for the sparkles and rustling objects behind them. This makes the outline itself the
# thing that is clicked. Its events bubble up to the clip, so the click handlers stay the same.
_courseData_template_patch = dedent("""\
    this.main_course_list[i].template = new sceneClass();
    this.clickOutlines(this.main_course_list[i].template);""")
_courseData_clickOutlines_patch = dedent("""\
    private function clickOutlines(container:DisplayObjectContainer) : void
    {
       var i:int = 0;
       var child:MovieClip = null;
       for(i = 0; i < container.numChildren; i++)
       {
          child = container.getChildAt(i) as MovieClip;
          if(child)
          {
             if(child.name == "myhitarea" || getQualifiedClassName(child).indexOf("hitarea") >= 0)
             {
                child.addFrameScript(0,null);
                child.visible = true;
                child.alpha = 0;
                container["hitArea"] = null;
                container.mouseEnabled = false;
             }
             else
             {
                this.clickOutlines(child);
             }
          }
       }
    }

    public function getRandomEncountScene(n:*) : Array""")
# The sparkles of an item appear anywhere in its "backarea", also where its picture is
# transparent, so the whole box is clickable.
_setBg_setEncountEvent_patch = dedent("""\
    encount.buttonMode = true;
    encount.backarea.addFrameScript(0,null);
    encount.backarea.visible = true;
    encount.backarea.alpha = 0;""")

# ---------------
# Feature tweaks
# ---------------

# Shiny art is stored as frame 2 of each species/form SWF, so showing a shiny Pokemon
# only requires selecting frame 2 once its SWF has loaded.

# The renderer keeps the shiny flag of the latest load so the completion handler can
# select frame 2.
_PokemonRenderer_fields_patch = dedent("""\
    private var _placeName:String;

    private var _shiny:Boolean = false;""")

# When a function has a local named `number`, ffdec recompiles the filter
# `.(@number == number)` as `.(number == number)`, which matches every Pokemon. Renaming
# the local in every load function keeps the filter intact.
_PokemonRenderer_number_decl_patch = "var dexNumber:int = param1;"
_PokemonRenderer_number_filter_patch = "this.param = pokemonParams.pokemons.pokemon.(@number == dexNumber)[form];"
_PokemonRenderer_number_error_patch = \
    'throw new ArgumentError("図鑑番号" + dexNumber + ", フォルム番号" + form + "は定義されていません");'
_PokemonRenderer_packageName_patch = dedent("""\
    this._shiny = shiny;
    this.packageName = this.getPackageName(dexNumber,form);""")
_PokemonRenderer_loadToPGLIntro_packageName_patch = "this.packageName = this.getPackageName(dexNumber,form + 100);"

_PokemonRenderer_load_signature_patch = \
    "public function load(param1:int, param2:int, param3:Number = 1, shiny:Boolean = false) : void"
_PokemonRenderer_loadToArea_signature_patch = \
    "public function loadToArea(param1:int, param2:int, param3:Number, param4:Number, param5:Boolean = true, " \
    "shiny:Boolean = false) : void"
_PokemonRenderer_loadToScene_signature_patch = \
    "public function loadToScene(param1:int, param2:int, param3:String, shiny:Boolean = false) : void"

_PokemonRenderer_imageLoaderCompleteHandler_patch = dedent("""\
    if(this._shiny)
    {
       flash.display.MovieClip(this.imageLoader.content).gotoAndStop(2);
    }
    this.imageLoader.alpha = 0;""")

_IPokemonRenderer_load_patch = "function load(param1:int, param2:int, param3:Number = 1, shiny:Boolean = false) : void;"
_IPokemonRenderer_loadToArea_patch = "function loadToArea(param1:int, param2:int, param3:Number, param4:Number, param5:Boolean = true, shiny:Boolean = false) : void;"
_IPokemonRenderer_loadToScene_patch = "function loadToScene(param1:int, param2:int, param3:String, shiny:Boolean = false) : void;"

# render the player's Dream World Pokemon shiny if PDWHomeData says so (Arc and Garden
# make the same call)
_myPokemon_load_patch = "pokemon.load(PDWHomeData.myPokemonNo,PDWHomeData.myPokemonFormNo,0.55,PDWHomeData.myPokemonShiny);"

# the Garden's FarmData and the Share Shelf's ShareData manage the Pokémon the same way
_pokemonShiny_field_patch = dedent("""\
    public var pokemonFormID:Number = 0;
    public var pokemonShiny:Boolean = false;""")


_Main_pokemonShiny_patch = dedent("""\
    this.data.pokemonFormID = PDWHomeData.myPokemonFormNo;
    this.data.pokemonShiny = PDWHomeData.myPokemonShiny;""")

_PokemonFiledArea_loadToScene_patch = "this.pokemonObj.loadToScene(this.data.pokemonID,this.data.pokemonFormID,PokemonRendererScene.CROFT,this.data.pokemonShiny);"
_ShareArea_loadToScene_patch = "this.pokemonObj.loadToScene(this.data.pokemonID,this.data.pokemonFormID,PokemonRendererScene.SHARING_SHELF,this.data.pokemonShiny);"


_RCData_myPokemonShiny_field_patch = dedent("""\
    public var myPokemonFormID:Number = 0;
    public var myPokemonShiny:Boolean = false;""")

_RCData_friendPokemonShiny_field_patch = dedent("""\
    public var friendPokemonFormID:Number = 8;
    public var friendPokemonShiny:Boolean = false;""")

_Room_Main_myPokemonShiny_patch = dedent("""\
    this.rcData.myPokemonFormID = PDWHomeData.myPokemonFormNo;
    this.rcData.myPokemonShiny = PDWHomeData.myPokemonShiny;""")

_Room_Main_friendPokemonShiny_patch = dedent("""\
    this.rcData.friendPokemonFormID = PDWHomeData.anotherPokemonFormNo;
    this.rcData.friendPokemonShiny = PDWHomeData.anotherPokemonShiny;""")

_PokemonArea_myPokemon_loadToScene_patch = "this.myPokemonObj.loadToScene(this.rcData.myPokemonID,this.rcData.myPokemonFormID,PokemonRendererScene.ROOM,this.rcData.myPokemonShiny);"
_PokemonArea_friendPokemon_loadToScene_patch = "this.friendPokemonObj.loadToScene(this.rcData.friendPokemonID,this.rcData.friendPokemonFormID,PokemonRendererScene.ROOM,this.rcData.friendPokemonShiny);"

_DialogPokemonList_patch = "pokemon.loadToArea(data.pokemon_list[i].pokemon_no,data.pokemon_list[i].form_no,82,82,true,data.pokemon_list[i].shiny);"

_InitPDWHomeData_myPokemon_patch = dedent("""\
    PDWHomeData.myPokemonBall = json.pokemon.ball_name;
    PDWHomeData.myPokemonShiny = Boolean(json.pokemon.shiny);""")

_InitPDWHomeData_myPokemon_reset_patch = dedent("""\
    PDWHomeData.myPokemonBall = "";
    PDWHomeData.myPokemonShiny = false;""")

# the same for the Pokémon of the player being visited
_InitPDWHomeData_anotherPokemon_patch = dedent("""\
    PDWHomeData.anotherPokemonBall = json.friend_pokemon.ball_name;
    PDWHomeData.anotherPokemonShiny = Boolean(json.friend_pokemon.shiny);""")

_InitPDWHomeData_anotherPokemon_reset_patch = dedent("""\
    PDWHomeData.anotherPokemonBall = "";
    PDWHomeData.anotherPokemonShiny = false;""")

# the Dream Pal request dialogs show the visited player's Pokémon
_DialogFriend_anotherPokemon_patch = \
    "pokemon.loadToArea(PDWHomeData.anotherPokemonNo,PDWHomeData.anotherPokemonFormNo,180,180,true," \
    "PDWHomeData.anotherPokemonShiny);"

# The Dream Pal map counts the islands to draw before it takes the island the player came
# from out of the list, so with 4 or fewer islands it reads past the end of the list.
_World_moveCount_patch = dedent("""\
    json.friend_list.splice(i,1);
    max = Math.min(4,json.friend_list.length);
    break;""")

# The room loads its Decor one item at a time, each waiting for the last, so a room with a
# several hundred items takes many seconds to appear. This starts every load at once and
# loads each kind of Decor once.
_FirstInteriorLoader_fields_patch = dedent("""\
    private var loadCount:Number = 0;
    private var loadTotal:Number = 0;""")
_FirstInteriorLoader_startLoad_patch = dedent("""\
    private function startLoad() : *
    {
       var seen:Object = {};
       var unique:Array = [];
       var i:int = 0;
       var infoObj:* = undefined;
       var loader:InteriorLoader = null;
       for(i = 0; i < this.rcData.arrangedInteriorList.length; i++)
       {
          infoObj = this.rcData.arrangedInteriorList[i];
          if(seen[infoObj.interior_id] == undefined)
          {
             seen[infoObj.interior_id] = true;
             unique.push(infoObj);
          }
       }
       this.loadTotal = unique.length;
       if(this.loadTotal == 0)
       {
          dispatchEvent(new CustomEvent("onFirstInteriorLoadComplete"));
          return;
       }
       for(i = 0; i < unique.length; i++)
       {
          loader = new InteriorLoader();
          loader.addEventListener("onItenriorRoomLoaderComplete",this.onItenriorRoomLoaderComplete);
          loader.load(unique[i].interior_id,unique[i].interior_category_id);
       }
    }""")
_FirstInteriorLoader_complete_patch = dedent("""\
    private function onItenriorRoomLoaderComplete(evt:CustomEvent) : *
    {
       ++this.loadCount;
       if(this.loadCount == this.loadTotal)
       {
          dispatchEvent(new CustomEvent("onFirstInteriorLoadComplete"));
       }
    }""")

# Ruffle: keep main.swf's copy of the defaultVolume SharedObject up to date.
_SoundController_sendVolume_patch = dedent("""\
    ExternalInterface.addCallback("sendVolume",function(param1:*):void
    {
       my_so.data.defaultVolume = param1;
       receivedFromJavaScript(param1);
    });""")

# ---------------
# SWF paths / insertions
# ---------------

_SWF_DIR = ROOT_DIR / "dreamworld_assets" / "shared.pokemon-gl.com" / "src" / "swf"

# Ruffle's unloadAndStop() only unloads: the clips of a closed mini game played on, and each jump of theirs costs as much
# as in a running game (see frame_guard.py). Do not cut off their ENTER_FRAME listeners with stopImmediatePropagation():
# Ruffle uses one event object for all of them, so no mini game opened later would run.
_gameManager_stopTree_patch = dedent("""\
    private function stopTree(object:DisplayObject) : void
    {
        var clip:MovieClip = object as MovieClip;
        var container:DisplayObjectContainer = object as DisplayObjectContainer;
        var child:DisplayObject = null;
        var i:int = 0;
        if(clip)
        {
            clip.stop();
        }
        if(container)
        {
            i = 0;
            while(i < container.numChildren)
            {
                child = container.getChildAt(i);
                if(child)
                {
                    this.stopTree(child);
                }
                i++;
            }
        }
    }

    private function closeGame() : void
""")

_gameManager_closeGame_patch = dedent("""\
    this.area_mc.removeChild(this.gameLoader);
    this.stopTree(this.gameLoader);
""")

# The way home from the Tree of Dreams goes through the page like the island's home button, so it can reload to free the
# memory of all the mini games played (substitutions.py). dsdLeaveTree() returns true if it takes care of going home.
_yumenoki_goHome_patch = dedent("""\
    private function goHome() : void
    {
        PDWBridge.changeScene(PDWBridge.SCENE_HOME);
    }

    private function leaveTree() : void
    {
        if(ExternalInterface.available)
        {
            ExternalInterface.addCallback("dsdTreeHome",this.goHome);
            if(ExternalInterface.call("dsdLeaveTree") === true)
            {
                return;
            }
        }
        this.goHome();
    }

    private function bgmanagerFinishYumenoki(param1:Event) : void
""")

# When a line of a wrapped text is so full that only its last space doesn't fit, Ruffle puts the first letter of the next
# word on it, where the field cuts it off ("to meet the Pokémon / ou took."). A line break instead of that space gives
# what Flash showed. main.swf is loaded first, so its FontManager writes the texts of all the Dream World's screens.
_FontManager_keepLetters_patch = dedent("""\
    private static function keepLetters(param1:TextField) : void
    {
        var line:int = 0;
        var end:int = 0;
        var text:String = null;
        if(!param1.wordWrap)
        {
            return;
        }
        while(line < param1.numLines - 1)
        {
            line++;
            end = param1.getLineOffset(line);
            text = param1.text;
            if(end > 2 && text.charAt(end - 2) == " " && " \\r\\n".indexOf(text.charAt(end - 1)) < 0 && " \\r\\n".indexOf(text.charAt(end)) < 0)
            {
                param1.replaceText(end - 2,end - 1,"\\n");
            }
        }
    }

    public static function setTextID(param1:TextField, param2:String, param3:Boolean = false) : void
""")


def _text_setter_patches() -> tuple[Insertion, ...]:
    """Every place in FontManager that writes a text, with how often the line occurs."""
    lines = {"_loc4_": 2, "_loc5_": 2, "_loc6_": 2, "markupMultilingualText(param1.text,false)": 1,
             "markupMultilingualText(param1.text,true)": 1, "getAutoFontText(_loc5_,param3,param4)": 1}
    return tuple(Insertion("bfp.common.FontManager", f"param1.htmlText = {value};",
                           f"param1.htmlText = {value};\nkeepLetters(param1);", count=count)
                 for value, count in lines.items())


# The promise screen of the Korean and Japanese intro. Korean shows the clip's second frame, and Ruffle still hands out the
# first frame's button right after gotoAndStop(), so the listeners sat on a button nobody sees and "OK" did nothing.
# They are on the clip now and react to its button only (a click beside it has the clip itself as target).
_Opening_click_patch = "terms.addEventListener(MouseEvent.CLICK,function(param1:MouseEvent):void"

_Opening_clicked_patch = dedent("""\
    if(event.target == terms)
    {
        return;
    }
    terms.mouseChildren = false;
""")

_Opening_hover_patch = dedent("""\
    terms.addEventListener(MouseEvent.MOUSE_OVER,function(param1:MouseEvent):void
    {
        if(param1.target == terms)
        {
            return;
        }
        PDWBridge.sfxMouseOver();
""")

SWF_PATHS = {
    "main.swf":       _SWF_DIR / "theme" / "assets" / "common" / "main.swf",
    "pdw_home.swf":   _SWF_DIR / "pdw" / "assets" / "pdw_home.swf",
    "pdw.swf":        _SWF_DIR / "pdw" / "assets" / "pdw.swf",
    "pdw_garden.swf": _SWF_DIR / "pdw" / "assets" / "pdw_garden.swf",
    "poke.swf":       _SWF_DIR / "theme" / "assets" / "common" / "poke.swf",
    "pdw_arc.swf":    _SWF_DIR / "pdw" / "assets" / "pdw_arc.swf",
    "pdw_farm.swf":   _SWF_DIR / "pdw" / "assets" / "pdw_farm.swf",
    "pdw_room.swf":   _SWF_DIR / "pdw" / "assets" / "pdw_room.swf",
    "pdw_share.swf":  _SWF_DIR / "pdw" / "assets" / "pdw_share.swf",
    "pdw_world.swf":  _SWF_DIR / "pdw" / "assets" / "pdw_world.swf",
    "pdw_footprint.swf": _SWF_DIR / "pdw" / "assets" / "pdw_footprint.swf",
    "pdw_island.swf": _SWF_DIR / "pdw" / "assets" / "pdw_island.swf",
    "pdw_dreamtree.swf": _SWF_DIR / "pdw" / "assets" / "pdw_dreamtree.swf",
    "pdw_opening.swf": _SWF_DIR / "pdw" / "assets" / "pdw_opening.swf",
}

def _pokemon_renderer_patches(package: str) -> tuple[Insertion, ...]:
    """poke.swf has the renderer twice, in com.pokemon_gl.pdw and com.pokemon_gl.pdw2."""
    renderer = f"com.pokemon_gl.{package}.display.PokemonRenderer"
    interface = f"com.pokemon_gl.{package}.display.IPokemonRenderer"
    return (
        Insertion(renderer, "this.imageLoader.alpha = 0;", _PokemonRenderer_imageLoaderCompleteHandler_patch),
        Insertion(renderer, "var number:int = param1;", _PokemonRenderer_number_decl_patch, count=4),
        Insertion(renderer, "this.param = pokemonParams.pokemons.pokemon.(@number == number)[form];",
                  _PokemonRenderer_number_filter_patch, count=4),
        Insertion(renderer, 'throw new ArgumentError("図鑑番号" + number + ", フォルム番号" + form + "は定義されていません");',
                  _PokemonRenderer_number_error_patch, count=4),
        Insertion(renderer, "this.packageName = this.getPackageName(number,form);",
                  _PokemonRenderer_packageName_patch, count=3),
        Insertion(renderer, "this.packageName = this.getPackageName(number,form + 100);",
                  _PokemonRenderer_loadToPGLIntro_packageName_patch),
        Insertion(renderer, "public function loadToScene(param1:int, param2:int, param3:String) : void",
                  _PokemonRenderer_loadToScene_signature_patch),
        Insertion(renderer, "public function loadToArea(param1:int, param2:int, param3:Number, param4:Number, "
                            "param5:Boolean = true) : void",
                  _PokemonRenderer_loadToArea_signature_patch),
        Insertion(renderer, "public function load(param1:int, param2:int, param3:Number = 1) : void",
                  _PokemonRenderer_load_signature_patch),
        Insertion(renderer, "private var _placeName:String;", _PokemonRenderer_fields_patch),
        Insertion(interface, "function loadToScene(param1:int, param2:int, param3:String) : void;",
                  _IPokemonRenderer_loadToScene_patch),
        Insertion(interface, "function loadToArea(param1:int, param2:int, param3:Number, param4:Number, "
                             "param5:Boolean = true) : void;",
                  _IPokemonRenderer_loadToArea_patch),
        Insertion(interface, "function load(param1:int, param2:int, param3:Number = 1) : void;",
                  _IPokemonRenderer_load_patch),
    )


INSERTIONS: dict[str, tuple[Insertion, ...]] = {
    "main.swf": (
        Insertion("bfp.common.PokemonBridge",
                  'Logger.log("PATH : " + PokemonBridge.PATH);\nLogger.log("API : " + PDW_API);',
                  _PokemonBridge_patch),
        Insertion("bfp.main.SoundController", 'ExternalInterface.addCallback("sendVolume",this.receivedFromJavaScript);',
                  _SoundController_sendVolume_patch),
        Insertion("bfp.common.FontManager",
                  "public static function setTextID(param1:TextField, param2:String, param3:Boolean = false) : void",
                  _FontManager_keepLetters_patch),
        *_text_setter_patches(),
    ),
    "pdw_home.swf": (
        # InitPDWHomeData copies the API response into PDWHomeData, so the shiny flag needs
        # the same copy. Every SWF shares pdw.swf's PDWHomeData, which pdw.swf loads first,
        # and that copy has no shiny field. AVM2 class objects are dynamic, so setting
        # myPokemonShiny here creates it, and the SWFs that read it see the same value.
        Insertion("bfp.tpc.pdw.home.InitPDWHomeData", 'PDWHomeData.myPokemonBall = "";',
                  _InitPDWHomeData_myPokemon_reset_patch),
        Insertion("bfp.tpc.pdw.home.InitPDWHomeData", "PDWHomeData.myPokemonBall = json.pokemon.ball_name;",
                  _InitPDWHomeData_myPokemon_patch),
        Insertion("bfp.tpc.pdw.home.InitPDWHomeData", 'PDWHomeData.anotherPokemonBall = "";',
                  _InitPDWHomeData_anotherPokemon_reset_patch),
        Insertion("bfp.tpc.pdw.home.InitPDWHomeData", "PDWHomeData.anotherPokemonBall = json.friend_pokemon.ball_name;",
                  _InitPDWHomeData_anotherPokemon_patch),
        *(Insertion(f"bfp.tpc.pdw.dialog.{dialog}",
                    "pokemon.loadToArea(PDWHomeData.anotherPokemonNo,PDWHomeData.anotherPokemonFormNo,180,180);",
                    _DialogFriend_anotherPokemon_patch)
          for dialog in ("DialogInviteFriend", "DialogBecomeFriend")),
        _Dialog_insertion,
    ),
    "pdw_footprint.swf": (
        _Dialog_insertion,
    ),
    "pdw.swf": (
        Insertion("bfp.tpc.pdw.pdw.PDW",
                  "root.transform.perspectiveProjection.projectionCenter = "
                  "new Point(int(stage.stageWidth / 2),int(stage.stageHeight / 2));", _PDW_patch),
        Insertion("bfp.tpc.pdw.pdw.PDW", 'PDWBridge.isLocal = localConnection.domain == "localhost";', _PDW_patch_2),
        Insertion("bfp.tpc.pdw.dialog.Alert",
                  "this.root.transform.perspectiveProjection.projectionCenter = new Point(int(1003 / 2),int(528 / 2));",
                  _Alert_patch),
        Insertion("bfp.tpc.pdw.pdw.PDW", "switch(0)", _closeMoveAlert_fix, block=True),
        Insertion("bfp.tpc.pdw.dialog.DialogPokemonList",
                  "pokemon.loadToArea(data.pokemon_list[i].pokemon_no,data.pokemon_list[i].form_no,82,82);",
                  _DialogPokemonList_patch),
        Insertion("jp.feb19.utils.Tracer", 'tracermc.tf.text = "";', _Tracer_update_patch),
    ),
    "pdw_garden.swf": (
        Insertion("bfp.tpc.pdw.garden.Garden",
                  "pokemon.load(PDWHomeData.myPokemonNo,PDWHomeData.myPokemonFormNo,0.55);",
                  _myPokemon_load_patch),
        Insertion("bfp.tpc.pdw.garden.Garden", 'if(new LocalConnection().domain == "localhost")',
                  _Garden_patch, block=True),
    ),
    "poke.swf": _pokemon_renderer_patches("pdw") + _pokemon_renderer_patches("pdw2"),
    "pdw_arc.swf": (
        Insertion("bfp.tpc.pdw.arc.Arc", "pokemon.load(PDWHomeData.myPokemonNo,PDWHomeData.myPokemonFormNo,0.55);",
                  _myPokemon_load_patch),
    ),
    "pdw_farm.swf": (
        Insertion("bfp.pdw.farm.objects.PokemonFiledArea",
                  "this.pokemonObj.loadToScene(this.data.pokemonID,this.data.pokemonFormID,"
                  "PokemonRendererScene.CROFT);", _PokemonFiledArea_loadToScene_patch),
        Insertion("bfp.pdw.farm.document.Main", "this.data.pokemonFormID = PDWHomeData.myPokemonFormNo;",
                  _Main_pokemonShiny_patch),
        Insertion("bfp.pdw.farm.FarmData", "public var pokemonFormID:Number = 0;", _pokemonShiny_field_patch),
    ),
    "pdw_share.swf": (
        Insertion("bfp.pdw.share.view.PokemonArea",
                  "this.pokemonObj.loadToScene(this.data.pokemonID,this.data.pokemonFormID,"
                  "PokemonRendererScene.SHARING_SHELF);", _ShareArea_loadToScene_patch),
        Insertion("bfp.pdw.share.document.Main", "this.data.pokemonFormID = PDWHomeData.myPokemonFormNo;",
                  _Main_pokemonShiny_patch),
        Insertion("bfp.pdw.share.ShareData", "public var pokemonFormID:Number = 0;", _pokemonShiny_field_patch),
    ),
    "pdw_room.swf": (
        Insertion("bfp.pdw.room.objects.PokemonArea",
                  "this.myPokemonObj.loadToScene(this.rcData.myPokemonID,this.rcData.myPokemonFormID,"
                  "PokemonRendererScene.ROOM);", _PokemonArea_myPokemon_loadToScene_patch, count=2),
        Insertion("bfp.pdw.room.objects.PokemonArea",
                  "this.friendPokemonObj.loadToScene(this.rcData.friendPokemonID,this.rcData.friendPokemonFormID,"
                  "PokemonRendererScene.ROOM);", _PokemonArea_friendPokemon_loadToScene_patch),
        Insertion("bfp.pdw.room.document.Main", "this.rcData.friendPokemonFormID = PDWHomeData.anotherPokemonFormNo;",
                  _Room_Main_friendPokemonShiny_patch),
        Insertion("bfp.pdw.room.document.Main", "this.rcData.myPokemonFormID = PDWHomeData.myPokemonFormNo;",
                  _Room_Main_myPokemonShiny_patch),
        Insertion("bfp.pdw.common_y.RCData", "public var friendPokemonFormID:Number = 8;",
                  _RCData_friendPokemonShiny_field_patch),
        Insertion("bfp.pdw.common_y.RCData", "public var myPokemonFormID:Number = 0;",
                  _RCData_myPokemonShiny_field_patch),
        Insertion("bfp.pdw.room.net.FirstInteriorLoader", "private var loadCount:Number = 0;",
                  _FirstInteriorLoader_fields_patch),
        Insertion("bfp.pdw.room.net.FirstInteriorLoader", "private function startLoad() : *",
                  _FirstInteriorLoader_startLoad_patch, block=True),
        Insertion("bfp.pdw.room.net.FirstInteriorLoader",
                  "private function onItenriorRoomLoaderComplete(evt:CustomEvent) : *",
                  _FirstInteriorLoader_complete_patch, block=True),
    ),
    "pdw_world.swf": (
        Insertion("bfp.tpc.pdw.world.World", "json.friend_list.splice(i,1);\nbreak;", _World_moveCount_patch),
    ),
    "pdw_dreamtree.swf": (
        Insertion("bfp.pdw.yumenoki.main", "PDWBridge.changeScene(PDWBridge.SCENE_HOME);", "leaveTree();", count=2),
        Insertion("bfp.pdw.yumenoki.main", "private function bgmanagerFinishYumenoki(param1:Event) : void",
                  _yumenoki_goHome_patch),
    ),
    "pdw_opening.swf": (
        Insertion("bfp.tpc.pdw.opening.Opening",
                  "terms.button.addEventListener(MouseEvent.CLICK,function(param1:MouseEvent):void", _Opening_click_patch),
        Insertion("bfp.tpc.pdw.opening.Opening", "terms.button.mouseEnabled = false;", _Opening_clicked_patch),
        Insertion("bfp.tpc.pdw.opening.Opening",
                  "terms.button.addEventListener(MouseEvent.MOUSE_OVER,function(param1:MouseEvent):void\n{\n"
                  "PDWBridge.sfxMouseOver();", _Opening_hover_patch),
    ),
    "pdw_island.swf": (
        Insertion("bfp.pdw.yumeshima.gameManager", "private function closeGame() : void", _gameManager_stopTree_patch),
        Insertion("bfp.pdw.yumeshima.gameManager", "this.area_mc.removeChild(this.gameLoader);",
                  _gameManager_closeGame_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "this.main_course_list[i].template = new sceneClass();",
                  _courseData_template_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "public function getRandomEncountScene(n:*) : Array",
                  _courseData_clickOutlines_patch),
        Insertion("bfp.pdw.yumeshima.setBg", "encount.buttonMode = true;", _setBg_setEncountEvent_patch),
    ),
}

# SWFs whose main timeline is cut to its first frame (see timeline.py)
FIRST_FRAME_ONLY = {"pdw_world.swf"}
