"""Step 13: all thesis tables in Word files, laid out like journal tables, for copying into the thesis.

  Table 1   Sample selection                       analysis/table_1_sample_selection.csv
  Table 2   Variable definitions                   written here
  Table 3   Sample composition                     results/table_3_sample_composition.csv
  Table 4   Descriptive statistics                 results/table_4_descriptives.csv
  Table 5   Correlations                           results/table_5_correlations.csv
  Table 6   Main results                           results/table_6_main_results.csv
  Table 7   Robustness: TalkWalkGap                results/table_7_robustness_gap.csv
  Table 8   Robustness: talk and walk separately   results/table_8_robustness_talk_walk.csv
  Table 9   Talk not followed by emission cuts     results/table_9_delayed_gap.csv
  Table 10  Cross-sectional tests                  results/table_10_cross_sectional_tests.csv
  Table 11  Summary of the results                 read from the coefficient files of steps 09, 10, 11 and 11b
  Table A1  Cross-sectional tests, all models      results/table_A1_cross_sectional_all_models.csv
Control variable coefficients are shown in Table 6 only; the other regression tables say "Control variables: Yes" (the
result files keep every coefficient).

Outputs: results/tables_for_manuscript.docx (Tables 1-11), results/tables_appendix.docx (Table A1)
Run after steps 07-12, including 11b. build() can also print short explanations under each table (argument notes);
the thesis tables do not use them.
"""

import re
from pathlib import Path
import pandas as pd
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
STARS = "*** p < 0.01, ** p < 0.05, * p < 0.1."
CONTROLS = ["Firm size, t−1", "Return on assets, t−1", "Leverage, t−1", "Revenue growth, t−1",
            "Interest coverage, t−1"]
CHECKS = ("(1) z-scores instead of percentile ranks; (2) talk and walk ranked within year only; (3) environmental claims "
          "counted at probability > 0.8 instead of > 0.5; (4) talk measured by Sautner et al. (2023) climate change "
          "exposure; (5) UK firms excluded; (6) firm instead of industry fixed effects; (7) walk measured with S&P Global "
          "Trucost emissions instead of LSEG")                  # the robustness checks, same words in Tables 6 and 7
GROUP_ROWS = ("Rows without “× group” give the coefficient for firms outside the group; rows with “× group” give how "
              "much it differs for firms in the group, so the group's own coefficient is the sum of the two. The Group row "
              "gives the difference in the average cost of debt between the groups.")    # same words in Tables 9 and A1


def new_document():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)                      # A4
    margins(sec)                                                          # as in the manuscript template (9 Dec 2026)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(10)
    doc.styles["Normal"].paragraph_format.line_spacing = 1.0      # single line spacing throughout (rows stand out)
    return doc


def border(cell, **sides):
    """set cell borders, e.g. top='single'"""
    tcPr = cell._tc.get_or_add_tcPr()
    b = tcPr.find(qn("w:tcBorders"))
    if b is None:
        b = OxmlElement("w:tcBorders")
        tcPr.append(b)
    for side, val in sides.items():
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), "6")
        el.set(qn("w:color"), "000000")
        b.append(el)
    order = ["top", "left", "start", "bottom", "right", "end", "insideH", "insideV"]     # the order Word expects
    for el in sorted(b, key=lambda e: order.index(e.tag.split("}")[1])):
        b.append(el)                                                                    # re-appending moves it


def margins(sec, landscape=False):
    """the manuscript template's margins: 3.4 cm at the sides, so the text is 14.2 cm wide on a portrait page and
    22.9 cm on a landscape page; tables are sized to fit (9 Dec 2026)"""
    sec.left_margin = sec.right_margin = Cm(3.4)
    sec.top_margin, sec.bottom_margin = (Cm(3.0), Cm(3.0)) if landscape else (Cm(3.7), Cm(3.0))


def landscape(doc):
    s = doc.add_section()
    s.orientation = WD_ORIENT.LANDSCAPE
    s.page_width, s.page_height = Cm(29.7), Cm(21)
    margins(s, landscape=True)


