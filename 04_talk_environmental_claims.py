"""Step 4: the talk measure. ClimateBERT's environmental claim detection model (climatebert/environmental-claims
on Hugging Face; Stammbach et al., 2023) applied to the earnings calls of the sample firms.

Which text:
  - earnings calls (LSEG StreetEvents transcripts) of the firms with reported Scope 1 emissions in 2015-2024, current
    and delisted firms, fiscal years 2015-2024
  - company speakers only (analysts and the operator are dropped)
  - one sentence at a time (sentences are on separate lines in the transcripts)

Output: one row per sentence with the model's probability that it is an environmental claim (p_claim), plus call,
firm, fiscal year and part of the call (presentation or Q&A). The cut-off (0.5 in the main analysis, 0.8 as a
robustness check) is applied in step 07, so it can change without rerunning this step.

How to run:
  python3 replication/04_talk_environmental_claims.py test 200   timing test on 200 random calls (test_output.parquet)
  python3 replication/04_talk_environmental_claims.py full       full run, one file per fiscal year in talk/env_claims/
  python3 replication/04_talk_environmental_claims.py addon      only calls not yet classified (firms added later)
The full run skips finished years, so it can be stopped and restarted. Runs on an Apple GPU (mps) or, more slowly,
on a CPU.
"""

import sys
import time
from pathlib import Path

import pandas as pd
from transformers import pipeline
import os

# This script lives in replication/ but reads and writes its data in the talk/ folder,
# so it can be run from anywhere: python3 replication/04_talk_environmental_claims.py
os.chdir(Path(__file__).resolve().parents[1] / "talk")

MODEL = "climatebert/environmental-claims"
CALLS = Path("../earningscalls")
OUT = Path("env_claims")
YEARS = range(2015, 2025)

# ---------------- our sample firms ----------------
# (combined_scope1_extra.csv = firms with calls that are no longer in today's firm list, mostly delisted)
e = pd.concat([pd.read_csv("../emissions/combined_scope1.csv"),
               pd.read_csv("../emissions/combined_scope1_extra.csv")])
e = e[(e.combined_method == "Reported_value") & e.fiscal_year.between(2015, 2024)]
our_firms = set(e.permid.astype("int64").astype(str))

# ---------------- their calls ----------------
meta = pd.read_parquet(CALLS / "confcalls_200201_202604_metadata.parquet",
                       columns=["id", "OrganizationPermId", "FiscalYear", "Year"])
meta = meta[meta.OrganizationPermId.isin(our_firms) & meta.FiscalYear.isin(YEARS)]
meta = meta.drop_duplicates("id")       # a few calls list several firms; keep one row per call
meta = meta.rename(columns={"OrganizationPermId": "permid", "FiscalYear": "fiscal_year",
                            "Year": "file_year"})
meta["fiscal_year"] = meta.fiscal_year.astype(int)
print("calls in scope:", len(meta))

speakers = pd.read_parquet(CALLS / "confcalls_200201_202604_speakers.parquet",
                           columns=["id", "SpeakerID", "Organizer"])
company_side = speakers[speakers.Organizer == True][["id", "SpeakerID"]]

classify = pipeline("text-classification", model=MODEL, device="mps",
                    truncation=True, max_length=512)


def sentences_of(calls):
    """All company-speaker sentences of the given calls, one row per sentence."""
    pieces = []
    # transcripts are stored in one file per calendar year of the call
    for file_year, group in calls.groupby("file_year"):
        f = CALLS / "confcalls_200201_202604_transcripts" / f"confcalls_{file_year}_transcripts.parquet"
        t = pd.read_parquet(f, filters=[("id", "in", list(group.id))])
        t = t.merge(company_side, on=["id", "SpeakerID"])           # company speakers only
        pieces.append(t)
    t = pd.concat(pieces)
    s = t.assign(sentence=t.Sentence.str.split("\n")).explode("sentence")
    s["sentence"] = s.sentence.str.strip()
    s = s[s.sentence.notna() & (s.sentence != "")]
    s["sentence_no"] = s.groupby(["id", "TurnID"]).cumcount() + 1
    s["words"] = s.sentence.str.split().str.len()
    s = s.merge(calls[["id", "permid", "fiscal_year"]], on="id")
    return s[["id", "permid", "fiscal_year", "Session", "SpeakerID", "TurnID",
              "sentence_no", "words", "sentence"]].reset_index(drop=True)


def score(s):
    """Add p_claim: the model's probability that each sentence is an environmental claim."""
    # sorting by length makes batches of similar length, which runs much faster
    order = s.sentence.str.len().sort_values().index
    out = classify(s.loc[order, "sentence"].tolist(), batch_size=64, top_k=None)
    p = [next(d["score"] for d in o if d["label"] == "yes") for o in out]
    s.loc[order, "p_claim"] = p
    return s


mode = sys.argv[1] if len(sys.argv) > 1 else "test"

if mode == "test":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    sample = meta.sample(n, random_state=7)
    t0 = time.time()
    s = sentences_of(sample)
    t1 = time.time()
    s = score(s)
    t2 = time.time()
    s.to_parquet("test_output.parquet", index=False)

    per_call = (t2 - t0) / n
    print(f"\ncalls: {n} | sentences: {len(s):,} | claims (p > 0.5): {(s.p_claim > 0.5).sum()}")
    print(f"reading text: {t1 - t0:.0f} s | model: {t2 - t1:.0f} s | {len(s) / (t2 - t1):.0f} sentences per second")
    print(f"estimated full run: {len(meta):,} calls x {per_call:.2f} s = {len(meta) * per_call / 3600:.1f} hours")

elif mode == "addon":
    # calls of firms added after the full run (EEA countries, delisted firms): only calls not yet classified
    # everything already classified: the yearly files and any earlier add-on files
    done = set(pd.concat([pd.read_parquet(p, columns=["id"]) for p in OUT.glob("env_claims_*.parquet")]).id)
    todo = meta[~meta.id.isin(done)]
    print("calls not yet classified:", len(todo))
    t0 = time.time()
    parts = []
    for i in range(0, len(todo), 500):
        parts.append(score(sentences_of(todo.iloc[i:i + 500])))
        print(f"  {min(i + 500, len(todo))} of {len(todo)} calls done ({(time.time() - t0) / 60:.0f} min)", flush=True)
    s = pd.concat(parts, ignore_index=True)
    n = len(list(OUT.glob("env_claims_addon*.parquet"))) + 1     # addon1, addon2, ... never overwrite
    s.to_parquet(OUT / f"env_claims_addon{n}.parquet", index=False)
    print(f"saved env_claims_addon{n}.parquet: {len(s):,} sentences")

elif mode == "full":
    OUT.mkdir(exist_ok=True)
    for year in YEARS:
        f = OUT / f"env_claims_fy{year}.parquet"
        if f.exists():
            print(year, "already done, skipping")
            continue
        t0 = time.time()
        calls = meta[meta.fiscal_year == year]
        # 500 calls at a time, to keep memory use moderate
        parts = []
        for i in range(0, len(calls), 500):
            parts.append(score(sentences_of(calls.iloc[i:i + 500])))
            done = min(i + 500, len(calls))
            print(f"  {year}: {done} of {len(calls)} calls done ({(time.time() - t0) / 60:.0f} min)", flush=True)
        s = pd.concat(parts, ignore_index=True)
        s.to_parquet(f, index=False)
        print(f"{year}: {len(s):,} sentences in {(time.time() - t0) / 60:.0f} min", flush=True)
