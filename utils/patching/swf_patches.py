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
    this.main_course_list[i].templateClass = sceneClass;
    this.main_course_list[i].outline = this.clickOutlines;""")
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

# A Pokemon moves by script: two endless animators each, for the body and its shadow. Nobody stopped them when a screen was
# left, so every trip to the island left the Pokemon of the Share Shelf, the garden field and the island moving for good.
# They rest now while the Pokemon is not on the stage.
_PokemonAnimator_stage_patch = dedent("""\
    this.speed = parseFloat(param3.speed.toString() || "1");
    this.target1.addEventListener(Event.ADDED_TO_STAGE,this.addedToStageHandler);
    this.target1.addEventListener(Event.REMOVED_FROM_STAGE,this.removedFromStageHandler);
""")

_PokemonAnimator_fields_patch = dedent("""\
    private var animator2:Animator;

    private var wanted:Boolean = false;

    private var startFrame:int = 0;
""")

_PokemonAnimator_play_patch = dedent("""\
    private function addedToStageHandler(param1:Event) : void
    {
        if(this.wanted)
        {
            this.play(this.startFrame);
        }
    }

    private function removedFromStageHandler(param1:Event) : void
    {
        var wasWanted:Boolean = this.wanted;
        this.stop();
        this.wanted = wasWanted;
    }

    public function play(param1:int = 0) : void
    {
        this.stop();
        this.wanted = true;
        this.startFrame = param1;
        if(!this.target1.stage)
        {
            return;
        }
        this.motion = this.motion || PokemonMotion.getMotion(this.type,this.scale,this.speed);
        this.animator1 = this.animator1 || new Animator(this.motion,this.target1);
        this.animator1.repeatCount = 0;
        this.animator1.play(param1);
        this.animator2 = this.animator2 || new Animator(this.motion,this.target2);
        this.animator2.repeatCount = 0;
        this.animator2.play(param1);
        this.animator1.addEventListener(MotionEvent.MOTION_END,this.motionEndHandler);
    }