def portrait(doc):
    s = doc.add_section()
    s.orientation = WD_ORIENT.PORTRAIT
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    margins(s)


def spaces(text):
    """thousands separated by a non-breaking space, not a comma (a comma could be read as a decimal point);
    negative numbers with a real minus sign, as in the text; curly apostrophes (10 Dec 2026)"""
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "\u00a0", text)
    text = re.sub(r"(?<![\w\-\u2013\u2212])-(?=\d)", "\u2212", text)
    return text.replace("'", "\u2019")


def text_with_bold(par, text, size=None):
    """write text into a paragraph; parts between ** and ** are bold"""
    for i, part in enumerate(text.split("**")):
        if part:
            run = par.add_run(spaces(part))
            run.bold = i % 2 == 1
            if size:
                run.font.size = Pt(size)


def bullets(doc, items):
    """items: text, or ("sub", text) for a bullet one level down"""
    for item in items:
        level, item = item if isinstance(item, tuple) else ("top", item)
        par = doc.add_paragraph(style="List Bullet 2" if level == "sub" else "List Bullet")
        par.paragraph_format.space_after = Pt(2)
        text_with_bold(par, item)


def table(doc, title, df, note, widths, size=8.5, bold_rows=(), left_cols=(0,), pad=0, groups=None, explain=None,
          vline_after=None, gap=None):
    """journal-style table: title above, rules at top, under the header and at the bottom, note below.
    pad: extra space (points) above and below each cell's text, for tables with long or multi-line cells.
    groups: optional header row above the column names, as (label, number of columns) pairs.
    explain: optional bullet points printed under the note (not used for the thesis tables).
    vline_after: optional column number (0 = the label column) after which a vertical line separates the columns.
    gap: for regression tables, space (points) above each variable's coefficient row and above the first row of the
         bottom block, and none between a coefficient and its standard error; replaces pad for the body rows."""
    p = doc.add_paragraph()
    p.add_run(title).bold = True
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True               # title stays with its table
    t = doc.add_table(rows=0, cols=len(df.columns))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    # fixed layout with explicit column widths, so Word and LibreOffice keep the widths
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)
    for j, w in enumerate(widths):
        t.columns[j].width = Cm(w)

    def write(cell, value, j, bold, keep=True, before=None):
        par = cell.paragraphs[0]
        par.paragraph_format.line_spacing = 1.0
        par.paragraph_format.space_after = Pt(pad if before is None else 0)
        par.paragraph_format.space_before = Pt(pad if before is None else before)
        par.alignment = WD_ALIGN_PARAGRAPH.LEFT if j in left_cols else WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.keep_with_next = keep                        # keep the table on one page
        run = par.add_run("" if value == "nan" else spaces(value))
        run.font.size = Pt(size)
        run.bold = bold
        mark = OxmlElement("w:rPr")                          # the paragraph mark gets the table's font size too, so an
        sz = OxmlElement("w:sz")                             # empty cell is no taller than a filled one
        sz.set(qn("w:val"), str(int(size * 2)))
        mark.append(sz)
        par._p.get_or_add_pPr().append(mark)

    if groups:                                             # extra header row naming groups of columns
        cells = t.add_row().cells
        for c, w in zip(cells, widths):
            c.width = Cm(w)
        j = 0
        for label, span in groups:
            c = cells[j].merge(cells[j + span - 1]) if span > 1 else cells[j]
            write(c, label, j if span == 1 else -1, True)
            border(c, top="single", **({"bottom": "single"} if label else {}))
            if vline_after is not None and j + span - 1 == vline_after:
                border(c, right="single")
            j += span
    rows = [list(df.columns)] + df.astype(str).values.tolist()
    named = [str(r[0]).strip() not in ("", "nan") for r in rows]            # rows with a label in the first column

    def space_above(i):
        """with gap: space above a coefficient row (its standard error row follows) and above the first labelled
        row after a standard error row; none elsewhere"""
        if gap is None or i == 0:
            return None
        coefficient_row = named[i] and i + 1 < len(rows) and not named[i + 1]
        first_after_errors = named[i] and not named[i - 1]
        return gap if (coefficient_row or first_after_errors) else 0

    for i, values in enumerate(rows):
        cells = t.add_row().cells
        for j, v in enumerate(values):
            c = cells[j]
            c.width = Cm(widths[j])
            write(c, v, j, (i == 0) or (i in bold_rows), keep=i < len(rows) - 1, before=space_above(i))
            if i == 0:
                border(c, bottom="single", **({} if groups else {"top": "single"}))
            if i == len(rows) - 1:
                border(c, bottom="single")
            if j == vline_after:
                border(c, right="single")
    n = doc.add_paragraph()
    n.paragraph_format.space_before = Pt(3)
    r = n.add_run(spaces(note))
    r.font.size = Pt(8)
    if explain:
        n.paragraph_format.space_after = Pt(6)
        bullets(doc, explain)
    doc.add_paragraph()


