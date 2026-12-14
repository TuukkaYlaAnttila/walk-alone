# Walk alone: Greenwashing and the cost of debt – replication code

This repository holds the code behind the master's thesis *Walk alone: Greenwashing and the cost of debt* by Tuukka
Ylä-Anttila (Aalto University School of Business, Master's Programme in Accounting). Every number, table and figure
in the thesis comes from these scripts.

The thesis asks whether lenders charge European listed firms more for greenwashing: environmental talk that their
environmental performance does not back up. Talk is the share of company representatives' sentences in earnings calls
that a language model classifies as environmental claims; walk is reported Scope 1 emissions per euro of revenue;
the outcome is the cost of debt in the following year.

**No data are included.** The data come from licensed databases (LSEG, S&P Global Trucost via WRDS), which cannot be
shared. With access to the same sources, the scripts rebuild everything from the raw downloads.


## How to cite

Ylä-Anttila, T. (2027). *Walk alone: Greenwashing and the cost of debt – replication code* (Version 1.0) [Computer
software]. Zenodo. https://doi.org/[DOI added at release]

The citation details are also in `CITATION.cff`.


## Data needed

- **LSEG Workspace**, used through the LSEG Data Library for Python: the list of listed firms, Scope 1 emissions
  (`TR.Scope1EstTotal` with `TR.Scope1EstMethod`; the unscreened `TR.CO2DirectScope1` for step 06) and the financial
  figures. Downloaded 3–5 November 2026 under Aalto University's licence. The Workspace desktop application must be
  open and logged in while steps 01, 02, 03, 05 and 06 run.
- **LSEG StreetEvents earnings call transcripts**, downloaded in September 2026, saved in `earningscalls/` as
  `confcalls_200201_202604_metadata.parquet`, `confcalls_200201_202604_speakers.parquet` and the yearly files in
  `confcalls_200201_202604_transcripts/`.
- **S&P Global Trucost** through Wharton Research Data Services (WRDS), for the robustness check with a second
  emissions source (step 14, downloaded 9 November 2026). See "WRDS login" below.
- **Firm-level climate change exposure** of Sautner, van Lent, Vilkov and Zhang, version of 3 July 2025, from
  https://doi.org/10.17605/OSF.IO/FD6JQ: the file `firmquarter_score_2024Q4_Version_2025_Jul_03.csv`, saved in a
  folder named `sautner et al data/`.
- **The environmental claim detection model** `climatebert/environmental-claims` (Stammbach et al., 2023), which step
  04 downloads from Hugging Face. The thesis used revision 9ce1fe309ed7088a2f0b7af422eb44107c335b99.
- The **STAKE scores** of Dhaliwal et al. (2012, Table 3) are typed into step 11b.


## Folder layout

The scripts expect this repository as a folder named `replication/` inside a project folder, next to the data folders:

    project/
        replication/          this repository
        earningscalls/        transcripts (see above)
        sautner et al data/   climate change exposure (see above)
        emissions/            created empty before running; steps 01, 02, 03 and 06 write here
        financials/           created empty before running; step 05 writes here
        talk/                 created empty before running; step 04 writes here
        trucost/              created empty before running; step 14 writes here
        analysis/             created empty before running; steps 07 and 11c write here
        results/              created by the scripts; tables, figures and result files

Run every script from the project folder, for example `python3 replication/07_build_dataset.py`.


## Software

Python 3.12.6. Install the packages with `python3 -m pip install -r replication/requirements.txt`; the file lists the
exact versions used. Regressions are estimated with pyfixest 0.60 (OLS with fixed effects and standard errors
clustered by firm). Step 04 runs on an Apple GPU (mps) or, more slowly, on a CPU; on an Apple M3 the full run took
about five hours.


## Running the steps

Run the steps in this order. Steps that download data save the raw downloads next to their outputs and reuse them on
later runs; delete them to download fresh data. LSEG revises its data, so a fresh download can differ slightly from
the thesis (in November 2026, 99.2% of the Scope 1 values that also appeared in an October download were identical).

1. `01_firm_list.py` – currently listed firms headquartered in the EU-27, the UK, Norway, Iceland and Liechtenstein
   → `emissions/firm_list.csv`
2. `02_scope1_emissions.py` – Scope 1 emissions for these firms, all LSEG labels → `emissions/combined_scope1.csv`
3. `03_delisted_firms_from_calls.py` – firms with earnings calls in 2015–2024 that are no longer listed, and their
   emissions → `emissions/extra_firms.csv`, `emissions/combined_scope1_extra.csv`
4. `04_talk_environmental_claims.py full` – every company speaker's sentence in the calls, classified by the model
   → `talk/env_claims/env_claims_fy2015.parquet` … `fy2024.parquet`. The thesis ran `full` once and then `addon`
   twice for firms added later (`addon` classifies only calls not yet classified). `test 200` times the model on 200
   calls.
5. `05_financials.py` – revenue, interest expense, debt, assets, net income and EBIT → `financials/financials.csv`
6. `06_lseg_screening_check.py` – how LSEG's screening changes firm-reported emissions (Sections 3.12 and 6.3)
   → `emissions/screening_full_sample.csv`, `emissions/screening_accepted_values.csv`
7. `14_trucost_download.py` – Trucost emissions from WRDS → files in `trucost/`. It has a later number but must run
   before step 07, which reads its files.
8. `07_build_dataset.py` – the analysis dataset → `analysis/analysis_dataset.csv`,
   `analysis/analysis_dataset_followup.csv`, `analysis/table_1_sample_selection.csv`
9. `08_descriptives.py` – Tables 3, 4 and 5, and the cost of debt by year (Section 4.2)
10. `09_main_regressions.py` – Table 6, variance inflation factors, controls added one at a time (Section 4.4)
11. `10_followup_regressions.py` – Table 9 and its descriptive statistics (Section 4.6)
12. `11_robustness.py` – Tables 7 and 8
13. `11b_cross_sectional_splits.py` – Table 10, Table A1 and each group's own coefficients (Section 4.7)
14. `11c_walk_screening_check.py` – the main models with the firm-years that LSEG's screening replaced (Section 6.3)
    → `results/walk_screening_check.csv`
15. `12_figures.py` – Figures 2, 3 and 4 → `results/figures/`, with the numbers behind them in
    `results/figures/figure_data.xlsx`
16. `13_word_tables.py` – all tables as Word files → `results/tables_for_manuscript.docx` (Tables 1–11),
    `results/tables_appendix.docx` (Table A1)
17. `15_figure_typology.py` – Figure 1, the greenwashing typology (no data)

`tables.py` is not a step: it holds the table layout shared by steps 09, 10, 11 and 11b.


## Where each table and figure comes from

- Table 1, sample selection: `analysis/table_1_sample_selection.csv` (step 07)
- Table 2, variable definitions: written in step 13
- Table 3, sample composition: `results/table_3_sample_composition.csv` (step 08)
- Table 4, descriptive statistics: `results/table_4_descriptives.csv` (step 08)
- Table 5, correlations: `results/table_5_correlations.csv` (step 08)
- Table 6, main results: `results/table_6_main_results.csv` (step 09)
- Table 7, robustness of TalkWalkGap: `results/table_7_robustness_gap.csv` (step 11)
- Table 8, robustness with talk and walk separately: `results/table_8_robustness_talk_walk.csv` (step 11)
- Table 9, talk not followed by emission cuts: `results/table_9_delayed_gap.csv` (step 10)
- Table 10, cross-sectional tests: `results/table_10_cross_sectional_tests.csv` (step 11b)
- Table 11, summary of the results: built in step 13 from the coefficient files of steps 09, 10, 11 and 11b
- Table A1, cross-sectional tests with all models: `results/table_A1_cross_sectional_all_models.csv` (step 11b)
- Figure 1, typology of greenwashing: `results/figures/figure_1_greenwashing_typology` (step 15)
- Figures 2–4: `results/figures/figure_2_claims_over_time`, `figure_3_talk_and_walk_by_sector`,
  `figure_4_size_of_association` (step 12)

Every regression also writes a `_coefficients.csv` file with all coefficients, standard errors, p-values and 95%
confidence intervals, including those not shown in the tables.


## WRDS login (step 14)

Step 14 needs a WRDS account with access to Trucost. Before running it, put your WRDS username in
`trucost/wrds_username.txt` and connect once in your own terminal:

    python3 -c "import wrds; wrds.Connection(wrds_username='YOUR_USERNAME')"

The wrds package asks for your password and offers to save it in `~/.pgpass`; answer yes, so that step 14 can connect
without asking. Never put the password in a script or in this repository.


## Licence

The code is released under the MIT licence (`LICENSE`). The data are not part of this repository and remain subject
to the terms of their providers.
