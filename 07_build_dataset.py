"""Step 7: build the analysis dataset, one row per firm and fiscal year.

Main model (Section 3.9): cost of debt in year t ~ TalkWalkGap in year t-1 + controls in year t-1 + industry and year
fixed effects. Talk and walk are percentile ranks within TRBC economic sector and fiscal year, and TalkWalkGap is the
talk rank minus the walk rank. The script also builds the alternative measures of the robustness checks and the
delayed gap of the second analysis.

Inputs
  emissions/firm_list.csv, emissions/extra_firms.csv                  firms (current list and delisted firms)
  emissions/combined_scope1.csv, emissions/combined_scope1_extra.csv  Scope 1 (only "Reported_value" is kept)
  talk/env_claims/env_claims_*.parquet                                one row per sentence, with p_claim (step 04)
  financials/financials.csv                                           revenue, interest expense, debt, assets, ...
  sautner et al data/firmquarter_score_2024Q4_Version_2025_Jul_03.csv  climate change exposure of Sautner et al.
                                                                       (alternative talk measure), aligned with
                                                                       fiscal years via the call dates
  trucost/raw_trucost_environment.parquet, trucost_isin_link.csv,     S&P Global Trucost emissions (alternative walk
  trucost_companies.csv                                               measure), from step 14

Outputs
  analysis/analysis_dataset.csv           one row per firm-year; variables explained in the comments below
  analysis/analysis_dataset_followup.csv  second analysis: talk not followed by emission cuts (1-3 year windows)
  analysis/table_1_sample_selection.csv   how many firm-years remain after each step (Table 1)
"""

from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis"
steps = []          # (step description, firm-years, firms) for the sample-selection table


def note(label, df):
    steps.append({"step": label, "firm_years": len(df), "firms": df.permid.nunique()})
    print(f"{label}: {len(df):,} firm-years, {df.permid.nunique():,} firms")


def pid(s):
    """PermIDs come as text, whole numbers or decimals in different files; make them all the same text."""
    return pd.to_numeric(s, errors="coerce").astype("Int64").astype(str)


# ---------------- 1. Firms: headquarters country and industry, financial firms dropped ----------------
firms = pd.concat([
    pd.read_csv(ROOT / "emissions/firm_list.csv")[["permid", "name", "isin", "hq_country", "sector", "industry_group"]],
    pd.read_csv(ROOT / "emissions/extra_firms.csv")[["permid", "name", "isin", "hq_country", "sector", "industry_group"]],
])
firms["permid"] = pid(firms.permid)
firms = firms.drop_duplicates("permid")

# ---------------- 2. Walk: reported Scope 1, 2015-2024 ----------------
e = pd.concat([pd.read_csv(ROOT / "emissions/combined_scope1.csv"),
               pd.read_csv(ROOT / "emissions/combined_scope1_extra.csv")])
e = e[(e.combined_method == "Reported_value") & e.fiscal_year.between(2015, 2024)]
e["permid"] = pid(e.permid)
e = e[["permid", "fiscal_year", "combined_tco2e"]].rename(columns={"combined_tco2e": "scope1_tco2e"})
e = e.drop_duplicates(["permid", "fiscal_year"]).merge(firms, on="permid", how="left")
note("Reported Scope 1, 2015-2024 (all firms)", e)
e = e[e.sector != "Financials"]
note("... excluding financial firms", e)

# ---------------- 3. Talk: share of company speakers' sentences that are environmental claims ----------------
parts = []
for f in sorted((ROOT / "talk/env_claims").glob("env_claims_*.parquet")):
    s = pd.read_parquet(f, columns=["id", "permid", "fiscal_year", "p_claim"])
    parts.append(s)
s = pd.concat(parts)
s = s.drop_duplicates()            # safety: a call classified twice would count twice
s["permid"] = pid(s.permid)
talk = s.groupby(["permid", "fiscal_year"]).agg(
    calls=("id", "nunique"),
    sentences=("p_claim", "size"),
    claims_05=("p_claim", lambda p: (p > 0.5).sum()),
    claims_08=("p_claim", lambda p: (p > 0.8).sum()),
).reset_index()
talk["talk"] = talk.claims_05 / talk.sentences          # main measure (cut-off 0.5)
talk["talk_08"] = talk.claims_08 / talk.sentences       # robustness (stricter cut-off 0.8)

