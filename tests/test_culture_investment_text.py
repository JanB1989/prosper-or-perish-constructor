"""The culture slider's tooltip at full prestige (2026-12-24, beta report: "-39.23% investment").

The engine charges for min(slider, prestige still to gain / PRESTIGE_INVEST_FACTOR) and never stops that at zero; works
of art, artists' effects and the slider itself read the raw position. The texts show it that way."""

from __future__ import annotations

from pathlib import Path

import pytest

from prosper_or_perish_constructor.loc_replace import read_entries
from prosper_or_perish_constructor.loc_languages import LANGUAGES

ROOT = Path(__file__).resolve().parents[1]
LOC = ROOT / "mod/pp/main_menu/localization"
VANILLA = Path.home() / ".cache/eu5-vanilla/game/main_menu/localization/english/interfaces_l_english.yml"
OURS = LOC / "replace/english/pp_culture_investment_l_english.yml"
SHARE = "[Max_float(FixedPointToFloat(MaintenanceSetting.GetSliderValue), '(float)0')|2=%V]"


def test_the_charged_share_never_reads_below_zero():
    text = read_entries(OURS)["EXPENSE_MAINT_TT_TEXT_LONG"]
    assert SHARE in text
    assert "[MaintenanceSetting.GetSliderValue" not in text


def test_works_of_art_show_the_slider_not_the_charged_share():
    text = read_entries(OURS)["LIST_TITLE_SOURCES_CULT"]
    assert "MaintenanceSetting.GetDefault" in text and "GetSliderValue" not in text


def test_the_cap_is_explained_for_culture_only():
    text = read_entries(OURS)["EXPENSE_MAINT_TT_TEXT_LONG"]
    assert "SelectLocalization(And(MaintenanceSetting.IsCultural, " in text
    english = {}
    for path in (LOC / "english").glob("*.yml"):
        english |= read_entries(path)
    assert english["PP_CULTURE_INVESTMENT_CAPPED"] and english["PP_EMPTY_LOC"] == ""


def test_brackets_and_parentheses_close():
    for text in read_entries(OURS).values():
        for a, b in ("[]", "()"):
            assert text.count(a) == text.count(b)
        assert text.count("'") % 2 == 0


@pytest.mark.skipif(not VANILLA.is_file(), reason="needs the local game copy")
def test_vanilla_still_shows_the_uncapped_number():
    """Fails when a game update rewords these texts: port the new wording, or drop our copy once vanilla is right."""
    vanilla = read_entries(VANILLA)
    ours = read_entries(OURS)
    assert vanilla["LIST_TITLE_SOURCES_CULT"] == (
        "[works_of_art|e] progress at a rate of [MaintenanceSetting.GetSliderValue|2=%V] each month.")
    long = vanilla["EXPENSE_MAINT_TT_TEXT_LONG"].replace("[MaintenanceSetting.GetSliderValue|2=%V]", SHARE)
    assert ours["EXPENSE_MAINT_TT_TEXT_LONG"].startswith(long)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_the_texts(language):
    replaced = read_entries(LOC / f"replace/{language}/pp_mod_text_l_{language}.yml")
    assert replaced["LIST_TITLE_SOURCES_CULT"] == read_entries(OURS)["LIST_TITLE_SOURCES_CULT"]
    assert "PP_CULTURE_INVESTMENT_CAPPED" in read_entries(LOC / f"{language}/pp_mod_text_l_{language}.yml")
