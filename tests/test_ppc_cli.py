import ast
import json
import re
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import cli

ROOT = Path(__file__).resolve().parents[1]


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "constructor.toml").write_text('name = "test"\n')
    return tmp_path


def test_production_profit_import_missing_command_is_registered() -> None:
    args, extra = cli._build_parser().parse_known_args(
        ["production-profit", "--import-missing", "--dry-run"]
    )

    assert extra == []
    assert args.handler is cli._production_profit
    assert args.import_missing is True
    assert args.dry_run is True


def _write_minimal_europedia_sources(repo: Path) -> None:
    repo.joinpath("constructor.toml").write_text(
        '[project]\nmod_root = "mod/test-mod"\n',
        encoding="utf-8",
    )
    mod_root = repo / "mod" / "test-mod"
    gui = mod_root / "in_game" / "gui" / "encyclopedia_lateralview.gui"
    loc = mod_root / "main_menu" / "localization" / "english" / "pp_europedia_l_english.yml"
    concepts = mod_root / "main_menu" / "common" / "game_concepts"
    gui.parent.mkdir(parents=True)
    loc.parent.mkdir(parents=True)
    concepts.mkdir(parents=True)
    gui.write_text(
        """
button_regular = {
  raw_text = "All"
  onclick = "[GetVariableSystem.Set('pp_filter', 'all')]"
}
button_regular = {
  raw_text = "Food Production"
  onclick = "[GetVariableSystem.Set('pp_filter', 'food')]"
}
vbox = {
  visible = "[Or(GetVariableSystem.HasValue('pp_filter', 'all'), GetVariableSystem.HasValue('pp_filter', 'food'))]"
  icon = { texture = "gfx/interface/icons/flat_icons/trade_market/food_stockpile.dds" size = { 45 45 } }
  text_single = { text = "game_concept_pp_food" }
  text_multi = { text = "game_concept_pp_food_desc" }
}
""",
        encoding="utf-8",
    )
    title = json.dumps("P&P: Food Production")
    desc = json.dumps("#T Food#!\n$BULLET$ Build Cookshops.")
    loc.write_text(
        "l_english:\n"
        f"  game_concept_pp_food: {title}\n"
        f"  game_concept_pp_food_desc: {desc}\n",
        encoding="utf-8-sig",
    )
    (concepts / "pp_food_production.txt").write_text(
        'pp_food = { family = food texture = "flat_icons/trade_market/food_stockpile" }\n',
        encoding="utf-8",
    )


def _write_savegame_manifest(repo: Path, save_path: Path | None = None) -> None:
    manifest = repo / "graphs" / "dataset" / "manifest.parquet"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(
        [
            {
                "snapshot_id": "s1",
                "playthrough_id": "aaa",
                "path": str(save_path or "/tmp/s1.eu5"),
                "year": 1337,
                "month": 1,
                "day": 1,
                "mtime_ns": 1,
                "size": 1,
            }
        ]
    ).write_parquet(manifest)


def test_test_command_passes_arguments_through_to_pytest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    calls: list[list[str]] = []

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)

    assert cli.main(["--repo", str(repo), "test", "-s", "tests/test_project_config.py"]) == 0

    assert calls == [[cli.sys.executable, "-m", "pytest", "-s", "tests/test_project_config.py"]]


def test_blueprint_tag_routes_to_filtered_evaluation_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    calls: list[list[str]] = []

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)

    assert cli.main(["--repo", str(repo), "blueprint", "tag", "farming_capacity"]) == 0

    assert calls == [
        [
            "eu5-orchestrator",
            "blueprint",
            "evaluate",
            "--project",
            str(repo / "constructor.toml"),
            "--building",
            "farming_capacity",
        ]
    ]


def test_finalize_command_runs_constructor_finalizer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    calls: list[Path] = []

    monkeypatch.setattr(
        cli,
        "_finalize_constructor_mod",
        lambda repo_arg, project_arg: calls.append(project_arg),
    )

    assert cli.main(["--repo", str(repo), "finalize"]) == 0

    assert calls == [repo / "constructor.toml"]


def test_constructor_text_bom_finalizer_scans_game_loaded_files(tmp_path: Path) -> None:
    mod_root = tmp_path / "mod" / "test-mod"
    scripted_trigger = mod_root / "in_game" / "common" / "scripted_triggers" / "pp_test.txt"
    setup_start = mod_root / "main_menu" / "setup" / "1337" / "07_test.txt"
    setup_country = mod_root / "main_menu" / "setup" / "countries" / "pp_test.txt"
    metadata = mod_root / ".metadata" / "metadata.json"
    scripted_trigger.parent.mkdir(parents=True)
    setup_start.parent.mkdir(parents=True)
    setup_country.parent.mkdir(parents=True)
    metadata.parent.mkdir(parents=True)
    scripted_trigger.write_bytes('pp_test = { name = "café" }\r\n'.encode("cp1252"))
    setup_start.write_text("locations={\n\tstockholm={ rank = town }\n}\n", encoding="utf-8-sig")
    setup_country.write_text("countries={ countries={ SWE={ capital = stockholm } } }\n", encoding="utf-8")
    metadata.write_text("{}", encoding="utf-8")

    cli._ensure_constructor_text_boms(mod_root)

    raw = scripted_trigger.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig") == 'pp_test = { name = "café" }\r\n'
    assert not setup_start.read_bytes().startswith(b"\xef\xbb\xbf")
    assert setup_start.read_text(encoding="utf-8") == "locations={\n\tstockholm={ rank = town }\n}\n"
    assert setup_country.read_bytes().startswith(b"\xef\xbb\xbf")
    assert not metadata.read_bytes().startswith(b"\xef\xbb\xbf")


