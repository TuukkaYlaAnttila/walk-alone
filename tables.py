"""Shared table layout for the regression scripts (09, 10, 11 and 11b). Not a step of its own.
"""

import pandas as pd


def stars(p):
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


def regression_table(models, labels):
    """Thesis-style table: one column per model; coefficient (stars) and standard error in brackets below."""
    rows = []
    for var, label in labels.items():
        coef_row, se_row = {"": label}, {"": ""}
        for name, m in models.items():
            t = m.tidy()
            if var in t.index:
                coef_row[name] = f"{t.loc[var, 'Estimate']:.3f}{stars(t.loc[var, 'Pr(>|t|)'])}"
                se_row[name] = f"({t.loc[var, 'Std. Error']:.3f})"
            else:
                coef_row[name], se_row[name] = "", ""
        if any(v for k, v in coef_row.items() if k):
            rows += [coef_row, se_row]
    rows.append({"": "Industry fixed effects", **{n: "Yes" for n in models}})
    rows.append({"": "Year fixed effects", **{n: "Yes" for n in models}})
    rows.append({"": "Observations (firm-years)", **{n: f"{m._N:,}" for n, m in models.items()}})
    rows.append({"": "Firms", **{n: f"{m._data.permid.nunique():,}" for n, m in models.items()}})
    rows.append({"": "R²", **{n: f"{m._r2:.3f}" for n, m in models.items()}})
    rows.append({"": "Within R²", **{n: f"{m._r2_within:.3f}" for n, m in models.items()}})
    return pd.DataFrame(rows)
