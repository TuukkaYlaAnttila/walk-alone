"""Step 12: Figures 2-4, and the numbers behind them in one Excel file.

  Figure 2  environmental claims over time (2015-2024): share of company speakers' sentences that are claims, and
            share of firm-years with at least one claim; non-financial firm-years with reported Scope 1 emissions and
            an earnings call
  Figure 3  talk and walk by sector: mean talk share and median Scope 1 intensity per TRBC economic sector, year t-1,
            regression sample
  Figure 4  size of the associations: difference in the cost of debt compared with a firm at the sample mean, across
            the observed range (1st-99th percentile) of TalkWalkGap (Table 6, column 3) and of the walk rank (Table 6,
            column 4), with 95% confidence bands
(In the code comments below, the three figures are called F1-F3.)

Inputs:  talk/env_claims/*.parquet, emissions and firm files, analysis/analysis_dataset.csv
Outputs: results/figures/figure_2_claims_over_time, figure_3_talk_and_walk_by_sector, figure_4_size_of_association
         (.png at 300 dpi and .pdf), results/figures/figure_data.xlsx
Colours: two categorical slots of a colour-blind-checked palette (blue #2a78d6, orange #eb6834).
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import pyfixest as pf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/figures"
OUT.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


def pid(s):
    return pd.to_numeric(s, errors="coerce").astype("Int64").astype(str)


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


sheets = {}

# ---------------- sample firm-years (non-financial, reported Scope 1, 2015-2024) ----------------
firms = pd.concat([pd.read_csv(ROOT / "emissions/firm_list.csv")[["permid", "sector"]],
                   pd.read_csv(ROOT / "emissions/extra_firms.csv")[["permid", "sector"]]])
firms["permid"] = pid(firms.permid)
firms = firms.drop_duplicates("permid")
e = pd.concat([pd.read_csv(ROOT / "emissions/combined_scope1.csv"),
               pd.read_csv(ROOT / "emissions/combined_scope1_extra.csv")])
e = e[(e.combined_method == "Reported_value") & e.fiscal_year.between(2015, 2024)]
e["permid"] = pid(e.permid)
e = e[["permid", "fiscal_year"]].drop_duplicates().merge(firms, on="permid")
e = e[e.sector != "Financials"]

# ---------------- F1: claims over time ----------------
s = pd.concat([pd.read_parquet(f, columns=["id", "permid", "fiscal_year", "p_claim"])
               for f in sorted((ROOT / "talk/env_claims").glob("env_claims_*.parquet"))]).drop_duplicates()
s["permid"] = pid(s.permid)
s = s.merge(e[["permid", "fiscal_year"]], on=["permid", "fiscal_year"])
fy = s.groupby(["permid", "fiscal_year"]).agg(sentences=("p_claim", "size"),
                                               claims=("p_claim", lambda p: (p > 0.5).sum())).reset_index()
f1 = fy.groupby("fiscal_year").agg(firm_years=("permid", "size"), sentences=("sentences", "sum"),
                                   claims=("claims", "sum"),
                                   firm_years_with_claim=("claims", lambda c: (c > 0).sum())).reset_index()
f1["claims_pct_of_sentences"] = f1.claims / f1.sentences * 100
f1["firm_years_with_claim_pct"] = f1.firm_years_with_claim / f1.firm_years * 100
sheets["Figure 2 claims over time"] = f1

fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.8))
for ax, col, title, unit in [
        (axes[0], "claims_pct_of_sentences", "(a) Environmental claims, % of sentences", "%"),
        (axes[1], "firm_years_with_claim_pct", "(b) Firm-years with at least one claim, %", "%")]:
    ax.plot(f1.fiscal_year, f1[col], color=BLUE, linewidth=2, marker="o", markersize=4)
    ax.set_title(title)
    ax.set_ylim(0, f1[col].max() * 1.15)
    ax.set_xticks(f1.fiscal_year)
    ax.set_xticklabels([str(y)[2:] if y not in (2015, 2024) else str(y) for y in f1.fiscal_year])
    for y in (2015, 2021, 2024):                         # label start, peak and end only
        v = f1.loc[f1.fiscal_year == y, col].iloc[0]
        ax.annotate(f"{v:.2f}" if col.startswith("claims") else f"{v:.0f}", (y, v),
                    textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8, color=INK)
    ax.set_xlabel("Fiscal year")
fig.tight_layout()
save(fig, "figure_2_claims_over_time")

# ---------------- F2 and F3 need the ranked firm-years: rebuild them from the dataset's lagged values ----------------
d = pd.read_csv(ROOT / "analysis/analysis_dataset.csv")

# F2: by industry (one row per firm-year t-1 in the regression sample)
f2 = d.groupby("sector").agg(firm_years=("permid", "size"),
                             talk_mean_pct=("talk_lag", lambda x: x.mean() * 100),
                             intensity_median=("intensity_lag", "median")).reset_index()
f2 = f2.sort_values("intensity_median")
sheets["Figure 3 by sector"] = f2

fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
y = np.arange(len(f2))
axes[0].barh(y, f2.talk_mean_pct, color=BLUE, height=0.6)
axes[0].set_title("(a) Talk: claims, % of sentences")
axes[1].barh(y, f2.intensity_median, color=ORANGE, height=0.6)
axes[1].set_xscale("log")
axes[1].set_title("(b) Walk: Scope 1 intensity")
axes[0].set_xlabel("Mean")
axes[1].set_xlabel("Median, t CO2e per € m revenue, log scale")
axes[1].xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
axes[0].set_yticks(y)
axes[0].set_yticklabels(f2.sector)
for ax, col, fmt in [(axes[0], "talk_mean_pct", "{:.2f}"), (axes[1], "intensity_median", "{:,.0f}")]:
    for yi, v in zip(y, f2[col]):
        ax.annotate(fmt.format(v), (v, yi), textcoords="offset points", xytext=(3, 0), va="center",
                    fontsize=7.5, color=INK)
    ax.grid(axis="y", visible=False)
axes[0].set_xlim(0, f2.talk_mean_pct.max() * 1.25)
axes[1].set_xlim(f2.intensity_median.min() / 1.5, f2.intensity_median.max() * 4)
fig.tight_layout()
save(fig, "figure_3_talk_and_walk_by_sector")

# ---------------- F3: size of the effect ----------------
d["cost_of_debt_pct"] = d.cost_of_debt * 100
controls = "size_lag + roa_lag + leverage_lag + revenue_growth_lag + interest_coverage_lag"
m1 = pf.feols(f"cost_of_debt_pct ~ gap_lag + {controls} | sector + fiscal_year", data=d, vcov={"CRV1": "permid"})
m2 = pf.feols(f"cost_of_debt_pct ~ talk_rank_lag + walk_rank_lag + {controls} | sector + fiscal_year",
              data=d, vcov={"CRV1": "permid"})
rows = []
for label, m, var in [("TalkWalkGap", m1, "gap_lag"), ("Walk rank", m2, "walk_rank_lag")]:
    b, se = m.tidy().loc[var, ["Estimate", "Std. Error"]]
    lo, hi = d[var].quantile([0.01, 0.99])
    grid = np.linspace(lo, hi, 41)
    diff = grid - d[var].mean()          # distance from the average firm
    effect = b * diff                    # percentage points compared with the average firm
    rows.append(pd.DataFrame({"variable": label, "value": grid, "difference_pp": effect,
                              "ci95_low": effect - 1.96 * se * np.abs(diff),
                              "ci95_high": effect + 1.96 * se * np.abs(diff)}))
f4 = pd.concat(rows)
sheets["Figure 4 size of association"] = f4

fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9), sharey=True)
for ax, (label, g), xlabel in zip(axes, f4.groupby("variable", sort=False),
                                  ["TalkWalkGap, t−1 (1st to 99th percentile)",
                                   "Walk rank, t−1 (1st to 99th percentile)"]):
    ax.fill_between(g.value, g.ci95_low, g.ci95_high, color=BLUE, alpha=0.15, linewidth=0)
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.plot(g.value, g.difference_pp, color=BLUE, linewidth=2)
    ax.set_title(f"({'a' if label == 'TalkWalkGap' else 'b'}) {label}")
    ax.set_xlabel(xlabel)
    for x in (g.value.iloc[0], g.value.iloc[-1]):
        v = g.loc[g.value == x, "difference_pp"].iloc[0]
        ax.annotate(f"{v:+.2f}", (x, v), textcoords="offset points", xytext=(0, 7), ha="center",
                    fontsize=8, color=INK)
axes[0].set_ylabel("Cost of debt vs. average firm\n(percentage points)")
fig.tight_layout()
save(fig, "figure_4_size_of_association")

# ---------------- the numbers behind the figures ----------------
with pd.ExcelWriter(OUT / "figure_data.xlsx") as w:
    pd.DataFrame({"sheet": list(sheets), "content": [
        "Figure 2: per fiscal year, sentences, claims, share of sentences that are claims, firm-years with a claim",
        "Figure 3: per sector, mean talk share (%) and median Scope 1 intensity (t CO2e per € million revenue), year t-1",
        "Figure 4: difference in cost of debt vs. an otherwise average firm (pp) along the 1st-99th percentile range, 95% band",
    ]}).to_excel(w, sheet_name="README", index=False)
    for name, df in sheets.items():
        df.round(4).to_excel(w, sheet_name=name[:31], index=False)

print(f1.round(3).to_string(index=False), "\n")
print(f2.round(3).to_string(index=False), "\n")
print("Saved figure_2 to figure_4 (.png, .pdf) and figure_data.xlsx in results/figures/")