def test_clean_game_rule_presets_removes_mod_settings_only(tmp_path: Path) -> None:
    repo = tmp_path
    mod_root = repo / "mod" / "test-mod"
    game_rules = mod_root / "main_menu" / "common" / "game_rules" / "pp_rules.txt"
    preset = repo / "eu5-user" / "player" / "game_rules" / "presets.txt"
    repo.joinpath("constructor.toml").write_text(
        '[project]\nmod_root = "mod/test-mod"\n',
        encoding="utf-8",
    )
    game_rules.parent.mkdir(parents=True)
    game_rules.write_text(
        "pp_test_rule = {\n"
        "\tdefault = pp_test_normal\n"
        "\tpp_test_normal = { flag = general_rule }\n"
        "\tpp_test_hard = { flag = general_rule }\n"
        "}\n",
        encoding="utf-8-sig",
    )
    preset.parent.mkdir(parents=True)
    preset.write_text(
        'game_rules_preset={\n\tname="LastAppliedRules"\n'
        "\tsetting={ player_normal_difficulty pp_test_normal ai_normal_difficulty pp_test_hard pp_ai_building_maintenance_normal }\n"
        "\tironman=no\n}\n",
        encoding="utf-8-sig",
    )

    assert cli.main(["--repo", str(repo), "clean-game-rule-presets", "--preset", str(preset)]) == 0

    text = preset.read_text(encoding="utf-8-sig")
    assert "pp_test_normal" not in text
    assert "pp_test_hard" not in text
    assert "pp_ai_building_maintenance_normal" not in text
    assert "player_normal_difficulty" in text
    assert "ai_normal_difficulty" in text
    assert preset.read_bytes().startswith(b"\xef\xbb\xbf")


def test_sync_requires_explicit_confirmation(tmp_path: Path) -> None:
    repo = _repo(tmp_path)

    with pytest.raises(SystemExit, match="without explicit confirmation"):
        cli.main(["--repo", str(repo), "sync"])


def test_sync_full_build_and_force_deploy_use_recovery_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    (repo / "constructor.local.toml").write_text("[deploy]\ntarget = 'live'\n", encoding="utf-8")
    calls: list[list[str]] = []
    recorded: list[Path] = []

    monkeypatch.setattr(cli, "_finalize_constructor_mod", lambda repo_arg, project_arg: None)
    monkeypatch.setattr(cli, "_check_blank_effects", lambda repo_arg: 0)
    monkeypatch.setattr(cli, "_record_current_sync_state", lambda repo_arg, project_arg: recorded.append(project_arg))
    monkeypatch.setattr(cli, "_game_running", lambda: False)
    # a successful deploy logs its commit (sync_log.py); the fake deploy must not write the machine's real sync log
    logged: list[Path] = []
    monkeypatch.setattr(cli, "_log_deploy", lambda repo_arg, project_arg: logged.append(project_arg))

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)

    assert cli.main(["--repo", str(repo), "sync", "--yes", "--full-build", "--force-deploy"]) == 0
    assert logged == [repo / "constructor.toml"]

    assert calls == [
        ["eu5-orchestrator", "build", "--project", str(repo / "constructor.toml"), "--overwrite"],
        ["eu5-orchestrator", "deploy", "--project", str(repo / "constructor.toml"), "--clean", "--force"],
    ]
    assert recorded == [repo / "constructor.toml"]


