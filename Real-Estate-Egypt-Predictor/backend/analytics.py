"""Aggregated, chart-ready analytics computed from the cleaned CSV."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd

from data_loader import SECTORS, get_dataset

MIN_GROUP = 5          # minimum listings for a location to appear in an average ranking
SCATTER_MAX = 1000


@dataclass(frozen=True)
class Filters:
    sector: str = "buy"
    district: Optional[str] = None
    town: Optional[str] = None
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_area: Optional[float] = None
    max_area: Optional[float] = None
    bedrooms: Optional[int] = None
    furnished: Optional[str] = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


def _r(x, nd=0):
    return None if x is None or pd.isna(x) else round(float(x), nd)


def sector_df(sector: str) -> pd.DataFrame:
    df = get_dataset().df
    return df[df["category"] == sector]


def apply_filters(f: Filters, ignore: tuple[str, ...] = ()) -> pd.DataFrame:
    df = sector_df(f.sector)
    m = pd.Series(True, index=df.index)
    if f.district and "district" not in ignore:
        m &= df["district"] == f.district
    if f.town and "town" not in ignore:
        m &= df["town"] == f.town
    if f.min_price is not None:
        m &= df["price_egp"] >= f.min_price
    if f.max_price is not None:
        m &= df["price_egp"] <= f.max_price
    if f.min_area is not None:
        m &= df["area_value"] >= f.min_area
    if f.max_area is not None:
        m &= df["area_value"] <= f.max_area
    if f.bedrooms is not None:
        m &= df["bedrooms"] == f.bedrooms
    if f.furnished:
        m &= df["furnished"] == f.furnished
    return df[m]


def _label(v):  # user-facing label for the "Unknown" category
    return "Not specified" if v == "Unknown" else v


def _group_stats(df: pd.DataFrame, by: str) -> pd.DataFrame:
    g = df.groupby(by, observed=True)
    out = g.agg(count=("price_egp", "size"), avg_price=("price_egp", "mean"),
                median_price=("price_egp", "median"),
                avg_price_per_sqm=("price_per_sqm", "mean"),
                median_price_per_sqm=("price_per_sqm", "median")).reset_index()
    return out


def _records(df: pd.DataFrame, cols_round: dict) -> list[dict]:
    rows = []
    for rec in df.to_dict("records"):
        rows.append({k: (_r(v, cols_round[k]) if k in cols_round else v) for k, v in rec.items()})
    return rows


def _empty(f: Filters) -> dict:
    return {"empty": True, "filters": f.as_dict()}


# ---------------------------------------------------------------- overview
@lru_cache(maxsize=256)
def overview(f: Filters) -> dict:
    d = apply_filters(f)
    if d.empty:
        return _empty(f)
    kpis = {
        "total_listings": int(len(d)),
        "avg_price": _r(d.price_egp.mean()),
        "median_price": _r(d.price_egp.median()),
        "min_price": _r(d.price_egp.min()),
        "max_price": _r(d.price_egp.max()),
        "avg_area": _r(d.area_value.mean(), 1),
        "avg_price_per_sqm": _r(d.price_per_sqm.mean()),
        "median_price_per_sqm": _r(d.price_per_sqm.median()),
        "districts": int(d.district.nunique()),
        "towns": int(d.town.nunique()),
    }
    q = get_dataset().quality
    return {
        "empty": False, "filters": f.as_dict(), "currency": "EGP", "kpis": kpis,
        "price_basis": "Listing (asking) prices — not completed transaction prices.",
        "quality": {
            "extreme_values_in_selection": int(d.is_extreme_price.sum()),
            "dataset": q,
        },
    }


# ------------------------------------------------------------------ prices
def _histogram(s: pd.Series, bins: int = 12) -> list[dict]:
    lo, hi = float(s.min()), float(s.max())
    cap = float(s.quantile(0.99))
    if cap <= lo or cap >= hi:
        cap = hi
    if cap <= lo:
        return [{"start": lo, "end": hi, "count": int(len(s)), "overflow": False}]
    edges = np.linspace(lo, cap, bins + 1)
    out = []
    for i in range(bins):
        a, b = edges[i], edges[i + 1]
        last = i == bins - 1
        n = int(((s >= a) & ((s <= b) if last and cap == hi else (s < b))).sum())
        out.append({"start": _r(a), "end": _r(b), "count": n, "overflow": False})
    if cap < hi:  # the top 1% is shown as one explicit bucket instead of being dropped
        out.append({"start": _r(cap), "end": _r(hi), "count": int((s > cap).sum()), "overflow": True})
    return out


@lru_cache(maxsize=256)
def prices(f: Filters) -> dict:
    d = apply_filters(f)
    if d.empty:
        return _empty(f)

    by_district = _group_stats(d, "district")
    by_district = by_district[by_district["count"] >= MIN_GROUP]
    avg_price = by_district.sort_values("avg_price", ascending=False).head(15)
    ppsm = by_district.sort_values("avg_price_per_sqm", ascending=False).head(15)
    rd = {"avg_price": 0, "median_price": 0, "avg_price_per_sqm": 0, "median_price_per_sqm": 0}

    sc = d.sample(min(len(d), SCATTER_MAX), random_state=42)[["area_value", "price_egp", "bedrooms"]]

    bed = []
    for b, g in d.groupby("bedrooms"):
        q1, med, q3 = g.price_egp.quantile([0.25, 0.5, 0.75])
        bed.append({"bedrooms": int(b), "count": int(len(g)), "q1": _r(q1), "median": _r(med),
                    "q3": _r(q3), "avg": _r(g.price_egp.mean())})

    fur = _group_stats(d, "furnished")
    fur["furnished"] = fur["furnished"].map(_label)

    comp = d[d.completion_status != "Unknown"]
    comp_stats = _group_stats(comp, "completion_status") if not comp.empty else pd.DataFrame()
    comp_ok = len(comp_stats) >= 2

    return {
        "empty": False, "filters": f.as_dict(), "currency": "EGP",
        "histogram": _histogram(d.price_egp),
        "avg_price_by_district": _records(avg_price, rd),
        "avg_price_per_sqm_by_district": _records(ppsm, rd),
        "min_listings_per_district": MIN_GROUP,
        "scatter": {"points": [{"area": _r(a, 1), "price": _r(p), "bedrooms": int(b)}
                               for a, p, b in sc.itertuples(index=False)],
                    "shown": int(len(sc)), "total": int(len(d))},
        "by_bedrooms": bed,
        "by_furnished": _records(fur, rd),
        "by_completion_status": {
            "available": bool(comp_ok),
            "reason": None if comp_ok else "Completion status is not specified for this selection.",
            "rows": _records(comp_stats, rd) if comp_ok else [],
        },
    }


# --------------------------------------------------------------- locations
@lru_cache(maxsize=256)
def locations(f: Filters) -> dict:
    d = apply_filters(f)
    if d.empty:
        return _empty(f)
    rd = {"avg_price": 0, "median_price": 0, "avg_price_per_sqm": 0, "median_price_per_sqm": 0}
    dist = _group_stats(d, "district")
    top_avg = dist[dist["count"] >= MIN_GROUP].sort_values("avg_price", ascending=False).head(10)
    towns = _group_stats(d, "town").sort_values("count", ascending=False)
    top_towns = towns.head(10)

    dc = dist.sort_values("count", ascending=False)
    head = dc.head(10)[["district", "count"]]
    rest = int(dc["count"].iloc[10:].sum())
    distribution = [{"district": r.district, "count": int(r.count)} for r in head.itertuples()]
    if rest:
        distribution.append({"district": "All other districts", "count": rest})

    return {
        "empty": False, "filters": f.as_dict(), "currency": "EGP",
        "top_districts_by_avg_price": _records(top_avg, rd),
        "top_towns_by_listings": _records(top_towns, rd),
        "district_distribution": distribution,
        "district_price_comparison": _records(
            dc.head(8).sort_values("median_price", ascending=False), rd),
        "min_listings_per_district": MIN_GROUP,
    }


# -------------------------------------------------------------- properties
@lru_cache(maxsize=256)
def properties(f: Filters) -> dict:
    d = apply_filters(f)
    if d.empty:
        return _empty(f)

    def dist(col, label=lambda v: v):
        vc = d[col].value_counts().sort_index() if d[col].dtype != object else d[col].value_counts()
        return [{"name": label(k), "count": int(v)} for k, v in vc.items()]

    edges = list(range(0, 325, 25))
    cut = pd.cut(d.area_value, bins=edges, right=False)
    area = [{"name": f"{int(i.left)}–{int(i.right)}", "count": int(n)}
            for i, n in cut.value_counts(sort=False).items() if n > 0]
    over = int((d.area_value >= 300).sum())
    if over:
        area.append({"name": "300+", "count": over})

    return {
        "empty": False, "filters": f.as_dict(),
        "bedrooms": [{"name": int(k), "count": int(v)} for k, v in d.bedrooms.value_counts().sort_index().items()],
        "bathrooms": [{"name": int(k), "count": int(v)} for k, v in d.bathrooms.value_counts().sort_index().items()],
        "area": area,
        "furnished": dist("furnished", _label),
        "listing_level": dist("listing_level"),
        "completion_status": dist("completion_status", _label),
    }


# ------------------------------------------------------------- comparisons
@lru_cache(maxsize=256)
def comparisons(f: Filters) -> dict:
    d = apply_filters(f)
    if d.empty:
        return _empty(f)
    rd = {"avg_price": 0, "median_price": 0, "avg_price_per_sqm": 0, "median_price_per_sqm": 0}
    city = _group_stats(d, "city").sort_values("count", ascending=False)
    town = _group_stats(d[d.groupby("town")["town"].transform("size") >= MIN_GROUP], "town")
    town = town.sort_values("count", ascending=False).head(8)

    # Buy vs Rent side by side, respecting the location filters only (they are not comparable in price).
    sectors = []
    for s in SECTORS:
        x = apply_filters(Filters(sector=s, district=f.district, town=f.town))
        if not x.empty:
            sectors.append({"sector": s, "count": int(len(x)), "median_price": _r(x.price_egp.median()),
                            "median_area": _r(x.area_value.median(), 1),
                            "median_price_per_sqm": _r(x.price_per_sqm.median())})
    return {"empty": False, "filters": f.as_dict(), "currency": "EGP",
            "by_city": _records(city, rd), "by_town": _records(town, rd), "sectors": sectors,
            "sector_note": "Buy and rent prices use different scales; compare listing counts and areas, not prices."}


# ----------------------------------------------------------------- filters
@lru_cache(maxsize=8)
def filter_options(sector: str) -> dict:
    d = sector_df(sector)
    dist = d.groupby("district").size().sort_values(ascending=False)
    town = d.groupby("town").size().sort_values(ascending=False)
    pairs = d[["town", "district"]].drop_duplicates()
    return {
        "sector": sector,
        "towns": [{"name": k, "count": int(v)} for k, v in town.items()],
        "districts": [{"name": k, "count": int(v)} for k, v in dist.items()],
        "district_town": [{"town": t, "district": x} for t, x in pairs.itertuples(index=False)],
        "price_range": {"min": _r(d.price_egp.min()), "max": _r(d.price_egp.max())},
        "area_range": {"min": _r(d.area_value.min()), "max": _r(d.area_value.max())},
        "bedrooms": sorted(int(x) for x in d.bedrooms.unique()),
        "furnished": [{"value": v, "label": _label(v)} for v in sorted(d.furnished.unique())],
    }


def clear_caches() -> None:
    """Call whenever the dataset is (re)loaded so no stale aggregate survives."""
    for fn in (overview, prices, locations, properties, comparisons, filter_options):
        fn.cache_clear()
