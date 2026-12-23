import { Link } from 'react-router-dom'

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container footer-grid">
        <div>
          <strong className="footer-brand">Cairo Estate Predictor</strong>
          <p>Apartment price estimates and market analytics for Cairo and Giza, built on historical listing data.</p>
        </div>
        <div className="footer-links">
          <Link to="/predict">Price Prediction</Link>
          <Link to="/dashboard">Dashboard</Link>
          <Link to="/about">About the project</Link>
          <Link to="/contact">Contact</Link>
        </div>
      </div>
      <div className="container footer-note">
        Estimates are based on historical listing (asking) prices and are not valuations or financial advice.
      </div>
    </footer>
  )
}
