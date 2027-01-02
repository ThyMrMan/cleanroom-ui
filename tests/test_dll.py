"""The DLL split: CleanroomUI.dll (the framework) and CleanroomDialogue.dll, each under its own name, the movies
asking each by that name, and the framework changing nothing until a mod asks.

See: docs/spin_offs.md#split
"""

import re

from crui import REPO

DLL = REPO / 'dll'
FRAMEWORK, DIALOGUE = DLL / 'framework', DLL / 'dialogue'


def _scaleform_name(entry):
    """The f4se.plugins name `entry` (a plugin.cpp) registers under."""
    source = entry.read_text(encoding='utf-8')
    name = re.search(r'scaleform->Register\((\w+|"\w+")', source).group(1)
    return name.strip('"') if name.startswith('"') else re.search(rf'{name} = "(\w+)"', source).group(1)


def test_commonlibf4_takes_none_arrays_and_names_actor_parameters():
    """Our CommonLibF4 patch: a None array unpacks empty (it crashed SetTab on a new game) and RE::Actor has
    Actor's script type (its natives bound as ObjectReference); applied to CommonLibF4 itself (docs/spin_offs.md)."""
    patch = (DLL / 'patches' / 'commonlibf4.patch').read_text(encoding='utf-8')
    assert '+++ b/include/RE/B/BSScriptUtil.h' in patch and '+\t\tif (!in) {' in patch
    assert '+++ b/include/RE/A/Actor.h' in patch and '+\t\tstatic constexpr auto TYPE_ID{ BSScript::kActor };' in patch
    build = (REPO / 'crui' / '__main__.py').read_text(encoding='utf-8')
    assert "if patch.stem == 'commonlib-shared' else COMMONLIB" in build


def test_create_object_is_called_in_the_games_slot():
    """Our patch declares IVirtualMachine's two-value CreateObject first: MSVC lays overloads out backwards, and the
    game's slot 0x16 is the one with properties (docs/swf_framework.md#create-object-slot)."""
    patch = (DLL / 'patches' / 'commonlibf4-createobject.patch').read_text(encoding='utf-8')
    assert '+++ b/include/RE/B/BSScript_IVirtualMachine.h' in patch
    moved = [line for line in patch.splitlines() if 'CreateObject(' in line]
    assert [line[0] for line in moved] == ['+', ' ', '-']
    assert 'a_properties' in moved[1] and 'a_properties' not in moved[0] + moved[2]


def test_each_dll_is_built_and_named_as_its_movies_ask():
    """xmake.lua builds CleanroomUI.dll and CleanroomDialogue.dll (CommonLibF4), each under the F4SE plugin name it
    gives and the Scaleform name its movie asks for; the F4SE 0.7.9 build is gone."""
    xmake = (DLL / 'xmake.lua').read_text(encoding='utf-8')
    assert not (DLL / 'build.bat').exists() and not (DLL / 'shared').exists()
    for name in ('CleanroomUI', 'CleanroomDialogue'):
        assert f'target("{name}")' in xmake and f'name = "{name}"' in xmake
    assert 'author = "cleanroom-ui"' in xmake
    for entry, name, movie in ((FRAMEWORK / 'plugin.cpp', 'CleanroomUI', REPO / 'menus/pipboy/as3/CRUI_Pipboy.as'),
                               (DIALOGUE / 'plugin.cpp', 'CleanroomDialogue',
                                REPO / 'menus/dialogue/as3/DialogueMenu.as')):
        assert _scaleform_name(entry) == name
        assert f'private static const DLL:String = "{name}";' in movie.read_text(encoding='utf-8')
    bridge = (REPO / 'as3' / 'crui' / 'Bridge.as').read_text(encoding='utf-8')
    assert 'natives("CleanroomUI")' in bridge and 'natives("CleanroomDialogue")' in bridge


def test_the_framework_changes_nothing_at_load():
    """The framework takes no trampoline and writes no game setting; the FNV rules (Damage Threshold, Hardcore,
    spawn condition, combat sprint) are not in this repo."""
    framework = ''.join(p.read_text(encoding='utf-8') for p in FRAMEWORK.glob('*.*'))
    for gone in ('AllocateFromBranchPool', 'g_branchTrampoline', 'NoCombatSprint', 'SpawnMaxHealth', 'HookHud',
                 'HookDamage', 'HookAmmoWeight', 'HookDialogue'):
        assert gone not in framework, gone
    assert not list(DLL.rglob('damage.cpp')) and not list(DLL.rglob('hardcore.cpp'))