d = e.merge(talk, on=["permid", "fiscal_year"], how="left")
note("... with at least one earnings call in the same fiscal year", d[d.calls.notna()])

# ---------------- 4. Financial data and the variables built from it ----------------
# All ratios and growth rates are computed in the firm's reporting currency, so no exchange rate enters them.
# Euro values are used only where amounts are compared across firms: firm size and emissions intensity.
fin = pd.read_csv(ROOT / "financials/financials.csv")
fin["permid"] = pid(fin.permid)
fin = fin.sort_values(["permid", "fiscal_year"])
prev = fin.groupby("permid").shift(1)                          # the firm's previous row
# previous row is really last year, and in the same reporting currency (a change of currency breaks comparisons)
consecutive = ((fin.fiscal_year - prev.fiscal_year) == 1) & (fin.currency == prev.currency)

# cost of debt: interest expense divided by the average of start- and end-of-year total debt
avg_debt = (fin.total_debt + prev.total_debt) / 2
fin["cost_of_debt"] = np.where(consecutive & (avg_debt > 0) & (fin.interest_expense >= 0),
                               fin.interest_expense / avg_debt, np.nan)
# controls
fin["size"] = np.log(fin.total_assets_eur.where(fin.total_assets_eur > 0))          # euros: compared across firms
fin["roa"] = fin.net_income / fin.total_assets.where(fin.total_assets > 0)
fin["leverage"] = fin.total_debt / fin.total_assets.where(fin.total_assets > 0)
fin["revenue_growth"] = np.where(consecutive & (prev.revenue > 0), fin.revenue / prev.revenue - 1, np.nan)
fin["interest_coverage"] = fin.ebit / fin.interest_expense.where(fin.interest_expense > 0)
fin = fin[["permid", "fiscal_year", "revenue_eur", "cost_of_debt", "size", "roa", "leverage",
           "revenue_growth", "interest_coverage"]]

d = d.merge(fin, on=["permid", "fiscal_year"], how="left")

# walk: Scope 1 intensity = tonnes per million euros of revenue (lower = better walk)
d["intensity"] = d.scope1_tco2e / (d.revenue_eur.where(d.revenue_eur > 0) / 1e6)

# ---------------- 5. Ranks within industry (TRBC economic sector) and year, and the gap ----------------
# Ranks are computed among firm-years that have both talk and walk, so every firm is compared with the
# same peers on both. Percentile ranks run from 0 (lowest) to 1 (highest).
g = d[d.talk.notna() & d.intensity.notna()].copy()
note("... with both talk and walk", g)
# a rank among very few firms means little: keep sector-years with at least 5 firms
# (drops only LSEG's tiny "Academic & Educational Services" sector, 1-2 firms per year)
g = g[g.groupby(["sector", "fiscal_year"]).permid.transform("size") >= 5]
note("... in sector-years with at least 5 firms (gap can be computed)", g)


def pct_rank(x):
    return x.rank(pct=True)


def zscore(x):
    return (x - x.mean()) / x.std()


by_ind = g.groupby(["sector", "fiscal_year"])
by_year = g.groupby("fiscal_year")
g["talk_rank"] = by_ind.talk.transform(pct_rank)
g["walk_rank"] = by_ind.intensity.transform(lambda x: pct_rank(-x))   # low emissions = high walk rank
g["gap"] = g.talk_rank - g.walk_rank                                   # main variable of interest
# robustness versions
g["gap_z"] = by_ind.talk.transform(zscore) - by_ind.intensity.transform(lambda x: zscore(-x))
g["gap_year"] = by_year.talk.transform(pct_rank) - by_year.intensity.transform(lambda x: pct_rank(-x))
g["talk_rank_08"] = by_ind.talk_08.transform(pct_rank)
# the talk and walk parts of the z-score and year-rank gaps, for Table 8 (talk and walk entered separately)
g["talk_z"] = by_ind.talk.transform(zscore)
g["walk_z"] = by_ind.intensity.transform(lambda x: zscore(-x))
g["talk_rank_year"] = by_year.talk.transform(pct_rank)
g["walk_rank_year"] = by_year.intensity.transform(lambda x: pct_rank(-x))
g["gap_08"] = g.talk_rank_08 - g.walk_rank
g["peers_in_cell"] = by_ind.talk.transform("size")                     # firms in the sector-year

