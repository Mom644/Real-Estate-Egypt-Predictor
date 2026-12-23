"""SQL data-source tests.

SQL Server itself is NOT available in the test environment. These tests build a SQLite stand-in whose tables
and columns follow RealEstateDB_PartB_Populate4.sql, filled from the CSV with the same DISTINCT logic, then run
the app's real query/loader code through the same DB-API calls. They verify the loader logic and that analytics
match the CSV; they do not exercise ODBC or T-SQL.
"""
import sqlite3

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import data_loader

DDL = """
CREATE TABLE dbo.City(city_id INTEGER PRIMARY KEY, city_name TEXT);
CREATE TABLE dbo.Town(town_id INTEGER PRIMARY KEY, city_id INT, town_name TEXT);
CREATE TABLE dbo.District(district_id INTEGER PRIMARY KEY, town_id INT, district_name TEXT);
CREATE TABLE dbo.Subdistrict(subdistrict_id INTEGER PRIMARY KEY, district_id INT, subdistrict_name TEXT);
CREATE TABLE dbo.ListingCategory(category_id INTEGER PRIMARY KEY, category_name TEXT);
CREATE TABLE dbo.CompletionStatus(completion_status_id INTEGER PRIMARY KEY, completion_status_name TEXT);
CREATE TABLE dbo.FurnishedStatus(furnished_id INTEGER PRIMARY KEY, furnished_name TEXT);
CREATE TABLE dbo.ListingLevel(level_id INTEGER PRIMARY KEY, level_name TEXT);
CREATE TABLE dbo.Listing(listing_id INTEGER PRIMARY KEY, subdistrict_id INT, category_id INT, completion_status_id INT,
  furnished_id INT, level_id INT, price_egp REAL, area_sqm REAL, bedrooms INT, bathrooms INT, latitude REAL,
  longitude REAL, is_new_construction INT, is_direct_from_developer INT);
"""


def open_db(path):
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ? AS dbo", (str(path),))
    return con


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("sql") / "realestate.db"
    csv = pd.read_csv("data/cleaned_real_estate.csv", encoding="utf-8-sig")
    con = open_db(path)
    con.executescript(DDL)
    ids = {}

    def lookup(table, idcol, namecol, values):
        for v in sorted({str(x).strip() for x in values}):
            cur = con.execute(f"INSERT INTO dbo.{table}({namecol}) VALUES (?)", (v,))
            ids[(table, v)] = cur.lastrowid

    lookup("ListingCategory", "category_id", "category_name", csv.category)
    lookup("CompletionStatus", "completion_status_id", "completion_status_name", csv.completion_status)
    lookup("FurnishedStatus", "furnished_id", "furnished_name", csv.furnished)
    lookup("ListingLevel", "level_id", "level_name", csv.listing_level)
    lookup("City", "city_id", "city_name", csv.city)
    for city, town in csv[["city", "town"]].drop_duplicates().itertuples(index=False):
        ids[("Town", city, town)] = con.execute("INSERT INTO dbo.Town(city_id,town_name) VALUES (?,?)", (ids[("City", city)], town)).lastrowid
    for city, town, dist in csv[["city", "town", "district"]].drop_duplicates().itertuples(index=False):
        ids[("District", city, town, dist)] = con.execute("INSERT INTO dbo.District(town_id,district_name) VALUES (?,?)", (ids[("Town", city, town)], dist)).lastrowid
    for city, town, dist, sub in csv[["city", "town", "district", "subdistrict"]].drop_duplicates().itertuples(index=False):
        ids[("Sub", city, town, dist, sub)] = con.execute("INSERT INTO dbo.Subdistrict(district_id,subdistrict_name) VALUES (?,?)", (ids[("District", city, town, dist)], sub)).lastrowid

    rows = csv.assign(lat=csv.lat.round(6), lon=csv.lon.round(6), price_egp=csv.price_egp.round(2)).drop_duplicates(
        subset=["city", "town", "district", "subdistrict", "category", "completion_status", "furnished",
                "listing_level", "price_egp", "area_value", "bedrooms", "bathrooms", "lat", "lon"])
    for r in rows.itertuples(index=False):
        con.execute("INSERT INTO dbo.Listing(subdistrict_id,category_id,completion_status_id,furnished_id,level_id,price_egp,"
                    "area_sqm,bedrooms,bathrooms,latitude,longitude,is_new_construction,is_direct_from_developer) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,0,0)",
                    (ids[("Sub", r.city, r.town, r.district, r.subdistrict)], ids[("ListingCategory", r.category)],
                     ids[("CompletionStatus", r.completion_status)], ids[("FurnishedStatus", r.furnished)],
                     ids[("ListingLevel", r.listing_level)], r.price_egp, r.area_value, int(r.bedrooms), int(r.bathrooms), r.lat, r.lon))
    con.commit(); con.close()
    return path