def reg(path, hide_controls=False):
    """a regression table from results/; optionally the control rows replaced by one 'Control variables: Yes' row"""
    t = pd.read_csv(path).fillna("")
    t.columns = ["" if c.startswith("Unnamed") else c for c in t.columns]
    # in narrow column heads, "TalkWalkGap" may only break as "TalkWalk / Gap" (invisible break point; 9 Dec 2026)
    t.columns = [c.replace("TalkWalkGap", "TalkWalk​Gap") for c in t.columns]
    t[""] = t[""].str.replace("Talk–walk gap", "TalkWalkGap")
    if hide_controls:
        drop = []
        for i in t.index[t[""].isin(CONTROLS)]:
            drop += [i, i + 1]                                     # coefficient row and its standard error row
        first_fe = t.index[t[""] == "Industry fixed effects"][0]
        yes = pd.DataFrame([{"": "Control variables", **{c: "Yes" for c in t.columns[1:]}}])
        t = pd.concat([t.loc[:first_fe - 1].drop(index=drop, errors="ignore"), yes, t.loc[first_fe:]],
                      ignore_index=True)
    return t


def summary_rows():
    """Table 11 (added 8 Dec 2026): each expectation of Section 2.8, where it is tested, and the result. The numbers are
    read from the result files, so the table follows any change in the results."""
    def coef(file, model, name):
        c = pd.read_csv(R / file)
        row = c[(c.model == model) & (c.Coefficient == name)].iloc[0]
        return row["Estimate"], row["Pr(>|t|)"]

    def show(est, p):
        stars = "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""
        return f"{est:.3f}".replace("-", "−") + stars

    main = "table_6_main_results_coefficients.csv"
    gap = coef(main, "(3) TalkWalkGap", "gap_lag")
    talk = coef(main, "(4) Talk and walk separately", "talk_rank_lag")
    walk = coef(main, "(4) Talk and walk separately", "walk_rank_lag")
    product = coef(main, "(5) Talk × walk interaction", "talk_x_walk")
    rob = pd.read_csv(R / "table_7_8_robustness_coefficients.csv")
    rob = rob[(rob.table == "T7") & (rob.model != "(6) Firm FE")]          # checks that compare firms with each other
    n_checks = rob.model.nunique()
    walk_sig = int((rob[rob.Coefficient == "walk_part"]["Pr(>|t|)"] < 0.1).sum())
    talk_sig = int((rob[rob.Coefficient == "talk_part"]["Pr(>|t|)"] < 0.1).sum())
    later = pd.read_csv(R / "table_9_delayed_gap_coefficients.csv")
    later = later[later.Coefficient == "gap_follow"]
    splits = pd.read_csv(R / "table_10_A1_cross_sectional_coefficients.csv")
    deciding = splits[splits.Coefficient == "talk_x_walk_x_group"].set_index("split")["Pr(>|t|)"]
    walk_group = splits[(splits.model == "(2) Talk and walk separately")
                        & (splits.Coefficient == "walk_x_group")].set_index("split")

    def significant_in(n):
        return "any" if n == 0 else f"{n}"

    rows = [                                             # H1 first, the other expectations under it (10 Dec 2026)
        ["H1: greenwashing (the talk–walk gap) is positively associated with the cost of debt",
         "Table 6, columns 3–5",
         f"Supported, with a caveat. TalkWalkGap {show(*gap)}, but the association comes from walk alone (see the next rows)."],
        ["Walk: firms with lower emissions intensity than their industry peers borrow at a lower cost",
         "Table 6, column 4; Tables 8 and 10",
         f"Supported. Walk rank {show(*walk)}; negative and significant in {walk_sig} of the {n_checks} robustness "
         "checks that compare firms with each other. Holds when firm size is held constant; a difference between firms."],
        ["Mismatch: talk raises the cost of debt more, the weaker the firm's performance",
         "Table 6, column 5",
         f"No evidence. Talk rank × walk rank {show(*product)}, with the opposite sign to the expected one."],
        ["Talk at a given level of performance: raises the cost of debt (lenders see through talk), lowers it (lenders "
         "accept talk or read it as a signal) or makes no difference (lenders rely on what they know)",
         "Table 6, column 4; Table 8",
         f"No difference. Talk rank {show(*talk)}; not significant in {significant_in(talk_sig)} of the robustness "
         "checks."],
        ["Talk not followed by emission cuts within one to three years raises the cost of debt",
         "Table 9",
         "No evidence. TalkWalkGapDelayed_k " + ", ".join(show(e, p) for e, p in
                                                           zip(later.Estimate, later["Pr(>|t|)"])) +
         (" (none significant)." if (later["Pr(>|t|)"] >= 0.1).all() else ".")],
        ["Stronger penalty for the mismatch, and stronger reward for lower emissions, in environmentally sensitive "
         "sectors and in stakeholder-oriented countries",
         "Table 10; Table A1",
         f"Mismatch: no evidence (talk × walk × group p\u00a0=\u00a0{deciding['Split 1']:.2f} for sectors and "
         f"{deciding['Split 2']:.2f} for countries). Lower emissions rewarded more in the sensitive sectors (walk × group "
         f"{show(walk_group.loc['Split 1', 'Estimate'], walk_group.loc['Split 1', 'Pr(>|t|)'])}); no significant "
         f"difference between the country groups (p\u00a0=\u00a0{walk_group.loc['Split 2', 'Pr(>|t|)']:.2f})."],
    ]
    if talk_sig:                                         # wording above assumes talk is never significant
        rows[3][2] = f"Talk rank {show(*talk)}; significant in {talk_sig} of the robustness checks."
    return pd.DataFrame(rows, columns=["Expectation", "Tested in", "Result"])


