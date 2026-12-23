import { useEffect, useMemo, useRef, useState } from 'react'
import { Calculator, RotateCcw, TriangleAlert } from 'lucide-react'
import { errorMessage } from '../services/api'
import { getFeatures, getLocations, getModelInfo, predictPrice } from '../services/predictionService'
import { ErrorBanner, Segmented, Spinner } from '../components/ui'
import { egp, int, label } from '../utils/format'

const blank = {
  city: '', town: '', district: '', subdistrict: '', completion_status: '', furnished: '',
  listing_level: '', area_value: '', bedrooms: '', bathrooms: '', lat: '', lon: '',
}
const uniq = (a) => [...new Set(a)].sort((x, y) => x.localeCompare(y))


function SelectField({ id, text, value, options, onChange, disabled, hint, fmt = (x) => x, errors, busy }) {
  return (
    <div className="field">
      <label htmlFor={id}>{text}</label>
      <select id={id} className={`input ${errors[id] ? 'invalid' : ''}`} value={value} disabled={disabled || busy} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select…</option>
        {options.map((o) => <option key={o} value={o}>{fmt(o)}</option>)}
      </select>
      {hint && <span className="hint">{hint}</span>}
      {errors[id] && <span className="field-error">{errors[id]}</span>}
    </div>
  )
}

function NumField({ id, text, step, hint, errors, busy, form, set }) {
  return (
    <div className="field">
      <label htmlFor={id}>{text}</label>
      <input id={id} type="number" inputMode="decimal" step={step || 'any'} className={`input ${errors[id] ? 'invalid' : ''}`}
             value={form[id]} disabled={busy} onChange={(e) => set(id, e.target.value)} />
      {hint && <span className="hint">{hint}</span>}
      {errors[id] && <span className="field-error">{errors[id]}</span>}
    </div>
  )
}

