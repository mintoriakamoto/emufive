"""The data files the home screen ships with, and the cheat file reader."""
import json
import os
import re

import pytest

from conftest import ROOT
from ps5 import cheats, i18n

LIB = os.path.join(ROOT, "overlay/opt/ps5-on-ps4/lib/ps5")
BLANK = re.compile(r"\{([a-z]+)\}")     # {n}: filled in by i18n; {game}: by the screen (str.format).


def test_translations_only_use_the_blanks_of_the_english_text():
    """A blank the English text does not have cannot be filled in: the line would stay English."""
    with open(os.path.join(LIB, "translations.json"), encoding="utf-8") as f:
        table = json.load(f)
    languages = set(i18n.LANGUAGES) - {"en"}
    wrong = []
    for english, translations in table.items():
        assert set(translations) <= languages, english
        for language, text in translations.items():
            if not text.strip() or not set(BLANK.findall(text)) <= set(BLANK.findall(english)):
                wrong.append((language, english))
            if "{" in text.replace("{{", ""):
                try:
                    text.format(**dict.fromkeys(BLANK.findall(english), "x"))
                except (KeyError, IndexError, ValueError):
                    wrong.append((language, english))
    assert not wrong


def test_translated_line_with_blanks():
    i18n.set_language("fr")
    try:
        assert i18n.translate("Settings") == "Paramètres"
        assert i18n.translate("No such text 123") == "No such text 123"
    finally:
        i18n.set_language("en")


def test_compat_list_is_well_formed():
    with open(os.path.join(LIB, "compat.json"), encoding="utf-8") as f:
        games = json.load(f)["games"]
    assert games
    for game in games:
        assert game["status"] in ("works", "slow", "broken"), game
        assert game["title"] and game["result"], game
        assert all(re.fullmatch(r"[A-Z]{4}\d{5}", t) for t in game.get("title_ids", [])), game


TRAINER = """<?xml version="1.0"?>
<Trainer Game="Test" ID="PPSA00000" Version="01.000">
 <Cheat Text="Infinite health">
  <Cheatline><Offset>1A2B</Offset><Section>0</Section><ValueOn>90-90</ValueOn><ValueOff>74 05</ValueOff></Cheatline>
 </Cheat>
</Trainer> trailing bytes after the end"""


def test_trainer_is_read():
    plan = cheats.trainer_to_plan(TRAINER.encode())
    assert "9090" in json.dumps(plan) and "7405" in json.dumps(plan)


@pytest.mark.parametrize("data", [
    b"not a trainer",
    b'<?xml version="1.0"?><!DOCTYPE t [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
    b"<Trainer><Cheat Text='&b;'/></Trainer>",
])
def test_bad_trainer_is_refused(data):
    with pytest.raises(ValueError):
        cheats.trainer_to_plan(data)


@pytest.mark.parametrize("param", [
    {"titleId": 5, "contentVersion": 1},
    {"titleId": "PPSA00001", "attribute3": [1]},
    {"titleId": "PPSA\u000000001", "localizedParameters": {"defaultLanguage": "en-US", "en-US": {"titleName": 7}}},
    ["not", "a", "table"],
])
def test_game_with_a_strange_param_json_is_still_a_game(tmp_path, param):
    """A game folder on a USB drive is not trusted: whatever its param.json holds, the home screen
    gets text for the title, the title ID and the version."""
    from ps5 import system
    folder = tmp_path / "Some Game"
    (folder / "sce_sys").mkdir(parents=True)
    (folder / "sce_sys/param.json").write_text(json.dumps(param))
    game = system.Game(str(folder))
    assert isinstance(game.title, str) and isinstance(game.title_id, str) and isinstance(game.version, str)
    assert "\0" not in game.title_id and isinstance(game.subtitle(), str)
