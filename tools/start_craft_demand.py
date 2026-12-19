"""Start demand and other supply per game region for the start crafts placement (config/start_craft_demand.csv).
uv run python region_demand.py <playthrough prefix> <year> <table json in sim/out>
pops = simulated pop demand of the table on that save's people; other = the save's building, construction, unit and
slider demand, spread over the market's locations by population; other_supply = the save's production of the good by
every building that the placement does not set, and by RGOs."""
import glob, json, sys
from pathlib import Path
import numpy as np, polars as pl
SIM = Path.home() / "development/pp_workspace/demand_overhaul/sim"
sys.path.insert(0, str(SIM))
import dsim, engine
run, year, tabfile = sys.argv[1], int(sys.argv[2]), sys.argv[3]
CRAFT = sys.argv[4].split(",")
cal = json.load(open(dsim.OUTD / "calib3.json"))["vanilla"]
tab = json.load(open(dsim.OUTD / tabfile))
goods = sorted(tab)
Y = engine.YearArrays(run, year, goods)
Y.build_F("t", tab, engine.merged_facs(dsim.BASE / "culture" / "pop_demand_groups_applied.csv"), {})
Y.release()
base, thr, dp = engine.table_mats(tab, goods)
Dc = Y.demand("t", base, thr, Y.W_ledger, engine.kvec(goods, cal["k"]), engine.mvec(cal["m"]))
full = Path(glob.glob(f"{dsim.D}/market_goods/playthrough_id={run}*")[0]).name.split("=")[1]
def tb(t, cols=None):
    return pl.read_parquet(glob.glob(f"{dsim.D}/{t}/playthrough_id={full}/{year}_*.parquet")[0], columns=cols)
L = tb("locations", ["location_id", "slug", "region", "macro_region", "market_id", "total_population"])
pop = pl.DataFrame({"location_id": np.repeat(Y.location_id, len(goods)), "good": goods * len(Y.location_id), "pops": Dc.reshape(-1).astype(np.float64)})
pop = pop.group_by("location_id", "good").agg(pl.col("pops").sum()).join(L, on="location_id").group_by("region", "macro_region", "good").agg(pl.col("pops").sum())
M = tb("market_goods")
oc = [c for c in ("demanded_Building", "demanded_Construction", "demanded_Roads", "demanded_Units", "demanded_Temporary", "demanded_Consumption") if c in M.columns]
M = M.select("market_id", pl.col("good_id").alias("good"), other=pl.sum_horizontal(oc))
sh = L.filter(pl.col("market_id").is_not_null()).with_columns(w=pl.col("total_population") / pl.col("total_population").sum().over("market_id"))
oth = sh.join(M, on="market_id").group_by("region", "macro_region", "good").agg(other=(pl.col("w") * pl.col("other")).sum())
F = tb("production_method_good_flows", ["building_type", "good_id", "direction", "allocated_amount", "location_id"]).filter((pl.col("direction") == "output") & ~pl.col("building_type").is_in(CRAFT))
sup = F.join(L, on="location_id").group_by("region", "macro_region", pl.col("good_id").alias("good")).agg(other_supply=pl.col("allocated_amount").sum())
try:
    R = tb("rgo_flows"); gc = "good_id" if "good_id" in R.columns else "good"; ac = [c for c in R.columns if "output" in c or "amount" in c][:1]
    print("rgo cols", R.columns[:14])
except Exception as e:
    print("no rgo", e)
out = pop.join(oth, on=["region", "macro_region", "good"], how="full", coalesce=True).join(sup, on=["region", "macro_region", "good"], how="full", coalesce=True).fill_null(0.0).filter(pl.col("region").is_not_null()).sort("good", "macro_region", "region")
out.write_csv(sys.argv[5], float_precision=3)
print(out.group_by("good").agg(pl.col("pops").sum(), pl.col("other").sum(), pl.col("other_supply").sum()).sort("pops", descending=True).head(60))