def build(path, notes=None):
    """all tables; notes (optional) = {"intro": (title, [bullets]), "tables_heading": text, table number: [bullets],
    "end": (title, [bullets])}"""
    notes = notes or {}
    doc = new_document()
    _sample = pd.read_csv(ROOT / "analysis/analysis_dataset.csv", usecols=["permid"])
    n_fy, n_firms = f"{len(_sample):,}", f"{_sample.permid.nunique():,}"      # regression sample, for table notes

    if "intro" in notes:
        title, items = notes["intro"]
        p = doc.add_paragraph()
        r = p.add_run(title)
        r.bold, r.font.size = True, Pt(13)
        bullets(doc, items)
        doc.add_paragraph()
    if "tables_heading" in notes:                          # e.g. "Tables", between the intro and Table 1
        r = doc.add_paragraph().add_run(notes["tables_heading"])
        r.bold, r.font.size = True, Pt(13)

    # ---------------- Table 1 sample selection ----------------
    ss = pd.read_csv(ROOT / "analysis/table_1_sample_selection.csv")
    ss = ss[~ss.step.str.startswith("Firm-years t with the gap")]          # duplicate of the line above it
    labels = {
        "Reported Scope 1, 2015-2024 (all firms)": "Firm-years with firm-reported Scope 1 emissions, FY2015–2024",
        "... excluding financial firms": "  less financial firms",
        "... with at least one earnings call in the same fiscal year": "  with at least one earnings call in the same fiscal year",
        "... with both talk and walk": "  with revenue data, needed for walk",
        "... in sector-years with at least 5 firms (gap can be computed)": "  in sector-years with at least five such firms (TalkWalkGap)",
        "... with cost of debt in year t": "  with the cost of debt in the following year",
        "... with all controls in year t-1 (regression sample)": "  with all control variables: regression sample (Tables 3–8 and 10)",
    }
    main = ss[ss.step.isin(labels)].copy()
    main["Step"] = main.step.map(labels)
    follow = ss[ss.step.str.startswith("Follow-up")].copy()
    follow["Step"] = ["Delayed gap, 1-year window (Table 9, column 1)", "Delayed gap, 2-year window (Table 9, column 2)",
                      "Delayed gap, 3-year window (Table 9, column 3)"]
    t1 = pd.concat([main, pd.DataFrame([{"Step": "Second analysis", "firm_years": "", "firms": ""}]), follow])
    t1 = t1.rename(columns={"firm_years": "Firm-years", "firms": "Firms"})
    for c in ("Firm-years", "Firms"):
        t1[c] = t1[c].apply(lambda v: f"{int(v):,}" if str(v).strip() not in ("", "nan") else "")
    table(doc, "Table 1. Sample selection", t1[["Step", "Firm-years", "Firms"]],
          "Firms headquartered in the EU-27, Norway, Iceland, Liechtenstein and the UK. Talk, walk and the control "
          "variables are measured in fiscal years 2015–2024 and the cost of debt one year later, in 2016–2025.", [8.6, 1.9, 1.5], bold_rows=(len(main) + 1,),
          explain=notes.get(1))

    # ---------------- Table 2 variable definitions ----------------
    t2 = pd.DataFrame([
        ["Dependent variable", "", ""],
        ["Cost of debt", "Interest expense divided by average total debt (mean of start- and end-of-year values), %", "LSEG"],
        ["Variables of interest", "", ""],
        ["Talk", "Share of company representatives' sentences in the firm's earnings calls during the fiscal year that "
                 "the Environmental Claim Detection model classifies as environmental claims (probability > 0.5), %",
         "LSEG transcripts; Stammbach et al. (2023)"],
        ["Walk", "Scope 1 emissions intensity: tonnes CO2e per € million revenue; firm-reported values. Lower "
                 "intensity = better walk", "LSEG"],
        ["TalkWalkGap", "Talk rank minus walk rank, both percentile ranks within TRBC economic sector and fiscal year "
                        "(walk rank: lowest intensity = highest rank)", "Constructed"],
        ["TalkWalkGapDelayed_k", "Talk rank in year t−1−k minus the rank of the change in log emissions intensity from "
                                 "t−1−k to t−1 (largest reduction = highest rank), within sector and year; k = 1, 2, 3",
         "Constructed"],
        ["Control variables", "", ""],
        ["Firm size", "Natural logarithm of total assets", "LSEG"],
        ["Return on assets", "Net income divided by total assets", "LSEG"],
        ["Leverage", "Total debt divided by total assets", "LSEG"],
        ["Revenue growth", "Yearly change in revenue", "LSEG"],
        ["Interest coverage", "EBIT divided by interest expense", "LSEG"],
        ["Additional analyses", "", ""],
        ["Climate change exposure", "Sautner et al. (2023) firm-level climate change exposure (alternative talk measure)",
         "Sautner et al. (2023)"],
        ["Walk (Trucost)", "Scope 1 emissions intensity as for Walk, but with S&P Global Trucost emissions (alternative walk "
                           "measure): Trucost's as-reported figure; otherwise Trucost's main figure if its PCAF data "
                           "quality score is 2 and it is not extrapolated from the previous year",
         "S&P Global Trucost (WRDS); LSEG revenue"],
        ["Environmentally sensitive sector", "1 if the firm's TRBC economic sector is Energy, Utilities or Basic Materials, "
                                             "otherwise 0", "LSEG"],
        ["Stakeholder-oriented country", "1 if the STAKE score of the firm's headquarters country is above the sample "
                                         "median (0.81, Germany), otherwise 0; countries without a score are left out",
         "Dhaliwal et al. (2012)"],
    ], columns=["Variable", "Definition", "Source"])
    table(doc, "Table 2. Variable definitions", t2,
          "Firm size and emissions intensity use values in euros; the other ratios and growth rates are computed in the "
          "firm's reporting currency. Cost of debt and the control variables are winsorized at the 1st and 99th "
          "percentiles. Explanatory variables are measured in year t−1, the cost of debt in year t.",
          [3.2, 7.9, 3.1], left_cols=(0, 1, 2), pad=2, explain=notes.get(2),
          bold_rows=tuple(i + 1 for i in t2.index[t2.Definition == ""]))          # subheading rows

    # ---------------- Table 3 sample composition by country, sector and year ----------------
    sc = pd.read_csv(R / "table_3_sample_composition.csv")
    heads = {"country": "Country of headquarters", "sector": "TRBC economic sector",
             "year": "Fiscal year of talk and walk (t−1)"}
    rows = []
    for block, heading in heads.items():
        rows.append({"": heading, "Firm-years": "", "Firms": "", "% of firm-years": ""})
        for _, r in sc[sc.block == block].iterrows():
            rows.append({"": "  " + str(r.category), "Firm-years": f"{int(r.firm_years):,}",
                         "Firms": "" if block == "year" else f"{int(r.firms):,}", "% of firm-years": f"{r.pct:.1f}"})
    rows.append({"": "Total", "Firm-years": n_fy, "Firms": n_firms, "% of firm-years": "100.0"})
    t3c = pd.DataFrame(rows)
    table(doc, "Table 3. Sample composition", t3c,
          f"Regression sample: {n_fy} firm-years of {n_firms} firms. Firms are headquartered in the EU-27, Norway, "
          "Iceland, Liechtenstein or the UK; countries without firms in the sample are not listed. Each firm has one "
          "sector and one country. Talk and walk are measured in the fiscal year shown, the cost of debt in the "
          "following year.", [5.6, 2.2, 1.6, 2.6], pad=0.5, explain=notes.get("3c"),
          bold_rows=tuple(i + 1 for i in t3c.index[t3c["Firm-years"] == ""]) + (len(t3c),))

    # ---------------- Table 4 descriptive statistics ----------------
    t3 = pd.read_csv(R / "table_4_descriptives.csv", index_col=0)
    t3 = t3.drop(index=[i for i in t3.index if i.startswith(("Talk rank", "Walk rank"))])
    fmt = lambda v: f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"
    t3o = pd.DataFrame({"Variable": t3.index})                  # N is the same for all, so it goes in the note
    for c in ["Mean", "SD", "Min", "P25", "Median", "P75", "Max"]:
        t3o[c] = [fmt(v) for v in t3[c]]
    # subheadings as in Table 2; rows come in the order cost of debt, talk, walk, gap, five controls (script 08)
    head = lambda name: pd.DataFrame([{"Variable": name}])
    t3o = pd.concat([head("Dependent variable"), t3o.iloc[:1], head("Variables of interest"), t3o.iloc[1:4],
                     head("Control variables"), t3o.iloc[4:]], ignore_index=True).fillna("")
    landscape(doc)
    table(doc, "Table 4. Descriptive statistics", t3o,
          f"Regression sample: {n_fy} firm-years of {n_firms} firms. Talk, walk and the control variables are measured "
          "in fiscal years 2015–2024 and the cost of debt one year later, in 2016–2025. "
          "Cost of debt and the control variables are winsorized at the 1st and 99th percentiles. Talk and emissions "
          "intensity are not, because the models use them only as ranks. The mean of TalkWalkGap is zero by construction.",
          [8.0] + [1.9] * 7, explain=notes.get(3), bold_rows=tuple(i + 1 for i in t3o.index[t3o.Mean == ""]))
    landscape(doc)

    # ---------------- Table 5 correlations (lower triangle) ----------------
    t4 = pd.read_csv(R / "table_5_correlations.csv", index_col=0)
    t4.index = [i.replace("Talk–walk gap", "TalkWalkGap") for i in t4.index]
    vals = t4.values
    low = [[(f"{vals[i, j]:.2f}" if j < i else ("1" if i == j else "")) for j in range(len(t4))] for i in range(len(t4))]
    t4o = pd.DataFrame(low, columns=t4.columns)
    t4o.insert(0, "Variable", t4.index)
    table(doc, "Table 5. Correlations", t4o,
          f"Pearson correlations in the regression sample ({n_fy} firm-years). Cost of debt in year t; all other "
          "variables in year t−1.", [7.2] + [1.45] * len(t4.columns), explain=notes.get(4))
    portrait(doc)

    # ---------------- Table 6 main results ----------------
    table(doc, "Table 6. Main results", reg(R / "table_6_main_results.csv"),
          "OLS. Dependent variable: cost of debt in year t (%). Explanatory variables in year t−1. Columns 1 and 3: "
          "TalkWalkGap; columns 2 and 4: talk rank and walk rank separately; column 5: adds their product, with ranks "
          "centred on 0.5, so the talk and walk rows describe a firm in the middle of its peer group. Columns 1–2 have "
          "sector and year fixed effects only; columns 3–5 add the control variables. Standard errors clustered by firm "
          "in brackets. " + STARS, [4.2] + [2.0] * 5, pad=1.0, gap=5,
          groups=[("", 1), ("Without controls (1–2)", 2), ("With controls (3–5)", 3)], vline_after=2,
          explain=notes.get(5))

    # ---------------- Tables 7 and 8 robustness ----------------
    landscape(doc)
    t6 = reg(R / "table_7_robustness_gap.csv", hide_controls=True)
    t6[""] = t6[""].str.replace("TalkWalkGap (version as in column head), t−1", "TalkWalkGap, t−1")   # versions: see note
    table(doc, "Table 7. Robustness: TalkWalkGap", t6,
          "OLS. Dependent variable: cost of debt in year t (%). Each column changes one element of Table 6, column 3: "
          + CHECKS + ". Control variables as in Table 6. Standard errors clustered by firm in brackets. " + STARS, [5.0] + [2.35] * 7, pad=1.0, gap=5, explain=notes.get(6))
    landscape(doc)
    table(doc, "Table 8. Robustness: talk and walk separately",
          reg(R / "table_8_robustness_talk_walk.csv", hide_controls=True),
          "OLS. Dependent variable: cost of debt in year t (%). This table checks which side of the gap, walk or talk, "
          "carries the result in each robustness check: " + CHECKS + ". Control variables as in Table 6. Standard "
          "errors clustered by firm in brackets. " + STARS, [5.0] + [2.35] * 7, pad=1.0, gap=5,
          explain=notes.get(7))
    portrait(doc)

    # ---------------- Table 9 delayed gap ----------------
    t8 = reg(R / "table_9_delayed_gap.csv", hide_controls=True)
    t8[""] = t8[""].str.replace("TalkWalkGapDelayed_k", "TalkWalkGapDelayed_k, t−1")
    table(doc, "Table 9. Talk not followed by emission cuts", t8,
          "OLS. Dependent variable: cost of debt in year t (%). TalkWalkGapDelayed_k: talk rank in year t−1−k minus the "
          "rank of the change in emissions intensity from t−1−k to t−1. Columns: k = 1, 2, 3. Control variables as in "
          "Table 6, in year t−1. Standard errors clustered by firm in brackets. " + STARS,
          [5.0, 3.0, 3.0, 3.0], pad=1.0, gap=5, explain=notes.get(8))

    # ---------------- Table 10 cross-sectional tests: gap model and talk-and-walk model of each split (all: Table A1)
    if notes:
        portrait(doc)              # with explanations under the tables, Table 10 needs a page of its own
    table(doc, "Table 10. Cross-sectional tests", reg(R / "table_10_cross_sectional_tests.csv", hide_controls=True),
          "OLS. Dependent variable: cost of debt in year t (%). Columns 1–2: group = 1 for firms in the TRBC economic "
          "sectors Energy, Utilities and Basic Materials, 0 for the other sectors. Columns 3–4: group = 1 for firms "
          "headquartered in countries whose STAKE score (Dhaliwal et al., 2012) is above the median of the firm-years with "
          "a score (0.81), 0 for those at or below it; firms in countries without a score are left out. " + GROUP_ROWS +
          " Columns 1–2 have no Group row, because the sector fixed effects already give each sector its own average. "
          "Talk and walk ranks are centred on 0.5. Control variables as in Table 6. Standard errors clustered by firm in "
          "brackets. " + STARS,
          [4.6] + [2.4] * 4, pad=1.0, gap=5,
          groups=[("", 1), ("Environmentally sensitive sectors (1⁠–⁠2)", 2),       # "(1–2)" kept together
                  ("Stakeholder-oriented countries (3⁠–⁠4)", 2)],
          vline_after=2, explain=notes.get(9))

    # ---------------- Table 11 summary of the results against the expectations ----------------
    # Thesis version only (when build() is called without notes).
    if not notes:
        t11 = summary_rows()
        table(doc, "Table 11. Summary of the results", t11,
              "Expectations as set out in Section 2.8. Coefficients are from the models with control variables (Table 6, "
              "columns 3–5) unless stated otherwise. The robustness checks that compare firms with each other are those of "
              "Tables 7 and 8 except firm fixed effects (column 6). " + STARS,
              [5.0, 2.6, 6.6], left_cols=(0, 1, 2), pad=2)

    if "end" in notes:
        last = doc.paragraphs[-1]._element                    # the empty line after Table 10 would spill onto a
        last.getparent().remove(last)                         # blank page before the portrait page break
        portrait(doc)
        title, items = notes["end"]
        p = doc.add_paragraph()
        r = p.add_run(title)
        r.bold, r.font.size = True, Pt(13)
        bullets(doc, items)
    doc.save(path)
    print("Saved", path.relative_to(ROOT))


