import re
from pathlib import Path

from eu5gameparser.load_order import LoadOrderConfig


ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
EVENT_ROOT = MOD_ROOT / "in_game" / "events"

OVERRIDDEN_EVENT_FILES = (
    Path("DHE") / "flavor_HAB.txt",
    Path("DHE") / "flavor_OMA.txt",
    Path("DHE") / "flavor_dan.txt",
    Path("DHE") / "flavor_por.txt",
    Path("DHE") / "flavor_SWE.txt",
    Path("colonization") / "conquest_of_paradise.txt",
    Path("economy") / "prices.txt",
    Path("missionevents") / "generic_mission_events.txt",
)

OLD_WORKER_GATES = (
    "rgo_workers >= 6",
    "rgo_workers >= 5",
    "rgo_workers >= 3",
    "rgo_workers >= 2",
    "rgo_workers > 2",
    "rgo_workers > 1",
)
ACTIVE_WORKER_GATE_RE = re.compile(r"\brgo_workers\s*(?:>=|>|<=|<|=)\s*-?\d+")


def test_event_rgo_adjustments_override_vanilla_files_by_exact_path() -> None:
    assert not (EVENT_ROOT / "pp_rgo_requirement_event_adjustments.txt").exists()

    for relative_path in OVERRIDDEN_EVENT_FILES:
        assert (EVENT_ROOT / relative_path).is_file()


def test_event_rgo_adjustments_cover_all_active_non_debug_vanilla_worker_gates() -> None:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_event_root = load_order.vanilla_root / "game" / "in_game" / "events"
    active_gate_paths: set[Path] = set()

    for path in sorted(vanilla_event_root.rglob("*.txt")):
        relative_path = path.relative_to(vanilla_event_root)
        if relative_path.parts[0] == "debug":
            continue
        for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            content = line.split("#", 1)[0]
            if ACTIVE_WORKER_GATE_RE.search(content):
                active_gate_paths.add(relative_path)

    assert active_gate_paths == set(OVERRIDDEN_EVENT_FILES)


def test_event_rgo_adjustments_reduce_worker_gates_to_zero() -> None:
    combined_text = "\n".join(
        (EVENT_ROOT / relative_path).read_text(encoding="utf-8-sig")
        for relative_path in OVERRIDDEN_EVENT_FILES
    )

    # 13 vanilla worker gates in EU5 1.4 (1.4 added one to generic_mission_events.27)
    assert combined_text.count("rgo_workers >= 0") == 13
    for old_gate in OLD_WORKER_GATES:
        assert old_gate not in combined_text
    assert "TRY_REPLACE:" not in combined_text
    assert "goods_output" not in combined_text
    assert "custom_tooltip = pp_" not in combined_text


def test_event_rgo_adjustments_keep_vanilla_good_checks() -> None:
    combined_text = "\n".join(
        (EVENT_ROOT / relative_path).read_text(encoding="utf-8-sig")
        for relative_path in OVERRIDDEN_EVENT_FILES
    )

    for good in ("silver", "incense", "sugar", "cotton", "tobacco", "elephants"):
        # EU5 1.4.2 writes some of these checks as raw_material ?= goods:<good>
        assert re.search(rf"raw_material \??= goods:{good}\b", combined_text), good


def test_event_rgo_adjustments_only_change_worker_thresholds_and_intentional_event_fixes() -> None:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_event_root = load_order.vanilla_root / "game" / "in_game" / "events"

    for relative_path in OVERRIDDEN_EVENT_FILES:
        vanilla_text = (vanilla_event_root / relative_path).read_text(encoding="utf-8-sig")
        expected = _expected_event_override_text(relative_path, vanilla_text)

        assert (EVENT_ROOT / relative_path).read_text(encoding="utf-8-sig") == expected


# These hand-authored overrides also carry the water access review: their coast tests mean the open sea (vanilla wrote
# them before the navigable river channels made river banks is_coastal).
SEA_COAST_EVENT_FILES = (Path("DHE") / "flavor_OMA.txt", Path("DHE") / "flavor_dan.txt", Path("DHE") / "flavor_por.txt")


def _expected_event_override_text(relative_path: Path, vanilla_text: str) -> str:
    expected = vanilla_text
    for old_gate in OLD_WORKER_GATES:
        expected = expected.replace(old_gate, "rgo_workers >= 0")
    if relative_path in SEA_COAST_EVENT_FILES:
        expected = expected.replace("is_coastal = yes", "pp_is_sea_coast = yes").replace("is_coastal = no", "NOT = { pp_is_sea_coast = yes }")
    return _apply_intentional_non_rgo_event_fixes(relative_path, expected)


def _apply_intentional_non_rgo_event_fixes(relative_path: Path, text: str) -> str:
    # Only our own annotation. Until EU5 1.4 this also stripped vanilla's megalopolis rank checks (HAB, OMA, generic
    # missions), is_alive checks and the feitoria has_owner / is_discovered_by checks (por): vanilla added those in
    # 1.3.8 after our copies were taken, so they were stale content, not fixes, and are vanilla's again.
    if relative_path == Path("DHE") / "flavor_HAB.txt":
        text = text.replace(
            "\n\t\t\traw_material = goods:silver\n\t\t\trgo_workers >= 0",
            "\n\t\t\traw_material = goods:silver\n"
            "\t\t\t# Prosper or Perish: keep the Schwaz silver mine event reachable under our RGO setup.\n"
            "\t\t\trgo_workers >= 0",
        )
    if relative_path == Path("economy") / "prices.txt":
        # 2026-12-11 (Jan): the pop-scaled demand spikes for coffee, tea, sugar and tobacco never fire; the pops carry
        # that demand (config/pop_demand*.csv, age/pp_age_adjustments.txt).
        for event in NO_DEMAND_SPIKE_EVENTS:
            start = re.search(rf"(?m)^{re.escape(event)} = \{{\n", text).end()
            at = text.index("\ttrigger = {\n", start) + len("\ttrigger = {\n")
            text = text[:at] + NO_DEMAND_SPIKE_LINES + text[at:]
    return text


NO_DEMAND_SPIKE_EVENTS = ("prices.5", "prices.7", "prices.23", "prices.30")
NO_DEMAND_SPIKE_LINES = (
    "\t\t# PP 2026-12-11 (Jan): never fires. Coffee, tea, sugar and tobacco demand comes from the pops and\n"
    "\t\t# grows with the ages (config/pop_demand*.csv, age/pp_age_adjustments.txt), not from a demand spike in one market.\n"
    "\t\talways = no\n"
)


def test_no_pop_scaled_demand_spike_for_the_cash_crops() -> None:
    prices = (EVENT_ROOT / "economy" / "prices.txt").read_text(encoding="utf-8-sig")
    for event in NO_DEMAND_SPIKE_EVENTS:
        body = prices[re.search(rf"(?m)^{re.escape(event)} = \{{", prices).end():]
        assert re.split(r"\r?\n\}\r?\n", body)[0].count("always = no") == 1, event
