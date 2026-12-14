"""Step 9: main results (Table 6).

  Columns 1-2: as columns 3-4, but without the control variables (fixed effects only), to show what the controls change
  Column 3: cost of debt (t) on TalkWalkGap (t-1) and controls (t-1)
  Column 4: talk rank and walk rank entered separately, in place of the gap
  Column 5: as column 4, plus talk rank x walk rank (ranks centred on 0.5, so the talk and walk rows describe a firm in
            the middle of its peer group). A negative product term would mean that talk costs more when walk is weak.
All: OLS with industry (TRBC economic sector) and year fixed effects; standard errors clustered by firm.

Input:   analysis/analysis_dataset.csv (step 07)
Outputs: results/table_6_main_results.csv (the table as printed)
         results/table_6_main_results_coefficients.csv (all coefficients with standard errors, t, p and 95% CI)
         results/vif.csv (variance inflation factors of the regressors in columns 3-5)
         results/controls_stepwise.csv (column 4 with the controls added one at a time; Section 4.4)
Software: pyfixest 0.60 (Python version of R's fixest; comparable to Stata's reghdfe).

Units: cost of debt in percent (4.2 = 4.2%). Ranks are between 0 and 1 and the gap between -1 and 1, so a coefficient
of 0.5 on the gap means that moving from a gap of 0 to a gap of 1 goes with a cost of debt 0.5 percentage points higher,
other things equal.
"""

from pathlib import Path
import pandas as pd
import pyfixest as pf
from tables import regression_table   # table layout, shared with script 10


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)

d = pd.read_csv(ROOT / "analysis/analysis_dataset.csv")
d["cost_of_debt_pct"] = d.cost_of_debt * 100

# column 5: ranks centred on the middle of the peer group, and their product
d["talk_centred"] = d.talk_rank_lag - 0.5
d["walk_centred"] = d.walk_rank_lag - 0.5
d["talk_x_walk"] = d.talk_centred * d.walk_centred

controls = "size_lag + roa_lag + leverage_lag + revenue_growth_lag + interest_coverage_lag"
fixed_effects = "sector + fiscal_year"
cluster = {"CRV1": "permid"}

fit = lambda rhs: pf.feols(f"cost_of_debt_pct ~ {rhs} | {fixed_effects}", data=d, vcov=cluster)
models = {
    "(1) TalkWalkGap": fit("gap_lag"),                                               # without controls
    "(2) Talk and walk separately": fit("talk_rank_lag + walk_rank_lag"),            # without controls
    "(3) TalkWalkGap": fit(f"gap_lag + {controls}"),
    "(4) Talk and walk separately": fit(f"talk_rank_lag + walk_rank_lag + {controls}"),
    "(5) Talk × walk interaction": fit(f"talk_centred + walk_centred + talk_x_walk + {controls}"),
}

# the table as it would appear in the thesis: coefficient with stars, standard error below in brackets
labels = {
    "gap_lag": "TalkWalkGap, t−1", "talk_rank_lag": "Talk rank, t−1", "walk_rank_lag": "Walk rank, t−1",
    "talk_centred": "Talk rank (centred), t−1", "walk_centred": "Walk rank (centred), t−1",
    "talk_x_walk": "Talk rank × walk rank, t−1",
    "size_lag": "Firm size, t−1", "roa_lag": "Return on assets, t−1", "leverage_lag": "Leverage, t−1",
    "revenue_growth_lag": "Revenue growth, t−1", "interest_coverage_lag": "Interest coverage, t−1",
}
table = regression_table(models, labels)
table.to_csv(OUT / "table_6_main_results.csv", index=False)

# all coefficients in one long table
coefs = pd.concat([m.tidy().assign(model=name) for name, m in models.items()]).reset_index()
coefs.to_csv(OUT / "table_6_main_results_coefficients.csv", index=False)

pd.set_option("display.width", 250)
print(table.to_string(index=False))
print("Standard errors clustered by firm in brackets. *** p<0.01, ** p<0.05, * p<0.1")
print()
for name, m in models.items():
    print(name, "| N =", m._N, "| within R2 =", round(m._r2_within, 3))
    print(m.tidy().round(4).to_string(), "\n")
print("Saved results/table_6_main_results.csv and results/table_6_main_results_coefficients.csv")

# ---------------- variance inflation factors (collinearity check, added 8 Dec 2026) ----------------
# For the regressors of columns 3-5, with a constant. The fixed effects are left out, as is usual for this check.
# A VIF shows how much a coefficient's variance grows because the variable overlaps with the other regressors;
# values above 5 or 10 are the usual warning signs.
import statsmodels.api as sm
from statsmodels.stats.outliers_influence import variance_inflation_factor
ctrl = controls.split(" + ")
rows = []
for col, rhs in (("(3)", ["gap_lag"]), ("(4)", ["talk_rank_lag", "walk_rank_lag"]),
                 ("(5)", ["talk_centred", "walk_centred", "talk_x_walk"])):
    X = sm.add_constant(d[rhs + ctrl].dropna())
    for i, v in enumerate(X.columns):
        if v != "const":
            rows.append({"column": col, "variable": labels[v], "VIF": round(variance_inflation_factor(X.values, i), 2)})
vif = pd.DataFrame(rows)
vif.to_csv(OUT / "vif.csv", index=False)
print("\nVariance inflation factors (columns 3-5)"); print(vif.to_string(index=False))
print("Largest VIF:", vif.VIF.max(), "| saved results/vif.csv")

# ---------------- controls added one at a time (added 8 Dec 2026; reported in the text of Section 4.4) ----------------
# Column 4 (talk and walk entered separately) from no controls (= column 2) to all controls (= column 4), adding one
# control at a time, plus one model with all controls except firm size. Shows which control makes walk matter.
steps = {
    "no controls (column 2)": [],
    "size": ["size_lag"],
    "size, ROA": ["size_lag", "roa_lag"],
    "size, ROA, leverage": ["size_lag", "roa_lag", "leverage_lag"],
    "size, ROA, leverage, revenue growth": ["size_lag", "roa_lag", "leverage_lag", "revenue_growth_lag"],
    "all controls (column 4)": ctrl,
    "all controls except size": [c for c in ctrl if c != "size_lag"],
}
rows = []
for name, cs in steps.items():
    m = fit(" + ".join(["talk_rank_lag", "walk_rank_lag"] + cs))
    t = m.tidy()
    for v in ["talk_rank_lag", "walk_rank_lag"]:
        rows.append({"controls": name, "variable": labels[v], "coef": round(t.loc[v, "Estimate"], 3),
                     "se": round(t.loc[v, "Std. Error"], 3), "p": round(t.loc[v, "Pr(>|t|)"], 3), "N": m._N})
stepwise = pd.DataFrame(rows)
stepwise.to_csv(OUT / "controls_stepwise.csv", index=False)
print("\nTalk and walk ranks as controls are added (column 4 step by step)"); print(stepwise.to_string(index=False))
print("Saved results/controls_stepwise.csv")
