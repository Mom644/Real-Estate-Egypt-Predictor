"""Prediction pipeline tests.

IMPORTANT: the models here are throw-away STAND-INS trained inside the test (small XGBoost pipelines built
exactly like the notebook's: ColumnTransformer + XGBRegressor, log1p target, engineered features outside).
They exercise the loader, feature engineering, API and error handling. They say nothing about YOUR models.
For your real files see test_reference_notebook.py.
"""
import json
import os

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

META = json.load(open("data/model_metadata.json"))
F, CATS, NUMS, HUBS = META["feature_cols"], META["categorical_cols"], META["numeric_base"], META["hubs"]


# ---- independent copy of the notebook's feature engineering (NOT imported from the backend) ----
def nb_haversine(lat, lon, hl, ho):
    la1, lo1, la2, lo2 = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float)), np.radians(hl), np.radians(ho)
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def nb_features(frame):
    out = frame.copy()
    b, ba, ar = out.bedrooms.astype(float), out.bathrooms.astype(float), out.area_value.astype(float)
    rb = b + ba
    out["rooms_plus_baths"] = rb
    out["has_zero_bedrooms"] = (b.fillna(0) == 0).astype("int8")
    out["area_per_bedroom"] = ar / b.where(b > 0)
    out["bathrooms_per_bedroom"] = ba / b.where(b > 0)
    out["area_per_room_bath"] = ar / rb.where(rb > 0)
    for n, (la, lo) in HUBS.items():
        out[f"dist_{n}_km"] = nb_haversine(out.lat, out.lon, la, lo)
    out["min_hub_dist_km"] = out[[f"dist_{n}_km" for n in HUBS]].min(axis=1)
    return out


NUM_COLS = NUMS + ["rooms_plus_baths", "has_zero_bedrooms", "area_per_bedroom", "bathrooms_per_bedroom",
                   "area_per_room_bath", *[f"dist_{n}_km" for n in HUBS], "min_hub_dist_km"]


def train_standin(sector, path):
    df = pd.read_csv("data/cleaned_real_estate.csv", encoding="utf-8-sig").drop_duplicates()
    df = df[df.category == sector]
    df = df[df.price_egp >= 500_000] if sector == "buy" else df[df.price_egp.between(3_000, 500_000)]
    df = df.sample(2500, random_state=1)
    X = nb_features(df[F])
    pre = ColumnTransformer([
        ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), NUM_COLS),
        ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                          ("onehot", OneHotEncoder(handle_unknown="ignore", min_frequency=10))]), CATS)])
    pipe = Pipeline([("preprocessor", pre), ("model", XGBRegressor(n_estimators=80, max_depth=5, random_state=0))])
    pipe.fit(X, np.log1p(df.price_egp))
    joblib.dump(pipe, path)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    d = tmp_path_factory.mktemp("models")
    train_standin("buy", d / "b.joblib")
    train_standin("rent", d / "r.joblib")
    os.environ["MODEL_BUY_PATH"], os.environ["MODEL_RENT_PATH"] = str(d / "b.joblib"), str(d / "r.joblib")
    import main
    with TestClient(main.app) as c:
        yield c
    os.environ.pop("MODEL_BUY_PATH"); os.environ.pop("MODEL_RENT_PATH")


def sample_payload(sector, i=5):
    df = pd.read_csv("data/cleaned_real_estate.csv", encoding="utf-8-sig")
    r = df[df.category == sector].iloc[i]
    p = {c: (r[c].item() if hasattr(r[c], "item") else r[c]) for c in F}
    p["sector"] = sector
    return p


def test_models_loaded_and_verified(client):
    info = client.get("/model-info").json()["data"]
    for s in ("buy", "rent"):
        m = info["models"][s]
        assert m["loaded"] and m["model_type"] == "XGBRegressor" and m["pipeline_steps"] == ["preprocessor", "model"]
        assert m["input_columns_verified_from_model"] and len(m["engineered_features"]) == 9
    assert info["models"]["buy"]["test_metrics"]["R2"] == pytest.approx(0.6192769586254261)   # from metadata


