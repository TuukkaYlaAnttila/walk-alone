"""Step 3: firms that held earnings calls in fiscal years 2015-2024 but are not in today's firm list.

A list of currently listed firms misses firms that have since been delisted, taken over or merged (survivorship bias).
LSEG's screener finds hardly any firms delisted before 2025, so these firms are found through the earnings call data
instead (Section 3.1 of the thesis): every firm with a call in 2015-2024 (any country of domicile) whose LSEG firm ID
(PermID) is not in firm_list.csv. LSEG still holds their data and accepts the PermID directly. For each such firm the
script pulls the headquarters country, sector and Scope 1 data (as in step 02) and keeps firms headquartered in the
sample countries.

Outputs: emissions/extra_firms.csv (one row per firm: name, headquarters country, sector, ...)
         emissions/combined_scope1_extra.csv (Scope 1 data, same layout as combined_scope1.csv)
Needs:   LSEG Workspace, open and logged in; the earnings call metadata in earningscalls/
"""

import time
import lseg.data as ld
import pandas as pd
import os
from pathlib import Path

# This script lives in replication/ but reads and writes its data in the emissions/ folder,
# so it can be run from anywhere: python3 replication/03_delisted_firms_from_calls.py
os.chdir(Path(__file__).resolve().parents[1] / "emissions")

COUNTRIES = [
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR",
    "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL",
    "PL", "PT", "RO", "SK", "SI", "ES", "SE", "GB",
    "NO", "IS", "LI",
]
BATCH_SIZE = 200
YEARS = {"SDate": "0", "EDate": "-30", "Frq": "FY"}

# ---------------- firms with calls that are missing from today's list ----------------
calls = pd.read_parquet("../earningscalls/confcalls_200201_202604_metadata.parquet",
                        columns=["OrganizationPermId", "FiscalYear", "DomiciledInGeographyIso2", "Ric"])
# Any country of domicile: the call data have no headquarters country, and e.g. UK-headquartered firms
# incorporated in Jersey would otherwise be missed. Headquarters country from LSEG decides (below).
calls = calls[calls.FiscalYear.between(2015, 2024)]
today = set(pd.read_csv("firm_list.csv").permid.astype("Int64").astype(str))
missing = sorted(set(calls.OrganizationPermId.dropna()) - today)
print("firms with 2015-2024 calls not in firm_list.csv:", len(missing))


def get(universe, fields, params=None):
    """ld.get_data with three tries."""
    for attempt in range(3):
        try:
            return ld.get_data(universe=universe, fields=fields, parameters=params or {})
        except Exception as e:
            print(f"    attempt {attempt + 1} failed: {str(e)[:100]}")
            time.sleep(5)
    raise RuntimeError("Giving up after three tries.")


ld.open_session()

# ---------------- who are they? ----------------
info = []
for i in range(0, len(missing), BATCH_SIZE):
    df = get(missing[i:i + BATCH_SIZE], ["TR.CommonName", "TR.HQCountryCode", "TR.TRBCEconomicSector",
                                         "TR.TRBCIndustryGroup", "TR.ISIN"])
    df.columns = ["permid", "name", "hq_country", "sector", "industry_group", "isin"]
    info.append(df)
firms = pd.concat(info).replace("", pd.NA).dropna(subset=["name"]).drop_duplicates("permid")
print("found in LSEG:", len(firms))
firms = firms[firms.hq_country.isin(COUNTRIES)]
print("headquartered in our countries:", len(firms))

# ---------------- Scope 1 Combined, as in 02_scope1_emissions.py ----------------
parts = []
for i in range(0, len(firms), BATCH_SIZE):
    batch = firms.permid.tolist()[i:i + BATCH_SIZE]
    df = get(batch, ["TR.Scope1EstTotal", "TR.Scope1EstTotal.fperiod", "TR.Scope1EstTotal.date",
                     "TR.Scope1EstMethod"], YEARS)
    df.columns = ["permid", "combined_tco2e", "fiscal_year", "period_end", "combined_method"]
    parts.append(df)
ld.close_session()

s = pd.concat(parts).replace("", pd.NA).dropna(subset=["combined_tco2e"])
s["fiscal_year"] = pd.to_numeric(s.fiscal_year.str[2:], errors="coerce")
s = s.dropna(subset=["fiscal_year"]).astype({"fiscal_year": int})
s = s.drop_duplicates(["permid", "fiscal_year"])
s = s.merge(firms[["permid", "name", "hq_country"]], on="permid")
s["ric"] = pd.NA     # these firms are identified by PermID only
s = s[["permid", "ric", "name", "hq_country", "fiscal_year", "period_end", "combined_tco2e", "combined_method"]]

firms.to_csv("extra_firms.csv", index=False)
s.to_csv("combined_scope1_extra.csv", index=False)

rep = s[(s.combined_method == "Reported_value") & s.fiscal_year.between(2015, 2024)]
print(f"\nwith reported Scope 1 in 2015-2024: {rep.permid.nunique()} firms, {len(rep)} firm-years")
print("Saved extra_firms.csv and combined_scope1_extra.csv")
