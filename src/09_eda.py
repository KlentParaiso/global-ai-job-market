"""
Phase 4 - Exploratory analysis of the NextGig SQLite database.

Runs the named queries in sql/eda_queries.sql, adds medians that SQLite cannot compute
directly, saves each result to reports/eda/tables/ and draws the charts in reports/eda/figures/.
Read-only: the role-family view is a TEMP view and nothing is written to the database.
OWID is not used (private until its licence is confirmed).

    python src/09_eda.py
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/eda"
TABLES, FIGS = OUT / "tables", OUT / "figures"
TABLES.mkdir(parents=True, exist_ok=True)
FIGS.mkdir(parents=True, exist_ok=True)
MIN_N = 30
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)

# ------------------------------------------------------------------ run SQL
sql_text = (ROOT / "sql/eda_queries.sql").read_text(encoding="utf-8")
blocks = re.split(r"^-- name: (\w+)\s*$", sql_text, flags=re.M)[1:]
queries = dict(zip(blocks[::2], blocks[1::2]))

con = sqlite3.connect(f"file:{ROOT / 'data/processed/nextgig.sqlite'}?mode=ro", uri=True)
con.executescript(queries.pop("create_role_family"))
R = {name: pd.read_sql_query(sql, con) for name, sql in queries.items()}
con.close()


def median_table(df, by, value="salary_mid"):
    g = df.groupby(by)[value]
    t = pd.DataFrame({"n": g.size(), "p25": g.quantile(0.25), "median": g.median(), "p75": g.quantile(0.75)})
    t["small_sample"] = t.n < MIN_N
    return t.round(0).reset_index()


# Duplicate comparison: add annual medians to the SQL counts
d = R.pop("duplicate_salary_rows")
d = pd.concat([d.assign(segment=d.ai_category), d[d.is_ai_broad == 1].assign(segment="Broad AI (incl. core)"),
               d.assign(segment="All postings")])
med = d.groupby(["population", "segment"]).salary_mid.median().rename("annual_median_usd").reset_index()
R["duplicate_comparison"] = R["duplicate_comparison"].merge(med, on=["population", "segment"])

# Salary medians by role family (AI segments vs Not AI), and AI premium within role
s = R.pop("salary_rows")
s["segment"] = s.ai_category
R["salary_by_role"] = median_table(s, ["role_family", "segment"])
# Sensitivity: ~90% of valid annual salaries are US postings; US-only medians for comparison
R["salary_us_only"] = median_table(s[s.country_iso3 == "USA"], ["segment"]).merge(
    median_table(s, ["segment"])[["segment", "n", "median"]].rename(columns={"n": "n_all", "median": "median_all"}))

for name, df in R.items():
    df.to_csv(TABLES / f"{name}.csv", index=False, encoding="utf-8")
print(f"Saved {len(R)} tables to {TABLES.relative_to(ROOT)}")

# ------------------------------------------------------------------ charts
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

CORE, BROAD, NOTAI = "#257de0", "#f47230", "#9c9c9c"   # validated categorical slots 1-2 + neutral
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
SEG_COLOR = {"Core AI": CORE, "Broad AI only": BROAD, "Not AI": NOTAI}
SOURCE = "Source: NextGig multi-ATS job postings snapshot (June 2026), CC BY 4.0. Distinct postings (possible duplicates excluded)."
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9.5, "text.color": INK, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK, "axes.edgecolor": GRID, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "figure.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white",
})


def finish(fig, name, title, subtitle, note=SOURCE, note_y=-0.02):
    fig.suptitle(title, x=0.01, ha="left", fontsize=12.5, fontweight="bold", y=1.085)
    fig.text(0.01, 1.03, subtitle, ha="left", va="top", fontsize=9.5, color=INK2)
    fig.text(0.01, note_y, note, ha="left", va="top", fontsize=7.5, color=INK2)
    fig.savefig(FIGS / f"{name}.png")
    plt.close(fig)


def hbar_axis(ax):
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.invert_yaxis()


# 1. Role mix of core vs broad-only AI postings
r = R["roles"].pivot(index="role_family", columns="segment", values="postings").fillna(0)
r = r.loc[r.sum(axis=1).sort_values(ascending=False).index]
pct = r / r.sum() * 100
fig, ax = plt.subplots(figsize=(8.5, 4.6))
y = range(len(r))
for off, seg in [(-0.19, "Core AI"), (0.19, "Broad AI only")]:
    bars = ax.barh([i + off for i in y], pct[seg], height=0.36, color=SEG_COLOR[seg], label=f"{seg} (n={int(r[seg].sum()):,})")
    for b, n in zip(bars, r[seg]):
        if n == 0:
            continue
        lab = f"{int(n)}" + (" (n<30)" if n < MIN_N else "")
        ax.text(b.get_width() + 0.4, b.get_y() + b.get_height() / 2, lab, va="center", fontsize=8, color=INK2)
ax.set_yticks(list(y), r.index)
ax.set_xlabel("% of the segment's postings (labels = postings)")
hbar_axis(ax)
ax.legend(frameon=False, loc="lower right")
finish(fig, "fig1_ai_roles", "Core AI is mostly engineering; broad-only AI is spread across business roles",
       "Role family from job title. Core and broad-only AI are separate, non-overlapping groups.")

# 2. Countries: volume and share (two panels, separate axes)
c = R["countries"].dropna(subset=["country_iso3"]).head(10)
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.5, 4.2), sharey=True)
a1.barh(c.country_name, c.core_ai_postings, color=CORE, height=0.6)
a2.barh(c.country_name, c.core_ai_share_pct, color=CORE, height=0.6)
for ax, col, fmt in [(a1, "core_ai_postings", "{:,.0f}"), (a2, "core_ai_share_pct", "{:.1f}%")]:
    for i, (v, small) in enumerate(zip(c[col], c.small_ai_sample)):
        ax.text(v, i, " " + fmt.format(v) + (" (n<30)" if small else ""), va="center", fontsize=8, color=INK2)
    hbar_axis(ax) if ax is a1 else ax.grid(axis="y", visible=False)
a2.tick_params(axis="y", length=0)
a2.spines["left"].set_visible(False)
a1.set_xlabel("Core AI postings")
a2.set_xlabel("Core AI share of the country's postings")
a1.set_xlim(0, c.core_ai_postings.max() * 1.25)
a2.set_xlim(0, c.core_ai_share_pct.max() * 1.35)
unknown = R["countries"][R["countries"].country_iso3.isna()].core_ai_postings.iloc[0]
finish(fig, "fig2_countries", "The US has the most core AI postings; India and Singapore have the highest share",
       f"Top 10 countries by core AI postings. {unknown} core AI postings have no country and are excluded.",
       SOURCE + " Shares reflect the employers in this snapshot, not national markets.")

# 3. Core AI skills vs all postings
k = R["skills"][R["skills"].segment == "Core AI"].head(15)
fig, ax = plt.subplots(figsize=(8, 5))
ax.barh(k.skill_name, k.pct_of_segment, color=CORE, height=0.6, label="Core AI postings")
ax.scatter(k.pct_of_all_postings, k.skill_name, color=INK2, s=22, zorder=3, label="All postings")
for i, (v, n) in enumerate(zip(k.pct_of_segment, k.postings)):
    ax.text(v + 0.6, i, f"{v:.0f}%  ({n})", va="center", fontsize=8, color=INK2)
hbar_axis(ax)
ax.set_xlabel("% of postings that list skills")
ax.legend(frameon=False, loc="lower right")
n_core = int(R["skill_pairs"].core_with_skills.iloc[0])
finish(fig, "fig3_core_skills", "Python appears in 46% of core AI postings, 15× its rate in the whole snapshot",
       f"Top 15 skills in core AI postings that list skills (n={n_core:,}). Grey dot = share among all postings.")

# 4. Median annual USD salary by role family and by level
sr = R["salary_by_role"]
sl = R["salary_by_level"].rename(columns={"postings_with_range": "n", "p25_mid": "p25", "median_mid": "median", "p75_mid": "p75"})
sl = sl[~sl.job_level.isin(["Unknown", "All levels", "Intern", "Executive"])]
order_role = (sr[sr.segment == "Not AI"].sort_values("median", ascending=False).role_family.tolist())
order_role = [x for x in order_role if x not in ("AI training & annotation", "AI/ML engineering")]
order_role = ["AI/ML engineering"] + order_role
order_lvl = ["Entry", "Mid", "Senior", "Lead/Staff/Principal", "Manager/Director"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 5), gridspec_kw={"width_ratios": [1.25, 1]})
for ax, df, key, order in [(a1, sr, "role_family", order_role), (a2, sl, "job_level", order_lvl)]:
    for off, seg in [(-0.22, "Core AI"), (0, "Broad AI only"), (0.22, "Not AI")]:
        d = df[df.segment == seg].set_index(key).reindex(order)
        for i, row in enumerate(d.itertuples()):
            if pd.isna(row.median) or row.n < 5:   # too few to plot
                continue
            small = row.n < MIN_N
            ax.plot([row.p25 / 1e3, row.p75 / 1e3], [i + off] * 2, color=SEG_COLOR[seg], lw=2, alpha=0.35)
            ax.scatter(row.median / 1e3, i + off, s=34, zorder=3, color="white" if small else SEG_COLOR[seg],
                       edgecolor=SEG_COLOR[seg], linewidth=1.6)
    ax.set_yticks(range(len(order)), order)
    hbar_axis(ax)
    ax.set_xlabel("Annual USD, thousands (dot = median, line = middle 50%)")
a1.set_title("By role family", loc="left", fontsize=10, color=INK)
a2.set_title("By job level", loc="left", fontsize=10, color=INK)
for seg, col in SEG_COLOR.items():
    a2.scatter([], [], color=col, s=34, label=seg)
a2.scatter([], [], color="white", edgecolor=INK2, s=34, label="Hollow = fewer than 30 postings")
a2.legend(frameon=False, loc="upper left", bbox_to_anchor=(-0.05, -0.13), ncol=2, fontsize=8)
finish(fig, "fig4_salary", "AI postings advertise higher pay within the same role family and level",
       "Valid USD annual salary ranges (midpoint), all countries; 90% are US postings. Advertised ranges, not actual pay.",
       SOURCE + " Groups with fewer than 5 postings are not plotted.", note_y=-0.12)

# 5. Entry-level and remote availability, overall and within software & data engineering
dc = R["duplicate_comparison"]
dc = dc[dc.population == "Excluding possible duplicates"].set_index("segment")
wr = R["within_role"]
sw = wr[wr.role_family == "Software & data engineering"].set_index("segment")
groups = [("All roles", [("Core AI", dc.loc["Core AI"]), ("Broad AI only", dc.loc["Broad AI only"]), ("Not AI", dc.loc["Not AI"])]),
          ("Software & data\nengineering titles", [("Broad AI (incl. core)", sw.loc["Broad AI (incl. core)"]), ("Not AI", sw.loc["Not AI"])])]
fig, axes = plt.subplots(1, 2, figsize=(10, 3.9), sharey=False)
for ax, metric, label in [(axes[0], "entry_pct_of_known", "Entry-level or intern"), (axes[1], "remote_pct_of_known", "Fully remote")]:
    x, ticks, labels = 0, [], []
    for gname, items in groups:
        start = x
        for seg, row in items:
            col = SEG_COLOR.get(seg, "#7fb1ea")
            ax.bar(x, row[metric], color=col, width=0.7)
            ax.text(x, row[metric] + 0.6, f"{row[metric]:.0f}%", ha="center", fontsize=8.5)
            ticks.append(x); labels.append(seg.replace(" (incl. core)", "\n(incl. core)").replace("Broad AI only", "Broad AI\nonly"))
            x += 1
        ax.text((start + x - 1) / 2, -0.22, gname, transform=ax.get_xaxis_transform(), ha="center", fontsize=8.5, color=INK2)
        x += 0.6
    ax.set_xticks(ticks, labels, fontsize=8)
    ax.grid(axis="x", visible=False)
    ax.tick_params(axis="x", length=0)
    ax.set_title(f"{label} (% of postings where known)", loc="left", fontsize=10)
finish(fig, "fig5_entry_remote", "AI postings are about 4× as likely to be remote, and far less likely to be entry-level",
       "Shares exclude postings with an unknown level or work model. Right-hand pair in each panel compares the same role family.",
       note_y=-0.1)

# 6. Employer concentration and the effect of duplicate flags
co = R["companies"].head(12).copy()
dup_by_co = pd.read_sql_query(
    """SELECT c.company_name, SUM(p.is_ai_core) AS core_all_rows FROM fact_posting p
       JOIN dim_company c USING (company_id) GROUP BY c.company_name""",
    sqlite3.connect(f"file:{ROOT / 'data/processed/nextgig.sqlite'}?mode=ro", uri=True))
co = co.merge(dup_by_co, on="company_name")
co["label"] = co.company_name.replace({"Remote": "Remote (the company)"})
fig, ax = plt.subplots(figsize=(8, 4.8))
y = range(len(co))
ax.barh([i - 0.19 for i in y], co.core_all_rows, height=0.36, color="#a8c9f0", label="All rows")
ax.barh([i + 0.19 for i in y], co.core_ai_postings, height=0.36, color=CORE, label="Excluding possible duplicates")
for i, (a, b) in enumerate(zip(co.core_all_rows, co.core_ai_postings)):
    ax.text(a + 1, i - 0.19, f"{a}", va="center", fontsize=7.5, color=INK2)
    ax.text(b + 1, i + 0.19, f"{b}", va="center", fontsize=7.5, color=INK2)
ax.set_yticks(list(y), co.label)
hbar_axis(ax)
ax.set_xlabel("Core AI postings")
ax.legend(frameon=False, loc="lower right")
top10 = R["companies"].cumulative_core_share_pct.iloc[9]
finish(fig, "fig6_companies", f"Ten employers account for {top10:.0f}% of core AI postings",
       f"Top 12 employers by core AI postings ({int(R['companies'].companies_with_ai.iloc[0]):,} employers have at least one broad AI posting).",
       SOURCE.replace(" Distinct postings (possible duplicates excluded).", ""))
print(f"Saved 6 charts to {FIGS.relative_to(ROOT)}")
