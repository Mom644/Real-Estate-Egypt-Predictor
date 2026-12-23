"""Dataset + metadata loading. The CSV is the single source for analytics."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
SECTORS = ("buy", "rent")

# Columns that are safe to expose / analyse. The CSV has no contact fields,
# but we whitelist anyway so nothing private can ever leak by accident.
KEEP_COLUMNS = [
    "category", "completion_status", "price_egp", "city", "town", "district",
    "subdistrict", "lat", "lon", "bedrooms", "bathrooms", "area_value",
    "furnished", "listing_level",
]


@dataclass
class Dataset:
    df: pd.DataFrame
    quality: dict
    metadata: dict


_dataset: Dataset | None = None


def _resolve(env_name: str, default: str) -> Path:
    p = Path(os.getenv(env_name, default))
    return p if p.is_absolute() else BASE_DIR / p


# Same shape as the CSV columns. Every table/column below is taken from RealEstateDB_PartB_Populate4.sql.
SQL_QUERY = """
SELECT cat.category_name          AS category,
       cs.completion_status_name  AS completion_status,
       l.price_egp                AS price_egp,
       c.city_name                AS city,
       t.town_name                AS town,
       d.district_name            AS district,
       sd.subdistrict_name        AS subdistrict,
       l.latitude                 AS lat,
       l.longitude                AS lon,
       l.bedrooms                 AS bedrooms,
       l.bathrooms                AS bathrooms,
       l.area_sqm                 AS area_value,
       f.furnished_name           AS furnished,
       lv.level_name              AS listing_level