# alternative talk (robustness): Sautner et al. climate change exposure, aligned with our fiscal years.
# Their quarterly scores refer to CALENDAR quarters of the call date, and their yearly score averages calendar
# quarters (checked 5 Nov 2026), whereas our talk year is the fiscal year a call reports on. So each of their
# quarterly scores is assigned to the fiscal year of our call held by the same firm in that calendar quarter,
# and averaged by fiscal year. Quarters without such a call are left out.
sq = pd.read_csv(ROOT / "sautner et al data/firmquarter_score_2024Q4_Version_2025_Jul_03.csv",
                 usecols=["isin", "year", "quarter", "cc_expo_ew"]).drop_duplicates(["isin", "year", "quarter"])
calls = pd.read_parquet(ROOT / "earningscalls/confcalls_200201_202604_metadata.parquet",
                        columns=["id", "OrganizationPermId", "EventDate", "FiscalYear"]).drop_duplicates("id")
calls = calls.rename(columns={"OrganizationPermId": "permid", "FiscalYear": "fiscal_year"})
calls = calls.dropna(subset=["fiscal_year"])                       # a few calls have no fiscal year
calls["year"], calls["quarter"] = calls.EventDate.dt.year, calls.EventDate.dt.quarter
calls = calls.merge(firms[["permid", "isin"]].dropna(), on="permid")
quarter_fy = (calls.groupby(["isin", "year", "quarter"]).fiscal_year
              .agg(lambda x: x.mode().iloc[0]).reset_index())           # usual case: one call per quarter
sa = (sq.merge(quarter_fy, on=["isin", "year", "quarter"])
      .groupby(["isin", "fiscal_year"]).cc_expo_ew.mean().reset_index()
      .rename(columns={"cc_expo_ew": "sautner_expo"}))
sa["fiscal_year"] = sa.fiscal_year.astype(int)
g = g.merge(sa, on=["isin", "fiscal_year"], how="left")
has_sa = g.sautner_expo.notna()
g.loc[has_sa, "talk_rank_sautner"] = g[has_sa].groupby(["sector", "fiscal_year"]).sautner_expo.transform(pct_rank)
g["gap_sautner"] = g.talk_rank_sautner - g.walk_rank

# alternative walk (robustness): Scope 1 emissions from S&P Global Trucost instead of LSEG, for the same firm-years.
# Selection rule as in Section 3.3; data downloaded from WRDS by step 14 (9 Nov 2026):
#   1. Trucost's as-reported Scope 1 figure, unless Trucost rejected it as not covering consolidated operations;
#   2. otherwise Trucost's main Scope 1 figure, if its PCAF data quality score is 2 and it is not extrapolated
#      from the previous year;
#   3. otherwise no value.
# Trucost sometimes holds two records for the same firm and year: if they agree within 1%, their mean is used,
# otherwise the firm-year gets no value. Intensity uses LSEG revenue in euros, as the main walk does.
# Talk and walk are ranked again among the firm-years ranked above that also have a Trucost value, so both ranks
# compare the firm with the same peers (at least 5 firms per sector-year).
TC = ROOT / "trucost"
tc = (pd.read_csv(TC / "trucost_isin_link.csv")[["permid", "companyid"]].dropna().drop_duplicates()
      .merge(pd.read_csv(TC / "trucost_companies.csv")[["institutionid", "companyid"]].dropna().drop_duplicates(),
             on="companyid")[["permid", "institutionid"]].drop_duplicates())
