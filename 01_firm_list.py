"""Step 1: the list of currently listed firms.

Active, publicly listed equities (primary listing only) headquartered in an EU-27 country, the UK, Norway, Iceland or
Liechtenstein, with values in euros. Funds, ETFs and similar products are dropped. Runs one country at a time, so the
number of firms per country can be seen.

Output: emissions/firm_list.csv (one row per firm)
Needs:  LSEG Workspace, open and logged in (LSEG Data Library for Python)
"""

import lseg.data as ld
import pandas as pd
import os
from pathlib import Path

# This script lives in replication/ but reads and writes its data in the emissions/ folder,
# so it can be run from anywhere: python3 replication/01_firm_list.py
os.chdir(Path(__file__).resolve().parents[1] / "emissions")

# ISO country codes: EU-27, the United Kingdom (GB), and the EEA countries Norway, Iceland, Liechtenstein
COUNTRIES = [
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR",
    "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL",
    "PL", "PT", "RO", "SK", "SI", "ES", "SE", "GB",
    "NO", "IS", "LI",   # EEA countries outside the EU (added 3 Nov 2026)
]

# What we want to know about each firm
FIELDS = [
    "TR.CommonName",            # firm name
    "TR.OrganizationID",        # PermID: LSEG's permanent firm identifier
    "TR.ISIN",                  # ISIN of the listed share
    "TR.HQCountryCode",         # headquarters country
    "TR.ExchangeCountryCode",   # country of the stock exchange
    "TR.ExchangeName",          # stock exchange
    "TR.TRBCEconomicSector",    # broad industry
    "TR.TRBCIndustryGroup",     # narrower industry
    "TR.InstrumentTypeCode",    # kind of security (ordinary share, ETF, ...)
]

# Security types that are investment products, not companies.
# Checked on 1 Oct 2026: these were the non-company types in the screen.
NOT_COMPANIES = [
    "ETFE", "ETFB", "ETFA", "ETFM", "ETFX", "ETFC", "ETFO",  # ETFs
    "CEF", "OPF",                                            # funds
    "ETV", "ETC", "NOTES", "PERPCAP",                        # traded products, debt
]


def screen_for(country):
    """Screener expression: active primary listings headquartered in one country."""
    return (
        "SCREEN(U(IN(Equity(active,public,primary))/*UNV:Public*/), "
        f'IN(TR.HQCountryCode,"{country}"), CURN=EUR)'
    )


ld.open_session()

pieces = []
for country in COUNTRIES:
    df = ld.get_data(universe=screen_for(country), fields=FIELDS)
    print(f"{country}: {len(df)} firms")
    pieces.append(df)

ld.close_session()

firms = pd.concat(pieces, ignore_index=True)

# Plain-language column names
firms.columns = [
    "ric", "name", "permid", "isin", "hq_country",
    "exchange_country", "exchange", "sector", "industry_group", "security_type",
]

# A firm with two ISINs comes back as a second, mostly empty row. Drop those.
# (LSEG sends the empty name as empty text, so treat that as missing too.)
firms["name"] = firms["name"].replace("", pd.NA)
firms = firms.dropna(subset=["name"])

# Drop funds and ETFs
is_company = ~firms["security_type"].isin(NOT_COMPANIES)
print(f"\nDropped {(~is_company).sum()} funds, ETFs and similar products")
firms = firms[is_company]

# Check: each firm should appear only once (one primary listing per firm)
duplicates = firms["permid"].duplicated(keep=False)
print(f"\nTotal: {len(firms)} rows, {firms['permid'].nunique()} distinct firms")
if duplicates.any():
    print(f"Warning: {duplicates.sum()} rows share a PermID with another row:")
    print(firms[duplicates].sort_values("permid").to_string())

firms.to_csv("firm_list.csv", index=False)
print("\nSaved firm_list.csv")
