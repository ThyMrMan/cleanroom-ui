"""Our dialogue menu's movie and the CleanroomDialogue.dll hooks it relies on.

See: docs/swf_framework.md#have
"""

import re

import pytest

from crui import REPO, menus, mxmlc
from crui.swf import Swf

MENU = menus.BY_NAME['dialogue']
MENU_AS = MENU.sources / 'DialogueMenu.as'
DIALOGUE_CPP = REPO / 'dll' / 'dialogue' / 'dialogue.cpp'
LIBRARY = REPO / 'as3' / 'crui'


def test_movie_draws_only_white_so_the_hud_color_shows():
    """Every fill is white, never a black backdrop (it would draw opaque): the menu fills nothing itself and leaves
    Theme.color white, and the library's outline and list fill only in Theme.color (the outline takes another color
    only when one is passed, which the menu and the list never do)."""
    menu = MENU_AS.read_text(encoding='utf-8')
    assert 'beginFill' not in menu and 'Theme.color' not in menu
    assert 'public static var color:uint = WHITE;' in (LIBRARY / 'Theme.as').read_text(encoding='utf-8')
    for name in ('ScrollList.as', 'Draw.as'):
        source = (LIBRARY / name).read_text(encoding='utf-8')
        body = source if name == 'ScrollList.as' else source[source.index('function outline'):source.index('function box')]
        fills = re.findall(r'beginFill\(([^,]+),', body)
        assert fills and {fill.split(' : ')[-1] for fill in fills} == {'Theme.color'}, name
    for source in (menu, (LIBRARY / 'ScrollList.as').read_text(encoding='utf-8')):
        assert all(call.count(',') == 6 for call in re.findall(r'Draw\.outline\(([^;]+)\);', source))


def test_backdrop_is_the_games_shaded_background():
    """The backdrop is the engine's shaded background, never a fill."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'dll.ShadeList(on)' in MENU_AS.read_text(encoding='utf-8')
    assert 'ENABLE_SHADED_BACKGROUND = Both(278402, 2287022);' in source and 'MENU_QUESTION_TARGET = 0xF8' in source


def test_failed_skill_checks_show_fnv_tags_in_the_hard_tint():
    """FNV's tags ([Speech 25] / [Sneak 17/25], two spaces after), failed rows in the Negative holder's Hard tint."""
    source, menu = DIALOGUE_CPP.read_text(encoding='utf-8'), MENU_AS.read_text(encoding='utf-8')
    assert '"[{} {}/{}]  "' in source and '"[{} {}]  "' in source
    assert 'TINT_CHALLENGE = Both(1432530, 2248685);' in source and 'CHALLENGE_HARD = 3' in source
    assert 'MENU_NEGATIVE_TARGET = 0xE8' in source
    assert 'FadeHolder_mc.Negative.addChild(this.failedRows)' in menu and 'dll.TintFailed(tint)' in menu


def test_a_challenge_shows_its_chance():
    """A check row naming a global shows a speech challenge's chance, "[Speech, 40%]  text", and never as failed."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'form->As<RE::TESGlobal>()' in source and '"{}, {}%]  {}"' in source
    assert 'if (check.chance) return Chanced(text, check.chance->GetValue());' in source


def test_a_low_value_shows_the_topics_other_wording():
    """Six columns give an answer topic a text shown before any line's own prompt while the value is no higher."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'if (f.size() == 6) {' in source and 'ReadWording(f, &wordings);' in source
    assert 'return value <= float(found->second.most) ? found->second.text.c_str() : nullptr;' in source
    assert 'const char *dim = DimWording(answer), *own = dim ? dim : g_engine.prompt(line);' in source


def test_the_npc_says_the_line_the_option_was_listed_with():
    """The picker takes a new Random line each time it is asked, so the listed one is kept while it still passes."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'passes(option.line, &flag, npc, player) ? option.line : g_engine.pick(' in source
    assert 'npc ? AnswerLine(picked.option, npc.get()) : nullptr' in source


def test_a_said_option_dims_only_its_own_row():
    """The game dims a said button's whole holder, and every row lives in the Question holder, so one said option
    dimmed them all (played 2026-11-15, Codsworth's "What happened?"). The DLL takes over that tint call (0xD9 into
    the SetButtonText handler in every checked build), keeps each button's said flag and challenge, tints undimmed
    (the Question holder in the HUD color); the movie dims only said rows and puts challenges in the tinted layer."""
    source, menu = DIALOGUE_CPP.read_text(encoding='utf-8'), MENU_AS.read_text(encoding='utf-8')
    assert 'BUTTON_TINT_CALL = Both(651751, 2248678, 0xD9);' in source
    assert 'g_engine.tintChallenge(menu, target, button == question ? 0 : type, false);' in source
    assert 'trampoline.write_call<5>(tintCall, TintButton);' in source
    assert 'RegisterFunction<ButtonsNative>(plugin, view, "GameButtons");' in source
    assert '"said":said, "dim":said, "challenge":challenge' in menu and 'this.dll.GameButtons()' in menu
    assert 'entry.failed == true || entry.challenge > 0 ? this.failedRows : null' in menu


