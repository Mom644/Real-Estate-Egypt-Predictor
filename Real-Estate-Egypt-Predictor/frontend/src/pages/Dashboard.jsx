import { useEffect, useMemo, useRef, useState } from 'react'
import { Info, RotateCcw } from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Legend, Pie, PieChart, Cell, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from 'recharts'
import { errorMessage, isCanceled } from '../services/api'
import { getDashboard, getFilterOptions } from '../services/analyticsService'
import { Card, EmptyState, ErrorBanner, Kpi, Segmented, Spinner } from '../components/ui'
import { compact, egp, egpCompact, int, label, trunc } from '../utils/format'

const NAVY = '#0B1F3A', GOLD = '#B8975A', BLUE = '#3E6AA8', SKY = '#9DB7DB'
const PIE = [NAVY, '#13305A', BLUE, SKY, GOLD, '#D9C79F', '#7C8BA3', '#C9D0DC', '#5B6577', '#E3E6EC', '#8A6E35']
const EMPTY = { town: '', district: '', min_price: '', max_price: '', min_area: '', max_area: '', bedrooms: '', furnished: '' }

function Bars({ data, x, series, vertical = false, height = 300, fmt = compact, yWidth = 150, tickLabel = (v) => v }) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout={vertical ? 'vertical' : 'horizontal'} margin={{ top: 6, right: 16, left: 4, bottom: 6 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#E3E6EC" vertical={vertical} horizontal={!vertical || true} />
        {vertical ? (
          <>
            <XAxis type="number" tickFormatter={fmt} tick={{ fontSize: 12 }} />
            <YAxis type="category" dataKey={x} width={yWidth} tick={{ fontSize: 12 }} tickFormatter={(v) => trunc(tickLabel(v))} interval={0} />
          </>
        ) : (
          <>
            <XAxis dataKey={x} tick={{ fontSize: 12 }} tickFormatter={tickLabel} interval={0} />
            <YAxis tickFormatter={fmt} tick={{ fontSize: 12 }} width={56} />
          </>
        )}
        <Tooltip formatter={(v, n) => [int(v), n]} labelFormatter={tickLabel} cursor={{ fill: 'rgba(11,31,58,.05)' }} />
        {series.length > 1 && <Legend />}
        {series.map((s) => <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={vertical ? [0, 4, 4, 0] : [4, 4, 0, 0]} />)}
      </BarChart>
    </ResponsiveContainer>
  )
}

