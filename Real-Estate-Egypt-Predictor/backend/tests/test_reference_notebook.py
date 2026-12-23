"""Runs ONLY when your real model files are in backend/models/.

Reproduces the example from the notebook (cell 30), whose saved output was:
  Predicted 7,318,470 EGP, lower 4,371,063, upper 12,253,313
"""
import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAVE = (ROOT / "models/xgb_buy.joblib").exists() and (ROOT / "models/xgb_rent.joblib").exists()


@pytest.mark.skipif(not HAVE, reason="real model files not present in backend/models/")
def test_matches_notebook_example():
    from data_loader import init_dataset
    from prediction import Predictor
    p = Predictor(init_dataset()); p.load_all()
    assert p.models["buy"].loaded, p.models["buy"].reason
    out = p.estimate({"lat": 30.0254, "lon": 31.4913, "bedrooms": 3, "bathrooms": 2, "area_value": 150,
                      "city": "Cairo", "town": "New Cairo City", "district": "The 5th Settlement",
                      "subdistrict": "5th Settlement", "completion_status": "completed",
                      "furnished": "NO", "listing_level": "standard"}, "buy")
    assert out["predicted_price"] == pytest.approx(7318470, rel=0.002)
    assert out["interval_low"] == pytest.approx(4371063, rel=0.002)
    assert out["interval_high"] == pytest.approx(12253313, rel=0.002)
