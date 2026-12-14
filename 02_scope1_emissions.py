"""Step 2: Scope 1 emissions for every firm in firm_list.csv (LSEG "Scope 1 Combined" data).

  TR.Scope1EstTotal   Scope 1 emissions, tonnes CO2 equivalent: the firm's reported value or an LSEG estimate
  TR.Scope1EstMethod  where the value comes from; "Reported_value" = a reported value that passed LSEG's screening
Source: LSEG GHG emissions estimation model methodology (July 2025; LSEG, 2025, in the thesis).

All values are kept here, estimates included; the thesis uses only "Reported_value" (filtered in step 07).
The raw downloads (raw_combined_value.csv, raw_combined_method.csv) are reused if present; delete them to download
fresh data.

Output: emissions/combined_scope1.csv (one row per firm and fiscal year)
Needs:  LSEG Workspace, open and logged in
"""

import os
import time
import lseg.data as ld
import pandas as pd
from pathlib import Path

# This script lives in replication/ but reads and writes its data in the emissions/ folder,
# so it can be run from anywhere: python3 replication/02_scope1_emissions.py
os.chdir(Path(__file__).resolve().parents[1] / "emissions")

BATCH_SIZE = 200

# Fiscal years counted back from each firm's latest one (same as 02_emissions.py)
YEARS = {"SDate": "0", "EDate": "-30", "Frq": "FY"}

firms = pd.read_csv("firm_list.csv")
rics = firms["ric"].tolist()


def pull(batch, field):
    """Get one field as a yearly series for a batch of firms. Tries three times."""
    fields = [field, f"{field}.fperiod", f"{field}.date"]
    for attempt in range(3):
        try:
            df = ld.get_data(universe=batch, fields=fields, parameters=YEARS)
            df.columns = ["ric", "value", "fiscal_year", "period_end"]
            df["value"] = df["value"].replace("", pd.NA)  # empty text = missing
            return df.dropna(subset=["value"])
        except Exception as e:
            print(f"    attempt {attempt + 1} failed: {str(e)[:100]}")
            time.sleep(5)
    raise RuntimeError("Giving up on this batch after three tries.")


if os.path.exists("raw_combined_value.csv") and os.path.exists("raw_combined_method.csv"):
    print("Reusing raw files from the earlier download.")
    value = pd.read_csv("raw_combined_value.csv")
    method = pd.read_csv("raw_combined_method.csv")
else:
    ld.open_session()
    value_parts, method_parts = [], []
    for start in range(0, len(rics), BATCH_SIZE):
        batch = rics[start:start + BATCH_SIZE]
        print(f"Firms {start + 1}-{start + len(batch)} of {len(rics)}")
        value_parts.append(pull(batch, "TR.Scope1EstTotal"))
        method_parts.append(pull(batch, "TR.Scope1EstMethod"))
    ld.close_session()

    value = pd.concat(value_parts).rename(columns={"value": "combined_tco2e"})
    method = pd.concat(method_parts).rename(columns={"value": "combined_method"})

    # Save the raw downloads first, so nothing is lost if a later step fails
    value.to_csv("raw_combined_value.csv", index=False)
    method.to_csv("raw_combined_method.csv", index=False)

# Turn "FY2015" into the number 2015; drop rows without a label
for name, df in (("value", value), ("method", method)):
    df["fiscal_year"] = pd.to_numeric(df["fiscal_year"].str[2:], errors="coerce")
    print(f"{name}: {df['fiscal_year'].isna().sum()} of {len(df)} rows have no fiscal year label")
value = value.dropna(subset=["fiscal_year"]).astype({"fiscal_year": int})
method = method.dropna(subset=["fiscal_year"]).astype({"fiscal_year": int})

# LSEG sometimes sends the same firm-year twice; keep one copy
value = value.drop_duplicates(["ric", "fiscal_year"])
method = method.drop_duplicates(["ric", "fiscal_year"])

# Put value and method together: one row per firm and fiscal year
combined = value.merge(method[["ric", "fiscal_year", "combined_method"]],
                       on=["ric", "fiscal_year"], how="left")
combined = combined.merge(firms[["ric", "permid", "name", "hq_country"]], on="ric")
combined = combined[["permid", "ric", "name", "hq_country", "fiscal_year",
                     "period_end", "combined_tco2e", "combined_method"]]
combined = combined.sort_values(["permid", "fiscal_year"])

combined.to_csv("combined_scope1.csv", index=False)
print(f"\nSaved combined_scope1.csv: {len(combined)} firm-years, "
      f"{combined['permid'].nunique()} firms")