def test_the_menu_stays_on_through_a_talk_of_ours():
    """Both dialogue-camera calls of the topic manager's update also pass in a talk of ours, and the
    movie's own show waits out a disabled menu (swf_framework.md#looking-away)."""
    source, menu = DIALOGUE_CPP.read_text(encoding='utf-8'), MENU_AS.read_text(encoding='utf-8')
    assert 'MENU_ENABLED_CALL = Both(386558, 2227151, 0x679, 0x56B);' in source
    assert 'MENU_SHOWN_CALL = Both(386558, 2227151, 0x891, 0x776);' in source
    hook = source[source.index('bool HookLookingAway()'):source.index('// The game tinting button holder')]
    assert hook.count('CallsTarget(') == 2 and hook.count('write_call<5>') == 2
    assert 'waited < UNSHOWN_MS || !this.FadeHolder_mc.visible' in menu


def test_a_challenge_keeps_its_own_color():
    """TintFailed reads its type with Num (swf_framework.md#dialogue-fixes)."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    tint = source[source.index('class TintFailedNative'):source.index('class ButtonsNative')]
    assert 'params.argCount > 0 ? std::uint32_t(Num(params.args[0])) : 0' in tint and '.IsNumber()' not in tint


def test_the_leave_row_is_a_setting_off_by_default():
    """[Leave] shows only with bLeaveRow=1 (swf_framework.md#dialogue-fixes)."""
    menu = MENU_AS.read_text(encoding='utf-8')
    assert 'private var leaveRow:Boolean = false;' in menu and 'settings.Dialogue.bLeaveRow == true' in menu
    assert 'if(this.dll != null && this.leaveRow)' in menu and 'this.leave(action);' in menu


def test_the_world_pauses_while_the_list_waits():
    """FO3's and FNV's dialogue is a menu mode. With bPauseWhileChoosing=1 (off by default) the movie pauses the game
    while its list waits for a pick, once done looking for options of ours, and lets it run on every way the list
    goes; the DLL flips DialogueMenu's Pauses Game flag through the engine's own call (old-gen 241336, next-gen
    2284770) on the UI thread, ordered with the menus."""
    source, menu = DIALOGUE_CPP.read_text(encoding='utf-8'), MENU_AS.read_text(encoding='utf-8')
    assert 'MENU_PAUSES = Both(241336, 2284770);' in source and 'tasks->AddUITask(ApplyChoosing);' in source
    assert 'RegisterFunction<PauseNative>(plugin, view, "PauseWhileChoosing");' in source
    assert 'this.list.visible && !this.looking' in menu and 'settings.Dialogue.bPauseWhileChoosing == true' in menu
    assert 'private var pauseWhileChoosing:Boolean = false;' in menu
    for body in ('function closeList', 'function HideButtonHelp', 'function layout', 'function lookAgain'):
        start = menu.index(body)
        assert 'this.hold();' in menu[start:menu.index('\n      }\n', start)], body


def test_nothing_is_listed_while_our_options_are_still_ahead():
    """The menu opened on the game's one option and turned into the full list up to 0.3 s later (fo3fnv-in-fo4 issue
    801): it lists nothing while the DLL says options of ours are to come, and the game's own once the looks are over."""
    source, menu = DIALOGUE_CPP.read_text(encoding='utf-8'), MENU_AS.read_text(encoding='utf-8')
    assert 'RegisterFunction<AheadNative>(plugin, view, "OptionsAhead");' in source
    assert '*params.retVal = g_hooked && OurTalk();' in source
    fill = menu[menu.index('function fill'):menu.index('function gameEntries')]
    assert fill.index('this.dll.OptionsAhead()') < fill.index('this.gameEntries();')
    again = menu[menu.index('function lookAgain'):menu.index('function draw')]
    assert again.index('this.retries = 0;') < again.index('this.entries.length == 0') < again.index('this.refresh();')


def test_movie_shows_escaped_prompts_as_written():
    """The links' &lt; &gt; &amp; show as < > & in the menu."""
    menu = MENU_AS.read_text(encoding='utf-8')
    assert 'split("&lt;").join("<").split("&gt;").join(">").split("&amp;").join("&")' in menu
    assert 'this.unescaped(String(options[i].text))' in menu and 'text = this.unescaped(text);' in menu


def test_npc_slot_gets_the_same_answer_on_every_ask():
    """The engine asks the NPC slot each frame until the NPC can speak; each ask of that action gets the picked line."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'if (picked.line) return Again(picked, action, scene);' in source
    assert 'if (picked.answeredBy != action) return nullptr;' in source and 'return picked.line;' in source
    assert 'REFR_MODEL_STATE = 0x10A' in source and 'answered = true' not in source


def test_prompts_write_out_the_players_macros_and_gray_on_the_answer_line():
    """&PCName; / &PCRace; (any case, or &amp;-escaped) become the player's; said follows the answer line."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'if (name == "pcname" && npc)' in source and 'if (name == "pcrace" && player->race)' in source
    assert 'if (name == "amp") name = MacroName(text, end + 1, &end);' in source
    assert 'Expanded(own && *own ? own : g_engine.prompt(info))' in source
    assert 'Field<std::uint8_t>(line, INFO_SAID) != 0' in source


def test_unused_rows_leave_the_holder_so_the_backdrop_fits():
    """A hidden row would still count in the holder's bounds that size the backdrop, so it leaves the holder."""
    rows = (LIBRARY / 'ScrollList.as').read_text(encoding='utf-8')
    assert 'var layer:Sprite = i < shown ? layerFor(items[first + i]) : null;' in rows
    assert 'field.parent.removeChild(field);' in rows
    assert 'scroll.show(this.entries' in MENU_AS.read_text(encoding='utf-8')


def test_wheel_scrolls_the_list_and_skips_the_camera():
    """The movie moves on ZoomIn/ZoomOut (Input maps them to up and down); CleanroomDialogue.dll refuses them at the first- and
    third-person cameras' tests."""
    source = DIALOGUE_CPP.read_text(encoding='utf-8')
    assert 'ZoomIn: UP' in (LIBRARY / 'Input.as').read_text(encoding='utf-8')
    assert 'this.input.control(name, down)' in MENU_AS.read_text(encoding='utf-8')
    for rva in ('0x25AAB08', '0x10213E0', '0x2522A88', '0x102DFC0'):
        assert rva in source
    assert 'CAMERA_ZOOM' not in source


def test_rows_take_text_only_through_crui():
    """Row text goes in through Text.show, never row.text = (a "$" loses the font)."""
    rows = (LIBRARY / 'ScrollList.as').read_text(encoding='utf-8')
    assert 'Text.show(text, ' in rows and not re.search(r'\.text\s*=', rows)
    assert not re.search(r'\.text\s*=', MENU_AS.read_text(encoding='utf-8'))



def test_the_list_stays_above_the_subtitles():
    """The HUD pins its subtitles to the safe bottom this menu is locked to, the speaker's name 150 above it and the
    line growing down from under it; the list and its hints end 159 above (where FO4's own options end), not 36,
    where the list grew up over the subtitles (swf_framework.md#dialogue-subtitles). fListBottom sets another."""
    menu = MENU_AS.read_text(encoding='utf-8')
    assert 'private static const LIST_BOTTOM:Number = 159;' in menu and 'BOTTOM:Number = 36' not in menu
    assert 'var bottom:Number = this.listBottom + (this.hints != null ? HINT_GAP + this.hints.height : 0);' in menu
    assert 'new Point(0, -bottom - high / 2)' in menu and 'new Point(0, -bottom))' in menu
    assert 'Number(settings.Dialogue.fListBottom)' in menu and 'area.y + area.height - this.safeY' in menu

@pytest.mark.skipif(not mxmlc.available(), reason='the Flex SDK is not installed')
def test_movie_builds_the_same_twice_with_the_menu_at_root_menu_mc(tmp_path):
    """Two uncompressed, undated builds are identical; Menu_mc registers the holders, calls the DLL, uses crui."""
    raw = menus.compile_movie(MENU, tmp_path / 'a.swf').read_bytes()
    assert raw == menus.compile_movie(MENU, tmp_path / 'b.swf').read_bytes() and raw[:3] == b'FWS'
    assert not {t.code for t in Swf.parse(raw).tags} & set(mxmlc.DATED)
    for name in (b'DialogueMenuRoot', b'Menu_mc', b'registerObjects', b'GetDialogueOptions', b'SelectDialogueOption',
                 b'onF4SEObjCreated', b'QuickkeyUp', b'crui'):
        assert name in raw