def test_full_sync_deploys_nothing_with_a_blank_effect(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _repo(tmp_path)
    (repo / "constructor.local.toml").write_text("[deploy]\ntarget = 'live'\n", encoding="utf-8")
    calls: list[str] = []
    monkeypatch.setattr(cli, "_finalize_constructor_mod", lambda repo_arg, project_arg: None)
    monkeypatch.setattr(cli, "_check_blank_effects", lambda repo_arg: 1)
    monkeypatch.setattr(cli, "_game_running", lambda: False)
    monkeypatch.setattr(cli, "_run", lambda command, cwd: calls.append(str(command[1])) or 0)

    assert cli.main(["--repo", str(repo), "sync", "--yes", "--full-build", "--force-deploy"]) == 1
    assert calls == ["build"]


def test_sync_does_not_deploy_while_the_game_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A deploy into a running debug-mode game hot-reloads the REPLACEd building types and floods error.log.
    repo = _repo(tmp_path)
    (repo / "constructor.local.toml").write_text("[deploy]\ntarget = 'live'\n", encoding="utf-8")
    calls: list[str] = []
    monkeypatch.setattr(cli, "_finalize_constructor_mod", lambda repo_arg, project_arg: None)
    monkeypatch.setattr(cli, "_check_blank_effects", lambda repo_arg: 0)
    monkeypatch.setattr(cli, "_record_current_sync_state", lambda repo_arg, project_arg: None)
    monkeypatch.setattr(cli, "_run", lambda command, cwd: calls.append(str(command[1])) or 0)
    monkeypatch.setattr(cli, "_game_running", lambda: True)
    # every deploy that went through is logged (sync_log.py); the fake one must not write the machine's real sync log
    logged: list[Path] = []
    monkeypatch.setattr(cli, "_log_deploy", lambda repo_arg, project_arg: logged.append(project_arg))

    assert cli.main(["--repo", str(repo), "sync", "--yes", "--full-build"]) == 3
    assert calls == ["build"]
    assert logged == []

    # --while-running deploys interface/text/graphics, never changed game data (2026-10-18: a hot reload of
    # building types corrupted the running game's saves)
    unsafe: list[str] = []
    monkeypatch.setattr(cli, "_unsafe_live_changes", lambda project: unsafe)
    assert cli.main(["--repo", str(repo), "sync", "--yes", "--full-build", "--while-running"]) == 0
    assert calls == ["build", "build", "deploy"]

    unsafe.append("in_game/common/building_types/zz_pp_entrepot.txt")
    assert cli.main(["--repo", str(repo), "sync", "--yes", "--full-build", "--while-running"]) == 3
    assert calls == ["build", "build", "deploy", "build"]
    assert cli.main(["--repo", str(repo), "sync", "--yes", "--full-build", "--while-running",
                     "--reload-game-data"]) == 0
    assert calls == ["build", "build", "deploy", "build", "build", "deploy"]
    assert len(logged) == 2


def test_smart_sync_reruns_world_builder_only_when_its_inputs_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path
    (repo / "constructor.toml").write_text(
        '[project]\nname = "test"\nmod_root = "mod/test-mod"\n'
        '[building_blueprints]\nmanifest = "blueprints/buildings.manifest.yml"\n',
        encoding="utf-8",
    )
    (repo / "constructor.local.toml").write_text("[deploy]\ntarget = 'live'\n", encoding="utf-8")
    (repo / "constructor.load_order.toml").write_text('[paths]\nvanilla_root = "missing"\n', encoding="utf-8")
    (repo / "blueprints" / "accepted" / "buildings").mkdir(parents=True)
    (repo / "blueprints" / "buildings.manifest.yml").write_text("enabled: {}\n", encoding="utf-8")
    farm = repo / "blueprints" / "accepted" / "buildings" / "farm.yml"
    farm.write_text("max_levels: 3\n", encoding="utf-8")
    setup = repo / "mod" / "test-mod" / "main_menu" / "setup" / "1337" / "05_hand_written.txt"
    setup.parent.mkdir(parents=True)
    setup.write_text("locations = {}\n", encoding="utf-8")
    runs: list[str] = []

    def fake_apply(repo_arg, project_arg):
        # Like the real stage: patches a blueprint it also reads and writes setup files it also parses.
        runs.append("worldbuilder")
        text = farm.read_text(encoding="utf-8")
        if "patched" not in text:
            farm.write_text(text + "patched: yes\n", encoding="utf-8")
        (setup.parent / "14_pp_start_buildings.txt").write_text("building_manager = {}\n", encoding="utf-8")

    def fake_run(command, cwd):
        runs.append(str(command[1]))
        return 0

    monkeypatch.setattr(cli, "_worldbuilder_apply", fake_apply)
    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(cli, "_game_running", lambda: False)
    monkeypatch.setattr(cli, "_finalize_constructor_mod", lambda repo_arg, project_arg: None)
    monkeypatch.setattr(cli, "_check_blank_effects", lambda repo_arg: 0)

    def sync() -> list[str]:
        runs.clear()
        assert cli.main(["--repo", str(repo), "sync", "--yes"]) == 0
        return [run for run in runs if run != "deploy"]

    assert sync() == ["worldbuilder", "render", "validate"]
    assert sync() == []  # its own blueprint patch and setup output do not trigger a rerun

    farm.write_text(farm.read_text(encoding="utf-8").replace("max_levels: 3", "max_levels: 4"), encoding="utf-8")
    assert sync() == ["worldbuilder", "render", "validate"]
    assert sync() == []

    setup.write_text("locations = { rome = {} }\n", encoding="utf-8")
    assert sync() == ["worldbuilder", "validate"]

    # a blank effect stops the sync before the deploy, and the next one checks again
    setup.write_text("locations = { milan = {} }\n", encoding="utf-8")
    monkeypatch.setattr(cli, "_check_blank_effects", lambda repo_arg: 1)
    runs.clear()
    assert cli.main(["--repo", str(repo), "sync", "--yes"]) == 1
    assert "deploy" not in runs
    monkeypatch.setattr(cli, "_check_blank_effects", lambda repo_arg: 0)
    assert "validate" in sync()


def test_world_builder_fingerprint_covers_the_code_the_stage_imports() -> None:
    package = ROOT / "src" / "prosper_or_perish_constructor"
    covered = [ROOT / relative for relative in cli.WORLDBUILDER_CODE_AND_DATA]
    seen = _stage_imports(package)
    uncovered = [
        str(path.relative_to(ROOT))
        for path in sorted(seen)
        if path.name != "__init__.py" or path.parent == package / "worldbuilder"
        if not any(path == entry or entry in path.parents for entry in covered)
    ]
    assert uncovered == []


def test_location_view_stays_out_of_the_start_setup() -> None:
    # 2026-10-05: a GUI edit to the location window reran the whole start setup (80 s sync); the window and the chip
    # tooltips are built in finalize (location_view.py), so the stage must not import them and their code must stay out
    # of the World Builder fingerprint
    package = ROOT / "src" / "prosper_or_perish_constructor"
    view = {package / name for name in ("location_view.py", "attribute_tooltips.py", "location_status.py")}
    assert not view & _stage_imports(package)
    covered = [ROOT / relative for relative in cli.WORLDBUILDER_CODE_AND_DATA]
    assert not [p.name for p in view if any(p == entry or entry in p.parents for entry in covered)]
    source = (package / "cli.py").read_text(encoding="utf-8-sig")
    start = source.index("\ndef _finalize_constructor_mod(")
    finalize = source[start:source.index("\ndef ", start + 1)]
    assert finalize.index("location_view.apply(") < finalize.index("gui_compat.strip(mod_root)")


def _stage_imports(package: Path) -> set[Path]:
    """Every package module the World Builder stage imports, directly or through other modules (function bodies too)."""
    seen: set[Path] = set()
    pending = [package / "worldbuilder" / "stage.py"]
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        module = path.relative_to(package.parent).with_suffix("").parts
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.ImportFrom):
                base = list(module[: len(module) - node.level]) if node.level else []
                names = [[*base, *(node.module or "").split(".")]]
                names += [[*names[0], alias.name] for alias in node.names]
            elif isinstance(node, ast.Import):
                names = [alias.name.split(".") for alias in node.names]
            else:
                continue
            for parts in names:
                parts = [part for part in parts if part]
                if parts[:1] != ["prosper_or_perish_constructor"]:
                    continue
                target = package.parent.joinpath(*parts)
                for candidate in (target.with_suffix(".py"), target / "__init__.py"):
                    if candidate.is_file():
                        pending.append(candidate)
    return seen


def test_build_does_not_finalize_after_failed_orchestrator_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    finalized = False

    def fake_run(command, cwd):
        assert cwd == repo
        return 7

    def fake_finalize(build_repo, project):
        nonlocal finalized
        finalized = True

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(cli, "_finalize_constructor_mod", fake_finalize)

    assert cli.main(["--repo", str(repo), "build"]) == 7
    assert not finalized


