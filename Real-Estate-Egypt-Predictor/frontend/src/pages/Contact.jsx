import { useState } from 'react'
import { Mail } from 'lucide-react'

const TO = import.meta.env.VITE_CONTACT_EMAIL

export default function Contact() {
  const [f, setF] = useState({ name: '', subject: '', message: '' })
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const href = TO
    ? `mailto:${TO}?subject=${encodeURIComponent(f.subject || 'Cairo Estate Predictor')}&body=${encodeURIComponent(`${f.message}\n\n— ${f.name}`)}`
    : undefined
  return (
    <div className="container page">
      <div className="page-head">
        <h1>Contact</h1>
        <p>Questions about the project, the data or the model? Write a message and it opens in your email app.</p>
      </div>
      <div className="card" style={{ maxWidth: 640 }}>
        {!TO && (
          <div className="banner banner-info">
            <Mail size={18} /><span>No contact email is configured yet. Set <code>VITE_CONTACT_EMAIL</code> in <code>frontend/.env</code> to enable sending.</span>
          </div>
        )}
        <div className="form-grid">
          <div className="field"><label htmlFor="n">Your name</label><input id="n" className="input" value={f.name} onChange={set('name')} /></div>
          <div className="field"><label htmlFor="s">Subject</label><input id="s" className="input" value={f.subject} onChange={set('subject')} /></div>
          <div className="field full"><label htmlFor="m">Message</label><textarea id="m" className="input" rows={6} value={f.message} onChange={set('message')} /></div>
        </div>
        <div className="form-actions">
          <a className={`btn btn-navy ${!href || !f.message.trim() ? 'btn-disabled' : ''}`} href={href && f.message.trim() ? href : undefined}
             aria-disabled={!href || !f.message.trim()} style={!href || !f.message.trim() ? { opacity: .6, pointerEvents: 'none' } : undefined}>
            <Mail size={16} /> Open in email app
          </a>
        </div>
      </div>
    </div>
  )
}
