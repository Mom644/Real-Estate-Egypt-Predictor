"""Analytics checked against independent pandas calculations on the raw CSV."""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

CSV = "data/cleaned_real_estate.csv"


@pytest.fixture(scope="module")
def client():
    import main
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(scope="module")
def raw():
    df = pd.read_csv(CSV, encoding="utf-8-sig").drop_duplicates()
    return df[(df.price_egp > 0) & (df.area_value > 0)]


def data(client, path, **params):
    r = client.get(path, params=params)
    assert r.status_code == 200, r.text
    return r.json()["data"]


@pytest.mark.parametrize("sector", ["buy", "rent"])
def test_overview_matches_direct_calculation(client, raw, sector):
    d = raw[raw.category == sector]
    k = data(client, "/analytics/overview", sector=sector)["kpis"]
    assert k["total_listings"] == len(d)
    assert k["avg_price"] == pytest.approx(d.price_egp.mean(), abs=1)
    assert k["median_price"] == pytest.approx(d.price_egp.median(), abs=1)
    assert k["min_price"] == d.price_egp.min() and k["max_price"] == d.price_egp.max()
    assert k["avg_area"] == pytest.approx(d.area_value.mean(), abs=0.1)
    assert k["avg_price_per_sqm"] == pytest.approx((d.price_egp / d.area_value).mean(), abs=1)
    assert k["districts"] == d.district.nunique() and k["towns"] == d.town.nunique()


def test_filters_match_direct_calculation(client, raw):
    d = raw[(raw.category == "buy") & (raw.town == "New Cairo City") & (raw.bedrooms == 3)
            & (raw.price_egp >= 5e6) & (raw.price_egp <= 9e6) & (raw.area_value >= 120) & (raw.area_value <= 200)
            & (raw.furnished == "NO")]
    o = data(client, "/analytics/overview", sector="buy", town="New Cairo City", bedrooms=3,
             min_price=5e6, max_price=9e6, min_area=120, max_area=200, furnished="NO")
    assert o["kpis"]["total_listings"] == len(d) > 0
    assert o["kpis"]["median_price"] == pytest.approx(d.price_egp.median(), abs=1)


def test_empty_selection(client):
    o = data(client, "/analytics/overview", sector="buy", min_price=1e9)
    assert o["empty"] is True
    for p in ("prices", "locations", "properties", "comparisons"):
        assert data(client, f"/analytics/{p}", sector="buy", min_price=1e9)["empty"] is True


def test_invalid_filter_ranges(client):
    assert client.get("/analytics/overview", params={"min_price": 10, "max_price": 5}).status_code == 422
    assert client.get("/analytics/overview", params={"sector": "lease"}).status_code == 422
    assert client.get("/analytics/overview", params={"furnished": "MAYBE"}).status_code == 422


def test_histogram_and_distributions_sum_to_total(client):
    p = data(client, "/analytics/prices", sector="rent")
    n = data(client, "/analytics/overview", sector="rent")["kpis"]["total_listings"]
    assert sum(b["count"] for b in p["histogram"]) == n          # nothing silently dropped
    pr = data(client, "/analytics/properties", sector="rent")
    for key in ("bedrooms", "bathrooms", "area", "furnished", "listing_level"):
        assert sum(x["count"] for x in pr[key]) == n, key
    assert sum(x["count"] for x in p["by_furnished"]) == n


def test_district_averages(client, raw):
    d = raw[raw.category == "buy"]
    g = d.groupby("district").price_egp.agg(["mean", "size"])
    g = g[g["size"] >= 5].sort_values("mean", ascending=False)
    rows = data(client, "/analytics/prices", sector="buy")["avg_price_by_district"]
    assert rows[0]["district"] == g.index[0]
    assert rows[0]["avg_price"] == pytest.approx(g["mean"].iloc[0], abs=1)
    assert [r["avg_price"] for r in rows] == sorted((r["avg_price"] for r in rows), reverse=True)


def test_completion_status_only_meaningful_for_buy(client):
    assert data(client, "/analytics/prices", sector="buy")["by_completion_status"]["available"] is True
    assert data(client, "/analytics/prices", sector="rent")["by_completion_status"]["available"] is False


def test_no_private_fields_in_any_response(client):
    import json
    blob = ""
    for p in ("overview", "prices", "locations", "properties", "comparisons", "filters"):
        blob += json.dumps(data(client, f"/analytics/{p}")).lower()
    blob += json.dumps(client.get("/locations").json()).lower()
    for bad in ("email", "phone", "agent", "contact"):
        assert bad not in blob


def test_filter_options(client):
    o = data(client, "/analytics/filters", sector="buy")
    assert o["bedrooms"] == sorted(o["bedrooms"]) and len(o["districts"]) > 100
    assert o["price_range"]["min"] > 0
