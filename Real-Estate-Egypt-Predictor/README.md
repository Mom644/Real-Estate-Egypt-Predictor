# Cairo Estate Predictor

React + FastAPI app that (1) estimates apartment prices with **your trained XGBRegressor models** and (2) shows a market dashboard computed from **your cleaned CSV**.

## Current status (read this first)

| Part | Status |
|---|---|
| Analytics API + Dashboard | Done. Tested against direct pandas calculations. Data source: CSV or SQL Server (see below). |
| Prediction API + form | Done. Your two model files are included in `backend/models/`. The notebook's own example reproduces exactly (7,318,470 EGP) and the API equals direct inference. If a model file is missing or fails verification, `/predict` answers `503` with the reason; no number is ever invented. |
| Frontend | Builds successfully (`vite build`). Not yet tested in a browser by the author. |

### Model files
Included: `backend/models/xgb_buy.joblib` and `backend/models/xgb_rent.joblib`, produced by the last notebook cell (`joblib.dump(xgb_models["buy"], ...)`).
Use the same library versions as training (pinned in `requirements.txt`: xgboost 3.4.1, scikit-learn 1.9.1), otherwise joblib may fail to load them.

### How prediction reproduces the notebook
- Each file is a sklearn **Pipeline** (`preprocessor` → `model`=XGBRegressor). The imputers, scaler and one-hot encoder live inside it and are reused as saved.
- The 9 engineered features (room ratios and distances to the three hubs) are computed **outside** the pipeline in the notebook, so `prediction.py` contains a verbatim port of `add_engineered_features`.
- The target is `log1p(price)`, so the output is converted with `expm1`. The interval uses the notebook's formula with `interval_log_radius`.
- At startup each model is verified: Pipeline structure, final step is `XGBRegressor`, the pipeline's input column names/order equal what the backend builds, and a self-check on 300 dataset rows (median error must be below 50%). Details at `GET /model-info`. A model that fails is refused with the reason.
- Values the encoder never saw in training (e.g. a rare subdistrict) are ignored by the one-hot encoder, and the user sees a warning. Inputs outside the training range also produce a warning.
- Training scope from the notebook: buy ≥ 500,000 EGP; rent 3,000–500,000 EGP. The dashboard still shows all listings and says how many fall outside that scope.
- `tests/test_reference_notebook.py` reproduces the notebook's own example (7,318,470 EGP) and runs automatically once your files are present.

## Windows setup (PowerShell, VS Code)

### Backend
```powershell
cd Cairo-Estate-Predictor\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --port 8000
```
Check http://127.0.0.1:8000/health and http://127.0.0.1:8000/docs.
Pin `xgboost==3.4.1` and `scikit-learn==1.9.1` if you want the exact training versions.

### Frontend (new terminal)
```powershell
cd Cairo-Estate-Predictor\frontend
npm install
copy .env.example .env            # VITE_API_BASE_URL=http://127.0.0.1:8000
npm run dev
```
Open http://localhost:5173.

Optional: put a photo at `frontend/public/hero.jpg` to layer it into the home hero.

## Creating the SQL Server database (RealEstateDB)

If `RealEstateDB` does not exist on your server yet, one command creates it and loads the CSV (no SSMS Import Wizard needed). From `backend`, venv active:

```powershell
python -m pip install -r requirements.txt
python build_database.py --server "DESKTOP-7IGGREM\SQLEXPRESS"
```
It runs `database/RealEstateDB_PartA_Create.sql`, loads the lookups, the location hierarchy and the listings (exact duplicates removed, same rules as `RealEstateDB_PartB_Populate4.sql`), prints a table of row counts against what the CSV should give (16926 listings, 2 cities, 35 towns, 311 districts, 987 subdistricts) and saves the working connection into `.env`. Options: `--sql-login`, `--reset` (reload rows), `--slow` (plain inserts if the bulk insert complains). Running it again on a filled database changes nothing.

## Using the SQL Server database (RealEstateDB)