@pytest.mark.parametrize("sector,i", [("buy", 5), ("buy", 40), ("rent", 5), ("rent", 77)])
def test_api_matches_direct_inference(client, sector, i):
    p = sample_payload(sector, i)
    api = client.post("/predict", json=p)
    assert api.status_code == 200, api.text
    pipe = joblib.load(os.environ[f"MODEL_{sector.upper()}_PATH"])
    X = nb_features(pd.DataFrame([{c: p[c] for c in F}])[F])
    y = float(pipe.predict(X)[0])
    direct = max(0.0, float(np.expm1(y)))
    r = META["interval_log_radius"][sector]
    b = api.json()
    assert b["predicted_price"] == pytest.approx(direct, rel=1e-6, abs=1)
    assert b["interval_low"] == pytest.approx(max(0, np.expm1(max(0, y - r))), abs=1)
    assert b["interval_high"] == pytest.approx(np.expm1(y + r), abs=1)
    assert b["price_per_sqm"] == pytest.approx(b["predicted_price"] / p["area_value"], abs=1)


def test_invalid_requests(client):
    p = sample_payload("buy")
    for bad in ({"area_value": -5}, {"area_value": 0}, {"bedrooms": 99}, {"sector": "lease"}, {"lat": 10}):
        assert client.post("/predict", json={**p, **bad}).status_code == 422, bad
    assert client.post("/predict", json={k: v for k, v in p.items() if k != "district"}).status_code == 422
    r = client.post("/predict", json={**p, "district": "Atlantis"})
    assert r.status_code == 422 and r.json()["status"] == "error"
    other = "Sheikh Zayed City" if p["town"] != "Sheikh Zayed City" else "New Cairo City"
    assert client.post("/predict", json={**p, "town": other}).status_code == 422   # hierarchy mismatch


def test_missing_model_gives_503_never_a_fake_number(monkeypatch):
    monkeypatch.setenv("MODEL_BUY_PATH", "models/does_not_exist.joblib")
    monkeypatch.setenv("MODEL_RENT_PATH", "models/does_not_exist.joblib")
    import main
    with TestClient(main.app) as c:
        r = c.post("/predict", json=sample_payload("buy"))
        assert r.status_code == 503 and "not found" in r.json()["message"]
        assert "predicted_price" not in r.json()
        assert c.get("/health").json()["models"]["buy"]["loaded"] is False


def test_bare_xgbregressor_is_rejected(tmp_path, monkeypatch):
    df = pd.read_csv("data/cleaned_real_estate.csv", encoding="utf-8-sig").sample(300, random_state=1)
    m = XGBRegressor(n_estimators=3).fit(df[NUMS], df.price_egp)
    joblib.dump(m, tmp_path / "x.joblib")
    monkeypatch.setenv("MODEL_BUY_PATH", str(tmp_path / "x.joblib"))
    monkeypatch.setenv("MODEL_RENT_PATH", str(tmp_path / "x.joblib"))
    import main
    with TestClient(main.app) as c:
        r = c.post("/predict", json=sample_payload("buy"))
        assert r.status_code == 503 and "bare XGBRegressor" in r.json()["message"]


def test_pipeline_with_different_columns_is_rejected(tmp_path, monkeypatch):
    df = pd.read_csv("data/cleaned_real_estate.csv", encoding="utf-8-sig")
    df = df[df.category == "buy"].sample(600, random_state=1)[F]          # no engineered features
    pre = ColumnTransformer([("num", StandardScaler(), NUMS), ("cat", OneHotEncoder(handle_unknown="ignore"), CATS)])
    pipe = Pipeline([("preprocessor", pre), ("model", XGBRegressor(n_estimators=3))]).fit(df, np.log1p(np.arange(len(df)) + 1.0))
    joblib.dump(pipe, tmp_path / "x.joblib")
    monkeypatch.setenv("MODEL_BUY_PATH", str(tmp_path / "x.joblib"))
    monkeypatch.setenv("MODEL_RENT_PATH", str(tmp_path / "x.joblib"))
    import main
    with TestClient(main.app) as c:
        r = c.post("/predict", json=sample_payload("buy"))
        assert r.status_code == 503 and "Input columns mismatch" in r.json()["message"]