tc["permid"] = pid(tc.permid)
tc = tc.merge(pd.read_parquet(TC / "raw_trucost_environment.parquet",
                              columns=["institutionid", "fiscalyear", "di_376883", "di_377148_text", "di_319413",
                                       "di_387688", "di_319403_text"]), on="institutionid")
rejected = tc.di_377148_text.fillna("").str.startswith("Disclosure rejected")
tc["as_reported"] = tc.di_376883.where(~rejected)
tc["main_figure"] = tc.di_319413.where((tc.di_387688 == 2) & (tc.di_319403_text != "Extrapolated from prior year"))


def one_value(v):
    """one figure per firm-year: the mean if all records agree within 1%, otherwise none"""
    return v.mean() if v.max() <= v.min() * 1.01 else np.nan


key = ["permid", "fiscalyear"]
step1 = tc.dropna(subset=["as_reported"]).groupby(key).as_reported.agg(one_value)
step2 = tc.dropna(subset=["main_figure"]).groupby(key).main_figure.agg(one_value)
step2 = step2[~step2.index.isin(step1.index)]                   # step 2 only where step 1 has no figure
trucost = pd.concat([step1, step2]).rename("scope1_trucost").reset_index().rename(columns={"fiscalyear": "fiscal_year"})
print(f"Trucost: {trucost.scope1_trucost.notna().sum():,} firm-years with a value, "
      f"{trucost.scope1_trucost.isna().sum()} left out because two records disagree")
g = g.merge(trucost.dropna(), on=["permid", "fiscal_year"], how="left")
g["intensity_trucost"] = g.scope1_trucost / (g.revenue_eur.where(g.revenue_eur > 0) / 1e6)
h = g[g.intensity_trucost.notna()].copy()
h = h[h.groupby(["sector", "fiscal_year"]).permid.transform("size") >= 5]
by_tc = h.groupby(["sector", "fiscal_year"])
h["talk_rank_trucost"] = by_tc.talk.transform(pct_rank)
h["walk_rank_trucost"] = by_tc.intensity_trucost.transform(lambda x: pct_rank(-x))
h["gap_trucost"] = h.talk_rank_trucost - h.walk_rank_trucost
g = g.merge(h[["permid", "fiscal_year", "talk_rank_trucost", "walk_rank_trucost", "gap_trucost"]],
            on=["permid", "fiscal_year"], how="left")
print(f"Trucost walk: {g.gap_trucost.notna().sum():,} of {len(g):,} ranked firm-years")

# ---------------- 6. One-year lag: outcome in year t, explanatory variables from year t-1 ----------------
explanatory = ["talk", "talk_rank", "walk_rank", "intensity", "gap", "gap_z", "gap_year", "gap_08",
               "talk_z", "walk_z", "talk_rank_year", "walk_rank_year", "talk_rank_08", "talk_rank_sautner",
               "gap_sautner", "intensity_trucost", "talk_rank_trucost", "walk_rank_trucost", "gap_trucost",
               "size", "roa", "leverage", "revenue_growth", "interest_coverage"]
lagged = g[["permid", "fiscal_year"] + explanatory].copy()
lagged["fiscal_year"] = lagged.fiscal_year + 1                 # year t-1 values attached to year t
lagged = lagged.rename(columns={c: c + "_lag" for c in explanatory})

panel = lagged.merge(fin[["permid", "fiscal_year", "cost_of_debt"]], on=["permid", "fiscal_year"], how="left")
panel = panel.merge(firms[["permid", "name", "hq_country", "sector", "industry_group"]], on="permid", how="left")
note("Firm-years t with the gap from year t-1", panel)
panel = panel[panel.cost_of_debt.notna()]
note("... with cost of debt in year t", panel)
controls = ["size_lag", "roa_lag", "leverage_lag", "revenue_growth_lag", "interest_coverage_lag"]
panel = panel.dropna(subset=controls)
note("... with all controls in year t-1 (regression sample)", panel)

