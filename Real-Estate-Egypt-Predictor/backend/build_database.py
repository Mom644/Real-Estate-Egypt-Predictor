"""Create RealEstateDB on your SQL Server and load cleaned_real_estate.csv into it (no Import Wizard needed).

Run from the backend folder with the venv active:
    python build_database.py --server "DESKTOP-7IGGREM\\SQLEXPRESS"
Options:
    --sql-login   ask for a SQL user/password instead of Windows authentication
    --reset       delete the rows already in the tables and load again
    --slow        plain inserts (use if the fast bulk insert reports an error)
    --csv PATH    another CSV (default: data/cleaned_real_estate.csv)

What it does (same rules as RealEstateDB_PartB_Populate4.sql):
  1) runs ../database/RealEstateDB_PartA_Create.sql  (database, tables, view; never drops data)
  2) loads lookups, City > Town > District > Subdistrict and Listing, removing exact duplicate listings
  3) checks the row counts, then saves the working server/driver into backend/.env
"""
from __future__ import annotations

import getpass
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import setup_db
from data_loader import BASE_DIR, build_connection_string

PART_A = BASE_DIR.parent / "database" / "RealEstateDB_PartA_Create.sql"
TEXT = ["category", "completion_status", "furnished", "listing_level", "city", "town", "district", "subdistrict"]
DELETE_ORDER = ["Listing", "Subdistrict", "District", "Town", "City",
                "ListingCategory", "CompletionStatus", "FurnishedStatus", "ListingLevel"]


def cf(s: str) -> str:
    """SQL Server's default collation is case-insensitive, so 'Cairo' and 'cairo' are one value."""
    return s.casefold()


def _num(v, nd):
    return None if pd.isna(v) else round(float(v), nd)


def _int(v):
    return None if pd.isna(v) else int(v)


def _flag(v) -> int:
    return 1 if str(v) in ("True", "1", "true") else 0


def _unique(values) -> list[str]:
    seen, out = set(), []
    for v in values:
        if cf(v) not in seen:
            seen.add(cf(v))
            out.append(v)
    return out


def prepare(csv: pd.DataFrame) -> dict:
    """CSV -> the rows to insert in every table (mirrors the DISTINCT logic of Part B)."""
    d = csv.copy()
    for c in TEXT:
        d[c] = d[c].fillna("Unknown").astype(str).str.strip()
    t = {"lookups": {k: sorted(_unique(d[c]), key=cf) for k, c in
                     {"category": "category", "completion": "completion_status",
                      "furnished": "furnished", "level": "listing_level"}.items()}}
    t["cities"] = sorted(_unique(d["city"]), key=cf)
    loc = d[["city", "town", "district", "subdistrict"]].drop_duplicates()
    seen, towns, districts, subs = set(), [], [], []
    for city, town, dist, sub in loc.itertuples(index=False):
        for lst, key, row in ((towns, (cf(city), cf(town)), (city, town)),
                              (districts, (cf(city), cf(town), cf(dist)), (city, town, dist)),
                              (subs, (cf(city), cf(town), cf(dist), cf(sub)), (city, town, dist, sub))):
            if (len(key),) + key not in seen:
                seen.add((len(key),) + key)
                lst.append(row)
    t["towns"], t["districts"], t["subdistricts"] = towns, districts, subs

    listings, seen = [], set()
    for r in d.itertuples(index=False):
        row = (cf(r.city), cf(r.town), cf(r.district), cf(r.subdistrict), cf(r.category), cf(r.completion_status),
               cf(r.furnished), cf(r.listing_level), _num(r.price_egp, 2), _num(r.area_value, 2), _int(r.bedrooms),
               _int(r.bathrooms), _num(r.lat, 6), _num(r.lon, 6), _flag(r.is_new_construction), _flag(r.is_direct_from_dev))
        if row not in seen:                      # SELECT DISTINCT
            seen.add(row)
            listings.append(row)
    t["listings"] = listings
    t["expected"] = {"Listing": len(listings), "City": len(t["cities"]), "Town": len(towns),
                     "District": len(districts), "Subdistrict": len(subs)}
    return t


