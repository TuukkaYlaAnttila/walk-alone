"""Step 5: yearly financial data for every firm with a reported Scope 1 value in 2015-2024 (current and delisted
firms, identified by PermID).

Fields, in the reporting currency and in euros:
  TR.TotalRevenue      revenue            -> emissions intensity, revenue growth
  TR.InterestExpense   interest expense   -> cost of debt, interest coverage
  TR.TotalDebt         total debt         -> cost of debt, leverage
  TR.TotalAssets       total assets       -> firm size, leverage, return on assets
  TR.NetIncome         net income         -> return on assets
  TR.EBIT              EBIT               -> interest coverage
Years: the latest 13 fiscal years of each firm, so that 2015 has the previous year for average debt and lags.

The raw downloads (raw_financials_local.csv in the reporting currency, raw_financials.csv in euros) are reused if
present; delete them to download fresh data.

Output: financials/financials.csv (one row per firm and fiscal year: all fields in the reporting currency with the
        currency code, plus revenue_eur and total_assets_eur)
Needs:  LSEG Workspace, open and logged in
"""

import os
import time
import lseg.data as ld
import pandas as pd
from pathlib import Path

# This script lives in replication/ but reads and writes its data in the financials/ folder,
# so it can be run from anywhere: python3 replication/05_financials.py
os.chdir(Path(__file__).resolve().parents[1] / "financials")

FIELDS = {
    "TR.TotalRevenue": "revenue",
    "TR.InterestExpense": "interest_expense",
    "TR.TotalDebt": "total_debt",
    "TR.TotalAssets": "total_assets",
    "TR.NetIncome": "net_income",
    "TR.EBIT": "ebit",
}
# Two downloads (decided 5 Nov 2026):
#  - in each firm's REPORTING currency: used for all ratios and growth rates (cost of debt, ROA, leverage,
#    revenue growth, interest coverage), so that no exchange rate enters them. LSEG's euro conversion uses one rate
#    per firm-year (the fiscal year-end rate), so ratios that combine two years (growth, average debt) would mix
#    two years' exchange rates for non-euro reporters.
#  - in EUROS: used only where amounts are compared across firms (firm size, emissions per euro of revenue).
YEARS_LOCAL = {"SDate": "0", "EDate": "-12", "Frq": "FY"}
YEARS_EUR = {"SDate": "0", "EDate": "-12", "Frq": "FY", "Curn": "EUR"}
BATCH_SIZE = 200

# ---------------- firms in the emissions sample ----------------
e = pd.concat([pd.read_csv("../emissions/combined_scope1.csv"),
               pd.read_csv("../emissions/combined_scope1_extra.csv")])
e = e[(e.combined_method == "Reported_value") & e.fiscal_year.between(2015, 2024)]
firms = sorted(e.permid.astype("int64").astype(str).unique())
print("firms:", len(firms))


def pull(batch, field, params, with_currency=False):
    """One field as a yearly series for a batch of firms (optionally with its currency). Tries three times."""
    fields = [field, f"{field}.fperiod"] + ([f"{field}.currency"] if with_currency else [])
    for attempt in range(3):
        try:
            df = ld.get_data(universe=batch, fields=fields, parameters=params)
            df.columns = ["permid", "value", "fiscal_year"] + (["currency"] if with_currency else [])
            df["value"] = pd.to_numeric(df["value"].replace("", pd.NA), errors="coerce")
            df["field"] = FIELDS[field]
            return df.dropna(subset=["value"])
        except Exception as err:
            print(f"    attempt {attempt + 1} failed: {str(err)[:100]}")
            time.sleep(5)
    raise RuntimeError("Giving up on this batch after three tries.")


def download(raw_file, params, with_currency):
    if os.path.exists(raw_file):
        print("Reusing", raw_file)
        return pd.read_csv(raw_file, dtype={"permid": str})
    ld.open_session()
    parts = []
    for start in range(0, len(firms), BATCH_SIZE):
        batch = firms[start:start + BATCH_SIZE]
        print(f"{raw_file}: firms {start + 1}-{start + len(batch)} of {len(firms)}", flush=True)
        for field in FIELDS:
            parts.append(pull(batch, field, params, with_currency))
    ld.close_session()
    raw = pd.concat(parts)
    raw.to_csv(raw_file, index=False)
    return raw


def tidy(raw):
    """'FY2015' -> 2015; LSEG sometimes repeats a firm-year, keep one"""
    raw["fiscal_year"] = pd.to_numeric(raw["fiscal_year"].astype(str).str[2:], errors="coerce")
    raw = raw.dropna(subset=["fiscal_year"]).astype({"fiscal_year": int})
    return raw.drop_duplicates(["permid", "field", "fiscal_year"])


local = tidy(download("raw_financials_local.csv", YEARS_LOCAL, with_currency=True))
eur = tidy(download("raw_financials.csv", YEARS_EUR, with_currency=False))

# one row per firm and fiscal year: all fields in the reporting currency, plus revenue and assets in euros
fin = local.pivot(index=["permid", "fiscal_year"], columns="field", values="value").reset_index()
currency = local[local.field == "revenue"][["permid", "fiscal_year", "currency"]]
fin = fin.merge(currency, on=["permid", "fiscal_year"], how="left")
e2 = eur[eur.field.isin(["revenue", "total_assets"])].pivot(index=["permid", "fiscal_year"], columns="field",
                                                             values="value").reset_index()
e2 = e2.rename(columns={"revenue": "revenue_eur", "total_assets": "total_assets_eur"})
fin = fin.merge(e2, on=["permid", "fiscal_year"], how="left")
fin = fin[["permid", "fiscal_year", "currency"] + list(FIELDS.values()) + ["revenue_eur", "total_assets_eur"]]
fin.to_csv("financials.csv", index=False)

print(f"\nSaved financials.csv: {len(fin)} firm-years, {fin.permid.nunique()} firms")
print("Reporting currencies (firm-years):", fin.currency.value_counts().head(8).to_dict())
print("Firm-years with a value, 2015-2024:")
print(fin[fin.fiscal_year.between(2015, 2024)][list(FIELDS.values()) + ["revenue_eur", "total_assets_eur"]]
      .notna().sum().to_string())
