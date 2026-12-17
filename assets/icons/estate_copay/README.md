# Estate co-payment line icons

One icon per co-payment building group (`config/estate_copay.toml` `[groups.*]`), shown on the display lines
"<Group> Cost, Paid by the <Estate>" that every privilege, societal value, industry and law with a cut carries
(`estate_copay.py`, "display lines on the sources").

- `<group>.png`: the 64 px icon, the source of the game DDS. The build (`estate_copay.install_show_icons`, in
  finalize) writes `main_menu/gfx/interface/icons/modifier_types/pp_cg_show_<group>.dds` from it when the DDS is
  missing or older.
- `drawings/<group>/draw.py`: the subject, drawn in code with `eu5_building_pipeline.iconkit` (one Opus agent per
  icon, 2026-12-17). `drawings/modicon.py`: the shared finish (grade, black outline, fit into 64 px, the gold-coin
  stack in the bottom-right corner that marks a cost, as vanilla's cost modifiers do) and a check of saturation and
  luminance against the vanilla modifier icons.

Rebuild one icon, then copy its `icon_64.png` here as `<group>.png`:

```bash
cd ~/development/eu5-building-pipeline
uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py \
  ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/<group>/draw.py
```

The build writes its outputs (`icon_64.png`, `icon_128.png`, `compare_*.png`, `subject_raw.png`) next to the
script; they are not tracked. `tests/test_estate_copay_show.py` fails when a group has no icon.
