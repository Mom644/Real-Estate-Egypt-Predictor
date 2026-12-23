"""Prediction layer around the user's pre-trained sklearn Pipelines (preprocessor + XGBRegressor).

Facts taken from the training notebook (Model_Training.ipynb):
  * each saved file is a sklearn Pipeline: ColumnTransformer ("preprocessor") -> XGBRegressor ("model")
  * the 9 engineered features are computed OUTSIDE the pipeline (add_engineered_features) -> ported verbatim below
  * target = log1p(price_egp)  ->  price = expm1(prediction)
  * interval: lower = expm1(max(0, y - r)), upper = expm1(y + r), r = interval_log_radius[sector]
  * training scope: BUY price >= 500,000 EGP; RENT price in [3,000 ; 500,000] EGP

Nothing is trained here. If a model file is missing or fails verification, /predict answers 503 with
the reason. It never falls back to an invented number.
"""
from __future__ import annotations

import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from xgboost import XGBRegressor

from data_loader import BASE_DIR, SECTORS, Dataset

BUY_MIN_EGP, RENT_MIN_EGP, RENT_MAX_EGP = 500_000, 3_000, 500_000   # from the notebook
SELF_CHECK_ROWS = 300
SELF_CHECK_MAX_MEDIAN_APE = 0.5


class PredictionError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def training_scope(df: pd.DataFrame, sector: str) -> pd.DataFrame:
    p = df["price_egp"]
    return df[p >= BUY_MIN_EGP] if sector == "buy" else df[p.between(RENT_MIN_EGP, RENT_MAX_EGP)]


# ---- ported verbatim from the notebook (cell 7) --------------------------------------------
def haversine_km(lat, lon, hub_lat, hub_lon):
    lat1 = np.radians(np.asarray(lat, dtype=float))
    lon1 = np.radians(np.asarray(lon, dtype=float))
    lat2 = np.radians(float(hub_lat))
    lon2 = np.radians(float(hub_lon))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def add_engineered_features(frame: pd.DataFrame, hubs: dict) -> pd.DataFrame:
    out = frame.copy()
    bedrooms = pd.to_numeric(out["bedrooms"], errors="coerce")
    bathrooms = pd.to_numeric(out["bathrooms"], errors="coerce")
    area = pd.to_numeric(out["area_value"], errors="coerce")
    rooms_plus_baths = bedrooms + bathrooms

    out["rooms_plus_baths"] = rooms_plus_baths
    out["has_zero_bedrooms"] = (bedrooms.fillna(0) == 0).astype("int8")
    out["area_per_bedroom"] = area / bedrooms.where(bedrooms > 0)
    out["bathrooms_per_bedroom"] = bathrooms / bedrooms.where(bedrooms > 0)
    out["area_per_room_bath"] = area / rooms_plus_baths.where(rooms_plus_baths > 0)
    for name, (hub_lat, hub_lon) in hubs.items():
        out[f"dist_{name}_km"] = haversine_km(out["lat"], out["lon"], hub_lat, hub_lon)
    distance_cols = [f"dist_{name}_km" for name in hubs]
    out["min_hub_dist_km"] = out[distance_cols].min(axis=1)
    return out
# ---------------------------------------------------------------------------------------------


def _extract_pipeline(obj) -> Pipeline:
    if isinstance(obj, XGBRegressor):
        raise ValueError("The file holds a bare XGBRegressor, but your notebook saved a full Pipeline "
                         "(preprocessor + model). Re-save with joblib.dump(xgb_models['buy'], ...).")
    if isinstance(obj, dict):
        found = {k: v for k, v in obj.items() if isinstance(v, Pipeline)}
        if len(found) != 1:
            raise ValueError(f"Expected exactly one Pipeline in the dict, found {list(found) or 'none'}.")
        obj = next(iter(found.values()))
    if not isinstance(obj, Pipeline):
        raise ValueError(f"Expected a sklearn Pipeline, got {type(obj).__name__}.")
    if not isinstance(obj.named_steps.get("preprocessor"), ColumnTransformer):
        raise ValueError("Pipeline has no ColumnTransformer step named 'preprocessor'.")
    if not isinstance(obj.named_steps.get("model"), XGBRegressor):
        raise ValueError(f"The final step 'model' is {type(obj.named_steps.get('model')).__name__}, not XGBRegressor.")
    return obj


