"""build_database.py loading logic, run against a SQLite stand-in that has the same tables, unique
constraints and qmark SQL. SQL Server itself and pyodbc are NOT exercised here."""
import sqlite3

import pandas as pd
import pytest

import build_database as bd
import data_loader
from tests.test_sqlserver_loader import DDL

CSV = "data/cleaned_real_estate.csv"


def db(path):
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ? AS dbo", (str(path),))
    return con


def fresh(path):
    con = db(path)
    con.executescript(DDL)
    # same uniqueness SQL Server enforces: a clash would make the real load fail
    for tbl, cols in (("City", "city_name"), ("Town", "city_id,town_name"), ("District", "town_id,district_name"),
                      ("Subdistrict", "district_id,subdistrict_name"), ("ListingCategory", "category_name"),
                      ("CompletionStatus", "completion_status_name"), ("FurnishedStatus", "furnished_name"),
                      ("ListingLevel", "level_name")):
        con.execute(f"CREATE UNIQUE INDEX dbo.ux_{tbl} ON {tbl}({cols})")
    return con


@pytest.fixture(scope="module")
def tables():
    return bd.prepare(pd.read_csv(CSV, encoding="utf-8-sig"))


def test_prepared_counts_match_part_b_expectations(tables):
    e = tables["expected"]
    assert (e["Listing"], e["City"], e["Town"], e["District"], e["Subdistrict"]) == (16926, 2, 35, 311, 987)


def test_load_inserts_everything_and_reads_back(tables, tmp_path, monkeypatch):
    con = fresh(tmp_path / "a.db")
    counts = bd.load(con.cursor(), tables)
    con.commit()
    assert counts == tables["expected"]
    # the app's own SQL loader reads it back and matches the CSV loader
    monkeypatch.setattr(data_loader, "_connect", lambda: db(tmp_path / "a.db"))
    monkeypatch.setenv("DATA_SOURCE", "sqlserver")
    sql = data_loader.load_dataset()
    monkeypatch.setenv("DATA_SOURCE", "csv")
    csv = data_loader.load_dataset()
    assert len(sql.df) == len(csv.df)
    for s in ("buy", "rent"):
        a, b = sql.df[sql.df.category == s], csv.df[csv.df.category == s]
        assert len(a) == len(b) and a.price_egp.sum() == pytest.approx(b.price_egp.sum(), rel=1e-9)
        assert a.subdistrict.nunique() == b.subdistrict.nunique()


def test_reset_reloads_without_duplicates(tables, tmp_path):
    con = fresh(tmp_path / "b.db")
    bd.load(con.cursor(), tables)
    con.commit()
    counts = bd.load(con.cursor(), tables, reset=True)
    assert counts == tables["expected"]


def test_case_variants_do_not_break_unique_constraints(tmp_path):
    df = pd.read_csv(CSV, encoding="utf-8-sig").head(40).copy()
    df.loc[df.index[:5], "city"] = df.loc[df.index[:5], "city"].str.upper()     # 'CAIRO' vs 'Cairo'
    df.loc[df.index[5:9], "furnished"] = df.loc[df.index[5:9], "furnished"].str.lower()
    t = bd.prepare(df)
    con = fresh(tmp_path / "c.db")
    counts = bd.load(con.cursor(), t)
    assert counts["City"] == len({c.casefold() for c in df.city}) and counts["Listing"] == len(t["listings"])


def test_exact_duplicates_are_removed(tmp_path):
    df = pd.read_csv(CSV, encoding="utf-8-sig").head(30)
    t = bd.prepare(pd.concat([df, df.iloc[:10]]))
    assert len(t["listings"]) == len(bd.prepare(df)["listings"])