""")

_PokemonAnimator_stop_patch = dedent("""\
    public function stop() : void
    {
        this.wanted = false;
""")

# ffdec writes this attribute in a way it can't read again
_PokemonAnimator_centerFrame_patch = "return parseInt(this.motion.@_loc1_::standardFrame);"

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

# Flash's unloadAndStop() stopped a screen for good. Ruffle's only takes it off the stage: it still runs every clip of it,
# until nothing refers to the screen any more. The Share Shelf and the Dream Island are referred to for ever by their own
# static objects, so every trip to the island left one more of each, and after 6 trips they took all of the time (28 ms per
# picture instead of 1). This takes a closed screen apart, so that what is left has nothing to run. Do not cut off the
# ENTER_FRAME listeners with stopImmediatePropagation(): Ruffle uses one event object for all of them, so no mini game
# opened later would run. The treasure chest (chest_main in takarabako.swf) is one for all screens, and the ice cream game puts
# it into itself, so it has to stay whole: taken apart, it opened invisible at the Tree of Dreams until the next page load.
_discardTree = dedent("""\
    private function discardTree(object:*) : void
    {
        var clip:flash.display.MovieClip = object as flash.display.MovieClip;
        var loader:flash.display.Loader = object as flash.display.Loader;
        var container:flash.display.DisplayObjectContainer = object as flash.display.DisplayObjectContainer;
        var child:flash.display.DisplayObject = null;
        var i:int = 0;
        if(clip)
        {
            clip.stop();
        }
        if(loader)
        {
            if(loader.content)
            {
                this.discardTree(loader.content);
            }
            return;
        }
        if(container)
        {
            i = container.numChildren - 1;
            while(i >= 0)
            {
                // a clip that was not built yet is null here, and a clip that goes may take others along
                try
                {
                    child = container.getChildAt(i);
                    if(child && child.name != "chest_main")
                    {
                        this.discardTree(child);
                    }
                    container.removeChildAt(i);
                }
                catch(error:Error)
                {
                }
                i--;
            }
        }
    }

""")

# The gem game (8) builds its whole level at once, several screens of rails, gems and shapes. On every frame Ruffle asks
# each of them whether the mouse is on it, which took more than half of the time, and lets every gem twinkle. It skips
# invisible objects, so everything far from the screen is hidden here. The game hides collected gems itself, so only what
# this has hidden is shown again. The shapes are looked at up to 600 pixels ahead of the cart, well inside the borders.
_gameManager_hideFarObjects_patch = dedent("""\
    private var gemStage:DisplayObjectContainer;

    private var gemFrames:int = 0;

    private function findGemStage(object:*, depth:int) : DisplayObjectContainer
    {
        var container:DisplayObjectContainer = object as DisplayObjectContainer;
        var found:DisplayObjectContainer = null;
        var i:int = 0;
        if(!container || depth > 10)
        {
            return null;
        }
        if(container.getChildByName("objAdd") && container.getChildByName("railAdd"))
        {
            return container;
        }
        while(i < container.numChildren && !found)
        {
            found = this.findGemStage(container.getChildAt(i),depth + 1);
            i++;
        }
        return found;
    }

    private function hideFarObjects(e:Event) : void
    {
        var group:DisplayObjectContainer = null;
        var child:* = undefined;
        var origin:Number = 0;
        var near:Boolean = false;
        var i:int = 0;
        ++this.gemFrames;
        if(this.gemFrames % 10 != 0 || !this.gameLoader)
        {
            return;
        }
        if(!this.gemStage || !this.gemStage.stage)
        {
            this.gemStage = this.findGemStage(this.gameLoader,0);
        }
        if(!this.gemStage)
        {
            return;
        }
        for each(var name:String in ["railAdd","objAdd","shapeAdd","bonusRailAdd","bonusObjAdd","bonusShapeAdd"])
        {
            group = this.gemStage.getChildByName(name) as DisplayObjectContainer;
            if(group && group.visible)
            {
                origin = group.localToGlobal(new Point(0,0)).x;
                i = group.numChildren - 1;
                while(i >= 0)
                {
                    child = group.getChildAt(i);
                    near = origin + child.x > -600 && origin + child.x < 1700;
                    if(near && child.dsdHidden)
                    {
                        child.dsdHidden = false;
                        child.visible = true;
                        if(child.blink)
                        {
                            child.blink.play();
                        }
                    }
                    else if(!near && child.visible)
                    {
                        child.dsdHidden = true;
                        child.visible = false;
                        if(child.blink)
                        {
                            child.blink.stop();
                        }
                    }
                    i--;
                }
            }
        }
    }

""")

_gameManager_loadSwf_patch = dedent("""\
    this.area_mc.addChild(this.gameLoader);
    if(this.json_data.minigame_id == 8)
    {
        this.area_mc.addEventListener(Event.ENTER_FRAME,this.hideFarObjects);
    }
""")

_gameManager_closeGame_patch = dedent("""\
    this.area_mc.removeEventListener(Event.ENTER_FRAME,this.hideFarObjects);
    this.gemStage = null;
    this.area_mc.removeChild(this.gameLoader);
    this.discardTree(this.gameLoader);
""")

_Main_changeScene_patch = dedent("""\
    var oldScene:* = this._loader.content;
    removeChild(oldScene);
    this.discardTree(oldScene);
    this._loader.unloadAndStop();
""")

# Ruffle never frees a SWF it has loaded (ruffle-rs/ruffle#24864, #24918), and the player's home loaded its six screens
# again on every return, 43 MB each time. The screens are made to be left and entered again, so the home keeps them, but
# for the Share Shelf and the garden field: these have small files and many objects, and Ruffle runs all objects, also
# the ones nobody sees. PDWBridge is one class for all SWFs and dynamic, so it can hold the screens.
_Home_fields_patch = dedent("""\
    private var _loaders:Array;

    private var _keepScreens:Boolean = false;
""")

_Home_startLoaders_patch = dedent("""\
    this._keepScreens = PDWHomeData.currentHomeType == PDWHomeData.HOME_MINE;
    if(this._keepScreens && PDWBridge["dsdHomeScreens"])
    {
        loaders = new MultipleLoader([path + "pdw_share.swf" + cacheBuster + versionPDWShare,path + "pdw_farm.swf" + cacheBuster + versionPDWFarm]);
        loaders.addEventListener(IOErrorEvent.IO_ERROR,this.loadErrorHandler);
        loaders.addEventListener(MultipleLoader.LOAD_COMPLETE,this.loadCompleteHandler);
        loaders.addEventListener(MultipleLoader.LOAD_PROGRESS,this.loadProgressHandler);
    }
    loaders.start();
""")

# the order of the screens: garden, Share Shelf, bridge, garden field, footprints, room
_Home_loadComplete_patch = dedent("""\
    var kept:Array = PDWBridge["dsdHomeScreens"];
    this._loaders = loaders.loaders;
    if(this._keepScreens)
    {
        if(kept)
        {
            this._loaders = [kept[0],this._loaders[0],kept[1],this._loaders[1],kept[2],kept[3]];
        }
        PDWBridge["dsdHomeScreens"] = [this._loaders[0],this._loaders[2],this._loaders[4],this._loaders[5]];
    }
    for each(var screen:* in this._loaders)
    {
        screen.content.x = 0;
        screen.content.alpha = 1;
        screen.content.mouseEnabled = true;
        screen.content.mouseChildren = true;
    }
""")

_Home_release_patch = dedent("""\
    this._current = null;
    for(var k:int = 0; k < this._loaders.length; k++)
    {
        if(!this._keepScreens || k == 1 || k == 3)
        {
            this.discardTree(this._loaders[k].content);
            this._loaders[k].unloadAndStop();
        }
    }
    this._loaders = [];
""")

# The garden keeps its scenery, too. The home waits for this event before it shows anything.
_Garden_keptExterior_patch = dedent("""\
    if(Boolean(this._exteriorLoader) && Boolean(this._exteriorLoader.content) && this._islandId == islandId)
    {
        dispatchEvent(new Event(Event.COMPLETE));
""")

# The pictures of an area (up to 1.7 MB) are only a collection of classes, so one copy serves every visit.
_courseData_loadTemplate_patch = dedent("""\
    if(!bfp.PDWBridge["dsdAreas"])
    {
        bfp.PDWBridge["dsdAreas"] = {};
    }
    this.templateUrl = String(url);
    this.template_loader = bfp.PDWBridge["dsdAreas"][this.templateUrl];
    if(!this.template_loader)
    {
        this.template_loader = new Loader();
        this.template_loader.load(req);
    }
    this.template_loader.addEventListener(Event.ENTER_FRAME,this.templateLoaderEnterFrameHandler);
""")

_courseData_templateLoaded_patch = dedent("""\
    this.template_loader.removeEventListener(Event.ENTER_FRAME,this.templateLoaderEnterFrameHandler);
    bfp.PDWBridge["dsdAreas"][this.templateUrl] = this.template_loader;
""")

# An island has up to 26 scenes, of which one is on the stage. Ruffle runs the other ones as well, 3000 objects behind every
# mini game, and again for each gotoAndStop(). So a scene is made when it is needed and taken apart when it is left. All it
# has to remember is its encounter: the object with the name of the old one takes its place and its click handler. A scene
# with a Pokemon that stands there stays as it is.
_sceneData_template_patch = dedent("""\
    public var templateClass:Class;

    public var outline:Function;

    public var canRest:Boolean = false;

    public var onRest:Function;

    public var onWake:Function;

    private var _template:MovieClip;

    public function get template() : MovieClip
    {
        if(!this._template && this.templateClass)
        {
            this._template = new this.templateClass() as MovieClip;
            this.outline(this._template);
            if(this.onWake != null)
            {
                this.onWake(this._template);
            }
        }
        return this._template;
    }

    public function get onStage() : Boolean
    {
        return this._template != null && this._template.stage != null;
    }

    public function rest() : void
    {
        if(this._template && (this.canRest || this.encountType == TYPE_FREEAREA))
        {
            this.close();
        }
    }

    public function close() : void
    {
        if(this._template)
        {
            if(this.onRest != null)
            {
                this.onRest();
            }
            this.discardTree(this._template);
            this._template = null;
        }
    }
""")

_setBg_restScenes_patch = dedent("""\
    private function restScenes() : void
    {
        for each(var entry:* in this.encountAndPokemonList)
        {
            if(!entry.objFlag && entry.scene.template.getChildByName(entry.encount.name) == entry.encount)
            {
                this.prepareRest(entry);
            }
        }
        this._buildbg.courseDataMain.restScenes(this.now_scene);
    }

    private function prepareRest(entry:*) : void
    {
        var scene:* = entry.scene;
        var objectName:String = entry.encount.name;
        scene.canRest = true;
        scene.onRest = function():void
        {
            if(scene.encountType == sceneData.TYPE_POKEMON && entry.loader.renderPokemon.display.parent)
            {
                entry.loader.renderPokemon.display.parent.removeChild(entry.loader.renderPokemon.display);
            }
        };
        scene.onWake = function(template:MovieClip):void
        {
            entry.encount = template.getChildByName(objectName);
            scene.encountObject = entry.encount;
            if(scene.encountType == sceneData.TYPE_POKEMON)
            {
                template.addChildAt(entry.loader.renderPokemon.display,template.getChildIndex(entry.encount));
            }
            if(scene.encountType == sceneData.TYPE_POKEMON || scene.encountType == sceneData.TYPE_ITEM)
            {
                setEncountEvent(entry.encount);
            }
        };
    }

    public function getStartSceneData() : sceneData
""")

_setBg_changeScene_patch = dedent("""\
    var leftScene:* = this.now_scene;
    this.now_scene = this.next_scene;
    if(leftScene != this.now_scene)
    {
        leftScene.rest();
    }
""")

_courseData_restScenes_patch = dedent("""\
    public function restScenes(shown:*) : void
    {
        for each(var scene:* in this.main_course_list)
        {
            if(scene != shown)
            {
                scene.rest();
            }
        }
    }

    public function remove() : void
""")

# The island closes before it fades out, so the scene on the stage has to stay; changeScene() of pdw_main.swf takes it apart.
_courseData_remove_patch = dedent("""\
    if(!this.main_course_list[i].onStage)
    {
        this.main_course_list[i].onWake = null;
        this.main_course_list[i].templateClass = null;
        this.main_course_list[i].close();
    }
    this.main_course_list[i] = null;
""")

# Entering a scene with an item adds 8 sparkles that start their animation again and again, also after the scene was left,
# so walking to and fro made the island and every mini game slower. They go when their scene is not on the stage any more.
_encountMotion_rustle_patch = dedent("""\
    public function startPokemonEncountMotion(obj:*, first_time:Number = 0) : void
    {
        if(!obj.parent)
        {
            return;
        }
""")

_encountMotion_star_patch = dedent("""\
    private function motionStar(mc:*, delaytime:*, backarea:*, scale:*) : *
    {
        if(!mc.stage)
        {
            if(mc.parent)
            {
                mc.parent.removeChild(mc);
            }
            return;
        }
""")

# No intro after a reload of our own (substitutions.py): dsdSkipOpening() returns true once after it.
_Main_opening_patch = dedent("""\
    PDWBridge.changeScene(flash.external.ExternalInterface.available && flash.external.ExternalInterface.call("dsdSkipOpening") === true ? PDWBridge.SCENE_HOME : PDWBridge.SCENE_OPENING);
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

# The 1 hour play time. A Timer only counts while Ruffle draws, so the hour stood still while the browser tab was in the
# background, and nobody was sent home. This looks at the clock once a second instead. The dialogs are the original ones:
# one after the hour, again every minute, and after 5 minutes the one without "Keep playing". It has to be one timer for all
# of them: after a long pause Ruffle sets its timer clock back, and a timer started meanwhile fires minutes too late.
_PDWEnterCheck_fields_patch = dedent("""\
    private static var _hourEnd:Number = 0;

    private static var _warnings:int = -1;

    private static function setHourTimer(param1:Number) : void
""")

_PDWEnterCheck_setHourTimer_patch = dedent("""\
    _hourEnd = new Date().getTime() + param1 * 1000;
    _warnings = -1;
    _ticketTimer = new Timer(1000,0);
    _ticketTimer.addEventListener(TimerEvent.TIMER,ticketTimerHandler);
""")

_PDWEnterCheck_ticketTimerHandler_patch = dedent("""\
    private static function ticketTimerHandler(param1:TimerEvent) : void
    {
        var minutes:int = int(Math.floor((new Date().getTime() - _hourEnd) / 60000));
        if(minutes < 0)
        {
            return;
        }
        _ticketFlag = false;
        if(PokemonBridge.now != PokemonBridge.SITE_PDW || minutes < 5 && minutes <= _warnings)
        {
            return;
        }
        if(!PokemonBridge.pdwAlertFlag)
        {
            PokemonBridge.dispatchEvent(new Event(PokemonBridge.MINI_GAME_PAUSE));
        }
        if(minutes < 5)
        {
            PDWEnterBridge.dispatchEvent(new Event(_warnings < 0 ? PDWEnterBridge.PDW_ONE_HOUR_ALERT_SLEEP : PDWEnterBridge.PDW_PRESSURE_ALERT_SLEEP));
            _warnings = minutes;
            return;
        }
        _ticketTimer.stop();
        _ticketTimer.removeEventListener(TimerEvent.TIMER,ticketTimerHandler);
        PDWEnterBridge.dispatchEvent(new Event(PDWEnterBridge.PDW_EXIT_ALERT_SLEEP));
    }
""")

# "Time is up" waited until an open "Keep playing" warning was answered. It takes its place now.
_PDW_exitAlert_patch = dedent("""\
    this.closeNotificationAlert();
    this.closeNotificationAlertSleep();
""")

# The movie home's billboard played a trailer whose stream is gone (utils/special_home.py takes it out of the layout).
_Main_noTrailer_patch = """if(!campaignData.data.home.hasOwnProperty("movieplayer"))
{
   break;
}
flvlist = [];"""

# Pokémon Bistro stayed at "Loading... 0%". Ruffle runs ENTER_FRAME before the first frame's stop(), so the play() of
# _preLoad() was undone at once. Then the game looked for its parts next to main.swf instead of next to itself.
_Bistro_start_patch = """if(currentFrame == 1)
{
   play();
}
this._wait();"""

# The texts of the special homes come with those of the Pokémon Café (utils/special_home.py). The new names get past the
# copies of the old files that browsers keep for a week.
_PDW_specialHomeTexts_patch = (
    'FontManager.loadStringsXml([path + la + "/xml/special_home_strings.xml",'
    'path + la + "/xml/special_home_format.xml"],"pdw_files16");'
)

SWF_PATHS = {
    "main.swf":       _SWF_DIR / "theme" / "assets" / "common" / "main.swf",
    "pdw_home.swf":   _SWF_DIR / "pdw" / "assets" / "pdw_home.swf",
    "pdw.swf":        _SWF_DIR / "pdw" / "assets" / "pdw.swf",
    "pdw_main.swf":   _SWF_DIR / "pdw" / "assets" / "pdw_main.swf",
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
    "campaign.swf":   _SWF_DIR / "campaign" / "assets" / "campaign.swf",
    "game11.swf":     _SWF_DIR / "pdw" / "assets" / "game" / "game11.swf",
}

def _pokemon_renderer_patches(package: str) -> tuple[Insertion, ...]:
    """poke.swf has the renderer twice, in com.pokemon_gl.pdw and com.pokemon_gl.pdw2."""
    renderer = f"com.pokemon_gl.{package}.display.PokemonRenderer"
    interface = f"com.pokemon_gl.{package}.display.IPokemonRenderer"
    animator = f"com.pokemon_gl.{package}.display.PokemonAnimator"
    return (
        Insertion(animator, 'this.speed = parseFloat(param3.speed.toString() || "1");', _PokemonAnimator_stage_patch),
        Insertion(animator, "private var animator2:Animator;", _PokemonAnimator_fields_patch),
        Insertion(animator, "public function play(param1:int = 0) : void", _PokemonAnimator_play_patch, block=True),
        Insertion(animator, "return parseInt(this.motion._loc1_::@standardFrame);", _PokemonAnimator_centerFrame_patch),
        Insertion(animator, "public function stop() : void\n{", _PokemonAnimator_stop_patch),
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


def _cjk_text(field: str, value: str) -> str:
    """The text fields of the Promotions page hold Latin letters only, so Japanese and Korean go through FontManager."""
    return dedent(f"""\
        if(PokemonBridge.lang == "ja" || PokemonBridge.lang == "ko")
        {{
            FontManager.setText({field},{value});
        }}
        else
        {{
            {field}.text = {value};
        }}
    """)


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
        Insertion("bfp.main.alert.PDWEnterCheck",
                  "_ticketTimer = new Timer(param1 * 1000,1);\n"
                  "_ticketTimer.addEventListener(TimerEvent.TIMER_COMPLETE,ticketTimerHandler);", _PDWEnterCheck_setHourTimer_patch),
        Insertion("bfp.main.alert.PDWEnterCheck", "private static function ticketTimerHandler(param1:TimerEvent) : void",
                  _PDWEnterCheck_ticketTimerHandler_patch, block=True),
        Insertion("bfp.main.alert.PDWEnterCheck", "private static function setHourTimer(param1:Number) : void",
                  _PDWEnterCheck_fields_patch),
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
        Insertion("bfp.tpc.pdw.home.Home", "private var _loaders:Array;", _Home_fields_patch),
        Insertion("bfp.tpc.pdw.home.Home", "loaders.start();", _Home_startLoaders_patch),
        Insertion("bfp.tpc.pdw.home.Home", "this._loaders = loaders.loaders;", _Home_loadComplete_patch),
        Insertion("bfp.tpc.pdw.home.Home", "this._current = null;\nthis._loaders = [];", _Home_release_patch),
        Insertion("bfp.tpc.pdw.home.Home", "public function release() : void", _discardTree + "public function release() : void"),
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
        *(Insertion("bfp.tpc.pdw.pdw.PDW", f"case PDWEnterBridge.{event}:", f"case PDWEnterBridge.{event}:\n{_PDW_exitAlert_patch}")
          for event in ("PDW_EXIT_ALERT", "PDW_EXIT_ALERT_SLEEP")),
        Insertion("bfp.tpc.pdw.dialog.DialogPokemonList",
                  "pokemon.loadToArea(data.pokemon_list[i].pokemon_no,data.pokemon_list[i].form_no,82,82);",
                  _DialogPokemonList_patch),
        Insertion("bfp.tpc.pdw.pdw.PDW",
                  'FontManager.loadStringsXml([path + la + "/xml/campaign_strings.xml",path + la + "/xml/campaign_format.xml"],"pdw_files16");',
                  _PDW_specialHomeTexts_patch),
        Insertion("jp.feb19.utils.Tracer", 'tracermc.tf.text = "";', _Tracer_update_patch),
    ),
    "pdw_main.swf": (
        Insertion("bfp.tpc.pdw.main.Main", "removeChild(this._loader.content);\nthis._loader.unloadAndStop();",
                  _Main_changeScene_patch),
        Insertion("bfp.tpc.pdw.main.Main", 'public function loadScene(scene:String = "scene_world") : void',
                  _discardTree + 'public function loadScene(scene:String = "scene_world") : void'),
        Insertion("bfp.tpc.pdw.main.Main", "PDWBridge.changeScene(PDWBridge.SCENE_OPENING);", _Main_opening_patch, count=2),
        Insertion("bfp.tpc.pdw.main.Main", "flvlist = [];", _Main_noTrailer_patch),
    ),
    "campaign.swf": (
        # "Sign Up" went to pokemon.com, which knows nothing of our accounts. The front page has the login and the sign-up.
        Insertion("bfp.pgl.campaign.CampaignDetail", 'PokemonBridge.href(_loc5_,"_brank");', 'PokemonBridge.href("/","_self");'),
        *(Insertion(f"bfp.pgl.campaign.{name}", f"{field}.text = {value};", _cjk_text(field, value))
          for name, field, value in (("CampaignDigestItem", "this._titleTf", "this._json.campaign_name"),
                                     ("CampaignDetail", "this._titleTf", "this._json.campaign.campaign_name"),
                                     ("CampaignDetail", "this._dateTf", "_loc2_"),
                                     ("CampaignDetail", "this._summaryTf", "_loc3_"))),
    ),
    "game11.swf": (
        Insertion("Main", "this._wait();", _Bistro_start_patch),
        Insertion("Main", "_loc4_ = stage.loaderInfo;", "_loc4_ = this.loaderInfo;"),
    ),
    "pdw_garden.swf": (
        Insertion("bfp.tpc.pdw.garden.Garden",
                  "if(Boolean(this._exteriorLoader) && Boolean(this._exteriorLoader.content) && this._islandId == islandId)\n{",
                  _Garden_keptExterior_patch),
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
        Insertion("bfp.pdw.yumeshima.gameManager", "private function closeGame() : void",
                  _gameManager_hideFarObjects_patch + _discardTree + "private function closeGame() : void"),
        Insertion("bfp.pdw.yumeshima.gameManager", "this.area_mc.addChild(this.gameLoader);", _gameManager_loadSwf_patch),
        Insertion("bfp.pdw.yumeshima.gameManager", "this.area_mc.removeChild(this.gameLoader);",
                  _gameManager_closeGame_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "this.main_course_list[i].template = new sceneClass();",
                  _courseData_template_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "private var template_loader:*;", "private var template_loader:*;\n\nprivate var templateUrl:String;"),
        Insertion("bfp.pdw.yumeshima.courseData",
                  "this.template_loader = new Loader();\n"
                  "this.template_loader.addEventListener(Event.ENTER_FRAME,this.templateLoaderEnterFrameHandler);\n"
                  "this.template_loader.load(req);", _courseData_loadTemplate_patch),
        Insertion("bfp.pdw.yumeshima.courseData",
                  "this.template_loader.removeEventListener(Event.ENTER_FRAME,this.templateLoaderEnterFrameHandler);",
                  _courseData_templateLoaded_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "this.main_course_list[i] = null;", _courseData_remove_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "public function remove() : void", _courseData_restScenes_patch),
        Insertion("bfp.pdw.yumeshima.sceneData", "public var template:MovieClip;", _sceneData_template_patch),
        Insertion("bfp.pdw.yumeshima.sceneData", "public function sceneData()", _discardTree + "public function sceneData()"),
        Insertion("bfp.pdw.yumeshima.setBg", "this.now_scene = this._buildbg.courseDataMain.getStartSceneData();",
                  "this.now_scene = this._buildbg.courseDataMain.getStartSceneData();\nthis.restScenes();"),
        Insertion("bfp.pdw.yumeshima.setBg", "public function getStartSceneData() : sceneData", _setBg_restScenes_patch),
        Insertion("bfp.pdw.yumeshima.setBg", "this.now_scene = this.next_scene;", _setBg_changeScene_patch),
        Insertion("bfp.pdw.yumeshima.encountMotion", "private function motionStar(mc:*, delaytime:*, backarea:*, scale:*) : *\n{",
                  _encountMotion_star_patch),
        Insertion("bfp.pdw.yumeshima.encountMotion",
                  "public function startPokemonEncountMotion(obj:*, first_time:Number = 0) : void\n{", _encountMotion_rustle_patch),
        Insertion("bfp.pdw.yumeshima.courseData", "public function getRandomEncountScene(n:*) : Array",
                  _courseData_clickOutlines_patch),
        Insertion("bfp.pdw.yumeshima.setBg", "encount.buttonMode = true;", _setBg_setEncountEvent_patch),
    ),
}

# SWFs whose main timeline is cut to its first frame (see timeline.py)
FIRST_FRAME_ONLY = {"pdw_world.swf"}