def test_publish_docs_copies_generated_graphs_and_assets(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    graphs = repo / "graphs"
    graphs.mkdir()
    (graphs / "goods_flow_explorer.html").write_text(f"goods {repo.as_posix()}/mod/file.txt\n")
    (graphs / "savegame_explorer.html").write_text("savegame\n")
    (graphs / "europedia.html").write_text("europedia\n")
    (graphs / "europedia_entries.json").write_text("{}\n")
    (graphs / "assets").mkdir()
    (graphs / "assets" / "icon.svg").write_text("<svg />\n")

    assert cli.main(["--repo", str(repo), "publish-docs"]) == 0

    assert (
        repo / "docs" / "examples" / "goods_flow_explorer.html"
    ).read_text() == "goods <constructor-repo>/mod/file.txt\n"
    assert (repo / "docs" / "examples" / "savegame_explorer.html").read_text() == "savegame\n"
    assert (repo / "docs" / "examples" / "europedia.html").read_text() == "europedia\n"
    assert (repo / "docs" / "examples" / "europedia_entries.json").read_text() == "{}\n"
    assert (repo / "docs" / "examples" / "assets" / "icon.svg").read_text() == "<svg />\n"


def test_publish_docs_ships_a_large_inline_payload_gzipped() -> None:
    # 2026-10-03: the savegame explorer's inline payload passed GitHub's 50 MB file warning; it ships as gzip + base64
    import base64
    import gzip

    data = json.dumps({"rows": [{"location": f"loc_{i}", "value": i * 0.5} for i in range(60_000)]})
    page = f"<html><body>\n  <script src=\"x.js\"></script>\n  <script>\n    const payload = {data};\n    draw(payload);\n  </script>\n</body></html>\n"
    out = cli._compress_inline_payload(page)
    assert len(out) < len(page) / 5 and "draw(payload);" in out
    assert out.index(cli.FFLATE_SCRIPT) < out.index("<script>\n    const payload = JSON.parse(fflate.strFromU8(fflate.gunzipSync(")
    packed = re.search(r'atob\("([A-Za-z0-9+/=]+)"\)', out).group(1)
    assert json.loads(gzip.decompress(base64.b64decode(packed))) == json.loads(data)
    # small payloads and pages without one stay as they are
    small = page.replace(data, "{}")
    assert cli._compress_inline_payload(small) == small
    assert cli._compress_inline_payload("<html></html>") == "<html></html>"


def test_europedia_generates_and_publishes_export(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write_minimal_europedia_sources(repo)

    assert cli.main(["--repo", str(repo), "europedia"]) == 0

    graph_html = repo / "graphs" / "europedia.html"
    graph_json = repo / "graphs" / "europedia_entries.json"
    docs_html = repo / "docs" / "examples" / "europedia.html"
    docs_json = repo / "docs" / "examples" / "europedia_entries.json"
    assert graph_html.exists()
    assert graph_json.exists()
    assert docs_html.read_text(encoding="utf-8") == graph_html.read_text(encoding="utf-8")
    assert docs_json.read_text(encoding="utf-8") == graph_json.read_text(encoding="utf-8")

    payload = json.loads(graph_json.read_text(encoding="utf-8"))
    assert payload["metadata"]["entry_count"] == 1
    assert payload["entries"][0]["title"] == "P&P: Food Production"
    assert "const europediaPayload =" in graph_html.read_text(encoding="utf-8")


def test_analyze_runs_orchestrator_then_publishes_goods_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    calls: list[list[str]] = []

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        (repo / "graphs").mkdir(exist_ok=True)
        (repo / "graphs" / "goods_flow_explorer.html").write_text("goods\n")
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)

    assert cli.main(["--repo", str(repo), "analyze"]) == 0

    assert calls == [
        [
            "eu5-orchestrator",
            "analyze",
            "--project",
            str(repo / "constructor.toml"),
        ]
    ]
    assert (repo / "docs" / "examples" / "goods_flow_explorer.html").read_text() == "goods\n"


def test_output_modifiers_prints_cumulative_age_table_sorted_by_final_total(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)

    def fake_inputs(*, profile: str, load_order_path: Path):
        assert profile == "constructor"
        assert load_order_path == repo / "constructor.load_order.toml"
        return (
            ["coal", "fish", "wheat"],
            [
                {"good": "wheat", "age": "age_1_traditions", "value": 0.1},
                {"good": "wheat", "age": "age_2_renaissance", "value": 0.05},
                {"good": "coal", "age": "age_2_renaissance", "value": 0.1},
                {"good": "fish", "age": "age_1_traditions", "value": 0.04},
                {
                    "good": "fish",
                    "age": "age_2_renaissance",
                    "value": 0.2,
                    "has_potential": True,
                },
            ],
            ["age_1_traditions", "age_2_renaissance"],
        )

    monkeypatch.setattr(cli, "_load_output_modifier_inputs", fake_inputs)

    assert cli.main(["--repo", str(repo), "output-modifiers"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["good", "age_1_traditions", "age_2_renaissance"]
    assert [line.split()[0] for line in lines[2:]] == ["wheat", "coal", "fish"]
    assert lines[2].split() == ["wheat", "0.10", "0.15"]
    assert lines[3].split() == ["coal", "0.00", "0.10"]
    assert lines[4].split() == ["fish", "0.04", "0.04"]


def test_output_modifiers_can_include_specific_gated_modifiers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)

    monkeypatch.setattr(
        cli,
        "_load_output_modifier_inputs",
        lambda *, profile, load_order_path: (
            ["fish", "wheat"],
            [
                {"good": "wheat", "age": "age_1_traditions", "value": 0.1},
                {
                    "good": "fish",
                    "age": "age_2_renaissance",
                    "value": 0.2,
                    "has_potential": True,
                },
            ],
            ["age_1_traditions", "age_2_renaissance"],
        ),
    )

    assert cli.main(["--repo", str(repo), "output-modifiers", "--include-specific"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines[2:]] == ["fish", "wheat"]
    assert lines[2].split() == ["fish", "0.00", "0.20"]
    assert lines[3].split() == ["wheat", "0.10", "0.10"]


def test_province_food_sales_check_prints_parsed_price_and_rank_edges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)

    def fake_inputs(*, profile: str, load_order_path: Path, project: Path):
        assert profile == "constructor"
        assert load_order_path == repo / "constructor.load_order.toml"
        assert project == repo / "constructor.toml"
        return {
            "growth_cap": 2.0,
            "static": {
                "cheap_food_in_location": -0.900,
                "expensive_food_in_location": 0.248,
                "stored_food": -0.043,
                "province_starving": 0.080,
            },
            "ranks": {
                "rural_settlement": 0.136,
                "town": 0.156,
                "city": 0.176,
                "megalopolis": 0.196,
            },
            "profitability_rows": [
                {
                    "scenario": "cheap_50",
                    "food_price": "50%",
                    "input_gold": 5.23,
                    "goods_input_gold": 5.0,
                    "worker_food_gold": 0.23,
                    "base_output_gold": 5.05,
                    "required_output_modifier": 5.23 / 5.05 - 1.0,
                    "actual_output_modifier": -0.225,
                    "modifier_margin": -0.225 - (5.23 / 5.05 - 1.0),
                    "output_gold": 3.91375,
                    "profit_gold": -1.31625,
                    "profitable": False,
                },
                {
                    "scenario": "base_100",
                    "food_price": "100%",
                    "input_gold": 5.36,
                    "goods_input_gold": 5.0,
                    "worker_food_gold": 0.36,
                    "base_output_gold": 5.05,
                    "required_output_modifier": 5.36 / 5.05 - 1.0,
                    "actual_output_modifier": 0.0,
                    "modifier_margin": -(5.36 / 5.05 - 1.0),
                    "output_gold": 5.05,
                    "profit_gold": -0.31,
                    "profitable": False,
                },
                {
                    "scenario": "expensive_150",
                    "food_price": "150%",
                    "input_gold": 5.52,
                    "goods_input_gold": 5.0,
                    "worker_food_gold": 0.52,
                    "base_output_gold": 5.05,
                    "required_output_modifier": 5.52 / 5.05 - 1.0,
                    "actual_output_modifier": 0.062,
                    "modifier_margin": 0.062 - (5.52 / 5.05 - 1.0),
                    "output_gold": 5.3631,
                    "profit_gold": -0.1569,
                    "profitable": False,
                },
            ],
            "warnings": [],
        }

    monkeypatch.setattr(cli, "_load_province_food_sales_check_inputs", fake_inputs)

    assert cli.main(["--repo", str(repo), "province-food-sales-check"]) == 0

    output = capsys.readouterr().out
    assert "cheap cap effect (food price 0x)" in output
    lines = output.splitlines()
    cheap_50_line = next(line for line in lines if line.startswith("cheap_50"))
    assert cheap_50_line.split() == ["cheap_50", "-0.225", "0.775"]
    rural_summary_line = next(line for line in lines if line.startswith("rural_settlement"))
    assert rural_summary_line.split()[:3] == ["rural_settlement", "+0.050", "-0.400"]
    threshold_start = lines.index("Tavern/Victualling Yard base-condition profitability:")
    threshold_rows = lines[threshold_start + 3 : threshold_start + 6]
    assert threshold_rows[0].split() == [
        "cheap_50",
        "50%",
        "5.230",
        "5.050",
        "+0.036",
        "-0.225",
        "-0.261",
        "3.914",
        "-1.316",
        "loss",
    ]
    assert threshold_rows[1].split() == [
        "base_100",
        "100%",
        "5.360",
        "5.050",
        "+0.061",
        "+0.000",
        "-0.061",
        "5.050",
        "-0.310",
        "loss",
    ]
    rank_threshold_start = lines.index(
        "Tavern/Victualling Yard base price + full storage profitability by rank:"
    )
    rank_threshold_rows = lines[rank_threshold_start + 3 : rank_threshold_start + 7]
    assert rank_threshold_rows[0].split() == [
        "rural_settlement",
        "+0.050",
        "5.303",
        "-0.058",
        "+0.303",
        "loss",
    ]
    assert [row.split()[0] for row in rank_threshold_rows] == [
        "rural_settlement",
        "town",
        "city",
        "megalopolis",
    ]
    assert [row.split()[-1] for row in rank_threshold_rows] == [
        "loss",
        "profit",
        "profit",
        "profit",
    ]
    matrix_start = lines.index("full edge matrix (48 rows):")
    matrix_rows = lines[matrix_start + 3 : matrix_start + 51]
    assert len(matrix_rows) == 48
    assert all(row.endswith("ok") for row in matrix_rows)
    assert matrix_rows[0].split() == [
        "rural_settlement",
        "cheap_cap_0x",
        "empty",
        "no",
        "+0.136",
        "-0.450",
        "+0.000",
        "+0.000",
        "-0.314",
        "0.686",
        "ok",
    ]
    assert matrix_rows[-1].split() == [
        "megalopolis",
        "expensive_cap_2x",
        "full",
        "yes",
        "+0.196",
        "+0.124",
        "-0.086",
        "+0.080",
        "+0.314",
        "1.314",
        "ok",
    ]
    assert "result=ok" in output


def test_province_food_sales_storage_target_solver_uses_configured_edge() -> None:
    edge = ("rural_settlement", "cheap_cap_0x", "full", "no")

    full_target = cli._province_food_sales_storage_full_target_for_edge(
        edge,
        matrix_targets={edge: -0.4},
        rank_targets={"rural_settlement": 0.136},
        price_targets={"cheap_cap_0x": -0.450},
        starving_targets={"no": 0.0},
    )
    raw_target = cli._province_food_sales_storage_raw_target_for_edge(
        edge,
        growth_cap=2.0,
        matrix_targets={edge: -0.4},
        rank_targets={"rural_settlement": 0.136},
        price_targets={"cheap_cap_0x": -0.450},
        starving_targets={"no": 0.0},
    )

    assert full_target == pytest.approx(-0.086)
    assert raw_target == pytest.approx(-0.043)


def test_province_food_sales_storage_target_solver_reacts_to_desired_floor() -> None:
    edge = ("rural_settlement", "cheap_cap_0x", "full", "no")

    raw_target = cli._province_food_sales_storage_raw_target_for_edge(
        edge,
        growth_cap=2.0,
        matrix_targets={edge: -0.45},
        rank_targets={"rural_settlement": 0.136},
        price_targets={"cheap_cap_0x": -0.450},
        starving_targets={"no": 0.0},
    )

    assert raw_target == pytest.approx(-0.068)


def test_province_food_sales_check_fails_when_matrix_total_leaves_band(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)

    monkeypatch.setattr(
        cli,
        "_load_province_food_sales_check_inputs",
        lambda *, profile, load_order_path, project: {
            "growth_cap": 2.0,
            "static": {
                "cheap_food_in_location": -1.4,
                "expensive_food_in_location": 1.4,
                "stored_food": -0.15,
                "province_starving": 0.1,
            },
            "ranks": {
                "rural_settlement": 0.5,
                "town": 0.525,
                "city": 0.55,
                "megalopolis": 0.6,
            },
            "profitability_rows": [],
            "warnings": [],
        },
    )

    assert cli.main(["--repo", str(repo), "province-food-sales-check"]) == 1

    output = capsys.readouterr().out
    assert "matrix band failures:" in output
    assert "megalopolis       expensive_cap_2x  empty    yes" in output
    assert "+1.400" in output
    assert "FAIL" in output
    assert "result=fail" in output


def test_province_food_sales_profitability_threshold_uses_scenario_input_and_base_output() -> None:
    method = SimpleNamespace(
        food_cost_scenarios=[
            SimpleNamespace(
                scenario="cheap_50",
                input_gold=5.23,
                output_gold=4.14605,
                output_multiplier=0.821,
                output_modifier=-0.179,
                profit_gold=-1.08395,
                worker_food_gold=0.23,
            )
        ]
    )

    rows = cli._province_food_sales_profitability_rows_from_method(method)

    assert rows[0]["base_output_gold"] == pytest.approx(5.05)
    assert rows[0]["required_output_modifier"] == pytest.approx(5.23 / 5.05 - 1.0)
    assert rows[0]["modifier_margin"] == pytest.approx(-0.179 - (5.23 / 5.05 - 1.0))
    assert rows[0]["goods_input_gold"] == pytest.approx(5.0)
    assert rows[0]["profitable"] is False


def test_province_food_sales_output_modifier_values_use_three_decimal_precision() -> None:
    paths = [
        ROOT
        / "mod"
        / "pp"
        / "main_menu"
        / "common"
        / "static_modifiers"
        / "pp_location_modifier_adjustments.txt",
        ROOT
        / "mod"
        / "pp"
        / "in_game"
        / "common"
        / "location_ranks"
        / "pp_location_rank_adjustments.txt",
    ]
    patterns = {
        good: re.compile(rf"\blocal_{good}_output_modifier\s*=\s*(-?\d+\.(\d+))\b")
        for good in ("province_food_sales",)
    }
    values_by_good: dict[str, list[str]] = {}

    for good, pattern in patterns.items():
        matches = []
        for path in paths:
            for match in pattern.finditer(path.read_text(encoding="utf-8-sig")):
                matches.append(match.group(1))
                assert len(match.group(2)) <= 3, match.group(1)
        values_by_good[good] = matches

    assert values_by_good["province_food_sales"]
    sales = [abs(float(value)) for value in values_by_good["province_food_sales"]]
    # province_starving and the two price modifiers (commented out), then the location ranks
    assert sales[0] == 0.08
    assert sales[1:] == [0.30, 0.50, 0.10, 0.05, 0.025, 0.0]


def test_production_throughput_prints_best_available_building_slot_sums(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)

    def fake_inputs(*, profile: str, load_order_path: Path, include_specific: bool):
        assert profile == "constructor"
        assert load_order_path == repo / "constructor.load_order.toml"
        assert include_specific is False
        return (
            ["berries", "tools", "victuals"],
            [
                {
                    "name": "cookshop_slot_0_low",
                    "building": "cookshop",
                    "production_method_group_index": 0,
                    "produced": "victuals",
                    "input_goods": ["grain"],
                    "input_amounts": [1.0],
                    "input_cost": 2.0,
                    "output_value": 3.0,
                    "effective_availability_kind": "available_by_default",
                },
                {
                    "name": "cookshop_slot_0_high",
                    "building": "cookshop",
                    "production_method_group_index": 0,
                    "produced": "victuals",
                    "input_goods": ["meat"],
                    "input_amounts": [1.0],
                    "input_cost": 4.0,
                    "output_value": 4.0,
                    "effective_availability_kind": "available_by_default",
                },
                {
                    "name": "cookshop_slot_1",
                    "building": "cookshop",
                    "production_method_group_index": 1,
                    "produced": "victuals",
                    "input_goods": ["wine"],
                    "input_amounts": [1.0],
                    "input_cost": 1.25,
                    "output_value": 1.25,
                    "effective_availability_kind": "available_by_default",
                },
                {
                    "name": "yard_slot_0",
                    "building": "public_kitchen",
                    "production_method_group_index": 0,
                    "produced": "victuals",
                    "input_goods": ["meat"],
                    "input_amounts": [2.0],
                    "input_cost": 6.0,
                    "output_value": 6.0,
                    "effective_availability_kind": "unlocked_by_advancement",
                    "effective_unlock_age": "age_2_renaissance",
                },
                {
                    "name": "yard_slot_1",
                    "building": "public_kitchen",
                    "production_method_group_index": 1,
                    "produced": "victuals",
                    "input_goods": ["salt"],
                    "input_amounts": [1.0],
                    "input_cost": 2.0,
                    "output_value": 2.0,
                    "effective_availability_kind": "unlocked_by_advancement",
                    "effective_unlock_age": "age_2_renaissance",
                },
                {
                    "name": "specific_victuals",
                    "building": "specific_kitchen",
                    "production_method_group_index": 0,
                    "produced": "victuals",
                    "input_goods": ["grain"],
                    "input_amounts": [1.0],
                    "input_cost": 100.0,
                    "output_value": 100.0,
                    "effective_availability_kind": "specific_only",
                    "effective_unlock_age": "age_1_traditions",
                },
                {
                    "name": "tools_output_only",
                    "building": "workshop",
                    "production_method_group_index": 0,
                    "produced": "tools",
                    "input_goods": [],
                    "input_amounts": [],
                    "input_cost": 0.0,
                    "output_value": 99.0,
                    "effective_availability_kind": "available_by_default",
                },
                {
                    "name": "tools_no_input_cost",
                    "building": "workshop",
                    "production_method_group_index": 0,
                    "produced": "tools",
                    "input_goods": ["wood"],
                    "input_amounts": [1.0],
                    "input_cost": 0.0,
                    "output_value": 99.0,
                    "effective_availability_kind": "available_by_default",
                },
                {
                    "name": "tools_valid",
                    "building": "workshop",
                    "production_method_group_index": 0,
                    "produced": "tools",
                    "input_goods": ["wood"],
                    "input_amounts": [1.0],
                    "input_cost": 2.345,
                    "output_value": 3.456,
                    "effective_availability_kind": "available_by_default",
                },
            ],
            ["age_1_traditions", "age_2_renaissance"],
        )

    monkeypatch.setattr(cli, "_load_production_throughput_inputs", fake_inputs)

    assert cli.main(["--repo", str(repo), "production-throughput"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["good", "age_1_traditions", "age_2_renaissance"]
    assert [line.split()[0] for line in lines[2:]] == ["victuals", "tools", "berries"]
    assert lines[2].split() == ["victuals", "10.50", "16.00"]
    assert lines[3].split() == ["tools", "5.80", "5.80"]
    assert lines[4].split() == ["berries", "0.00", "0.00"]


def test_production_throughput_can_include_specific_gated_methods(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)

    def fake_inputs(*, profile: str, load_order_path: Path, include_specific: bool):
        assert include_specific is True
        return (
            ["fish"],
            [
                {
                    "name": "specific_fishery",
                    "building": "fishery",
                    "production_method_group_index": 0,
                    "produced": "fish",
                    "input_goods": ["salt"],
                    "input_amounts": [1.0],
                    "input_cost": 1.5,
                    "output_value": 2.5,
                    "effective_availability_kind": "specific_only",
                    "effective_unlock_age": "age_2_renaissance",
                },
            ],
            ["age_1_traditions", "age_2_renaissance"],
        )

    monkeypatch.setattr(cli, "_load_production_throughput_inputs", fake_inputs)

    assert cli.main(["--repo", str(repo), "production-throughput", "--include-specific"]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[2].split() == ["fish", "0.00", "4.00"]


def test_savegame_notebooks_build_ingests_raw_dataset_without_rewrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    save_dir = tmp_path / "save games"
    save_dir.mkdir()
    (save_dir / "autosave.eu5").write_text("save\n")
    calls: list[list[str]] = []
    exports: list[tuple[Path, Path]] = []

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        return 0

    def fake_run_collecting_output(command, cwd, *, env=None):
        calls.append([str(part) for part in command])
        assert cwd == repo
        assert env is not None
        assert env["TMPDIR"] == str(repo / "artifacts" / "tmp")
        assert env["TMP"] == str(repo / "artifacts" / "tmp")
        assert env["TEMP"] == str(repo / "artifacts" / "tmp")
        _write_savegame_manifest(repo, save_dir / "autosave.eu5")
        return 0, "processed: 0\nskipped: 1\n"

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(cli, "_run_collecting_output", fake_run_collecting_output)
    monkeypatch.setattr(
        cli,
        "_build_run_report",
        lambda *, repo, project, dataset: exports.append((repo, dataset)),
    )

    assert (
        cli.main(
            ["--repo", str(repo), "savegame-notebooks", "build", "--save-dir", str(save_dir)]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "raw ingest skipped: no new saves processed (1 already digested)" in output
    assert "notebook rewrite: skipped (not required)" in output

    assert calls == [
        [
            "uv",
            "run",
            "eu5parse",
            "savegame",
            "ingest",
            "--save-dir",
            str(save_dir),
            "--output",
            str(repo / "graphs" / "dataset"),
            "--profile",
            "constructor",
            "--load-order",
            str(repo / "constructor.load_order.toml"),
        ]
    ]
    assert exports == [(repo, repo / "graphs" / "dataset")]


def test_savegame_notebooks_build_no_ingest_reports_existing_raw_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    _write_savegame_manifest(repo)
    calls: list[list[str]] = []
    exports: list[Path] = []

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(
        cli,
        "_build_run_report",
        lambda *, repo, project, dataset: exports.append(dataset),
    )
    derived: list[Path] = []
    monkeypatch.setattr(
        cli,
        "_update_building_investment",
        lambda repo, project, dataset, **kwargs: derived.append(dataset),
    )

    assert cli.main(["--repo", str(repo), "savegame-notebooks", "build", "--no-ingest"]) == 0
    output = capsys.readouterr().out
    assert f"raw dataset: {repo / 'graphs' / 'dataset'}" in output
    assert "notebook rewrite: skipped (not required)" in output

    assert calls == []
    assert exports == [repo / "graphs" / "dataset"]
    # the derived building-investment table is kept current before the report reads it
    assert derived == [repo / "graphs" / "dataset"]


def test_savegame_notebooks_build_no_report_skips_the_run_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    _write_savegame_manifest(repo)
    exports: list[Path] = []

    monkeypatch.setattr(
        cli,
        "_build_run_report",
        lambda *, repo, project, dataset: exports.append(dataset),
    )

    assert cli.main(["--repo", str(repo), "savegame-notebooks", "build", "--no-ingest", "--no-report"]) == 0

    assert exports == []


def test_savegame_notebooks_build_auto_detects_save_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    missing_home = tmp_path / "home" / "Documents" / "Paradox Interactive" / "Europa Universalis V" / "save games"
    save_dir = tmp_path / "windows" / "Documents" / "Paradox Interactive" / "Europa Universalis V" / "save games"
    missing_home.mkdir(parents=True)
    save_dir.mkdir(parents=True)
    (save_dir / "autosave.eu5").write_text("save\n")
    calls: list[list[str]] = []

    def fake_run(command, cwd):
        calls.append([str(part) for part in command])
        assert cwd == repo
        return 0

    def fake_run_collecting_output(command, cwd, *, env=None):
        calls.append([str(part) for part in command])
        assert cwd == repo
        assert env is not None
        assert env["TMPDIR"] == str(repo / "artifacts" / "tmp")
        return 0, "processed: 0\nskipped: 1\n"

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr(cli, "_run_collecting_output", fake_run_collecting_output)
    monkeypatch.setattr(cli, "_savegame_dir_candidates", lambda: [missing_home, save_dir])

    assert cli.main(["--repo", str(repo), "savegame-notebooks", "build"]) == 0

    assert calls[0][5:7] == ["--save-dir", str(save_dir)]


def test_savegame_notebooks_build_reports_checked_auto_dirs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    missing_home = tmp_path / "home" / "Documents" / "Paradox Interactive" / "Europa Universalis V" / "save games"
    missing_home.mkdir(parents=True)

    monkeypatch.setattr(cli, "_savegame_dir_candidates", lambda: [missing_home])

    with pytest.raises(SystemExit, match="Could not auto-detect"):
        cli.main(["--repo", str(repo), "savegame-notebooks", "build"])


def test_savegame_notebooks_build_reports_empty_save_dir(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    save_dir = tmp_path / "save games"
    save_dir.mkdir()

    with pytest.raises(SystemExit, match="No .eu5 saves found"):
        cli.main(["--repo", str(repo), "savegame-notebooks", "build", "--save-dir", str(save_dir)])


def test_savegame_purge_deletes_generated_savegame_outputs(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    savegame_dir = repo / "artifacts" / "data" / "savegame"
    progression_dir = repo / "artifacts" / "data" / "savegame_progression"
    dataset_dir = repo / "graphs" / "dataset"
    notebook_data_dir = repo / "graphs" / "savegame_notebooks" / "data"
    dataset_v2_dir = repo / "graphs" / "dataset_v2"
    progression_dataset_dir = repo / "graphs" / "savegame_progression_dataset"
    notebook_exports_dir = repo / "graphs" / "savegame_notebooks" / "exports"
    explorer = repo / "graphs" / "savegame_explorer.html"
    progression_explorer = repo / "graphs" / "savegame_progression.html"
    published_explorer = repo / "docs" / "examples" / "savegame_explorer.html"
    benchmark = repo / "graphs" / "dashboard_benchmark_report.json"

    savegame_dir.mkdir(parents=True)
    (savegame_dir / "facts.parquet").write_text("generated\n")
    progression_dir.mkdir(parents=True)
    (progression_dir / "dataset" / "manifest.json").parent.mkdir()
    (progression_dir / "dataset" / "manifest.json").write_text("{}\n")
    dataset_dir.mkdir(parents=True)
    (dataset_dir / "manifest.json").write_text("{}\n")
    notebook_data_dir.mkdir(parents=True)
    (notebook_data_dir / "metadata.json").write_text("{}\n")
    notebook_exports_dir.mkdir(parents=True)
    (notebook_exports_dir / "absolute" / "population_current.webp").parent.mkdir()
    (notebook_exports_dir / "absolute" / "population_current.webp").write_text("webp\n")
    dataset_v2_dir.mkdir(parents=True)
    (dataset_v2_dir / "manifest.json").write_text("{}\n")
    progression_dataset_dir.mkdir(parents=True)
    (progression_dataset_dir / "manifest.json").write_text("{}\n")
    explorer.write_text("<!doctype html>\n")
    progression_explorer.write_text("<!doctype html>\n")
    published_explorer.parent.mkdir(parents=True)
    published_explorer.write_text("<!doctype html>\n")
    benchmark.write_text("{}\n")

    assert cli.main(["--repo", str(repo), "savegame-purge"]) == 0

    assert not savegame_dir.exists()
    assert not progression_dir.exists()
    assert not dataset_dir.exists()
    assert not notebook_data_dir.exists()
    assert not notebook_exports_dir.exists()
    assert not dataset_v2_dir.exists()
    assert not progression_dataset_dir.exists()
    assert not explorer.exists()
    assert not progression_explorer.exists()
    assert not published_explorer.exists()
    assert not benchmark.exists()


def test_savegame_purge_dry_run_keeps_generated_outputs(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    savegame_dir = repo / "artifacts" / "data" / "savegame"
    savegame_dir.mkdir(parents=True)
    (savegame_dir / "facts.parquet").write_text("generated\n")

    assert cli.main(["--repo", str(repo), "savegame-purge", "--dry-run"]) == 0

    assert savegame_dir.exists()




def test_crop_farms_command_is_registered_and_checks_by_default() -> None:
    args, extra = cli._build_parser().parse_known_args(["crop-farms", "--check"])

    assert extra == []
    assert args.handler is cli._crop_farms
    assert args.check is True and args.write is False
    assert cli._build_parser().parse_known_args(["crop-farms", "--write"])[0].write is True


def test_crop_farms_check_passes_on_the_repo(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--repo", str(ROOT), "crop-farms", "--check"]) == 0
    assert "crop_farms=ok" in capsys.readouterr().out


def test_build_stops_when_crop_farms_are_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from prosper_or_perish_constructor import crop_farms

    repo = _repo(tmp_path)
    (repo / "config").mkdir()
    (repo / "config" / "crop_farms.toml").write_text("", encoding="utf-8")
    ran: list[object] = []
    monkeypatch.setattr(cli, "_worldbuilder_apply_on_build", lambda project: False)
    monkeypatch.setattr(crop_farms, "check", lambda repo_arg, project_arg: ["wheat_farm.yml: stale"])
    monkeypatch.setattr(cli, "_run", lambda command, cwd: ran.append(command) or 0)

    assert cli.main(["--repo", str(repo), "build"]) == 1
    assert ran == []