FROM dbo.Listing l
JOIN dbo.Subdistrict sd       ON sd.subdistrict_id = l.subdistrict_id
JOIN dbo.District d           ON d.district_id = sd.district_id
JOIN dbo.Town t               ON t.town_id = d.town_id
JOIN dbo.City c               ON c.city_id = t.city_id
JOIN dbo.ListingCategory cat  ON cat.category_id = l.category_id
JOIN dbo.CompletionStatus cs  ON cs.completion_status_id = l.completion_status_id
JOIN dbo.FurnishedStatus f    ON f.furnished_id = l.furnished_id
JOIN dbo.ListingLevel lv      ON lv.level_id = l.level_id
"""


def _odbc_escape(v: str) -> str:
    return "{" + v.replace("}", "}}") + "}"


def build_connection_string(env=os.environ) -> str:
    """ODBC connection string from environment variables (nothing is hard-coded)."""
    if env.get("DB_CONNECTION_STRING"):
        return env["DB_CONNECTION_STRING"]
    server = env.get("DB_SERVER")
    if not server:
        raise RuntimeError("DB_SERVER is not set. Add it to backend/.env (see .env.example).")
    driver = env.get("DB_DRIVER", "ODBC Driver 17 for SQL Server")
    parts = [f"DRIVER={{{driver}}}", f"SERVER={server}", f"DATABASE={env.get('DB_NAME', 'RealEstateDB')}"]
    if env.get("DB_USER"):
        parts += [f"UID={env['DB_USER']}", f"PWD={_odbc_escape(env.get('DB_PASSWORD', ''))}"]
    else:
        parts.append("Trusted_Connection=yes")           # Windows authentication
    if "ODBC Driver" in driver:                           # these keywords are not understood by the legacy driver
        parts.append(f"Encrypt={env.get('DB_ENCRYPT', 'yes')}")
        parts.append(f"TrustServerCertificate={env.get('DB_TRUST_SERVER_CERT', 'yes')}")
    return ";".join(parts)


def _connect():
    import pyodbc  # imported lazily so CSV mode needs no ODBC driver
    return pyodbc.connect(build_connection_string(), timeout=int(os.getenv("DB_TIMEOUT", "10")))


def read_sql_listings(conn) -> pd.DataFrame:
    cur = conn.cursor()
    try:
        cur.execute(SQL_QUERY)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
    finally:
        cur.close()
    df = pd.DataFrame.from_records([tuple(r) for r in rows], columns=cols)
    for c in ("price_egp", "area_value", "lat", "lon", "bedrooms", "bathrooms"):
        df[c] = pd.to_numeric(df[c], errors="coerce")      # DECIMAL -> float, NULL -> NaN
    return df[KEEP_COLUMNS]


def _read_raw() -> tuple[pd.DataFrame, str]:
    source = os.getenv("DATA_SOURCE", "csv").strip().lower()
    if source == "sqlserver":
        try:
            conn = _connect()
        except Exception as e:
            raise RuntimeError(
                f"Cannot connect to SQL Server ({type(e).__name__}: {str(e)[:300]}). "
                "Check DB_SERVER / DB_NAME / DB_DRIVER in backend/.env, or set DATA_SOURCE=csv to use the CSV file."
            ) from None
        try:
            return read_sql_listings(conn), "sqlserver"
        finally:
            conn.close()
    if source != "csv":
        raise RuntimeError("DATA_SOURCE must be 'csv' or 'sqlserver'.")
    raw = pd.read_csv(_resolve("DATA_PATH", "data/cleaned_real_estate.csv"), encoding="utf-8-sig")
    return raw[KEEP_COLUMNS], "csv"


def load_dataset() -> Dataset:
    raw, source = _read_raw()
    meta = json.loads(_resolve("METADATA_PATH", "data/model_metadata.json").read_text(encoding="utf-8"))

    raw_rows = len(raw)
    df = raw[KEEP_COLUMNS].copy()

    # 1) exact duplicate rows (the dataset has no listing id)
    before = len(df)
    df = df.drop_duplicates()
    dup_removed = before - len(df)

    # 2) invalid numerics: missing or non-positive price/area. Missing is never treated as 0.
    for c in ("price_egp", "area_value", "lat", "lon"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("bedrooms", "bathrooms"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    valid = df["price_egp"].gt(0) & df["area_value"].gt(0) & df["bedrooms"].notna() & df["bathrooms"].notna()
    invalid_removed = int((~valid).sum())
    df = df[valid].copy()
    df[["bedrooms", "bathrooms"]] = df[["bedrooms", "bathrooms"]].astype(int)

    # 3) normalise empty categories
    for c in ("city", "town", "district", "subdistrict", "completion_status", "furnished", "listing_level"):
        df[c] = df[c].fillna("Unknown").astype(str).str.strip().replace("", "Unknown")
    df["category"] = df["category"].str.lower().str.strip()
    df = df[df["category"].isin(SECTORS)].copy()

    df["price_per_sqm"] = df["price_egp"] / df["area_value"]

    # 4) extreme values are FLAGGED (Q3 + 3*IQR within each sector) but never removed.
    df["is_extreme_price"] = False
    for s in SECTORS:
        m = df["category"] == s
        q1, q3 = df.loc[m, "price_egp"].quantile([0.25, 0.75])
        df.loc[m, "is_extreme_price"] = df.loc[m, "price_egp"] > q3 + 3 * (q3 - q1)
    df = df.reset_index(drop=True)

    buy_out = int(((df.category == "buy") & (df.price_egp < 500_000)).sum())
    rent_out = int(((df.category == "rent") & ~df.price_egp.between(3_000, 500_000)).sum())
    source_note = ("Data source: SQL Server database (tables of RealEstateDB). Exact duplicates were already removed "
                   "when the data was loaded into the database." if source == "sqlserver"
                   else "Data source: the cleaned CSV file.")
    quality = {
        "source": source,
        "raw_rows": int(raw_rows),
        "duplicates_removed": int(dup_removed),
        "invalid_rows_removed": invalid_removed,
        "rows_used": int(len(df)),
        "extreme_values_flagged_not_removed": {
            s: int(df.loc[df.category == s, "is_extreme_price"].sum()) for s in SECTORS
        },
        "notes": [
            source_note,
            "Exact duplicate rows were treated as duplicate listings and counted once.",
            "Rows with a missing or non-positive price or area, or missing bedrooms or bathrooms, were excluded from price statistics.",
            "Very high values (above Q3 + 3×IQR within the sector) are kept and only counted.",
            "All prices are listing (asking) prices, not completed transaction prices.",
            "The dataset does not state the rent period, so rent figures are shown as listed.",
            f"Your models were trained on buy listings of 500,000 EGP or more and rent listings of 3,000–500,000 EGP. "
            f"{buy_out} buy and {rent_out} rent listings fall outside that range; they stay in the dashboard.",
        ],
    }
    return Dataset(df=df, quality=quality, metadata=meta)


def init_dataset() -> Dataset:
    global _dataset
    _dataset = load_dataset()
    return _dataset


def get_dataset() -> Dataset:
    if _dataset is None:
        raise RuntimeError("Dataset not loaded")
    return _dataset
