import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AlertCircle, CheckCircle2, ChevronRight, LoaderCircle, LocateFixed, MapPin, ShieldCheck } from 'lucide-react'
import MapView from '../components/MapView.jsx'
import { ApiError, createReport } from '../api.js'
import { ISSUE_TYPES } from '../utils/issues.js'

const DEFAULT_POINT = { lat: 23.8103, lng: 90.4125 }

function locationErrorMessage(error) {
  if (error.code === 1) return 'Location permission was denied. Tap the map to place your pin instead.'
  if (error.code === 2) return 'Your location is unavailable. Tap the map to place your pin instead.'
  if (error.code === 3) return 'Finding your location took too long. Tap the map to place your pin instead.'
  return 'Could not get your location. Tap the map to place your pin instead.'
}

export default function ReportPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const prefill = location.state || {}
  const [form, setForm] = useState({ product_name: prefill.product_name || '', batch_no: prefill.batch_no || '', issue_type: '', note: '' })
  const [point, setPoint] = useState(DEFAULT_POINT)
  const [errors, setErrors] = useState({})
  const [locationMessage, setLocationMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [success, setSuccess] = useState(false)

  useEffect(() => {
    if (location.state) navigate(location.pathname, { replace: true, state: null })
  }, [location.pathname, location.state, navigate])

  function updateField(key, value) {
    setForm((current) => ({ ...current, [key]: value }))
    setErrors((current) => ({ ...current, [key]: '' }))
  }

  function useCurrentLocation() {
    setLocationMessage('')
    if (!navigator.geolocation) {
      setLocationMessage('Location is not available in this browser. Tap the map to place your pin.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => { setPoint({ lat: coords.latitude, lng: coords.longitude }); setLocationMessage('Location added.') },
      (error) => setLocationMessage(locationErrorMessage(error)),
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
    )
  }

  async function submitReport(event) {
    event.preventDefault()
    const nextErrors = {}
    if (!form.product_name.trim()) nextErrors.product_name = 'Enter a product name.'
    else if (form.product_name.trim().length > 120) nextErrors.product_name = 'Use 120 characters or fewer.'
    if (!form.issue_type) nextErrors.issue_type = 'Choose an issue type.'
    if (form.batch_no.length > 50) nextErrors.batch_no = 'Use 50 characters or fewer.'
    if (form.note.length > 500) nextErrors.note = 'Use 500 characters or fewer.'
    if (!Number.isFinite(point.lat) || point.lat < -90 || point.lat > 90) nextErrors.location = 'Choose a valid location.'
    if (!Number.isFinite(point.lng) || point.lng < -180 || point.lng > 180) nextErrors.location = 'Choose a valid location.'
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length) return

    setSubmitting(true)
    try {
      await createReport({
        product_name: form.product_name.trim(),
        batch_no: form.batch_no.trim() || null,
        issue_type: form.issue_type,
        lat: point.lat,
        lng: point.lng,
        note: form.note.trim() || null,
      })
      setSuccess(true)
    } catch (error) {
      if (error instanceof ApiError && error.status === 422) {
        const detail = error.details?.detail
        const fieldLabels = { product_name: 'Product name', batch_no: 'Batch number', issue_type: 'Issue type', lat: 'Location', lng: 'Location', note: 'Note' }
        setErrors({ form: Array.isArray(detail) ? detail.map((item) => `${fieldLabels[item.loc?.at(-1)] || 'Details'}: ${item.msg}`).join(' ') : String(detail || 'Some details were not accepted. Check the form and try again.') })
      } else {
        setErrors({ form: error instanceof ApiError && error.status === 0 ? error.message : 'Your report could not be sent. Please try again.' })
      }
    } finally {
      setSubmitting(false)
    }
  }

  function reportAnother() {
    setForm({ product_name: '', batch_no: '', issue_type: '', note: '' })
    setPoint(DEFAULT_POINT)
    setErrors({})
    setSuccess(false)
  }

  if (success) return (
    <div className="page-wrap narrow-page">
      <section className="success-panel"><span className="success-icon"><CheckCircle2 size={35} /></span><p className="eyebrow">COMMUNITY REPORT</p><h1>Thank you, your report was added</h1><p>Your note can help others make a more informed choice. Reports are public and are not verified.</p><div className="success-actions"><Link className="button button-primary" to="/map">View on map <ChevronRight size={17} /></Link><button className="button button-secondary" onClick={reportAnother}>Report another</button></div></section>
    </div>
  )

  return (
    <div className="page-wrap report-page">
      <div className="page-title-row"><div><p className="eyebrow"><span className="eyebrow-line" /> COMMUNITY</p><h1>Share a product report</h1><p className="page-subtitle">A clear report can help someone nearby take a second look.</p></div><span className="title-icon"><MapPin size={22} /></span></div>
      <div className="report-layout">
        <form className="report-form" onSubmit={submitReport} noValidate>
          <section className="form-section">
            <div className="form-section-heading"><span className="step-number">01</span><div><h2>Product details</h2><p>Tell us what you noticed.</p></div></div>
            <label className="field-label" htmlFor="product-name">Product name <span className="required-mark">Required</span></label>
            <input id="product-name" value={form.product_name} onChange={(event) => updateField('product_name', event.target.value)} maxLength="120" placeholder="e.g. Cooking oil, 1 litre" aria-invalid={Boolean(errors.product_name)} aria-describedby={errors.product_name ? 'product-name-error' : undefined} />
            {errors.product_name && <span className="field-error" id="product-name-error">{errors.product_name}</span>}
            <label className="field-label" htmlFor="batch-number">Batch number <span className="optional-mark">Optional</span></label>
            <input id="batch-number" value={form.batch_no} onChange={(event) => updateField('batch_no', event.target.value)} maxLength="50" placeholder="Printed on the package" aria-invalid={Boolean(errors.batch_no)} />
            {errors.batch_no && <span className="field-error">{errors.batch_no}</span>}
            <label className="field-label" htmlFor="issue-type">What is the concern? <span className="required-mark">Required</span></label>
            <select id="issue-type" value={form.issue_type} onChange={(event) => updateField('issue_type', event.target.value)} aria-invalid={Boolean(errors.issue_type)}>
              <option value="">Choose an issue</option>
              {ISSUE_TYPES.map((issue) => <option value={issue.value} key={issue.value}>{issue.label}</option>)}
            </select>
            {errors.issue_type && <span className="field-error">{errors.issue_type}</span>}
            <label className="field-label" htmlFor="report-note">Additional note <span className="optional-mark">Optional</span></label>
            <textarea id="report-note" value={form.note} onChange={(event) => updateField('note', event.target.value)} maxLength="500" rows="4" placeholder="What did you notice? Please don't include personal details." aria-describedby="note-count" />
            <span className={`char-count${form.note.length > 480 ? ' near-limit' : ''}`} id="note-count">{form.note.length} / 500</span>
          </section>
          <section className="form-section location-section">
            <div className="form-section-heading"><span className="step-number">02</span><div><h2>Where did you find it?</h2><p>Set the pin near the shop or location.</p></div></div>
            <button type="button" className="button button-secondary location-button" onClick={useCurrentLocation}><LocateFixed size={17} /> Use my current location</button>
            {locationMessage && <p className="location-message" role="status">{locationMessage}</p>}
            <div className="location-map-wrap"><MapView height="250px" selectedPoint={point} onClick={(latlng) => { setPoint({ lat: latlng.lat, lng: latlng.lng }); setErrors((current) => ({ ...current, location: '' })); setLocationMessage('Pin updated.') }} /></div>
            <div className="coordinates"><MapPin size={15} /><span>{point.lat.toFixed(5)}, {point.lng.toFixed(5)}</span><span className="map-tap-hint">Tap map to adjust</span></div>
            {errors.location && <span className="field-error">{errors.location}</span>}
          </section>
          <div className="report-submit-area">
            <div className="public-note"><ShieldCheck size={17} /><span>Reports are public. Please don’t include personal details.</span></div>
            {errors.form && <div className="inline-alert error-alert" role="alert"><AlertCircle size={17} />{errors.form}</div>}
            <button className="button button-primary submit-report" type="submit" disabled={submitting}>{submitting ? <><LoaderCircle className="spin" size={18} /> Sending report</> : <>Submit report <ChevronRight size={18} /></>}</button>
          </div>
        </form>
        <aside className="report-aside"><div className="aside-number">03</div><div className="aside-line" /><p>Community<br />knowledge, shared.</p><span>Reports help surface patterns. Every report is visible on the public map.</span><Link to="/map" className="text-link">Explore the map <ChevronRight size={15} /></Link></aside>
      </div>
    </div>
  )
}