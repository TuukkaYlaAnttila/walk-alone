"""
Step 11c: does LSEG's screening of reported emissions change the main results? (reported in the
limitations, Section 6.3)

The walk measure uses only Scope 1 values that LSEG accepts as "Reported_value"; firm-years whose reported value LSEG
replaced in its screening (winsorized, extrapolated or model-based) are left out. This check rebuilds the dataset with
those firm-years kept:
  B  for firm-years LSEG replaced, the firm's own unscreened reported figure (TR.CO2DirectScope1, from step 06's
     download emissions/raw_unscreened_full.csv; years LSEG marks as estimated, "Energy" or "Median", excluded)
  C  for firm-years LSEG replaced, LSEG's replacement value (for the record: it also includes LSEG's estimates for years
     in which the firm reported nothing, so it is NOT a firm-reported measure)
and estimates the main models (Table 6, columns 3-5) on each, next to the main dataset (A).

Each version reruns step 07 with only the walk input changed, so peer groups, ranks, the five-firm rule and winsorizing
are rebuilt as in the thesis. The rebuilt datasets go to analysis/walk_screening_check/ (analysis_dataset.csv itself
is not touched).

Input:  emissions/raw_unscreened_full.csv (step 06), the inputs of step 07, analysis/analysis_dataset.csv (A)
Output: results/walk_screening_check.csv; analysis/walk_screening_check/version_B and version_C
Run:    python3 replication/11c_walk_screening_check.py   (after 06 and 07)
"""

from pathlib import Path
import pandas as pd
import pyfixest as pf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis/walk_screening_check"
OUT.mkdir(exist_ok=True)
REPLACED = ["Winsorized_low", "Winsorized_high", "Extrapolated", "Aggregated_model"]

# the firm's own unscreened reported figures, read as in step 06
raw = pd.read_csv(ROOT / "emissions/raw_unscreened_full.csv", dtype={"permid": str})
raw["fiscal_year"] = pd.to_numeric(raw.fiscal_year.astype(str).str[2:], errors="coerce")
raw = raw.dropna(subset=["fiscal_year"]).astype({"fiscal_year": int}).drop_duplicates(["permid", "field", "fiscal_year"])
own = raw.pivot(index=["permid", "fiscal_year"], columns="field", values="value").reset_index()
own = own.rename(columns={"TR.CO2DirectScope1": "own_value", "TR.CO2EstimationMethod": "total_method"})
own["own_value"] = pd.to_numeric(own.own_value, errors="coerce")
own = own[own.own_value.notna() & ~own.total_method.isin(["Energy", "Median"])][["permid", "fiscal_year", "own_value"]]


def walk_input(e, version):
    """LSEG's combined Scope 1 file with the replaced firm-years kept (B: firm's own figure; C: LSEG's value)"""
    e = e[e.fiscal_year.between(2015, 2024)].copy()
    if version == "C":
        return e[(e.combined_method == "Reported_value") | e.combined_method.isin(REPLACED)]
    e["_key"] = e.permid.astype("int64").astype(str)
    e = e.merge(own.rename(columns={"permid": "_key"}), on=["_key", "fiscal_year"], how="left")
    swap = e.combined_method.isin(REPLACED) & e.own_value.notna()
    e.loc[swap, "combined_tco2e"] = e.loc[swap, "own_value"]
    e.loc[swap, "combined_method"] = "Reported_value"
    print(f"  {int(swap.sum())} replaced firm-years get the firm's own figure; "
          f"{int(e.combined_method.isin(REPLACED).sum())} have none (LSEG estimates for unreported years) and stay out")
    return e[e.combined_method == "Reported_value"].drop(columns=["_key", "own_value"])


# step 07 with two changes: the walk input goes through walk_input(), and its outputs go to this check's folder
src = (ROOT / "replication/07_build_dataset.py").read_text()
old = 'e = e[(e.combined_method == "Reported_value") & e.fiscal_year.between(2015, 2024)]'
assert src.count(old) == 1 and src.count('OUT = ROOT / "analysis"') == 1
src = src.replace(old, "e = walk_input(e, VERSION)")

datasets = {"A": ROOT / "analysis/analysis_dataset.csv"}
for version in ["B", "C"]:
    print(f"\n=== version {version}: rebuilding the dataset (step 07)")
    vdir = OUT / f"version_{version}"
    vdir.mkdir(exist_ok=True)
    code = src.replace('OUT = ROOT / "analysis"', f'OUT = Path(r"{vdir}")')
    exec(compile(code, "07_build_dataset (walk check)", "exec"),
         {"__file__": str(ROOT / "replication/07_build_dataset.py"), "__name__": "walk_check",
          "walk_input": walk_input, "VERSION": version})
    datasets[version] = vdir / "analysis_dataset.csv"

# the main models (Table 6, columns 3-5) on each version
controls = "size_lag + roa_lag + leverage_lag + revenue_growth_lag + interest_coverage_lag"
main = pd.read_csv(datasets["A"])[["permid", "fiscal_year"]]
rows = []
for version, path in datasets.items():
    d = pd.read_csv(path)
    d["cost_of_debt_pct"] = d.cost_of_debt * 100
    d["talk_c"], d["walk_c"] = d.talk_rank_lag - 0.5, d.walk_rank_lag - 0.5
    d["talk_x_walk"] = d.talk_c * d.walk_c
    fit = lambda rhs: pf.feols(f"cost_of_debt_pct ~ {rhs} + {controls} | sector + fiscal_year", data=d,
                               vcov={"CRV1": "permid"}).tidy()
    added = len(d[["permid", "fiscal_year"]].merge(main, how="left", indicator=True).query("_merge == 'left_only'"))
    m3, m4, m5 = fit("gap_lag"), fit("talk_rank_lag + walk_rank_lag"), fit("talk_c + walk_c + talk_x_walk")
    for column, t, var in [("(3)", m3, "gap_lag"), ("(4)", m4, "talk_rank_lag"), ("(4)", m4, "walk_rank_lag"),
                           ("(5)", m5, "talk_x_walk")]:
        rows.append({"version": version, "table6_column": column, "variable": var,
                     "estimate": round(t.loc[var, "Estimate"], 3), "se": round(t.loc[var, "Std. Error"], 3),
                     "p": round(t.loc[var, "Pr(>|t|)"], 3), "firm_years": len(d), "firms": d.permid.nunique(),
                     "firm_years_not_in_main": added})
res = pd.DataFrame(rows)
res.to_csv(ROOT / "results/walk_screening_check.csv", index=False)
pd.set_option("display.width", 200)
print("\n", res.to_string(index=False))
print("\nSaved results/walk_screening_check.csv")