@pytest.fixture()
def sql_mode(monkeypatch, db_path):
    monkeypatch.setenv("DATA_SOURCE", "sqlserver")
    monkeypatch.setattr(data_loader, "_connect", lambda: open_db(db_path))


def test_connection_string_builder():
    env = {"DB_SERVER": r"localhost\SQLEXPRESS", "DB_NAME": "RealEstateDB", "DB_DRIVER": "ODBC Driver 17 for SQL Server"}
    cs = data_loader.build_connection_string(env)
    assert "SERVER=localhost\\SQLEXPRESS" in cs and "DATABASE=RealEstateDB" in cs and "Trusted_Connection=yes" in cs
    assert "TrustServerCertificate=yes" in cs and "PWD" not in cs
    sqlauth = data_loader.build_connection_string({**env, "DB_USER": "sa", "DB_PASSWORD": "p;w}d"})
    assert "UID=sa" in sqlauth and "PWD={p;w}}d}" in sqlauth and "Trusted_Connection" not in sqlauth
    legacy = data_loader.build_connection_string({**env, "DB_DRIVER": "SQL Server"})
    assert "Encrypt" not in legacy and "TrustServerCertificate" not in legacy
    with pytest.raises(RuntimeError, match="DB_SERVER"):
        data_loader.build_connection_string({})


def test_sql_load_matches_csv_load(sql_mode, monkeypatch):
    sql = data_loader.load_dataset()
    monkeypatch.setenv("DATA_SOURCE", "csv")
    csv = data_loader.load_dataset()
    assert sql.quality["source"] == "sqlserver" and csv.quality["source"] == "csv"
    assert len(sql.df) == len(csv.df)
    for s in ("buy", "rent"):
        a, b = sql.df[sql.df.category == s], csv.df[csv.df.category == s]
        assert len(a) == len(b)
        assert a.price_egp.sum() == pytest.approx(b.price_egp.sum(), rel=1e-9)
        assert a.price_egp.median() == b.price_egp.median()
        assert a.district.nunique() == b.district.nunique() and a.town.nunique() == b.town.nunique()
        assert a.subdistrict.nunique() == b.subdistrict.nunique()
    assert sql.df.bedrooms.dtype.kind == "i"


def test_api_runs_on_sql_data(sql_mode):
    import main
    with TestClient(main.app) as c:
        h = c.get("/health").json()
        assert h["data_source"] == "sqlserver" and h["listings_used"] > 10000
        k = c.get("/analytics/overview", params={"sector": "buy"}).json()["data"]["kpis"]
        raw = pd.read_csv("data/cleaned_real_estate.csv", encoding="utf-8-sig").drop_duplicates()
        d = raw[(raw.category == "buy") & (raw.price_egp > 0) & (raw.area_value > 0)]
        assert k["total_listings"] == len(d)
        assert k["median_price"] == pytest.approx(d.price_egp.median(), abs=1)
        assert c.get("/analytics/filters").status_code == 200
        notes = c.get("/analytics/overview").json()["data"]["quality"]["dataset"]["notes"]
        assert any("SQL Server" in n for n in notes)


def test_null_bedrooms_are_excluded_not_counted_as_zero(sql_mode, db_path, monkeypatch):
    before = data_loader.load_dataset()
    con = open_db(db_path)
    rid = con.execute("SELECT MIN(listing_id) FROM dbo.Listing").fetchone()[0]
    con.execute("UPDATE dbo.Listing SET bedrooms = NULL WHERE listing_id = ?", (rid,)); con.commit()
    try:
        after = data_loader.load_dataset()
        assert len(after.df) == len(before.df) - 1 and after.quality["invalid_rows_removed"] >= 1
    finally:
        con.execute("UPDATE dbo.Listing SET bedrooms = 3 WHERE listing_id = ?", (rid,)); con.commit(); con.close()


def test_connection_failure_message(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "sqlserver")
    def boom(): raise OSError("server not found")
    monkeypatch.setattr(data_loader, "_connect", boom)
    with pytest.raises(RuntimeError, match="DATA_SOURCE=csv"):
        data_loader.load_dataset()
    monkeypatch.setenv("DATA_SOURCE", "oracle")
    with pytest.raises(RuntimeError, match="csv' or 'sqlserver"):
        data_loader.load_dataset()
