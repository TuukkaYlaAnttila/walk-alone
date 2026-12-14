"""Step 11b: two cross-sectional tests (Table 10 and appendix Table A1), specified before they were run.

Test 1: environmentally sensitive sectors (TRBC Energy, Utilities, Basic Materials) against the other sectors.
Test 2: stakeholder-oriented countries: STAKE score (Dhaliwal et al., 2012, Table 3) above the firm-year median against
  at or below it. Firms in countries without a score are left out of this test only.

Each test is ONE regression on the whole sample, with the group indicator (1 = the group, 0 = the comparison)
interacted with the variables of interest, in three models, following Table 6, columns 3-5:
  (1) TalkWalkGap, and TalkWalkGap x group
  (2) talk rank and walk rank (centred on 0.5), each also x group
  (3) as (2), plus talk x walk and talk x walk x group   <- the key test of each comparison (Section 3.11)
Rows without "x group" describe the comparison group; the "x group" rows show how much the group differs from it.
Test 2 also has the group's own term; in test 1 the sector fixed effects absorb it. Controls are not interacted and
ranks are not recomputed within groups. Otherwise as Table 6.

Input:   analysis/analysis_dataset.csv (step 07)
Outputs: results/table_10_cross_sectional_tests.csv (Table 10: models 1 and 2 of each test)
         results/table_A1_cross_sectional_all_models.csv (Table A1: all three models of both tests)
         results/table_10_A1_cross_sectional_coefficients.csv (every coefficient of every model)
         results/table_10_group_coefficients.csv (each group's own coefficients; Section 4.7)
Numbered 11b so that it runs before step 13.
"""

from pathlib import Path
import pandas as pd
import pyfixest as pf
from tables import regression_table

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
d = pd.read_csv(ROOT / "analysis/analysis_dataset.csv")
d["cost_of_debt_pct"] = d.cost_of_debt * 100
d["talk_c"] = d.talk_rank_lag - 0.5                 # centred ranks, as in Table 6, column 5
d["walk_c"] = d.walk_rank_lag - 0.5
d["talk_x_walk"] = d.talk_c * d.walk_c

controls = "size_lag + roa_lag + leverage_lag + revenue_growth_lag + interest_coverage_lag"
fixed_effects = "sector + fiscal_year"
cluster = {"CRV1": "permid"}

# the two groups, as fixed in the plan
SENSITIVE = ["Energy", "Utilities", "Basic Materials"]
STAKE = {"DK": 2.95, "SE": 2.90, "NO": 2.62, "FI": 1.89, "NL": 1.52, "BE": 1.29, "AT": 1.25, "FR": 1.12,
         "DE": 0.81, "GB": 0.47, "IT": -0.09, "PT": -0.29, "GR": -0.33, "ES": -0.42}
split1 = d.assign(group=d.sector.isin(SENSITIVE).astype(int))
split2 = d.assign(stake=d.hq_country.map(STAKE)).dropna(subset=["stake"])
median = split2.stake.median()
split2 = split2.assign(group=(split2.stake > median).astype(int))


def size(df, label):
    for value, name in [(1, "group"), (0, "comparison")]:
        part = df[df.group == value]
        print(f"  {label} {name}: {len(part):,} firm-years, {part.permid.nunique():,} firms")


print("Group sizes (the plan expects 1,477 / 255 and 5,297 / 1,046; 2,941 / 536 and 3,336 / 664):")
size(split1, "Split 1")
print(f"  Split 2 median STAKE score: {median}")
size(split2, "Split 2")
print(f"  Split 2 left out (no score): {d.hq_country.map(STAKE).isna().sum():,} firm-years")


def three_columns(data, own_term):
    """the three regressions of one split"""
    data = data.assign(gap_x_group=data.gap_lag * data.group, talk_x_group=data.talk_c * data.group,
                       walk_x_group=data.walk_c * data.group, talk_x_walk_x_group=data.talk_x_walk * data.group)
    grp = " + group" if own_term else ""
    fit = lambda rhs: pf.feols(f"cost_of_debt_pct ~ {rhs}{grp} + {controls} | {fixed_effects}", data=data, vcov=cluster)
    return {
        "(1) TalkWalkGap": fit("gap_lag + gap_x_group"),
        "(2) Talk and walk separately": fit("talk_c + walk_c + talk_x_group + walk_x_group"),
        "(3) Talk × walk interaction": fit("talk_c + walk_c + talk_x_walk + talk_x_group + walk_x_group + talk_x_walk_x_group"),
    }


panels = {"Split 1": three_columns(split1, own_term=False),     # sector fixed effects absorb the group's own term
          "Split 2": three_columns(split2, own_term=True)}

