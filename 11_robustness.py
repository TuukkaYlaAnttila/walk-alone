"""Step 11: robustness checks (Tables 7 and 8).

Table 7: the main model (Table 6, column 3) with one change per column:
  (1) Z-scores    gap built from z-scores instead of percentile ranks
  (2) Year ranks  talk and walk ranked within year only, without industry
  (3) Cut-off 0.8 environmental claims counted at probability > 0.8 instead of 0.5
  (4) Sautner     talk = climate change exposure of Sautner et al. (2023) (firms matched by ISIN)
  (5) Excl. UK    UK-headquartered firms dropped
  (6) Firm FE     firm fixed effects instead of industry fixed effects
  (7) Trucost     walk from S&P Global Trucost emissions instead of LSEG (selection rule in Section 3.3), on the
                  firm-years with a Trucost value; talk and walk ranked again among those firm-years
Table 8: the model with talk and walk entered separately (Table 6, column 4) for every check of Table 7, using the talk
  and walk parts of that column's gap. (Firm fixed effects absorb industry, since a firm's industry does not change.)
All: controls in t-1, year fixed effects, standard errors clustered by firm. The precedents for each check are given in
Section 3.10.

Input:   analysis/analysis_dataset.csv (step 07)
Outputs: results/table_7_robustness_gap.csv, results/table_8_robustness_talk_walk.csv,
         results/table_7_8_robustness_coefficients.csv
"""

from pathlib import Path
import pandas as pd
import pyfixest as pf
from tables import regression_table

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
d = pd.read_csv(ROOT / "analysis/analysis_dataset.csv")
d["cost_of_debt_pct"] = d.cost_of_debt * 100

controls = "size_lag + roa_lag + leverage_lag + revenue_growth_lag + interest_coverage_lag"
cluster = {"CRV1": "permid"}

# (column name, which gap version, which rows, which fixed effects)
specs = [
    ("(1) Z-scores", "gap_z_lag", d, "sector + fiscal_year"),
    ("(2) Year ranks", "gap_year_lag", d, "sector + fiscal_year"),
    ("(3) Cut-off 0.8", "gap_08_lag", d, "sector + fiscal_year"),
    ("(4) Sautner", "gap_sautner_lag", d[d.gap_sautner_lag.notna()], "sector + fiscal_year"),
    ("(5) Excl. UK", "gap_lag", d[d.hq_country != "GB"], "sector + fiscal_year"),
    ("(6) Firm FE", "gap_lag", d, "permid + fiscal_year"),
    ("(7) Trucost", "gap_trucost_lag", d[d.gap_trucost_lag.notna()], "sector + fiscal_year"),
]

# Table 7: each column uses its own gap version, renamed "gap" so they share one row in the table
panel_a = {}
for name, gapvar, data, fe in specs:
    df = data.assign(gap=data[gapvar])
    panel_a[name] = pf.feols(f"cost_of_debt_pct ~ gap + {controls} | {fe}", data=df, vcov=cluster)

# Table 8: talk and walk entered separately, for every check: the two parts of each column's gap (each gap version is
# exactly its talk part minus its walk part), renamed so that they share the talk and walk rows of the table
parts = {"(1) Z-scores": ("talk_z_lag", "walk_z_lag"),
         "(2) Year ranks": ("talk_rank_year_lag", "walk_rank_year_lag"),
         "(3) Cut-off 0.8": ("talk_rank_08_lag", "walk_rank_lag"),
         "(4) Sautner": ("talk_rank_sautner_lag", "walk_rank_lag"),
         "(5) Excl. UK": ("talk_rank_lag", "walk_rank_lag"),
         "(6) Firm FE": ("talk_rank_lag", "walk_rank_lag"),
         "(7) Trucost": ("talk_rank_trucost_lag", "walk_rank_trucost_lag")}
panel_b = {}
for name, gapvar, data, fe in specs:
    talk, walk = parts[name]
    df = data.assign(talk_part=data[talk], walk_part=data[walk])
    panel_b[name] = pf.feols(f"cost_of_debt_pct ~ talk_part + walk_part + {controls} | {fe}", data=df, vcov=cluster)

controls_labels = {
    "size_lag": "Firm size, t−1", "roa_lag": "Return on assets, t−1", "leverage_lag": "Leverage, t−1",
    "revenue_growth_lag": "Revenue growth, t−1", "interest_coverage_lag": "Interest coverage, t−1",
}
table_a = regression_table(panel_a, {"gap": "TalkWalkGap (version as in column head), t−1", **controls_labels})
table_b = regression_table(panel_b, {"talk_part": "Talk, t−1", "walk_part": "Walk, t−1",
                                     **controls_labels})
# the firm fixed effects column has firm, not industry, fixed effects: say so in the table
for t in (table_a, table_b):
    row = t[""] == "Industry fixed effects"
    t.loc[row, "(6) Firm FE"] = "No (firm FE)"
    t.loc[len(t)] = {"": "Firm fixed effects", **{c: ("Yes" if c == "(6) Firm FE" else "No") for c in t.columns[1:]}}
table_a.to_csv(OUT / "table_7_robustness_gap.csv", index=False)
table_b.to_csv(OUT / "table_8_robustness_talk_walk.csv", index=False)
pd.concat([m.tidy().assign(table="T6", model=n) for n, m in panel_a.items()] +
          [m.tidy().assign(table="T7", model=n) for n, m in panel_b.items()]).reset_index().to_csv(
    OUT / "table_7_8_robustness_coefficients.csv", index=False)

pd.set_option("display.width", 250)
print("Table 6: TalkWalkGap"); print(table_a.to_string(index=False))
print("\nTable 7: talk and walk entered separately"); print(table_b.to_string(index=False))
print("Standard errors clustered by firm in brackets. *** p<0.01, ** p<0.05, * p<0.1")
# size of the gap effect per standard deviation of each gap version, for comparison across columns
print("\nEffect of a one-standard-deviation larger gap (percentage points of cost of debt):")
for name, gapvar, data, fe in specs:
    t = panel_a[name].tidy().loc["gap"]
    print(f"  {name}: {t['Estimate'] * data[gapvar].std():.3f}  (p = {t['Pr(>|t|)']:.3f})")
print("\nSaved results/table_7_robustness_gap.csv, table_8_robustness_talk_walk.csv and table_7_8_robustness_coefficients.csv")
