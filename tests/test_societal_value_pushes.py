"""The pushes between Traditional and Capital Economy (2026-11-30, Jan: slightly more countries on the capital side,
never an overwhelming number)."""

from pathlib import Path

MOD = Path(__file__).resolve().parents[1] / "mod" / "pp" / "in_game" / "common"


def _lines(path: Path, head: str, end: str) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    block = text.split(head, 1)[1].split(end, 1)[0]
    return [line.split("#", 1)[0].strip() for line in block.splitlines()]


def test_default_employment_system_pushes_a_fifth_of_vanilla() -> None:
    lines = _lines(
        MOD / "employment_systems" / "pp_food_security_priorities.txt",
        "TRY_REPLACE:first_come_first_serve = {",
        "priority = {",
    )
    assert "monthly_towards_traditional_economy = 0.02" in lines


def test_pop_share_pushes_shift_only_slightly() -> None:
    path = MOD / "auto_modifiers" / "pp_pop_distribution_modifiers.txt"
    # an inject adds to vanilla's line: burghers 0.5 + 0.1, peasants 0.1 - 0.04 (0.01 until 2026-12-09)
    assert "monthly_towards_capital_economy = 0.1" in _lines(path, "TRY_INJECT:burghers_percentage_in_country = {", "\n}")
    assert "monthly_towards_traditional_economy = -0.04" in _lines(path, "TRY_INJECT:peasants_percentage_in_country = {", "\n}")


def test_subjects_do_not_push_their_overlord_towards_decentralization() -> None:
    """2026-12-09, Jan: a country's centralization must not follow its number of vassals and fiefdoms."""
    for name in ("pp_vassal.txt", "pp_fiefdom.txt"):
        text = (MOD / "subject_types" / name).read_text(encoding="utf-8-sig")
        code = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        assert "monthly_towards_decentralization" not in code, name


def test_traditional_economy_agendas_of_nobles_and_peasants_at_half_chance() -> None:
    """2026-12-09, Jan: the uncapped +5 agenda steps of two estates ratcheted nearly every country to Traditional."""
    path = MOD / "parliament_agendas" / "pp_parliament_agenda_adjustments.txt"
    for agenda in ("pa_move_towards_traditional_economy_nobles", "pa_move_towards_traditional_economy_peasants"):
        lines = _lines(path, f"TRY_REPLACE:{agenda} = {{", "\n}")
        assert "chance = 5" in lines, agenda
        assert "value = societal_value_minor_move_to_right" in lines, agenda