labels = {
    "gap_lag": "TalkWalkGap, t−1", "gap_x_group": "TalkWalkGap × group",
    "talk_c": "Talk rank (centred), t−1", "walk_c": "Walk rank (centred), t−1",
    "talk_x_walk": "Talk rank × walk rank, t−1",
    "talk_x_group": "Talk rank × group", "walk_x_group": "Walk rank × group",
    "talk_x_walk_x_group": "Talk rank × walk rank × group",
    "group": "Group",
    "size_lag": "Firm size, t−1", "roa_lag": "Return on assets, t−1", "leverage_lag": "Leverage, t−1",
    "revenue_growth_lag": "Revenue growth, t−1", "interest_coverage_lag": "Interest coverage, t−1",
}
pd.set_option("display.width", 250)
# appendix Table A1: both splits with all three columns (Split 1 in columns 1-3, Split 2 in columns 4-6)
columns = {f"({i}) {name[4:]}": m for i, (name, m) in
           enumerate(list(panels["Split 1"].items()) + list(panels["Split 2"].items()), start=1)}
table = regression_table(columns, labels)
table.to_csv(OUT / "table_A1_cross_sectional_all_models.csv", index=False)
print(table.to_string(index=False))
# Table 10: for each split, the gap model and the talk-and-walk model (models 1 and 2 of each split).
# The full models with the deciding term (talk x walk x group) are in appendix Table A1 and reported in the text.
main = {"(1) TalkWalkGap": panels["Split 1"]["(1) TalkWalkGap"],
        "(2) Talk and walk separately": panels["Split 1"]["(2) Talk and walk separately"],
        "(3) TalkWalkGap": panels["Split 2"]["(1) TalkWalkGap"],
        "(4) Talk and walk separately": panels["Split 2"]["(2) Talk and walk separately"]}
regression_table(main, labels).to_csv(OUT / "table_10_cross_sectional_tests.csv", index=False)
pd.concat([m.tidy().assign(split=p, model=n) for p, ms in panels.items() for n, m in ms.items()]).reset_index().to_csv(
    OUT / "table_10_A1_cross_sectional_coefficients.csv", index=False)
print("Standard errors clustered by firm in brackets. *** p<0.01, ** p<0.05, * p<0.1")

print("\nDeciding terms (talk x walk x group, column 3); the plan uses the 5% level:")
for panel, models in panels.items():
    t = models["(3) Talk × walk interaction"].tidy().loc["talk_x_walk_x_group"]
    print(f"  {panel}: {t['Estimate']:.3f} (SE {t['Std. Error']:.3f}, p = {t['Pr(>|t|)']:.3f})")
print("\nSaved results/table_10_cross_sectional_tests.csv, table_A1_cross_sectional_all_models.csv and table_10_A1_cross_sectional_coefficients.csv")

# ---------------- each group's own coefficient (added 8 Dec 2026; reported in the text of Section 4.7) ----------------
# The table shows the comparison group's coefficient and the difference ("x group"). The group's own coefficient is
# their sum; its standard error comes from the model's variance matrix (clustered by firm), and the p-value uses the
# same t distribution as pyfixest (degrees of freedom = number of firms - 1).
import numpy as np
from scipy import stats
rows = []
for panel, models in panels.items():
    for model_name, pairs in [("(1) TalkWalkGap", [("gap_lag", "gap_x_group")]),
                              ("(2) Talk and walk separately", [("talk_c", "talk_x_group"), ("walk_c", "walk_x_group")])]:
        m = models[model_name]
        names, b, V = list(m.coef().index), m.coef().values, m._vcov
        df_t = m._data.permid.nunique() - 1
        check = m.tidy().iloc[0]                                    # same method on one coefficient must match pyfixest
        p_check = 2 * stats.t.sf(abs(check["Estimate"] / check["Std. Error"]), df_t)
        assert abs(p_check - check["Pr(>|t|)"]) < 1e-6, "p-value method differs from pyfixest"
        for base, diff in pairs:
            w = np.zeros(len(names)); w[names.index(base)] = 1; w[names.index(diff)] = 1
            est, se = w @ b, np.sqrt(w @ V @ w)
            rows.append({"split": panel, "model": model_name, "variable": labels[base],
                         "comparison_group": round(b[names.index(base)], 3), "difference": round(b[names.index(diff)], 3),
                         "group_own": round(est, 3), "group_own_se": round(se, 3),
                         "group_own_p": round(2 * stats.t.sf(abs(est / se), df_t), 3)})
own = pd.DataFrame(rows)
own.to_csv(OUT / "table_10_group_coefficients.csv", index=False)
print("\nEach group's own coefficient (comparison group + difference)"); print(own.to_string(index=False))
print("Saved results/table_10_group_coefficients.csv")