export default function Predict() {
  const [sector, setSector] = useState('buy')
  const [form, setForm] = useState(blank)
  const [errors, setErrors] = useState({})
  const [features, setFeatures] = useState(null)
  const [locs, setLocs] = useState([])
  const [modelInfo, setModelInfo] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [apiError, setApiError] = useState(null)
  const [result, setResult] = useState(null)
  const inFlight = useRef(false)

  useEffect(() => {
    Promise.all([getFeatures(), getModelInfo()])
      .then(([f, m]) => { setFeatures(f); setModelInfo(m) })
      .catch((e) => setLoadError(errorMessage(e)))
  }, [])

  useEffect(() => {
    setLocs([])
    getLocations(sector).then((d) => setLocs(d.locations)).catch((e) => setLoadError(errorMessage(e)))
  }, [sector])

  const set = (k, v) => { setForm((f) => ({ ...f, [k]: v })); setErrors((e) => ({ ...e, [k]: undefined })) }

  const cities = useMemo(() => uniq(locs.map((l) => l.city)), [locs])
  const towns = useMemo(() => uniq(locs.filter((l) => l.city === form.city).map((l) => l.town)), [locs, form.city])
  const districts = useMemo(() => uniq(locs.filter((l) => l.town === form.town).map((l) => l.district)), [locs, form.town])
  const subs = useMemo(() => uniq(locs.filter((l) => l.town === form.town && l.district === form.district).map((l) => l.subdistrict)), [locs, form.town, form.district])

  const cat = features?.categorical?.[sector] || {}
  const completionOptions = sector === 'rent' ? ['Unknown'] : cat.completion_status || []

  const changeSector = (s) => { setSector(s); setForm(blank); setErrors({}); setResult(null); setApiError(null) }
  const pick = (level, v) => {
    const clear = { city: ['town', 'district', 'subdistrict'], town: ['district', 'subdistrict'], district: ['subdistrict'], subdistrict: [] }[level]
    setForm((f) => {
      const n = { ...f, [level]: v }
      clear.forEach((k) => (n[k] = ''))
      if (level === 'subdistrict' && v) {
        const hit = locs.find((l) => l.town === f.town && l.district === f.district && l.subdistrict === v)
        if (hit) { n.lat = String(hit.lat); n.lon = String(hit.lon) }
      } else if (level !== 'subdistrict') { n.lat = ''; n.lon = '' }
      return n
    })
    setErrors((e) => ({ ...e, [level]: undefined }))
  }

  function validate() {
    const e = {}
    const req = ['city', 'town', 'district', 'subdistrict', 'furnished', 'listing_level']
    if (sector === 'buy') req.push('completion_status')
    req.forEach((k) => { if (!form[k]) e[k] = 'This field is required.' })
    const num = (k, { min, max, integer, positive }) => {
      const raw = form[k]
      if (raw === '' || raw == null) { e[k] = 'This field is required.'; return }
      const v = Number(raw)
      if (!Number.isFinite(v)) e[k] = 'Enter a number.'
      else if (positive && v <= 0) e[k] = 'Must be greater than 0.'
      else if (integer && !Number.isInteger(v)) e[k] = 'Use a whole number.'
      else if (v < min || v > max) e[k] = `Enter a value between ${min} and ${max}.`
    }
    num('area_value', { min: 1, max: 2000, positive: true })
    num('bedrooms', { min: 0, max: 10, integer: true })
    num('bathrooms', { min: 0, max: 10, integer: true })
    num('lat', { min: 29, max: 31 })
    num('lon', { min: 30, max: 32.5 })
    setErrors(e)
    return Object.keys(e).length === 0
  }

  async function submit(ev) {
    ev.preventDefault()
    if (inFlight.current || !validate()) return
    inFlight.current = true
    setBusy(true); setApiError(null); setResult(null)
    const payload = {
      sector, city: form.city, town: form.town, district: form.district, subdistrict: form.subdistrict,
      completion_status: sector === 'rent' ? 'Unknown' : form.completion_status,
      furnished: form.furnished, listing_level: form.listing_level,
      lat: Number(form.lat), lon: Number(form.lon),
      bedrooms: Number(form.bedrooms), bathrooms: Number(form.bathrooms), area_value: Number(form.area_value),
    }
    try {
      const res = await predictPrice(payload)
      setResult({ ...res, input: payload })
    } catch (err) {
      setApiError(errorMessage(err))
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  const reset = () => { setForm(blank); setErrors({}); setResult(null); setApiError(null) }

  const unavailable = modelInfo && !modelInfo.models[sector].loaded
  const disclaimer = 'This is an estimate based on historical listing (asking) prices. It is not a valuation, an appraisal or a guaranteed sale or rent price.'

  return (
    <div className="container page">
      <div className="page-head">
        <h1>Apartment price prediction</h1>
        <p>Enter the apartment's details. The estimate comes from your trained XGBoost model for the sector you choose.</p>
      </div>
      <ErrorBanner message={loadError} />
      {unavailable && (
        <div className="banner banner-error" role="alert">
          <TriangleAlert size={18} />
          <span>The {sector === 'buy' ? 'purchase' : 'rent'} model is not available on the server. {modelInfo.models[sector].reason}</span>
        </div>
      )}

      <div className="predict-grid">
        <form className="card" onSubmit={submit} noValidate>
          <div style={{ marginBottom: 20 }}>
            <Segmented label="Sector" value={sector} onChange={changeSector} options={[['buy', 'Buy'], ['rent', 'Rent']]} />
          </div>
          <div className="form-grid">
            <SelectField errors={errors} busy={busy} id="city" text="City" value={form.city} options={cities} onChange={(v) => pick('city', v)} />
            <SelectField errors={errors} busy={busy} id="town" text="Town" value={form.town} options={towns} disabled={!form.city} onChange={(v) => pick('town', v)} />
            <SelectField errors={errors} busy={busy} id="district" text="District" value={form.district} options={districts} disabled={!form.town} onChange={(v) => pick('district', v)} />
            <SelectField errors={errors} busy={busy} id="subdistrict" text="Subdistrict / compound" value={form.subdistrict} options={subs} disabled={!form.district} onChange={(v) => pick('subdistrict', v)} />
            <NumField errors={errors} busy={busy} form={form} set={set} id="area_value" text="Area (m²)" />
            <SelectField errors={errors} busy={busy} id="furnished" text="Furnishing" value={form.furnished} options={cat.furnished || []} fmt={label} onChange={(v) => set('furnished', v)} />
            <NumField errors={errors} busy={busy} form={form} set={set} id="bedrooms" text="Bedrooms" step="1" hint="Use 0 for a studio." />
            <NumField errors={errors} busy={busy} form={form} set={set} id="bathrooms" text="Bathrooms" step="1" />
            {sector === 'buy' && (
              <SelectField errors={errors} busy={busy} id="completion_status" text="Completion status" value={form.completion_status} options={completionOptions} fmt={label} onChange={(v) => set('completion_status', v)} />
            )}
            <SelectField errors={errors} busy={busy} id="listing_level" text="Listing tier" value={form.listing_level} options={cat.listing_level || []} onChange={(v) => set('listing_level', v)}
                    hint="How the listing is promoted. The model was trained with this input." />
            <NumField errors={errors} busy={busy} form={form} set={set} id="lat" text="Latitude" hint="Filled from the subdistrict. Edit it if you know the exact point." />
            <NumField errors={errors} busy={busy} form={form} set={set} id="lon" text="Longitude" />
          </div>
          <div className="form-actions">
            <button className="btn btn-gold" type="submit" disabled={busy || unavailable || !features}>
              {busy ? <><Spinner /> Estimating…</> : <><Calculator size={18} /> Estimate price</>}
            </button>
            <button className="btn btn-ghost" type="button" onClick={reset} disabled={busy}><RotateCcw size={16} /> Reset form</button>
          </div>
        </form>

        <aside aria-live="polite">
          <ErrorBanner message={apiError} />
          {busy && <div className="placeholder"><Spinner size={26} /><p style={{ marginTop: 10 }}>Running the model…</p></div>}
          {!busy && !result && !apiError && (
            <div className="placeholder">Your estimate will appear here after you submit the form.</div>
          )}
          {!busy && result && (
            <div className="result">
              <span className="sub">Estimated {result.sector === 'buy' ? 'purchase price' : 'rent'}</span>
              <div className="price">{egp(result.predicted_price)}</div>
              {result.interval_low != null && (
                <span className="sub">Likely range {int(result.interval_low)} – {int(result.interval_high)} EGP</span>
              )}
              <dl>
                <dt>Price per m²</dt><dd>{egp(result.price_per_sqm)}</dd>
                <dt>Location</dt><dd>{result.input.subdistrict}, {result.input.district}</dd>
                <dt>Town / city</dt><dd>{result.input.town}, {result.input.city}</dd>
                <dt>Area</dt><dd>{result.input.area_value} m²</dd>
                <dt>Bedrooms / bathrooms</dt><dd>{result.input.bedrooms} / {result.input.bathrooms}</dd>
                <dt>Furnishing</dt><dd>{label(result.input.furnished)}</dd>
                {result.sector === 'buy' && (<><dt>Completion</dt><dd>{label(result.input.completion_status)}</dd></>)}
                <dt>Listing tier</dt><dd>{result.input.listing_level}</dd>
              </dl>
              {result.warnings?.map((w) => <p className="warn" key={w}>{w}</p>)}
              <p className="disclaimer">{disclaimer}</p>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
