"""Step 10: second analysis, talk not followed by emission cuts (Table 9).

Cost of debt (t) on TalkWalkGapDelayed_k (gap_follow in the data) and controls (t-1), one column per window k:
  (1) k = 1: talk in t-2, change in log emissions intensity from t-2 to t-1
  (2) k = 2: talk in t-3, change from t-3 to t-1
  (3) k = 3: talk in t-4, change from t-4 to t-1
gap_follow = talk rank minus the rank of the change (largest cut = highest rank); a high value means that the firm
talked more than its peers but cut its emissions less. Built in step 07. Same model as Table 6: OLS, industry and year
fixed effects, standard errors clustered by firm.

Input:   analysis/analysis_dataset_followup.csv (step 07)
Outputs: results/table_9_delayed_gap.csv, results/table_9_delayed_gap_coefficients.csv
         results/table_9_delayed_gap_descriptives.csv (per window: change in emissions intensity, share of firm-years
         cutting it, correlation of the talk rank with the later cut rank; Section 4.6)
"""

from pathlib import Path
import pandas as pd
import pyfixest as pf
from tables import regression_table   # same table layout as script 09

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"

d = pd.read_csv(ROOT / "analysis/analysis_dataset_followup.csv")
d["cost_of_debt_pct"] = d.cost_of_debt * 100

controls = "size_lag + roa_lag + leverage_lag + revenue_growth_lag + interest_coverage_lag"
models = {}
for k in [1, 2, 3]:
    models[f"({k}) {k}-year window"] = pf.feols(
        f"cost_of_debt_pct ~ gap_follow + {controls} | sector + fiscal_year",
        data=d[d.window == k], vcov={"CRV1": "permid"})

labels = {
    "gap_follow": "TalkWalkGapDelayed_k",
    "size_lag": "Firm size, t−1", "roa_lag": "Return on assets, t−1", "leverage_lag": "Leverage, t−1",
    "revenue_growth_lag": "Revenue growth, t−1", "interest_coverage_lag": "Interest coverage, t−1",
}
table = regression_table(models, labels)
table.to_csv(OUT / "table_9_delayed_gap.csv", index=False)
pd.concat([m.tidy().assign(model=n) for n, m in models.items()]).reset_index().to_csv(
    OUT / "table_9_delayed_gap_coefficients.csv", index=False)

pd.set_option("display.width", 250)
print(table.to_string(index=False))
print("Standard errors clustered by firm in brackets. *** p<0.01, ** p<0.05, * p<0.1\n")
for n, m in models.items():
    t = m.tidy().loc["gap_follow"]
    print(f"{n}: coefficient {t['Estimate']:.3f}, p = {t['Pr(>|t|)']:.3f}, 95% CI {t['2.5%']:.3f} to {t['97.5%']:.3f}")
print("\nSaved results/table_9_delayed_gap.csv and results/table_9_delayed_gap_coefficients.csv")

# ---------------- descriptives for the text of Section 4.6 (added 8 Dec 2026) ----------------
# Per window: how much emissions intensity changed, how many firm-years cut it, and whether firms that talked more
# than their peers at the start went on to cut more than their peers (correlation of the talk rank with the
# emission-cut rank; both are ranks within sector and year). Also the gap's standard deviation, to express the
# coefficient per standard deviation.
rows = []
for k in [1, 2, 3]:
    w = d[d.window == k]
    rows.append({"window_years": k, "firm_years": len(w), "firms": w.permid.nunique(),
                 "median_change_log_intensity": round(w.intensity_change.median(), 3),
                 "share_cutting_intensity": round((w.intensity_change < 0).mean(), 3),
                 "corr_talk_rank_with_cut_rank": round(w.talk_rank.corr(w.walk_change_rank), 3),
                 "sd_gap": round(w.gap_follow.std(), 3)})
desc = pd.DataFrame(rows)
desc.to_csv(OUT / "table_9_delayed_gap_descriptives.csv", index=False)
print("\nDescriptives per window"); print(desc.to_string(index=False))
print("Saved results/table_9_delayed_gap_descriptives.csv")