The backend can read its data from your `RealEstateDB` tables instead of the CSV. It reads the tables created and filled by `RealEstateDB_PartB_Populate4.sql` (Listing, Subdistrict, District, Town, City and the four lookup tables), loads them into memory at startup, and everything else (dashboard, filters, prediction) works unchanged.

**Shortcut:** from `backend`, with the venv active, run `python setup_db.py` (add `--sql-login` if you use a SQL user). It tries your installed ODBC drivers against the local SQL Server, runs a real `SELECT COUNT(*) FROM dbo.Listing`, and writes the working `DB_SERVER` and `DB_DRIVER` into `.env` for you. The manual steps below are only needed if it cannot connect.

1. In SSMS, note the **server name** in the connect window (for example `localhost\SQLEXPRESS`) and whether you log in with Windows authentication or a SQL login.
2. Check that an ODBC driver is installed (PowerShell):
   ```powershell
   Get-OdbcDriver | Where-Object Name -like "*SQL Server*" | Select-Object Name
   ```
   Use the newest "ODBC Driver NN for SQL Server" you see. If there is none, install "Microsoft ODBC Driver 18 for SQL Server" from Microsoft, or use the built-in `SQL Server` driver as a fallback.
3. Install the new dependency (once): `python -m pip install -r requirements.txt` (adds `pyodbc`).
4. Edit `backend/.env` (copy from `.env.example` if you do not have one yet) and set:
   ```
   DATA_SOURCE=sqlserver
   DB_SERVER=localhost\SQLEXPRESS
   DB_NAME=RealEstateDB
   DB_DRIVER=ODBC Driver 17 for SQL Server
   ```
   Leave `DB_USER` empty for Windows authentication, or fill `DB_USER` and `DB_PASSWORD` for a SQL login.
5. Restart the backend and open http://127.0.0.1:8000/health. It must show `"data_source": "sqlserver"` and `listings_used` (about 16,9xx).

Notes:
- If the connection fails the backend stops with a message instead of silently using the CSV. Set `DATA_SOURCE=csv` to go back.
- Data is read once at startup. After changing rows in the database, restart the backend.
- The credentials live only in `backend/.env`, which is git-ignored. Only SELECT queries run, and no user input is placed in SQL.
- Prediction models still come from `backend/models/` and `data/model_metadata.json`.

## Using it
1. **Predict:** *Price Prediction* → choose Buy or Rent → pick city, town, district, subdistrict (latitude/longitude fill from the subdistrict) → area, bedrooms, bathrooms, furnishing, listing tier → *Estimate price*.
2. **Dashboard:** *Dashboard* → switch Buy/Rent listings.
3. **Filters:** change town, district, price, area, bedrooms or furnishing; KPIs and charts reload. *Reset filters* clears them. Impossible combinations show an empty state.

## API
`GET /health` · `/model-info` · `/features` · `/locations?sector=` · `POST /predict` · `GET /analytics/{overview|prices|locations|properties|comparisons|filters}` with `sector, district, town, min_price, max_price, min_area, max_area, bedrooms, furnished`.

## Data handling
Exact duplicate rows (240) counted once; rows with missing or non-positive price/area excluded from price statistics; very high values are **flagged, not removed**; buy and rent are never mixed in one average; prices are asking prices; the rent period is not in the data. Only whitelisted columns are loaded. The CSV has no contact fields.

## Tests
```powershell
cd backend
pytest -q
```
- `test_analytics.py` compares API output with independent pandas calculations on the raw CSV.
- `test_prediction.py` uses **throw-away stand-in pipelines trained inside the test** to check loading, feature engineering, API-vs-direct-inference parity, interval maths and 503/422 behaviour. It says nothing about your models' accuracy.
- `test_sqlserver_loader.py` checks the SQL loader against a SQLite stand-in with the same tables as your populate script. **It was not run against a real SQL Server.**
- `test_build_database.py` checks the loading logic of `build_database.py` on the same stand-in (counts, duplicates, case variants, reset). Also not run against a real SQL Server.
- `test_reference_notebook.py` runs against your real models (and is skipped if the files are absent). Last run: all 36 tests passed.
