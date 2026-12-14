"""Step 6: how much does LSEG's screening change firm-reported Scope 1 emissions? (Sections 3.12 and 6.3)

  A. TR.CO2DirectScope1: the firm-reported value, unscreened. Years where LSEG's flag for total emissions
     (TR.CO2EstimationMethod) says "Energy" or "Median" are dropped, because the firm reported no emissions that year.
  B. TR.Scope1EstTotal with its label TR.Scope1EstMethod: the screened field used in the thesis.
For every firm-year with a firm-reported value in A, the script counts the label that B gives it, and compares the
accepted values with the firm's own figure. Fiscal years 2015-2024, current and delisted firms.

The raw download (raw_unscreened_full.csv) is reused if present; step 11c reads it too.
Outputs: emissions/screening_full_sample.csv (one row per label, all firms and non-financial firms)
         emissions/screening_accepted_values.csv (accepted values against the firm's own figure)
Needs:   LSEG Workspace, open and logged in
"""

import os
import time
import lseg.data as ld
import pandas as pd
from pathlib import Path

# This script lives in replication/ but reads and writes its data in the emissions/ folder,
# so it can be run from anywhere: python3 replication/06_lseg_screening_check.py
os.chdir(Path(__file__).resolve().parents[1] / "emissions")

YEARS = {"SDate": "0", "EDate": "-30", "Frq": "FY"}
BATCH_SIZE = 200

# B: the screened field, all labels
b = pd.concat([pd.read_csv("combined_scope1.csv"), pd.read_csv("combined_scope1_extra.csv")])
b["permid"] = b.permid.astype("int64").astype(str)
firms = sorted(b.permid.unique())
print("firms with any screened Scope 1 data:", len(firms))


def pull(batch, field):
    """One field as a yearly series for a batch of firms. Tries three times."""
    for attempt in range(3):
        try:
            df = ld.get_data(universe=batch, fields=[field, f"{field}.fperiod"], parameters=YEARS)
            df.columns = ["permid", "value", "fiscal_year"]
            df["value"] = df["value"].replace("", pd.NA)
            df["field"] = field
            return df.dropna(subset=["value"])
        except Exception as err:
            print(f"    attempt {attempt + 1} failed: {str(err)[:100]}")
            time.sleep(5)
    raise RuntimeError("Giving up on this batch after three tries.")


if os.path.exists("raw_unscreened_full.csv"):
    raw = pd.read_csv("raw_unscreened_full.csv", dtype={"permid": str})
else:
    ld.open_session()
    parts = []
    for start in range(0, len(firms), BATCH_SIZE):
        batch = firms[start:start + BATCH_SIZE]
        print(f"Firms {start + 1}-{start + len(batch)} of {len(firms)}", flush=True)
        parts += [pull(batch, "TR.CO2DirectScope1"), pull(batch, "TR.CO2EstimationMethod")]
    ld.close_session()
    raw = pd.concat(parts)
    raw.to_csv("raw_unscreened_full.csv", index=False)

raw["fiscal_year"] = pd.to_numeric(raw.fiscal_year.astype(str).str[2:], errors="coerce")
raw = raw.dropna(subset=["fiscal_year"]).astype({"fiscal_year": int})
raw = raw.drop_duplicates(["permid", "field", "fiscal_year"])
a = raw.pivot(index=["permid", "fiscal_year"], columns="field", values="value").reset_index()
a = a.rename(columns={"TR.CO2DirectScope1": "reported", "TR.CO2EstimationMethod": "total_method"})
a = a[a.reported.notna() & a.fiscal_year.between(2015, 2024)]
a = a[~a.total_method.isin(["Energy", "Median"])]          # firm reported no emissions that year

# what does the screened field do with each firm-reported value?
both = a.merge(b[["permid", "fiscal_year", "combined_method"]], on=["permid", "fiscal_year"], how="left")
both["label"] = both.combined_method.fillna("(missing in screened field)")

# sector, to show non-financial firms separately
sect = pd.concat([pd.read_csv("firm_list.csv")[["permid", "sector"]],
                  pd.read_csv("extra_firms.csv")[["permid", "sector"]]])
sect["permid"] = sect.permid.astype("int64").astype(str)
both = both.merge(sect.drop_duplicates("permid"), on="permid", how="left")

rows = []
for name, d in [("all firms", both), ("non-financial firms", both[both.sector != "Financials"])]:
    counts = d.label.value_counts()
    share = (counts / counts.sum() * 100).round(1)
    firms_hit = d.assign(changed=d.label != "Reported_value").groupby("permid").changed.any()
    print(f"\n{name}: {len(d)} firm-reported values, {d.permid.nunique()} firms")
    print(pd.DataFrame({"firm-years": counts, "%": share}).to_string())
    print(f"firms with at least one year not accepted as reported: {firms_hit.mean() * 100:.1f}%")
    rows += [{"group": name, "label": k, "firm_years": v, "share_pct": share[k]} for k, v in counts.items()]
    rows.append({"group": name, "label": "firms with >=1 year changed (%)",
                 "firm_years": int(firms_hit.sum()), "share_pct": round(firms_hit.mean() * 100, 1)})

pd.DataFrame(rows).to_csv("screening_full_sample.csv", index=False)
print("\nSaved screening_full_sample.csv")

# ---------------- accepted values against the firm's own figure (added 8 Dec 2026; reported in Section 3.9) ----------------
# For the firm-years that LSEG accepts as "Reported_value" (the walk data of the thesis), compare LSEG's screened value
# with the firm-reported, unscreened figure of the same year: how often are they the same?
val = b[["permid", "fiscal_year", "combined_tco2e"]].drop_duplicates(["permid", "fiscal_year"])
acc = both[both.label == "Reported_value"].merge(val, on=["permid", "fiscal_year"], how="left")
acc["reported"] = pd.to_numeric(acc.reported, errors="coerce")
acc["gap"] = (acc.combined_tco2e - acc.reported).abs() / acc.reported.abs()
rows = []
for name, d in [("all firms", acc), ("non-financial firms", acc[acc.sector != "Financials"])]:
    d = d.dropna(subset=["gap"])
    rows.append({"group": name, "accepted_values": len(d),
                 "identical_pct": round(100 * (d.gap < 1e-4).mean(), 1),      # same up to rounding
                 "within_1pct_pct": round(100 * (d.gap <= 0.01).mean(), 1),
                 "differ_over_10pct_pct": round(100 * (d.gap > 0.10).mean(), 1)})
cmp = pd.DataFrame(rows)
cmp.to_csv("screening_accepted_values.csv", index=False)
print("\nAccepted values against the firm's own figure"); print(cmp.to_string(index=False))
print("Saved screening_accepted_values.csv")
