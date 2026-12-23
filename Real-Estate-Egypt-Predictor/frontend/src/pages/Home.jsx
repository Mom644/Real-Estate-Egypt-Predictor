import { Link } from 'react-router-dom'
import { BarChart3, Database, MapPin, Scale, SlidersHorizontal, Sparkles } from 'lucide-react'
import Skyline from '../components/Skyline'

const steps = [
  ['Describe the apartment', 'Pick the location, size, rooms and furnishing, and say whether you want a purchase or a rent estimate.'],
  ['The model estimates it', 'Your trained XGBoost model scores the apartment against patterns learned from historical Cairo and Giza listings.'],
  ['Read the result', 'See the estimated price, a plausible range and the price per square meter, with a clear note on what it means.'],
]
const features = [
  [Sparkles, 'Buy and rent estimates', 'Separate models for purchase and rental listings, so each is judged on its own price scale.'],
  [MapPin, 'Real Cairo and Giza locations', 'City, town, district and subdistrict options come straight from the dataset, so every choice is one the model can use.'],
  [BarChart3, 'Market dashboard', 'Explore listings by district, size, bedrooms and furnishing with charts that recalculate as you filter.'],
  [SlidersHorizontal, 'Filters that stay honest', 'Every KPI and chart reflects exactly the listings you selected, with empty states when nothing matches.'],
  [Scale, 'Asking prices, clearly labeled', 'The data is listings, not completed sales. The interface says so wherever it matters.'],
  [Database, 'Your data, your model', 'Nothing is mocked: charts are computed from your cleaned CSV and estimates come from your saved models.'],
]

export default function Home() {
  return (
    <>
      <section className="hero">
        <div className="container hero-grid">
          <div>
            <h1>Predict Your Apartment's Value with AI</h1>
            <p className="lead">Discover smarter real estate insights and accurate data-driven apartment price estimates in Cairo.</p>
            <div className="hero-actions">
              <Link to="/predict" className="btn btn-gold">Predict Price</Link>
              <Link to="/dashboard" className="btn btn-outline">Explore Dashboard</Link>
            </div>
          </div>
          <Skyline />
        </div>
      </section>

      <section className="section section-white">
        <div className="container">
          <h2>Built for Cairo's apartment market</h2>
          <p className="intro">
            Cairo Estate Predictor combines a machine-learning price model with an analytics dashboard. Both are
            built on a cleaned dataset of apartment listings across Cairo and Giza, so you can estimate a single
            apartment and see the market around it in one place.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>How it works</h2>
          <div className="steps">
            {steps.map(([t, d]) => (<div className="step" key={t}><h3>{t}</h3><p>{d}</p></div>))}
          </div>
        </div>
      </section>

      <section className="section section-white">
        <div className="container">
          <h2>What you can do</h2>
          <div className="features">
            {features.map(([Icon, t, d]) => (<div className="feature" key={t}><Icon size={24} /><h3>{t}</h3><p>{d}</p></div>))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container cta-band">
          <h2>Ready to estimate an apartment?</h2>
          <Link to="/predict" className="btn btn-gold">Predict Price</Link>
        </div>
      </section>
    </>
  )
}
