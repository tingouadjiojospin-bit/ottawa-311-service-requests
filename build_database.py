"""Download the City of Ottawa 311 open data, clean it and load it into SQLite.

Outputs:
  data/ottawa_311.db                      SQLite database (tables: service_requests, wards)
  data/powerbi/service_requests.parquet   clean fact table for Power BI
  data/powerbi/wards.csv                  ward dimension (name, sector, 2021 population)
"""
import json
import re
import sqlite3
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

BASE_URL = "https://311opendatastorage.blob.core.windows.net/311data/"
FILES = ["311opendata_lastyear.csv", "311opendata_currentyear.csv"]
CENSUS_URL = "https://www.arcgis.com/sharing/rest/content/items/8f75667abca94de8a7d4c467c3bc6f81/data"
WARDS_URL = ("https://services.arcgis.com/G6F8XLCl5KtAlZ2G/arcgis/rest/services/Wards_2022_2026/"
             "FeatureServer/0/query?where=1%3D1&outFields=WARD,SECTOR_EN&returnGeometry=false&f=json")

RAW = Path("data/raw")
DB_PATH = Path("data/ottawa_311.db")
PBI = Path("data/powerbi")
NULL = chr(92) + "N"  # the city files use \N for missing values

CHANNEL_GROUPS = {
    "Web": "Online", "Portal Self Service": "Online", "Citizen Mobile": "Online", "Email": "Online",
    "Phone": "Phone", "Voice In": "Phone",
    "Walk-In": "In person", "Counter": "In person",
    "Dispatch": "City staff", "Data In": "City staff", "Presidency": "City staff",
}


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        path.write_bytes(urllib.request.urlopen(req, timeout=300).read())
    return path


def english(col):
    # most text fields are "English | French", keep the English part
    return col.str.split(" | ", regex=False).str[0].str.strip()


def load_requests():
    frames = []
    for name in FILES:
        df = pd.read_csv(download(BASE_URL + name, RAW / name), encoding="utf-8-sig",
                         dtype=str, on_bad_lines="warn")
        df.columns = [c.split(" | ")[0].strip() for c in df.columns]
        frames.append(df)
    raw = pd.concat(frames, ignore_index=True).replace(NULL, np.nan)
    raw = raw.drop_duplicates("Service Request ID", keep="last")

    df = pd.DataFrame({
        "request_id": raw["Service Request ID"].str.strip(),
        "status": raw["Status"].str.strip(),
        "category": english(raw["Type"]).fillna("Other"),
        "description": english(raw["Description"]).fillna("Not specified"),
        "channel": raw["Channel"].str.strip(),
        "ward": pd.to_numeric(raw["Ward"], errors="coerce").astype("Int64"),
        "opened_date": pd.to_datetime(raw["Opened Date"], errors="coerce"),
        "closed_date": pd.to_datetime(raw["Closed Date"], errors="coerce"),
        "latitude": pd.to_numeric(raw["Latitude"], errors="coerce"),
        "longitude": pd.to_numeric(raw["Longitude"], errors="coerce"),
    })
    df = df[df["opened_date"].notna()].copy()
    df["channel_group"] = df["channel"].map(CHANNEL_GROUPS).fillna("Other")
    days = (df["closed_date"] - df["opened_date"]).dt.days
    # In May 2026 the City closed a very large number of old requests in a few days
    # (up to 30 times a normal day). For these requests the closed date is not a real
    # resolution date, so they are flagged and left out of the resolution time.
    daily = df.loc[df["status"] == "Resolved", "closed_date"].value_counts()
    bulk_days = daily[daily > 10 * daily.median()].index
    df["bulk_closed"] = (df["status"] == "Resolved") & df["closed_date"].isin(bulk_days) & (days > 7)
    keep = (df["status"] == "Resolved") & (days >= 0) & ~df["bulk_closed"]
    df["resolution_days"] = days.where(keep).astype("Int64")
    df.loc[df["ward"].notna() & ~df["ward"].between(1, 24), "ward"] = pd.NA
    print("bulk closing days:", [f"{x:%Y-%m-%d}" for x in sorted(bulk_days)], "requests flagged:", int(df["bulk_closed"].sum()))
    return df.sort_values("opened_date").reset_index(drop=True)


def load_wards():
    census = pd.read_csv(download(CENSUS_URL, RAW / "census_2021_wards.csv"),
                         encoding="utf-8-sig", dtype=str)
    first = census.columns[0]
    pop_row = census[census[first].str.strip().str.startswith("Total - Age groups")].iloc[0]
    rows = []
    for col in census.columns[1:]:
        m = re.match(r"^(.*?)\s*-\s*Ward\s*(\d+)\s*$", col.strip())
        if m:
            rows.append({"ward": int(m.group(2)), "ward_name": m.group(1).strip(),
                         "population_2021": int(str(pop_row[col]).replace(",", ""))})
    wards = pd.DataFrame(rows)

    req = urllib.request.Request(WARDS_URL, headers={"User-Agent": "Mozilla/5.0"})
    feats = json.load(urllib.request.urlopen(req, timeout=60))["features"]
    sectors = pd.DataFrame([{"ward": int(f["attributes"]["WARD"]), "sector": f["attributes"]["SECTOR_EN"]}
                            for f in feats])
    return wards.merge(sectors, on="ward", how="left").sort_values("ward").reset_index(drop=True)


def save_sqlite(requests, wards):
    DB_PATH.unlink(missing_ok=True)
    out = requests.copy()
    for c in ["opened_date", "closed_date"]:
        out[c] = out[c].dt.strftime("%Y-%m-%d")
    with sqlite3.connect(DB_PATH) as con:
        con.executescript(Path("sql/schema.sql").read_text(encoding="utf-8"))
        wards.to_sql("wards", con, if_exists="append", index=False)
        out.to_sql("service_requests", con, if_exists="append", index=False, chunksize=50000)
        con.executescript(
            "CREATE INDEX idx_sr_category ON service_requests(category);"
            "CREATE INDEX idx_sr_ward ON service_requests(ward);"
            "CREATE INDEX idx_sr_opened ON service_requests(opened_date);"
        )


def save_powerbi(requests, wards):
    PBI.mkdir(parents=True, exist_ok=True)
    cols = ["request_id", "status", "category", "description", "channel", "channel_group",
            "ward", "opened_date", "closed_date", "resolution_days", "bulk_closed"]
    requests[cols].to_parquet(PBI / "service_requests.parquet", index=False)
    wards.to_csv(PBI / "wards.csv", index=False)


if __name__ == "__main__":
    requests = load_requests()
    wards = load_wards()
    save_sqlite(requests, wards)
    save_powerbi(requests, wards)
    print(f"{len(requests):,} requests from {requests.opened_date.min():%Y-%m-%d} "
          f"to {requests.opened_date.max():%Y-%m-%d}, {len(wards)} wards")
