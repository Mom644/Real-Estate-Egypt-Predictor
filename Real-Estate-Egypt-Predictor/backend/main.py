from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

load_dotenv()

import analytics as an  # noqa: E402
from data_loader import SECTORS, get_dataset, init_dataset  # noqa: E402
from prediction import PredictionError, Predictor  # noqa: E402
from schemas import PredictRequest, PredictResponse  # noqa: E402

state: dict = {"predictor": None, "dataset_ok": False}


@asynccontextmanager
async def lifespan(app: FastAPI):
    ds = init_dataset()
    an.clear_caches()
    state["dataset_ok"] = True
    p = Predictor(ds)
    p.load_all()
    state["predictor"] = p
    yield


app = FastAPI(title="Cairo Estate Predictor API", version="1.0.0", lifespan=lifespan)

origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.exception_handler(PredictionError)
async def prediction_error_handler(_: Request, exc: PredictionError):
    return JSONResponse(status_code=exc.status_code, content={"status": "error", "message": exc.message})


def ok(data: dict) -> dict:
    return {"status": "success", "data": data}


def get_filters(
    sector: Literal["buy", "rent"] = "buy",
    district: Optional[str] = Query(None, max_length=120),
    town: Optional[str] = Query(None, max_length=80),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    min_area: Optional[float] = Query(None, ge=0),
    max_area: Optional[float] = Query(None, ge=0),
    bedrooms: Optional[int] = Query(None, ge=0, le=20),
    furnished: Optional[Literal["YES", "NO", "PARTLY", "Unknown"]] = None,
) -> an.Filters:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price cannot be greater than max_price")
    if min_area is not None and max_area is not None and min_area > max_area:
        raise HTTPException(422, "min_area cannot be greater than max_area")
    return an.Filters(sector, district or None, town or None, min_price, max_price, min_area, max_area, bedrooms, furnished)


# ------------------------------------------------------------------ system
@app.get("/health")
def health():
    p: Predictor = state["predictor"]
    q = get_dataset().quality
    return {"status": "ok", "dataset_loaded": state["dataset_ok"], "data_source": q["source"], "listings_used": q["rows_used"],
            "models": {s: {"loaded": p.models[s].loaded, "type": type(p.models[s].pipeline.named_steps["model"]).__name__ if p.models[s].pipeline else None}
                       for s in SECTORS}}


@app.get("/model-info")
def model_info():
    return ok(state["predictor"].info())


@app.get("/features")
def features():
    p: Predictor = state["predictor"]
    return ok({
        "feature_order": p.features,
        "numeric": {"lat": "float, 29.0–31.0", "lon": "float, 30.0–32.5", "bedrooms": "integer, 0–10",
                    "bathrooms": "integer, 0–10", "area_value": "float (m²), > 0 and ≤ 2000"},
        "categorical": {s: {c: p.categories[s][c] for c in p.categorical if c not in ("town", "district", "subdistrict")}
                        for s in SECTORS},
        "hierarchical": "city > town > district > subdistrict — see /locations",
        "sector": "buy | rent — selects which of your two models answers",
        "engineered_features": p.expected_input_columns[len(p.features):],
    })


@app.get("/locations")
def locations(sector: Literal["buy", "rent"] = "buy"):
    d = an.sector_df(sector)
    g = d.groupby(["city", "town", "district", "subdistrict"]).agg(
        lat=("lat", "median"), lon=("lon", "median"), count=("lat", "size")).reset_index()
    rows = [{"city": r.city, "town": r.town, "district": r.district, "subdistrict": r.subdistrict,
             "lat": round(float(r.lat), 6), "lon": round(float(r.lon), 6), "count": int(r.count)}
            for r in g.itertuples()]
    return ok({"sector": sector, "locations": rows,
               "note": "lat/lon are the median coordinates of listings in each subdistrict."})


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest):
    return state["predictor"].predict(req)


# --------------------------------------------------------------- analytics
@app.get("/analytics/overview")
def a_overview(f: an.Filters = Depends(get_filters)):
    return ok(an.overview(f))


@app.get("/analytics/prices")
def a_prices(f: an.Filters = Depends(get_filters)):
    return ok(an.prices(f))


@app.get("/analytics/locations")
def a_locations(f: an.Filters = Depends(get_filters)):
    return ok(an.locations(f))


@app.get("/analytics/properties")
def a_properties(f: an.Filters = Depends(get_filters)):
    return ok(an.properties(f))


@app.get("/analytics/comparisons")
def a_comparisons(f: an.Filters = Depends(get_filters)):
    return ok(an.comparisons(f))


@app.get("/analytics/filters")
def a_filters(sector: Literal["buy", "rent"] = "buy"):
    return ok(an.filter_options(sector))