# ---------------- 7. Winsorize cost of debt and controls at the 1st and 99th percentiles ----------------
cutoffs = {}
for c in ["cost_of_debt"] + controls:
    lo, hi = panel[c].quantile([0.01, 0.99])
    cutoffs[c] = (lo, hi)
    panel[c + "_raw"] = panel[c]
    panel[c] = panel[c].clip(lo, hi)

panel = panel.sort_values(["permid", "fiscal_year"])
panel.to_csv(OUT / "analysis_dataset.csv", index=False)

# ---------------- 8. Second analysis: talk not followed by emission cuts (decided 5 Nov 2026) ----------------
# Question: is the cost of debt in year t higher for firms whose environmental claims some years earlier were
# not followed by emission cuts up to the year before? For a window of k = 1, 2 or 3 years:
#   talk rank   in year s = t-1-k   (ranked within sector and year, as in the main analysis)
#   walk change from year s to year t-1: change in log emissions intensity; ranked within sector and
#               end year t-1 so that the largest cut ranks highest
#   gap_follow  = talk rank (year s) - walk-change rank;  high = talked more than peers, cut less
# Everything is known by year t, so there is no look-ahead. Controls are from year t-1 as in the main
# analysis, and the main analysis' winsorizing cut-offs are applied, so variables mean the same in both.
ctl = fin[["permid", "fiscal_year", "size", "roa", "leverage", "revenue_growth", "interest_coverage"]]
ends = d[d.intensity > 0][["permid", "fiscal_year", "sector", "intensity"]]      # walk at the end year
starts = g[g.intensity > 0][["permid", "fiscal_year", "talk", "talk_rank", "intensity"]]
follow = []
for k in [1, 2, 3]:
    a = starts.rename(columns={"fiscal_year": "start_year", "intensity": "intensity_start"}).copy()
    a["fiscal_year"] = a.start_year + k                                          # end year = t-1
    a = a.merge(ends.rename(columns={"intensity": "intensity_end"}), on=["permid", "fiscal_year"])
    a["intensity_change"] = np.log(a.intensity_end) - np.log(a.intensity_start)
    a = a[a.groupby(["sector", "fiscal_year"]).permid.transform("size") >= 5]   # same minimum as above
    a["walk_change_rank"] = a.groupby(["sector", "fiscal_year"]).intensity_change.transform(lambda x: pct_rank(-x))
    a["gap_follow"] = a.talk_rank - a.walk_change_rank
    a["window"] = k
    # attach to the outcome year t = end year + 1
    a = a.rename(columns={"fiscal_year": "end_year"})
    a["fiscal_year"] = a.end_year + 1
    a = a.merge(fin[["permid", "fiscal_year", "cost_of_debt"]], on=["permid", "fiscal_year"])
    c = ctl.rename(columns={x: x + "_lag" for x in ctl.columns if x not in ("permid", "fiscal_year")}).copy()
    c["fiscal_year"] = c.fiscal_year + 1
    a = a.merge(c, on=["permid", "fiscal_year"]).dropna(subset=["cost_of_debt"] + controls)
    for col, (lo, hi) in cutoffs.items():
        a[col + "_raw"] = a[col]
        a[col] = a[col].clip(lo, hi)
    note(f"Follow-up analysis, {k}-year window (talk in t-{k + 1}, emission change to t-1)", a)
    follow.append(a)
follow = pd.concat(follow).merge(firms[["permid", "name", "hq_country"]], on="permid", how="left")
follow.to_csv(OUT / "analysis_dataset_followup.csv", index=False)
print(f"Saved analysis_dataset_followup.csv ({len(follow):,} rows: one per firm-year and window)")
pd.DataFrame(steps).to_csv(OUT / "table_1_sample_selection.csv", index=False)
print(f"\nSaved analysis_dataset.csv ({len(panel):,} rows) and table_1_sample_selection.csv")
print("Outcome years:", panel.fiscal_year.min(), "-", panel.fiscal_year.max())
print("Smallest sector-year peer group used for ranks:", int(g.peers_in_cell.min()))
