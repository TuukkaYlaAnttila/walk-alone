"""Step 8: descriptive statistics, correlations and sample composition of the regression sample.

Input:   analysis/analysis_dataset.csv (step 07)
Outputs: results/table_3_sample_composition.csv (Table 3: firm-years and firms by country of headquarters, TRBC
         economic sector and fiscal year), results/table_4_descriptives.csv (Table 4), results/table_5_correlations.csv
         (Table 5), results/cost_of_debt_by_year.csv (mean and median cost of debt by year; Section 4.2)

All variables are as they enter the regressions: cost of debt in year t, everything else in year t-1. Cost of debt and
the controls are winsorized at the 1st and 99th percentiles (in step 07).
"""

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
d = pd.read_csv(ROOT / "analysis/analysis_dataset.csv")

# readable units: shares and rates in percent
d["cost_of_debt_pct"] = d.cost_of_debt * 100
d["talk_pct"] = d.talk_lag * 100
d["roa_pct"] = d.roa_lag * 100
d["leverage_pct"] = d.leverage_lag * 100
d["revenue_growth_pct"] = d.revenue_growth_lag * 100

# (column in the data, label in the table), in the order of Table 2: dependent variable, variables of interest
# (talk and walk before the gap built from them), controls
variables = [
    ("cost_of_debt_pct", "Cost of debt (%), t"),
    ("talk_pct", "Talk (% of sentences), t−1"),
    ("intensity_lag", "Walk: Scope 1 intensity (t CO2e per € million revenue), t−1"),
    ("talk_rank_lag", "Talk rank, t−1"),
    ("walk_rank_lag", "Walk rank, t−1"),
    ("gap_lag", "TalkWalkGap, t−1"),
    ("size_lag", "Firm size (ln total assets), t−1"),
    ("roa_pct", "Return on assets (%), t−1"),
    ("leverage_pct", "Leverage (%), t−1"),
    ("revenue_growth_pct", "Revenue growth (%), t−1"),
    ("interest_coverage_lag", "Interest coverage (EBIT / interest expense), t−1"),
]
cols = [c for c, _ in variables]
labels = dict(variables)

# ---------------- Table 4: descriptive statistics ----------------
t3 = pd.DataFrame({
    "N": d[cols].count(),
    "Mean": d[cols].mean(),
    "SD": d[cols].std(),
    "Min": d[cols].min(),
    "P25": d[cols].quantile(0.25),
    "Median": d[cols].median(),
    "P75": d[cols].quantile(0.75),
    "Max": d[cols].max(),
}).rename(index=labels).round(3)
t3["N"] = t3["N"].astype(int)
t3.to_csv(OUT / "table_4_descriptives.csv")

# ---------------- Table 5: correlations (Pearson) among the regression variables ----------------
reg_cols = ["cost_of_debt_pct", "talk_rank_lag", "walk_rank_lag", "gap_lag", "size_lag",
            "roa_pct", "leverage_pct", "revenue_growth_pct", "interest_coverage_lag"]
t4 = d[reg_cols].corr().round(2)
t4.index = [labels[c] for c in reg_cols]
t4.columns = [f"({i})" for i in range(1, len(reg_cols) + 1)]
t4.index = [f"({i}) {n}" for i, n in enumerate(t4.index, 1)]
t4.to_csv(OUT / "table_5_correlations.csv")

# ---------------- sample composition: country of headquarters, sector, year (thesis Table 3) ----------------
COUNTRY = {"GB": "United Kingdom", "DE": "Germany", "FR": "France", "SE": "Sweden", "IT": "Italy", "NL": "Netherlands",
           "ES": "Spain", "FI": "Finland", "DK": "Denmark", "NO": "Norway", "IE": "Ireland", "BE": "Belgium",
           "AT": "Austria", "LU": "Luxembourg", "PL": "Poland", "PT": "Portugal", "GR": "Greece", "HU": "Hungary",
           "CY": "Cyprus", "CZ": "Czechia", "IS": "Iceland", "RO": "Romania", "MT": "Malta", "LT": "Lithuania",
           "SI": "Slovenia", "SK": "Slovakia", "HR": "Croatia", "BG": "Bulgaria", "EE": "Estonia", "LV": "Latvia",
           "LI": "Liechtenstein"}
d["country_name"] = d.hq_country.map(COUNTRY)
assert d.country_name.notna().all(), "a country code without a name"
d["year_talk_walk"] = d.fiscal_year - 1          # talk and walk are measured in t-1, the cost of debt in t
parts = []
for block, col, order in (("country", "country_name", "size"), ("sector", "sector", "size"),
                          ("year", "year_talk_walk", "name")):
    g = d.groupby(col).agg(firm_years=("permid", "size"), firms=("permid", "nunique")).reset_index()
    g = g.sort_values("firm_years", ascending=False) if order == "size" else g.sort_values(col)
    parts.append(g.rename(columns={col: "category"}).assign(block=block))
comp = pd.concat(parts)
comp["pct"] = (100 * comp.firm_years / len(d)).round(1)
comp[["block", "category", "firm_years", "firms", "pct"]].to_csv(OUT / "table_3_sample_composition.csv", index=False)

pd.set_option("display.width", 250)
print(f"Regression sample: {len(d):,} firm-years, {d.permid.nunique():,} firms, "
      f"outcome years {d.fiscal_year.min()}–{d.fiscal_year.max()}\n")
print("T3 Descriptive statistics"); print(t3.to_string(), "\n")
print("T4 Correlations"); print(t4.to_string())
print("\nSample composition"); print(comp.to_string(index=False))
print("\nSaved results/table_4_descriptives.csv, results/table_5_correlations.csv and results/table_3_sample_composition.csv")

# ---------------- cost of debt by year (added 10 Dec 2026; reported, not tabulated, in Section 4.2) ----------------
# Mean and median cost of debt (%, winsorized as in the regressions) per outcome year t, to show that the measure
# follows the general level of interest rates over time.
by_year = (d.groupby("fiscal_year").cost_of_debt.agg(["mean", "median", "size"])
           .rename(columns={"size": "firm_years"}).reset_index().rename(columns={"fiscal_year": "outcome_year"}))
by_year[["mean", "median"]] = (by_year[["mean", "median"]] * 100).round(2)
by_year.to_csv(OUT / "cost_of_debt_by_year.csv", index=False)
print("\nCost of debt by outcome year (%)"); print(by_year.to_string(index=False))
print("Saved results/cost_of_debt_by_year.csv")