def _many(cur, sql, rows, chunk=2000):
    for i in range(0, len(rows), chunk):
        cur.executemany(sql, rows[i:i + chunk])


def _map(cur, sql, ncols):
    cur.execute(sql)
    return {tuple(cf(str(x)) for x in row[1:]) if ncols > 1 else cf(str(row[1])): row[0] for row in cur.fetchall()}


def load(cur, t: dict, reset: bool = False, fast: bool = True) -> dict:
    if fast:
        try:
            cur.fast_executemany = True          # pyodbc bulk insert; sqlite3 has no such attribute
        except AttributeError:
            pass
    if reset:
        for tbl in DELETE_ORDER:
            cur.execute(f"DELETE FROM dbo.{tbl}")
    L = t["lookups"]
    _many(cur, "INSERT INTO dbo.ListingCategory(category_name) VALUES (?)", [(n,) for n in L["category"]])
    _many(cur, "INSERT INTO dbo.CompletionStatus(completion_status_name) VALUES (?)", [(n,) for n in L["completion"]])
    _many(cur, "INSERT INTO dbo.FurnishedStatus(furnished_name) VALUES (?)", [(n,) for n in L["furnished"]])
    _many(cur, "INSERT INTO dbo.ListingLevel(level_name) VALUES (?)", [(n,) for n in L["level"]])
    cat = _map(cur, "SELECT category_id, category_name FROM dbo.ListingCategory", 1)
    comp = _map(cur, "SELECT completion_status_id, completion_status_name FROM dbo.CompletionStatus", 1)
    fur = _map(cur, "SELECT furnished_id, furnished_name FROM dbo.FurnishedStatus", 1)
    lev = _map(cur, "SELECT level_id, level_name FROM dbo.ListingLevel", 1)

    _many(cur, "INSERT INTO dbo.City(city_name) VALUES (?)", [(n,) for n in t["cities"]])
    city = _map(cur, "SELECT city_id, city_name FROM dbo.City", 1)
    _many(cur, "INSERT INTO dbo.Town(city_id, town_name) VALUES (?, ?)", [(city[cf(c)], n) for c, n in t["towns"]])
    town = _map(cur, "SELECT t.town_id, c.city_name, t.town_name FROM dbo.Town t JOIN dbo.City c ON c.city_id = t.city_id", 2)
    _many(cur, "INSERT INTO dbo.District(town_id, district_name) VALUES (?, ?)",
          [(town[(cf(c), cf(tn))], n) for c, tn, n in t["districts"]])
    dist = _map(cur, "SELECT d.district_id, c.city_name, t.town_name, d.district_name FROM dbo.District d "
                     "JOIN dbo.Town t ON t.town_id = d.town_id JOIN dbo.City c ON c.city_id = t.city_id", 3)
    _many(cur, "INSERT INTO dbo.Subdistrict(district_id, subdistrict_name) VALUES (?, ?)",
          [(dist[(cf(c), cf(tn), cf(dn))], n) for c, tn, dn, n in t["subdistricts"]])
    sub = _map(cur, "SELECT s.subdistrict_id, c.city_name, t.town_name, d.district_name, s.subdistrict_name "
                    "FROM dbo.Subdistrict s JOIN dbo.District d ON d.district_id = s.district_id "
                    "JOIN dbo.Town t ON t.town_id = d.town_id JOIN dbo.City c ON c.city_id = t.city_id", 4)

    rows = [(sub[(r[0], r[1], r[2], r[3])], cat[r[4]], comp[r[5]], fur[r[6]], lev[r[7]], *r[8:]) for r in t["listings"]]
    _many(cur, "INSERT INTO dbo.Listing(subdistrict_id, category_id, completion_status_id, furnished_id, level_id, "
               "price_egp, area_sqm, bedrooms, bathrooms, latitude, longitude, is_new_construction, "
               "is_direct_from_developer) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return count_rows(cur)


def count_rows(cur) -> dict:
    out = {}
    for tbl in ("Listing", "City", "Town", "District", "Subdistrict"):
        cur.execute(f"SELECT COUNT(*) FROM dbo.{tbl}")
        out[tbl] = int(cur.fetchone()[0])
    return out


def run_part_a(conn) -> None:
    text = PART_A.read_text(encoding="utf-8")
    cur = conn.cursor()
    for batch in re.split(r"^\s*GO\s*$", text, flags=re.M | re.I):
        if batch.strip():
            cur.execute(batch)
            try:
                while cur.nextset():
                    pass
            except Exception:
                pass
    cur.close()


def _connect(pyodbc_mod, server, driver, db, user, password, autocommit):
    env = {"DB_SERVER": server, "DB_DRIVER": driver, "DB_NAME": db, "DB_USER": user, "DB_PASSWORD": password}
    return pyodbc_mod.connect(build_connection_string(env), timeout=10, autocommit=autocommit)


def arg(name: str) -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[:-1] else ""


def main() -> int:
    try:
        import pyodbc
    except ImportError:
        print("pyodbc is not installed. Run:  python -m pip install -r requirements.txt")
        return 1
    server = arg("--server")
    if not server:
        print('Add your server name, e.g.  python build_database.py --server "DESKTOP-7IGGREM\\SQLEXPRESS"')
        return 1
    user = password = ""
    if "--sql-login" in sys.argv:
        user, password = input("SQL user name: ").strip(), getpass.getpass("SQL password: ")
    csv_path = Path(arg("--csv") or BASE_DIR / "data" / "cleaned_real_estate.csv")
    if not csv_path.exists() or not PART_A.exists():
        print(f"Missing file: {csv_path if not csv_path.exists() else PART_A}")
        return 1

    drivers = setup_db.order_drivers([d for d in pyodbc.drivers() if "SQL Server" in d])
    conn, used, last = None, None, ""
    for drv in drivers:
        try:
            conn, used = _connect(pyodbc, server, drv, "master", user, password, True), drv
            break
        except Exception as e:
            last = str(e).splitlines()[0][:250]
    if conn is None:
        print(f"Could not connect to {server}.\nLast error: {last}\nTry --sql-login if you log in to SSMS with a SQL user.")
        return 2
    print(f"Connected to {server} using '{used}'.")

    print("Creating the database and tables (Part A)...")
    run_part_a(conn)
    conn.close()

    tables = prepare(pd.read_csv(csv_path, encoding="utf-8-sig"))
    conn = _connect(pyodbc, server, used, "RealEstateDB", user, password, False)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM dbo.Listing")
    existing = int(cur.fetchone()[0])
    if existing and "--reset" not in sys.argv:
        print(f"RealEstateDB already holds {existing} listings. Nothing was changed (add --reset to reload).")
        counts = count_rows(cur)
    else:
        print(f"Loading {len(tables['listings'])} listings ...")
        try:
            counts = load(cur, tables, reset="--reset" in sys.argv, fast="--slow" not in sys.argv)
            conn.commit()
        except Exception as e:
            conn.rollback()
            print(f"Load failed and was rolled back: {str(e)[:400]}\nTry again with --slow.")
            return 3
    conn.close()

    ok = all(counts[k] == v for k, v in tables["expected"].items())
    print("\n  table        in database   expected from CSV")
    for k, v in tables["expected"].items():
        print(f"  {k:<12} {counts[k]:>11}   {v:>10}")
    print("\nAll counts match." if ok else "\nWARNING: counts differ from the CSV. Send me this output.")
    path = setup_db.write_env(server, used, user, password)
    print(f"Saved {path.name} (DATA_SOURCE=sqlserver). Now start the backend:\n  python -m uvicorn main:app --reload --port 8000")
    return 0 if ok else 4


if __name__ == "__main__":
    sys.exit(main())