def build_appendix(path):
    """appendix tables: Table A1, both cross-sectional tests with all three models each"""
    doc = new_document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    margins(sec, landscape=True)
    table(doc, "Table A1. Cross-sectional tests, all models", reg(R / "table_A1_cross_sectional_all_models.csv", hide_controls=True),
          "OLS. Dependent variable: cost of debt in year t (%). Columns 1–3: group = 1 for firms in the TRBC economic "
          "sectors Energy, Utilities and Basic Materials, 0 for the other sectors. Columns 4–6: group = 1 for firms "
          "headquartered in countries whose STAKE score (Dhaliwal et al., 2012) is above the median of the firm-years with "
          "a score (0.81), 0 for those at or below it; firms in countries without a score are left out. " + GROUP_ROWS +
          " Columns 1–3 have no Group row, because the sector fixed effects already give each sector its own average. "
          "Talk and walk ranks are centred on 0.5. Table 10 shows columns 1, 2, 4 and 5. Control variables as in Table 6. "
          "Standard errors clustered by firm in brackets. " + STARS, [5.4] + [2.6] * 6, pad=0.3, gap=3,
          groups=[("", 1), ("Environmentally sensitive sectors (1–3)", 3), ("Stakeholder-oriented countries (4–6)", 3)],
          vline_after=3)
    doc.save(path)
    print("Saved", path.relative_to(ROOT))


if __name__ == "__main__":
        build(R / "tables_for_manuscript.docx")
        build_appendix(R / "tables_appendix.docx")