class SectorModel:
    def __init__(self, sector: str, path: Path):
        self.sector, self.path = sector, path
        self.loaded = False
        self.reason: str | None = None
        self.pipeline: Pipeline | None = None
        self.input_columns_verified = False
        self.known_categories: dict[str, set[str]] = {}
        self.training_ranges: dict[str, tuple[float, float]] = {}
        self.self_check: dict | None = None


class Predictor:
    def __init__(self, dataset: Dataset):
        self.ds = dataset
        meta = dataset.metadata
        self.numeric = meta["numeric_base"]
        self.categorical = meta["categorical_cols"]
        self.features = meta["feature_cols"]
        self.hubs = {k: tuple(v) for k, v in meta["hubs"].items()}
        self.metrics = {m["Sector"].lower(): m for m in meta.get("test_metrics", [])}
        self.radius = meta.get("interval_log_radius", {})
        self.categories = {
            s: {c: sorted(dataset.df.loc[dataset.df.category == s, c].unique().tolist()) for c in self.categorical}
            for s in SECTORS
        }
        probe = add_engineered_features(pd.DataFrame([{**{c: 1.0 for c in self.numeric}, **{c: "x" for c in self.categorical}}])[self.features], self.hubs)
        self.expected_input_columns = list(probe.columns)
        self.models = {s: SectorModel(s, self._path(s)) for s in SECTORS}

    @staticmethod
    def _path(sector: str) -> Path:
        p = Path(os.getenv(f"MODEL_{sector.upper()}_PATH", f"models/xgb_{sector}.joblib"))
        return p if p.is_absolute() else BASE_DIR / p

    # ------------------------------------------------------------ loading
    def load_all(self) -> None:
        for s in SECTORS:
            self._load(self.models[s])

    def _load(self, sm: SectorModel) -> None:
        if not sm.path.exists():
            sm.reason = f"Model file not found: {sm.path.name}. Place your trained pipeline there."
            return
        try:
            pipe = _extract_pipeline(joblib.load(sm.path))
            names = getattr(pipe, "feature_names_in_", None)
            if names is not None:
                if list(names) != self.expected_input_columns:
                    raise ValueError(f"Input columns mismatch. Pipeline expects {list(names)}, "
                                     f"backend builds {self.expected_input_columns}.")
                sm.input_columns_verified = True
            sm.pipeline = pipe
            onehot = pipe.named_steps["preprocessor"].named_transformers_["cat"].named_steps["onehot"]
            sm.known_categories = {c: set(map(str, cats)) for c, cats in zip(self.categorical, onehot.categories_)}
            d = training_scope(self.ds.df[self.ds.df.category == sm.sector], sm.sector)
            sm.training_ranges = {c: (float(d[c].min()), float(d[c].max())) for c in self.numeric}
            self._self_check(sm, d)
            sm.loaded = True
        except Exception as e:  # keep the API alive; /predict reports the reason
            sm.pipeline, sm.loaded, sm.reason = None, False, f"{type(e).__name__}: {e}"

    def _self_check(self, sm: SectorModel, scope: pd.DataFrame) -> None:
        """Score real dataset rows (in the model's training scope) and compare with their listed prices.

        Catches wrong feature engineering / version drift. Rows may include training rows, so this is a
        sanity check, not a test metric.
        """
        sample = scope.sample(min(len(scope), SELF_CHECK_ROWS), random_state=0)
        X = self.build_frame(sample[self.features].to_dict("records"))
        pred = np.maximum(0, np.expm1(sm.pipeline.predict(X)))
        y = sample["price_egp"].to_numpy()
        med = float(np.median(np.abs(pred - y) / y))
        sm.self_check = {"rows": int(len(sample)), "median_abs_pct_error": round(med, 4),
                         "note": "Sanity check on dataset rows (may include training rows); not a test metric."}
        if not np.isfinite(med) or med > SELF_CHECK_MAX_MEDIAN_APE:
            raise ValueError(f"Self-check failed (median error {med:.0%}); refusing to serve this model.")

    # ---------------------------------------------------------- inference
    def build_frame(self, rows: list[dict]) -> pd.DataFrame:
        """Raw rows -> the exact frame the notebook fed to the pipeline (FEATURE_COLS + engineered)."""
        df = pd.DataFrame(rows)[self.features].copy()
        for c in self.numeric:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        for c in self.categorical:
            df[c] = df[c].fillna("Unknown").astype(str).str.strip()
            df.loc[df[c] == "", c] = "Unknown"
        return add_engineered_features(df, self.hubs)

    def _validate(self, req) -> None:
        for c in self.categorical:
            v = getattr(req, c)
            if v not in self.categories[req.sector][c]:
                raise PredictionError(f"'{v}' is not a known value for '{c}' in the {req.sector} dataset.")
        d = self.ds.df
        hit = d[(d.category == req.sector) & (d.city == req.city) & (d.town == req.town)
                & (d.district == req.district) & (d.subdistrict == req.subdistrict)]
        if hit.empty:
            raise PredictionError("This city / town / district / subdistrict combination does not exist in the dataset.")

    def estimate(self, row: dict, sector: str) -> dict:
        """Core inference (no dataset-hierarchy validation) — mirrors predict_apartment_price() in the notebook."""
        sm = self.models[sector]
        if not sm.loaded:
            raise PredictionError(f"The {sector.upper()} model is not available. {sm.reason}", 503)
        X = self.build_frame([row])
        log_pred = float(sm.pipeline.predict(X)[0])
        price = max(0.0, float(np.expm1(log_pred)))
        if price <= 0:
            raise PredictionError("The model returned a non-positive value for this input.", 422)
        out = {"sector": sector, "predicted_price": int(round(price)), "currency": "EGP",
               "price_per_sqm": int(round(price / float(row["area_value"])))}
        r = self.radius.get(sector)
        if r is not None:
            out["interval_low"] = int(round(max(0.0, float(np.expm1(max(0.0, log_pred - r))))))
            out["interval_high"] = int(round(float(np.expm1(log_pred + r))))
            out["interval_note"] = "Range calibrated in your notebook for about 90% nominal coverage."
        warnings = [
            f"'{row[c]}' ({c}) was not in the model's training data, so it was ignored. "
            "The estimate relies on the other fields." for c in self.categorical
            if str(row[c]) not in sm.known_categories.get(c, set())]
        warnings += [
            f"{c} = {row[c]} is outside the range seen in training ({sm.training_ranges[c][0]:g}–{sm.training_ranges[c][1]:g}); "
            "treat the estimate with extra caution." for c in self.numeric
            if not sm.training_ranges[c][0] <= float(row[c]) <= sm.training_ranges[c][1]]
        out["warnings"] = warnings
        return out

    def predict(self, req) -> dict:
        if not self.models[req.sector].loaded:
            return self.estimate(req.model_dump(), req.sector)   # raises the 503 with the reason
        self._validate(req)
        return self.estimate(req.model_dump(), req.sector)

    # --------------------------------------------------------------- info
    def info(self) -> dict:
        res = {}
        for s, sm in self.models.items():
            final = sm.pipeline.named_steps["model"] if sm.pipeline else None
            res[s] = {
                "loaded": sm.loaded, "reason": sm.reason, "file": sm.path.name,
                "model_type": type(final).__name__ if final else None,
                "pipeline_steps": [n for n, _ in sm.pipeline.steps] if sm.pipeline else None,
                "user_inputs": len(self.features), "feature_order": self.features,
                "engineered_features": self.expected_input_columns[len(self.features):],
                "input_columns_verified_from_model": sm.input_columns_verified,
                "target_scale": "log1p(price_egp) — prediction is converted with expm1",
                "training_scope": ("price >= 500,000 EGP" if s == "buy" else "price 3,000–500,000 EGP"),
                "self_check": sm.self_check, "test_metrics": self.metrics.get(s),
            }
        return {"models": res, "xgboost_runtime": xgboost.__version__, "sklearn_runtime": sklearn.__version__,
                "xgboost_trained_with": self.ds.metadata.get("xgboost_version"),
                "sklearn_trained_with": self.ds.metadata.get("sklearn_version")}
