import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Tests must not depend on the developer's .env or a live SQL Server: default to the CSV.
# (The SQL tests switch to a stand-in database explicitly with monkeypatch.)
os.environ["DATA_SOURCE"] = "csv"