def test_every_native_script_the_dlls_register_exists():
    """Each script a DLL registers natives on (its SCRIPT constants) is one of ours, named CRUI_."""
    scripts = set()
    for source in DLL.rglob('*.cpp'):
        scripts |= set(re.findall(r'\b\w*SCRIPT = "(\w+)"', source.read_text(encoding='utf-8')))
    assert scripts == {'CRUI_Condition', 'CRUI_Framework', 'CRUI_HudNative', 'CRUI_ItemCard', 'CRUI_LevelUpNative',
                       'CRUI_Pipboy', 'CRUI_PipboyAmmo', 'CRUI_Sex'}
    assert all((REPO / 'papyrus' / f'{name}.psc').is_file() for name in scripts)


def _body(source, signature):
    """The C++ function at `signature` in `source`, to its column-0 brace."""
    start = source.index(signature)
    return source[start:source.index('\n}', start)]


def test_hints_and_keys_wait_for_a_mod():
    """The REPAIR hint and the repair key wait for a tracked item, the AMMO hint and the ammo key for a mod's ammo
    lists."""
    pipboy = (FRAMEWORK / 'pipboy.cpp').read_text(encoding='utf-8')
    ammo = (FRAMEWORK / 'ammo.cpp').read_text(encoding='utf-8')
    hint = _body(pipboy, 'void AddHint(')
    assert 'repair && MakeHint(' in hint and 'ammo && MakeAmmoHint(' in hint
    assert 'key == KeyCode(OurKey::Repair) && RepairInUse()' in pipboy
    assert "key != KeyCode(OurKey::Ammo) || !AmmoInUse()" in _body(ammo, 'bool AmmoKey(')


def test_our_keys_are_settings():
    """The Pip-Boy's keys and hints and the edit menu's reset key come from [Keys] in CleanroomUI.ini (MCM's saved
    copy over it), read again as the Pip-Boy opens; no fixed G, B or R is left."""
    keys = (FRAMEWORK / 'keys.cpp').read_text(encoding='utf-8')
    base = (DLL / 'base' / 'base.cpp').read_text(encoding='utf-8')
    assert '"Keys"' in keys and 'MCM\\\\Settings\\\\" + mod + ".ini"' in base
    assert 'return IniText("CleanroomUI", section, name);' in (FRAMEWORK / 'condition.h').read_text(encoding='utf-8')
    assert all(f'"{name}"' in keys for name in ('sRepair', 'sAmmo', 'sHudReset'))
    pipboy = (FRAMEWORK / 'pipboy.cpp').read_text(encoding='utf-8')
    ammo = (FRAMEWORK / 'ammo.cpp').read_text(encoding='utf-8')
    for source in (pipboy, ammo):
        assert not re.search(r'KEY_[GB]\b|HINT_KEY', source)
    assert 'KeyName(OurKey::Repair)' in pipboy and 'KeyName(OurKey::Ammo)' in ammo
    assert 'ReadKeys();' in _body(pipboy, 'class OpenSink')
    plugin = (FRAMEWORK / 'plugin.cpp').read_text(encoding='utf-8')
    assert 'ReadKeys();' in plugin and 'RegisterKeys(movie, plugin);' in plugin
    assert '"framework/*.cpp"' in (DLL / 'xmake.lua').read_text(encoding='utf-8')
    edit = (REPO / 'menus' / 'hud' / 'as3' / 'CRUI_HudEdit.as').read_text(encoding='utf-8')
    assert 'dll.HudKeys()' in edit and 'e.keyCode == resetKey' in edit and 'KEY_R' not in edit


def test_several_mods_add_their_lists():
    """A mod's ammo lists and repair lists add to other mods' (a list given again replaces only its own entry);
    ammo lists are forgotten as a save loads, so each mod gives its own again."""
    ammo = (FRAMEWORK / 'ammo.cpp').read_text(encoding='utf-8')
    assert '.clear()' not in _body(ammo, 'void SetLists(')
    assert 'ForgetAmmoLists();' in (FRAMEWORK / 'plugin.cpp').read_text(encoding='utf-8')
    repair = _body((FRAMEWORK / 'repair.cpp').read_text(encoding='utf-8'), 'void TrackRepair(')
    assert 'push_back(list)' in repair and '.insert(group)' in repair


