import { AlertTriangle, Inbox, Loader2, RefreshCw } from 'lucide-react'

export const Spinner = ({ size = 18 }) => <Loader2 size={size} className="spin" aria-hidden />

export function ErrorBanner({ message, onRetry }) {
  if (!message) return null
  return (
    <div className="banner banner-error" role="alert">
      <AlertTriangle size={18} />
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}><RefreshCw size={14} /> Try again</button>
      )}
    </div>
  )
}

export function EmptyState({ title, text }) {
  return (
    <div className="empty">
      <Inbox size={28} />
      <h3>{title}</h3>
      <p>{text}</p>
    </div>
  )
}

export function Kpi({ label, value, hint }) {
  return (
    <div className="kpi">
      <span className="kpi-label">{label}</span>
      <span className="kpi-value">{value}</span>
      {hint && <span className="kpi-hint">{hint}</span>}
    </div>
  )
}

export function Card({ title, note, children, wide }) {
  return (
    <section className={`card ${wide ? 'card-wide' : ''}`}>
      <header><h3>{title}</h3>{note && <p className="muted small">{note}</p>}</header>
      {children}
    </section>
  )
}

export function Segmented({ value, onChange, options, label }) {
  return (
    <div className="segmented" role="tablist" aria-label={label}>
      {options.map(([v, text]) => (
        <button type="button" key={v} role="tab" aria-selected={value === v} className={value === v ? 'on' : ''} onClick={() => onChange(v)}>
          {text}
        </button>
      ))}
    </div>
  )
}