export default function Dashboard() {
  const [sector, setSector] = useState('buy')
  const [draft, setDraft] = useState(EMPTY)
  const [applied, setApplied] = useState(EMPTY)
  const [options, setOptions] = useState(null)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reload, setReload] = useState(0)
  const first = useRef(true)

  const rangeError =
    (draft.min_price !== '' && draft.max_price !== '' && +draft.min_price > +draft.max_price) ? 'Minimum price is above maximum price.' :
    (draft.min_area !== '' && draft.max_area !== '' && +draft.min_area > +draft.max_area) ? 'Minimum area is above maximum area.' : null

  // debounce typing in filters
  useEffect(() => {
    if (rangeError) return
    const t = setTimeout(() => setApplied(draft), first.current ? 0 : 400)
    first.current = false
    return () => clearTimeout(t)
  }, [draft, rangeError])

  useEffect(() => {
    const ctl = new AbortController()
    setOptions(null)
    getFilterOptions(sector, ctl.signal).then(setOptions).catch((e) => { if (!isCanceled(e)) setError(errorMessage(e)) })
    return () => ctl.abort()
  }, [sector])

  useEffect(() => {
    const ctl = new AbortController()
    setLoading(true); setError(null)
    getDashboard({ sector, ...applied }, ctl.signal)
      .then((d) => { setData(d); setLoading(false) })
      .catch((e) => { if (!isCanceled(e)) { setError(errorMessage(e)); setLoading(false) } })
    return () => ctl.abort()
  }, [sector, applied, reload])

  const changeSector = (s) => { setSector(s); setDraft(EMPTY); setApplied(EMPTY); setData(null) }
  const set = (k, v) => setDraft((d) => ({ ...d, [k]: v }))
  const setTown = (v) => setDraft((d) => {
    const ok = !v || !d.district || options?.district_town.some((p) => p.town === v && p.district === d.district)
    return { ...d, town: v, district: ok ? d.district : '' }
  })
  const districtOptions = useMemo(() => {
    if (!options) return []
    if (!draft.town) return options.districts
    const names = new Set(options.district_town.filter((p) => p.town === draft.town).map((p) => p.district))
    return options.districts.filter((d) => names.has(d.name))
  }, [options, draft.town])

  const filtersActive = Object.values(draft).some((v) => v !== '')
  const o = data?.overview
  const empty = o?.empty
  const unit = sector === 'buy' ? 'price' : 'rent'

  return (
    <div className="container page">
      <div className="page-head">
        <h1>Market analytics</h1>
        <p>Explore the cleaned listing dataset. Every figure is calculated on the server from the listings that match your filters.</p>
      </div>

      <div className="toolbar">
        <Segmented label="Sector" value={sector} onChange={changeSector} options={[['buy', 'Buy listings'], ['rent', 'Rent listings']]} />
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setDraft(EMPTY); setApplied(EMPTY) }} disabled={!filtersActive}>
          <RotateCcw size={14} /> Reset filters
        </button>
      </div>

      <div className="card" style={{ marginBottom: 24 }}>
        <div className="filters">
          <div className="field"><label htmlFor="f-town">Town</label>
            <select id="f-town" className="input" value={draft.town} onChange={(e) => setTown(e.target.value)} disabled={!options}>
              <option value="">All towns</option>
              {options?.towns.map((t) => <option key={t.name} value={t.name}>{t.name} ({t.count})</option>)}
            </select></div>
          <div className="field"><label htmlFor="f-district">District</label>
            <select id="f-district" className="input" value={draft.district} onChange={(e) => set('district', e.target.value)} disabled={!options}>
              <option value="">All districts</option>
              {districtOptions.map((t) => <option key={t.name} value={t.name}>{t.name} ({t.count})</option>)}
            </select></div>
          <div className="field"><label>{sector === 'buy' ? 'Price' : 'Rent'} range (EGP)</label>
            <div className="range">
              <input className="input" type="number" min="0" placeholder={options ? `Min ${compact(options.price_range.min)}` : 'Min'} aria-label="Minimum price" value={draft.min_price} onChange={(e) => set('min_price', e.target.value)} />
              <input className="input" type="number" min="0" placeholder={options ? `Max ${compact(options.price_range.max)}` : 'Max'} aria-label="Maximum price" value={draft.max_price} onChange={(e) => set('max_price', e.target.value)} />
            </div></div>
          <div className="field"><label>Area range (m²)</label>
            <div className="range">
              <input className="input" type="number" min="0" placeholder={options ? `Min ${options.area_range.min}` : 'Min'} aria-label="Minimum area" value={draft.min_area} onChange={(e) => set('min_area', e.target.value)} />
              <input className="input" type="number" min="0" placeholder={options ? `Max ${options.area_range.max}` : 'Max'} aria-label="Maximum area" value={draft.max_area} onChange={(e) => set('max_area', e.target.value)} />
            </div></div>
          <div className="field"><label htmlFor="f-bed">Bedrooms</label>
            <select id="f-bed" className="input" value={draft.bedrooms} onChange={(e) => set('bedrooms', e.target.value)} disabled={!options}>
              <option value="">Any</option>
              {options?.bedrooms.map((b) => <option key={b} value={b}>{b === 0 ? 'Studio (0)' : b}</option>)}
            </select></div>
          <div className="field"><label htmlFor="f-fur">Furnishing</label>
            <select id="f-fur" className="input" value={draft.furnished} onChange={(e) => set('furnished', e.target.value)} disabled={!options}>
              <option value="">Any</option>
              {options?.furnished.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
            </select></div>
        </div>
        {rangeError && <p className="field-error" role="alert">{rangeError}</p>}
      </div>

      <ErrorBanner message={error} onRetry={() => setReload((n) => n + 1)} />

      {loading && !data && <div className="empty"><Spinner size={28} /><p>Loading market data…</p></div>}

      {data && empty && !loading && (
        <EmptyState title="No listings match these filters" text="Widen the price or area range, or reset the filters to see the full dataset." />
      )}

      {data && !empty && (
        <div className={loading ? 'loading-veil' : ''} aria-busy={loading}>
          <div className="kpis">
            <Kpi label="Listings" value={int(o.kpis.total_listings)} />
            <Kpi label={`Average ${unit}`} value={egpCompact(o.kpis.avg_price)} hint={egp(o.kpis.avg_price)} />
            <Kpi label={`Median ${unit}`} value={egpCompact(o.kpis.median_price)} hint="Less affected by extreme listings" />
            <Kpi label={`Lowest ${unit}`} value={egpCompact(o.kpis.min_price)} />
            <Kpi label={`Highest ${unit}`} value={egpCompact(o.kpis.max_price)} />
            <Kpi label="Average area" value={`${o.kpis.avg_area} m²`} />
            <Kpi label="Average per m²" value={egpCompact(o.kpis.avg_price_per_sqm)} />
            <Kpi label="Median per m²" value={egpCompact(o.kpis.median_price_per_sqm)} />
            <Kpi label="Districts" value={int(o.kpis.districts)} />
            <Kpi label="Towns" value={int(o.kpis.towns)} />
          </div>
          <p className="basis"><Info size={13} style={{ verticalAlign: '-2px' }} /> {o.price_basis} {sector === 'rent' && 'The dataset does not state the rent period.'}</p>

          <section className="dash-section">
            <h2>Price analysis</h2>
            <div className="chart-grid">
              <Card title={`${sector === 'buy' ? 'Price' : 'Rent'} distribution`} note="Number of listings per price range. The top 1% is grouped in the last bar, not dropped." wide>
                <Bars data={data.prices.histogram.map((b) => ({ name: b.overflow ? `>${compact(b.start)}` : `${compact(b.start)}–${compact(b.end)}`, count: b.count }))}
                      x="name" series={[{ key: 'count', name: 'Listings', color: NAVY }]} fmt={int} />
              </Card>
              <Card title={`Average ${unit} by district`} note={`Districts with at least ${data.prices.min_listings_per_district} listings; top 15.`}>
                <Bars vertical height={430} data={data.prices.avg_price_by_district} x="district" series={[{ key: 'avg_price', name: `Average ${unit}`, color: NAVY }]} />
              </Card>
              <Card title="Average price per m² by district" note="Top 15 districts with enough listings.">
                <Bars vertical height={430} data={data.prices.avg_price_per_sqm_by_district} x="district" series={[{ key: 'avg_price_per_sqm', name: 'Average per m²', color: GOLD }]} />
              </Card>
              <Card title={`${sector === 'buy' ? 'Price' : 'Rent'} vs area`} note={`Showing ${int(data.prices.scatter.shown)} of ${int(data.prices.scatter.total)} listings (random sample).`}>
                <ResponsiveContainer width="100%" height={320}>
                  <ScatterChart margin={{ top: 6, right: 16, left: 4, bottom: 18 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E3E6EC" />
                    <XAxis type="number" dataKey="area" name="Area" unit=" m²" tick={{ fontSize: 12 }} label={{ value: 'Area (m²)', position: 'insideBottom', offset: -10, fontSize: 12 }} />
                    <YAxis type="number" dataKey="price" name={unit} tickFormatter={compact} tick={{ fontSize: 12 }} width={56} />
                    <ZAxis range={[28, 28]} />
                    <Tooltip cursor={{ strokeDasharray: '3 3' }} formatter={(v, n) => (n === 'Area' ? `${v} m²` : egp(v))} />
                    <Scatter data={data.prices.scatter.points} fill={BLUE} fillOpacity={0.45} />
                  </ScatterChart>
                </ResponsiveContainer>
              </Card>
              <Card title="Price range by bedrooms" note="Lower quartile, median and upper quartile for each bedroom count.">
                <Bars data={data.prices.by_bedrooms.map((b) => ({ ...b, name: b.bedrooms === 0 ? 'Studio' : `${b.bedrooms} bd` }))} x="name"
                      series={[{ key: 'q1', name: '25th percentile', color: SKY }, { key: 'median', name: 'Median', color: NAVY }, { key: 'q3', name: '75th percentile', color: GOLD }]} />
              </Card>
              <Card title={`Average ${unit} by furnishing`}>
                <Bars data={data.prices.by_furnished.map((r) => ({ ...r, name: r.furnished }))} x="name" series={[{ key: 'avg_price', name: `Average ${unit}`, color: NAVY }, { key: 'median_price', name: 'Median', color: GOLD }]} />
              </Card>
              <Card title={`Average ${unit} by completion status`} note={data.prices.by_completion_status.reason}>
                {data.prices.by_completion_status.available
                  ? <Bars data={data.prices.by_completion_status.rows.map((r) => ({ ...r, name: r.completion_status.replaceAll('_', ' ') }))} x="name" series={[{ key: 'avg_price', name: `Average ${unit}`, color: NAVY }]} />
                  : <p className="muted small">Not shown: the dataset has no completion status for this selection.</p>}
              </Card>
            </div>
          </section>

          <section className="dash-section">
            <h2>Locations</h2>
            <div className="chart-grid">
              <Card title="Top districts by average price" note={`Minimum ${data.locations.min_listings_per_district} listings per district.`}>
                <Bars vertical data={data.locations.top_districts_by_avg_price} x="district" series={[{ key: 'avg_price', name: 'Average', color: NAVY }]} />
              </Card>
              <Card title="Towns with the most listings">
                <Bars vertical data={data.locations.top_towns_by_listings} x="town" series={[{ key: 'count', name: 'Listings', color: GOLD }]} fmt={int} />
              </Card>
              <Card title="Listings by district" note="Ten largest districts; the rest are grouped.">
                <ResponsiveContainer width="100%" height={320}>
                  <PieChart>
                    <Pie data={data.locations.district_distribution} dataKey="count" nameKey="district" innerRadius={55} outerRadius={110} paddingAngle={1}>
                      {data.locations.district_distribution.map((_, i) => <Cell key={i} fill={PIE[i % PIE.length]} />)}
                    </Pie>
                    <Tooltip formatter={(v, n) => [int(v), n]} />
                    <Legend formatter={(v) => trunc(v, 24)} wrapperStyle={{ fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
              </Card>
              <Card title="Median price: biggest districts" note="The eight districts with the most listings.">
                <Bars vertical data={data.locations.district_price_comparison} x="district" series={[{ key: 'median_price', name: 'Median', color: NAVY }]} />
              </Card>
            </div>
          </section>

          <section className="dash-section">
            <h2>Property characteristics</h2>
            <div className="chart-grid">
              <Card title="Bedrooms"><Bars data={data.properties.bedrooms.map((r) => ({ ...r, name: r.name === 0 ? 'Studio' : r.name }))} x="name" series={[{ key: 'count', name: 'Listings', color: NAVY }]} fmt={int} height={260} /></Card>
              <Card title="Bathrooms"><Bars data={data.properties.bathrooms} x="name" series={[{ key: 'count', name: 'Listings', color: BLUE }]} fmt={int} height={260} /></Card>
              <Card title="Area (m²)"><Bars data={data.properties.area} x="name" series={[{ key: 'count', name: 'Listings', color: GOLD }]} fmt={int} height={260} /></Card>
              <Card title="Furnishing"><Bars data={data.properties.furnished} x="name" series={[{ key: 'count', name: 'Listings', color: NAVY }]} fmt={int} height={260} /></Card>
              <Card title="Listing tier" note="How listings were promoted on the portal."><Bars data={data.properties.listing_level} x="name" series={[{ key: 'count', name: 'Listings', color: BLUE }]} fmt={int} height={260} /></Card>
              {sector === 'buy' && (
                <Card title="Completion status"><Bars data={data.properties.completion_status.map((r) => ({ ...r, name: String(r.name).replaceAll('_', ' ') }))} x="name" series={[{ key: 'count', name: 'Listings', color: GOLD }]} fmt={int} height={260} /></Card>
              )}
            </div>
          </section>

          <section className="dash-section">
            <h2>Comparisons</h2>
            <div className="chart-grid">
              <Card title="Cairo vs Giza: median price per m²">
                <Bars data={data.comparisons.by_city} x="city" series={[{ key: 'median_price_per_sqm', name: 'Median per m²', color: NAVY }]} height={260} />
              </Card>
              <Card title="Towns compared: median price per m²" note="Eight towns with the most listings.">
                <Bars vertical data={data.comparisons.by_town} x="town" series={[{ key: 'median_price_per_sqm', name: 'Median per m²', color: GOLD }]} />
              </Card>
              <Card title="Buy and rent side by side" note={data.comparisons.sector_note} wide>
                <table className="metric-table">
                  <thead><tr><th>Sector</th><th>Listings</th><th>Median price (EGP)</th><th>Median area (m²)</th><th>Median per m² (EGP)</th></tr></thead>
                  <tbody>{data.comparisons.sectors.map((s) => (
                    <tr key={s.sector}><td>{s.sector === 'buy' ? 'Buy' : 'Rent'}</td><td>{int(s.count)}</td><td>{int(s.median_price)}</td><td>{s.median_area}</td><td>{int(s.median_price_per_sqm)}</td></tr>
                  ))}</tbody>
                </table>
              </Card>
            </div>
          </section>

          <section className="dash-section">
            <h2>Data quality and assumptions</h2>
            <Card title="How the numbers are calculated">
              <ul className="quality">
                {o.quality.dataset.notes.map((n) => <li key={n}>{n}</li>)}
                <li>
                  Dataset: {int(o.quality.dataset.raw_rows)} rows read, {int(o.quality.dataset.duplicates_removed)} duplicates and {int(o.quality.dataset.invalid_rows_removed)} invalid rows excluded,
                  {' '}{int(o.quality.dataset.rows_used)} used.
                </li>
                <li>
                  <span className="pill">{int(o.quality.extreme_values_in_selection)}</span> listings in this selection have unusually high prices. They are included in every figure above.
                  {sector === 'rent' && ' Some very high rent values may be data-entry errors; the median is the safer measure.'}
                </li>
                <li>Averages by district use only districts with at least {data.prices.min_listings_per_district} listings so a single listing cannot top a ranking.</li>
              </ul>
            </Card>
          </section>
        </div>
      )}
    </div>
  )
}