def test_one_version_everywhere():
    """GetVersion, the version query and F4SE's plugin version (VERSION.0.0, read by xmake.lua) all come from the
    one VERSION constant."""
    plugin = (FRAMEWORK / 'plugin.cpp').read_text(encoding='utf-8')
    assert 'return VERSION;' in plugin and 'std::uint32_t version = VERSION;' in plugin
    assert re.search(r'constexpr std::uint32_t VERSION = \d+;', (FRAMEWORK / 'condition.h').read_text(encoding='utf-8'))
    xmake = (DLL / 'xmake.lua').read_text(encoding='utf-8')
    assert 'header:match("constexpr std::uint32_t VERSION = (%d+);")' in xmake


def test_our_scripts_call_movies_on_the_ui_thread():
    """No script of ours runs a movie through F4SE's UI.Invoke, Set, Get or Load, which run it on the VM's thread
    (docs/spin_offs.md#ui-calls); CRUI_Framework's queue a UI task."""
    for script in (REPO / 'papyrus').glob('*.psc'):
        assert not re.search(r'\bUI\.(Invoke|Set|Get|Load)\(', script.read_text(encoding='utf-8')), script.name
    calls = (FRAMEWORK / 'calls.cpp').read_text(encoding='utf-8')
    assert 'AddUITask(' in calls and 'AddTask(' not in calls


def test_both_dlls_log_at_the_ini_level():
    """Each DLL logs at its own INI's [Log] iLevel (LogLevel into F4SE::Init)."""
    for entry in (FRAMEWORK / 'plugin.cpp', DIALOGUE / 'plugin.cpp'):
        assert '.logLevel = LogLevel(NAME), .logName = NAME' in entry.read_text(encoding='utf-8')
    assert '"iLevel"' in (DLL / 'base' / 'base.cpp').read_text(encoding='utf-8')


def test_the_dialogue_dll_hooks_only_where_its_layouts_were_read():
    """Every address in dialogue.cpp is an old-gen and a next-gen Address Library ID (its 1.11.240 RVA beside it),
    resolved without ending the game when a database lacks it; the hooks wait for the checked runtime."""
    dialogue = (DIALOGUE / 'dialogue.cpp').read_text(encoding='utf-8')
    ids = re.findall(r'= Both\(\d+, \d+(, 0x[0-9A-F]+){0,2}\);\s+// 0x', dialogue)
    assert 'RelocAddr' not in dialogue and 'Next(' not in dialogue and len(ids) == 31
    assert 'if (!CheckedRuntime())' in dialogue and 'if (!ResolveEngine())' in dialogue
    base = (DLL / 'base' / 'base.cpp').read_text(encoding='utf-8')
    assert 'if (!id || !db->has(id)) return 0;' in base
    checked = re.search(r'CHECKED\[\] = \{(.+?)\};', base, re.S).group(1)
    assert set(re.findall(r'\{1, (\d+), (\d+), 0\}', checked)) == {
        ('11', '240'), ('10', '163'), ('10', '984'), ('11', '137'), ('11', '159'), ('11', '169'), ('11', '191'),
        ('11', '221')}
    assert 'GetModuleHandleW(L"steam_api64.dll")' in _body(base, 'bool CheckedRuntime(')
    assert 'bool has(std::uint64_t a_id) const noexcept;' in (DLL / 'patches' / 'commonlib-shared.patch').read_text(
        encoding='utf-8')


def test_the_dialogue_release_stands_alone():
    """CleanroomDialogue.dll loads its own words (no plugin of ours needed) and reads its links from its own folder,
    the converter's old F3NV_Menus folder still read until the converter writes ours."""
    plugin = (DIALOGUE / 'plugin.cpp').read_text(encoding='utf-8')
    assert 'translator->AddTranslationsMod(NAME);' in plugin and 'kInputLoaded' in plugin
    dialogue = (DIALOGUE / 'dialogue.cpp').read_text(encoding='utf-8')
    assert re.search(r'LINKS = "Data.+CleanroomDialogue.+";', dialogue)
    assert 'FindLinks(LINKS,' in dialogue and 'FindLinks(LEGACY_LINKS,' in dialogue


