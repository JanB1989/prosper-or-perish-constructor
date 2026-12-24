"""The AI's own judgement (AGENTS.md "AI Judgement"): what it buys, which offers it takes. None of these change a rule,
price or effect of the game."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "mod/pp/in_game/common"
VANILLA = Path.home() / ".cache/eu5-vanilla/game/in_game/common"
needs_vanilla = pytest.mark.skipif(not VANILLA.is_dir(), reason="no vanilla mirror (ppc vanilla-mirror)")


def _read(path: str) -> str:
    return (COMMON / path).read_text(encoding="utf-8-sig")


def _block(text: str, key: str) -> str:
    found = re.search(rf"(?ms)^(?:\w+:)?{key} = \{{.*?^\}}", text)
    assert found, key
    return found[0]


@needs_vanilla
def test_copied_blocks_are_vanillas_with_one_entry_changed():
    result = subprocess.run([sys.executable, str(ROOT / "tools/ai_choice_copies.py"), "check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@needs_vanilla
def test_the_army_issue_bands_are_the_issues_own():
    """The weight asks for the money at the army sizes that hire the company (vanilla: under 10, 10 to 20, over 20)."""
    issue = _block((VANILLA / "parliament_issues/03_nobles_estate_parliament_issues.txt").read_text(encoding="utf-8-sig"),
                   "support_noble_sponsored_armies")
    sizes = set(re.findall(r"expected_army_size ([<>]=? ?\d+)", issue))
    ours = set(re.findall(r"expected_army_size ([<>]=? ?\d+)", _read("parliament_issues/pp_ai_parliament_choice.txt")))
    assert ours <= sizes, (ours, sizes)


def test_control_weights_name_the_buildings_that_read_them():
    values = _read("script_values/pp_control_weight.txt")
    for name in re.findall(r"(?m)^pp_ctl_weight_(\w+) = \{", values):
        body = "\n".join(p.read_text(encoding="utf-8-sig") for p in (COMMON / "building_types").glob(f"*{name}*.txt"))
        assert f"value = pp_ctl_weight_{name}" in body, name
        assert "ai_ignore_maintenance = yes" in body, name


def test_an_upgrade_over_a_skipped_tier_counts_the_land_it_takes():
    """One improved Field Management replaces two of the first tier, 2 x 10k land for 20k: no land gained."""
    term = _block(_read("script_values/pp_payback_weight.txt"), "pp_pb_field_management_improved")
    assert re.search(r'has_building = building_type:field_management "location_building_level\(building_type:field_management\)" >= 2 \} add = 0 \}', term)


def test_the_generated_gold_standard_keeps_its_weight():
    """The institution tree pass writes the advance whole; the weight has to come along."""
    assert re.search(r"ai_weight = \{\s*add = 100", _block(_read("advances/zzz_pp_institution_trees.txt"), "the_gold_standard"))
