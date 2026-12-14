"""Step 14: S&P Global Trucost emissions from WRDS, for the robustness check of the walk measure with a second data
source (Sections 3.3 and 3.10).

The download is broad: all Scope 1 and
Scope 2 items, for (a) every company worldwide with emissions based on company data (score below 4) or an "as reported"
figure, in any year, and (b) every year of every company matched to one of the sample firms' ISINs (also the modelled
years). Which value is used is decided in step 07 (Section 3.3):
  1. "Quantity: GHG Scope 1 As Reported" where available, unless Trucost rejected the disclosure because it does not
     cover the firm's consolidated operations;
  2. otherwise "Quantity: GHG Scope 1", if its "GHG Scope 1 Score" (PCAF data quality score) is 2 and "Source: GHG
     Scope 1" is not "Extrapolated from prior year".

Matching: the sample firms' ISINs -> Capital IQ company id (ciq.wrds_isin, all ISINs a company has had) -> Trucost
institution id (trucost_common.wrds_companies).

Before running: a WRDS account with access to Trucost. Put your WRDS username in trucost/wrds_username.txt and connect
once in your own terminal, saving the password in ~/.pgpass when the wrds package offers to (see README).
Raw downloads are reused if present; delete them to download fresh data.
Outputs (in trucost/): raw_trucost_environment.parquet, trucost_companies.csv, trucost_isin_link.csv,
                       trucost_data_items.csv
"""

import os
import warnings
from pathlib import Path
import pandas as pd
import psycopg2

warnings.filterwarnings("ignore", message=".*SQLAlchemy.*")   # pandas prefers SQLAlchemy; plain psycopg2 works fine
os.chdir(Path(__file__).resolve().parents[1] / "trucost")

user = open("wrds_username.txt").read().strip()
con = psycopg2.connect(host="wrds-pgdata.wharton.upenn.edu", port=9737, dbname="wrds", user=user, sslmode="require")


def sql(query, params=None):
    return pd.read_sql(query, con, params=params)


# ---------------- 1. Data item names and units ----------------
items = sql("select * from trucost_common.wrds_data_items")
items["dataitemid"] = items.dataitemid.astype(int)
items.to_csv("trucost_data_items.csv", index=False)

# Scope 1 and Scope 2 items (not Scope 3), plus Trucost's revenue and total direct GHG
wanted = items[items.dataitemname.str.contains("Scope 1|Scope 2", regex=True)
               & ~items.dataitemname.str.contains("Scope 3")].dataitemid.tolist() + [319522, 319410, 319416]
columns = sql("""select column_name from information_schema.columns
                 where table_schema = 'trucost_environ' and table_name = 'wrds_environment'""").column_name.tolist()
data_columns = [c for c in columns if c.startswith("di_") and int(c.split("_")[1]) in wanted]
print(f"{len(data_columns)} data columns:")
for c in data_columns:
    print("  ", c, "=", items.set_index("dataitemid").dataitemname.get(int(c.split("_")[1])))

# ---------------- 2. Our firms' ISINs -> Capital IQ -> Trucost ----------------
ours = pd.concat([pd.read_csv("../emissions/firm_list.csv", usecols=["permid", "isin"]),
                  pd.read_csv("../emissions/extra_firms.csv", usecols=["permid", "isin"])]).dropna().drop_duplicates()
link = sql("""select companyid, isin, companyname, startdate, enddate, primaryflag
              from ciq.wrds_isin where isin = any(%(isins)s)""", {"isins": ours["isin"].unique().tolist()})
link = link.merge(ours, on="isin", how="left")
link.to_csv("trucost_isin_link.csv", index=False)
company_ids = [int(x) for x in link.companyid.dropna().unique()]
matched = sql("""select institutionid, companyid from trucost_common.wrds_companies
                 where companyid = any(%(ids)s)""", {"ids": company_ids})
institutions = [int(x) for x in matched.institutionid.dropna().unique()]
print(f"\nOur ISINs: {ours['isin'].nunique()} | found in Capital IQ: {link['isin'].nunique()} | Trucost institutions: {len(institutions)}")

# ---------------- 3. The emissions rows ----------------
RAW = "raw_trucost_environment.parquet"
if os.path.exists(RAW):
    print("Reusing", RAW)
    env = pd.read_parquet(RAW)
else:
    env = sql(f"""select periodid, institutionid, reportedcurrencyisocode, tcprimarysectorid, fiscalyear, periodenddate,
                         {", ".join(data_columns)}
                  from trucost_environ.wrds_environment
                  where institutionid = any(%(inst)s) or di_387688 < 4 or di_376883 is not null""",
              {"inst": institutions})
    env.to_parquet(RAW, index=False)
print(f"Emissions rows: {len(env):,} | institutions: {env.institutionid.nunique():,} | years {env.fiscalyear.min()}–{env.fiscalyear.max()}")

# ---------------- 4. Company details for every institution downloaded ----------------
companies = sql("""select institutionid, companyid, gvkey, ticker, companyname, status, companytype, simpleindustry, country
                   from trucost_common.wrds_companies where institutionid = any(%(inst)s)""",
                {"inst": [int(x) for x in env.institutionid.unique()]})
companies.to_csv("trucost_companies.csv", index=False)
print(f"Companies saved: {len(companies):,}")
con.close()
