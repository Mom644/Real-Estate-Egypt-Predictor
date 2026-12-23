import { useEffect, useState } from 'react'
import { getModelInfo } from '../services/predictionService'
import { errorMessage } from '../services/api'
import { ErrorBanner } from '../components/ui'
import { int } from '../utils/format'

export default function About() {
  const [info, setInfo] = useState(null)
  const [error, setError] = useState(null)
  useEffect(() => { getModelInfo().then(setInfo).catch((e) => setError(errorMessage(e))) }, [])

  return (
    <div className="container page">
      <div className="page-head"><h1>About the project</h1></div>
      <div className="prose">
        <p>
          Cairo Estate Predictor estimates apartment prices in Cairo and Giza and lets you explore the listing data behind
          those estimates. It is a machine-learning project turned into a web application: a React interface, a FastAPI
          service, and XGBoost regression models trained on a cleaned dataset of apartment listings.
        </p>
        <h2>The models</h2>
        <p>There is one XGBoost regressor for purchase listings and one for rental listings. They use the same twelve inputs: latitude, longitude, bedrooms, bathrooms, area, city, town, district, subdistrict, completion status, furnishing and listing tier.</p>
        <ErrorBanner message={error} />
        {info && (
          <div className="card" style={{ margin: '14px 0' }}>
            <h3>Held-out test results from your training run</h3>
            <table className="metric-table">
              <thead><tr><th>Sector</th><th>R²</th><th>MAE (EGP)</th><th>MAPE</th><th>WAPE</th></tr></thead>
              <tbody>
                {['buy', 'rent'].map((s) => { const m = info.models[s].test_metrics; return m && (
                  <tr key={s}><td>{s === 'buy' ? 'Buy' : 'Rent'}</td><td>{m.R2.toFixed(3)}</td><td>{int(m.MAE_EGP)}</td><td>{m['MAPE_%'].toFixed(1)}%</td><td>{m['WAPE_%'].toFixed(1)}%</td></tr>) })}
              </tbody>
            </table>
            <p className="muted small" style={{ marginTop: 10 }}>These figures are read from the metadata saved with the models, not computed in the browser.</p>
          </div>
        )}
        <h2>The data</h2>
        <p>The dashboard is computed from a cleaned CSV of apartment listings. Exact duplicate rows are counted once, rows without a valid price or area are excluded from price statistics, and unusually high values are kept and flagged rather than deleted.</p>
        <h2>Limits to keep in mind</h2>
        <ul>
          <li>Prices are asking prices from listings, not completed transactions.</li>
          <li>An estimate reflects the patterns in historical listings; it is not an appraisal.</li>
          <li>The model can only use locations and categories it saw in training. If you pick one it did not, the result tells you.</li>
          <li>Purchase and rent prices are on very different scales, so the two sectors are always shown separately.</li>
        </ul>
      </div>
    </div>
  )
}
