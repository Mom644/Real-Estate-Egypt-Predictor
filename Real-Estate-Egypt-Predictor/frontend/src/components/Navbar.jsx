import { useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { Building2, Menu, X } from 'lucide-react'

const links = [
  ['/', 'Home'],
  ['/predict', 'Price Prediction'],
  ['/dashboard', 'Dashboard'],
  ['/about', 'About'],
  ['/contact', 'Contact'],
]

export default function Navbar() {
  const [open, setOpen] = useState(false)
  return (
    <header className="nav">
      <div className="container nav-inner">
        <Link to="/" className="brand" onClick={() => setOpen(false)}>
          <span className="brand-mark"><Building2 size={18} /></span>
          Cairo Estate Predictor
        </Link>
        <button className="nav-toggle" aria-label="Toggle menu" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <X size={22} /> : <Menu size={22} />}
        </button>
        <nav className={`nav-links ${open ? 'open' : ''}`}>
          {links.map(([to, text]) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)}>{text}</NavLink>
          ))}
        </nav>
      </div>
    </header>
  )
}