def test_links_files_are_read_in_load_order():
    """A later plugin's row for a line replaces an earlier one's, whatever the files are called; a switched-off
    plugin's file is left out, and a plugin's file in our folder goes after its old one."""
    dialogue = (DIALOGUE / 'dialogue.cpp').read_text(encoding='utf-8')
    order, read = _body(dialogue, 'LoadOrder() {'), _body(dialogue, 'void ReadAllLinks(')
    assert 'data->files' in order and 'IsActive() ? ++loaded : NOT_LOADED' in order
    assert 'if (place == NOT_LOADED)' in _body(dialogue, 'std::uint32_t FindLinks(')
    assert read.index('FindLinks(LEGACY_LINKS') < read.index('FindLinks(LINKS') < read.index('stable_sort') < read.index('ReadLinks(')


def test_other_mods_name_movies_for_menus():
    """Each Menus/*.ini section names a menu or its movie file, with sMovie and sParent (root by default); the movie
    loads once per open menu, the lists read as the game loads."""
    inject = (FRAMEWORK / 'inject.cpp').read_text(encoding='utf-8')
    assert 'CleanroomUI' + chr(92) * 2 + 'Menus"' in inject
    assert '"sMovie"' in inject and '"sParent"' in inject and '"root"' in inject
    assert 'ends_with(".swf")' in inject and 'GetFileURL()' in inject
    assert 'g_loaded.emplace(name, i).second' in inject and 'std::erase_if(g_loaded' in inject
    assert 'InstallInjections();' in _body((FRAMEWORK / 'plugin.cpp').read_text(encoding='utf-8'), 'void OnMessage(')


def test_movies_read_a_mods_settings():
    """Every movie gets Settings(mod): a plain file name only, both INI files, values typed by prefix; Bridge
    reaches it, and injected movies find F4SE through Bridge.attach."""
    base = (DLL / 'base' / 'base.cpp').read_text(encoding='utf-8')
    assert 'RegisterFunction<SettingsNative>(plugin, movie, "Settings");' in base
    assert 'if (!PlainName(mod)) return;' in base and 'mod.find("..")' in base
    assert all(f"case '{prefix}'" in _body(base, 'Value Typed(') for prefix in 'biuf')
    bridge = (REPO / 'as3' / 'crui' / 'Bridge.as').read_text(encoding='utf-8')
    assert 'dll.Settings(mod)' in bridge and 'public function attach(stage:Stage)' in bridge
    for movie in ('pipboy/as3/CRUI_Pipboy.as', 'transfer/as3/CRUI_Transfer.as'):
        assert 'bridge.attach(stage);' in (REPO / 'menus' / movie).read_text(encoding='utf-8')


def test_condition_steps_back_for_a_mod_that_owns_it():
    """With Equipment Condition Classic loaded (it keeps condition in the same engine health), Track and TrackRepair
    take nothing, so every CND row, hint, key, list and bar of ours stays off; ConditionOwner names the plugin for
    mods that wear items. See docs/swf_framework.md#compat-ecc"""
    plugin = (FRAMEWORK / 'plugin.cpp').read_text(encoding='utf-8')
    assert 'CONDITION_OWNERS[] = {"EquipmentConditionClassic.esm"};' in plugin
    for name in ('void Track(', 'void TrackRepairLists('):
        assert '{\n    if (!OwnerPlugin().empty()) return;' in _body(plugin, name), name
    assert 'vm->BindNativeMethod(SCRIPT, "ConditionOwner", ConditionOwner);' in plugin
    script = (REPO / 'papyrus' / 'CRUI_Condition.psc').read_text(encoding='utf-8')
    assert 'String Function ConditionOwner() Global Native' in script


def test_freeze_bystanders_is_a_dialogue_setting():
    """[Dialogue] bFreezeBystanders turns on the per-frame freeze once the hook is in; the close thaws gradually."""
    dialogue = (DIALOGUE / 'dialogue.cpp').read_text(encoding='utf-8')
    start = _body(dialogue, 'void StartFreeze()')
    assert 'IniText("CleanroomDialogue", "Dialogue", "bFreezeBystanders") == "1"' in start
    assert 'tasks->AddTaskPermanent(FreezeFrame);' in start
    assert 'if (g_hooked) StartFreeze();' in dialogue
    frame = _body(dialogue, 'void FreezeFrame()')
    assert 'if (active) BeginThaw();' in frame and 'if (!g_freeze.frozen.empty()) ThawSome();' in frame
    assert 'SecondsSince(g_freeze.closed) / THAW_SECONDS' in _body(dialogue, 'void ThawSome()')
    assert 'PackVariable(self, actor)' in _body(dialogue, 'bool SetAI(RE::Actor *actor, bool on)')
