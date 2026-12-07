"""Run the queries in sql/analysis.sql, save each result as CSV and draw the README charts."""
import re
import sqlite3
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DB_PATH = "data/ottawa_311.db"
RESULTS = Path("results")
ASSETS = Path("assets")
BLUE = "#1f5f8b"


def read_queries(path="sql/analysis.sql"):
    text = Path(path).read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\S+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip().rstrip(";") for i in range(1, len(parts), 2)}


def run_all():
    RESULTS.mkdir(exist_ok=True)
    out = {}
    with sqlite3.connect(DB_PATH) as con:
        for name, sql in read_queries().items():
            df = pd.read_sql_query(sql, con)
            df.to_csv(RESULTS / f"{name}.csv", index=False)
            out[name] = df
            print(f"\n== {name} ({len(df)} rows)")
            print(df.head(12).to_string(index=False))
    return out


def style(ax, title, xlabel=""):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x" if ax.get_ylabel() == "" else "y", alpha=0.3)


def charts(res):
    ASSETS.mkdir(exist_ok=True)

    # 1. monthly volume of the 5 biggest categories (last month is partial, so it is dropped)
    m = res["03_monthly_volume"]
    m = m[m["month"] < m["month"].max()]
    top = res["02_requests_by_category"]["category"].head(5).tolist()
    pv = m[m["category"].isin(top)].pivot(index="month", columns="category", values="requests")[top]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    pv.plot(ax=ax, linewidth=2)
    ax.set_ylabel("Requests per month")
    style(ax, "Monthly 311 requests, 5 largest categories")
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout(); fig.savefig(ASSETS / "monthly_volume.png", dpi=150); plt.close(fig)

    # 2. requests per 1,000 residents by ward
    w = res["06_requests_per_1000_residents"].sort_values("per_1000_residents")
    colors = {"Urban": BLUE, "Suburban": "#7aa6c2", "Rural": "#c9a227"}
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh(w["ward_name"], w["per_1000_residents"], color=w["sector"].map(colors))
    for s, c in colors.items():
        ax.bar(0, 0, color=c, label=s)
    ax.legend(frameon=False, loc="lower right")
    style(ax, "311 requests per 1,000 residents by ward (2025)", "Requests per 1,000 residents")
    fig.tight_layout(); fig.savefig(ASSETS / "requests_per_1000_by_ward.png", dpi=150); plt.close(fig)

    # 3. median resolution time by category
    r = res["05_resolution_time_by_category"].sort_values("median_days")
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(r["category"], r["median_days"], color=BLUE)
    for y, v in enumerate(r["median_days"]):
        ax.text(v, y, f" {v:g}", va="center", fontsize=9)
    style(ax, "Median days to resolve a request", "Days (resolved requests)")
    fig.tight_layout(); fig.savefig(ASSETS / "resolution_time.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    charts(run_all())
