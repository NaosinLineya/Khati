import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertTriangle, Check, CheckCircle2, ChevronRight, CircleHelp, Clock3, ImagePlus, LoaderCircle, RotateCcw, ShieldAlert, ShieldCheck, Trash2, Upload } from 'lucide-react'
import { analyzeImages, ApiError, evaluateExtracted, getReports } from '../api.js'
import { formatDate } from '../utils/dates.js'
import { resizeImage } from '../utils/images.js'
import { issueLabel } from '../utils/issues.js'

const PHOTO_SLOTS = [
  { title: 'Front of product', hint: 'Show the product name and brand clearly.' },
  { title: 'Batch / date side', hint: 'Look for a printed or stamped batch and dates.' },
  { title: 'BSTI / certification side', hint: 'Capture any certification mark on the label.' },
  { title: 'Other side (optional)', hint: 'Add another angle if useful.' },
]

const VERDICTS = {
  LOOKS_OK: { title: 'No problems found on the label', icon: CheckCircle2, className: 'verdict-ok' },
  SUSPICIOUS: { title: 'Something looks unusual', icon: ShieldAlert, className: 'verdict-suspicious' },
  EXPIRED: { title: 'This product may be expired', icon: Clock3, className: 'verdict-expired' },
  UNREADABLE: { title: "Couldn't read the label clearly", icon: CircleHelp, className: 'verdict-unreadable' },
}

function apiErrorMessage(error) {
  if (!(error instanceof ApiError)) return 'Something went wrong while checking this product. Please try again.'
  if (error.status === 0) return 'Could not connect to the server. Check your internet connection and try again.'
  if (error.status === 400) return 'The upload was rejected. Choose 1–5 images, each no larger than 5 MB and 15 MB total.'
  if (error.status === 502) return 'The reading service had a problem, try again.'
  if (error.status === 504 || error.name === 'AbortError') return 'Took too long, try again with clearer or fewer photos.'
  return error.message || 'Could not check the product. Please try again.'
}

function PhotoSlot({ slot, index, image, onChoose, onRemove, disabled }) {
  const inputRef = useRef(null)
  return (
    <div className={`photo-slot${image ? ' has-image' : ''}`}>
      {image ? (
        <>
          <img className="photo-thumb" src={image.preview} alt={`${slot.title} preview`} />
          <div className="photo-slot-info"><strong>{slot.title}</strong><span>{slot.hint}</span></div>
          <button type="button" className="icon-button remove-photo" onClick={() => onRemove(image.id)} aria-label={`Remove ${slot.title} photo`} disabled={disabled}><Trash2 size={17} /></button>
        </>
      ) : (
        <>
          <button className="photo-add" type="button" onClick={() => inputRef.current?.click()} disabled={disabled} aria-label={`Add ${slot.title} photo`}>
            <ImagePlus size={22} />
          </button>
          <div className="photo-slot-info"><strong>{slot.title}</strong><span>{slot.hint}</span></div>
          <button className="photo-select" type="button" onClick={() => inputRef.current?.click()} disabled={disabled}>Add photo</button>
          <input ref={inputRef} className="visually-hidden" type="file" accept="image/*" capture="environment" onChange={(event) => { onChoose(event.target.files?.[0], index); event.target.value = '' }} aria-label={`Choose ${slot.title} image`} />
        </>
      )}
    </div>
  )
}

export default function ScanPage() {
  const [images, setImages] = useState([])
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [slow, setSlow] = useState(false)
  const [elapsed, setElapsed] = useState(0)
  const [editMode, setEditMode] = useState(false)
  const [edited, setEdited] = useState({})
  const [savingEdit, setSavingEdit] = useState(false)
  const [updated, setUpdated] = useState(false)
  const [batchReports, setBatchReports] = useState([])
  const [confirmed, setConfirmed] = useState(false)
  const imageUrls = useRef(new Set())
  const pendingUploads = useRef(0)
  const photoCount = useRef(0)
  const totalImageBytes = useRef(0)
  const navigate = useNavigate()

  useEffect(() => () => imageUrls.current.forEach((url) => URL.revokeObjectURL(url)), [])

  async function addImage(file, slotIndex) {
    if (!file) return
    setError('')
    if (photoCount.current + pendingUploads.current >= 5) {
      setError('You can add up to 5 photos.')
      return
    }
    pendingUploads.current += 1
    try {
      const resized = await resizeImage(file)
      pendingUploads.current -= 1
      if (totalImageBytes.current + resized.size > 15 * 1024 * 1024) {
        setError('These photos exceed 15 MB total. Remove a photo or choose smaller images.')
        return
      }
      const preview = URL.createObjectURL(resized)
      imageUrls.current.add(preview)
      photoCount.current += 1
      totalImageBytes.current += resized.size
      setImages((current) => [...current, { id: `${Date.now()}-${Math.random()}`, file: resized, preview, slotIndex }])
    } catch (issue) {
      pendingUploads.current -= 1
      setError(issue.message)
    }
  }

  function removeImage(id) {
    setImages((current) => {
      const removed = current.find((image) => image.id === id)
      if (removed) {
        URL.revokeObjectURL(removed.preview)
        imageUrls.current.delete(removed.preview)
        photoCount.current -= 1
        totalImageBytes.current -= removed.file.size
      }
      return current.filter((image) => image.id !== id)
    })
  }

  async function checkProduct() {
    if (!images.length || busy) return
    setBusy(true)
    setError('')
    setResult(null)
    setBatchReports([])
    setSlow(false)
    setElapsed(0)
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 90000)
    const slowNotice = window.setTimeout(() => setSlow(true), 6000)
    const timer = window.setInterval(() => setElapsed((value) => value + 1), 1000)
    try {
      const response = await analyzeImages(images.map((image) => image.file), controller.signal)
      setResult(response)
      setEdited({
        batch_no: response.extracted.batch_no || '',
        mfg_date: response.extracted.mfg_date || '',
        exp_date: response.extracted.exp_date || '',
      })
      setConfirmed(false)
      if (response.extracted.batch_no) {
        getReports(response.extracted.batch_no).then(setBatchReports).catch(() => setBatchReports([]))
      }
    } catch (issue) {
      setError(issue.name === 'AbortError' ? 'Took too long, try again with clearer or fewer photos.' : apiErrorMessage(issue))
    } finally {
      window.clearTimeout(timeout)
      window.clearTimeout(slowNotice)
      window.clearInterval(timer)
      setBusy(false)
    }
  }

  async function saveCorrections(event) {
    event.preventDefault()
    if (!result || savingEdit) return
    setSavingEdit(true)
    setError('')
    const extracted = { ...result.extracted, ...edited }
    for (const key of ['batch_no', 'mfg_date', 'exp_date']) extracted[key] = extracted[key]?.trim() || null
    try {
      const evaluation = await evaluateExtracted(extracted)
      setResult({ ...result, extracted, verdict: evaluation.verdict, reasons: evaluation.reasons })
      setBatchReports([])
      if (extracted.batch_no) getReports(extracted.batch_no).then(setBatchReports).catch(() => setBatchReports([]))
      setUpdated(true)
      setEditMode(false)
    } catch (issue) {
      setError(issue instanceof ApiError && issue.status === 422 ? 'Please check the date format and try again.' : apiErrorMessage(issue))
    } finally {
      setSavingEdit(false)
    }
  }

  function startOver() {
    setImages((current) => {
      current.forEach((image) => {
        URL.revokeObjectURL(image.preview)
        imageUrls.current.delete(image.preview)
      })
      photoCount.current = 0
      totalImageBytes.current = 0
      return []
    })
    setResult(null)
    setError('')
    setBatchReports([])
    setEditMode(false)
    setUpdated(false)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const resultInfo = result ? VERDICTS[result.verdict] || VERDICTS.UNREADABLE : null
  const ResultIcon = resultInfo?.icon
  const fields = result ? [
    ['Product', result.extracted.product_name],
    ['Category', result.extracted.category?.replaceAll('_', ' ')],
    ['Batch no.', result.extracted.batch_no],
    ['Manufactured', formatDate(result.extracted.mfg_date)],
    ['Expires', formatDate(result.extracted.exp_date)],
    ['BSTI mark seen', result.extracted.bsti_mark_seen ? 'Yes' : result.extracted.bsti_mark_seen === false ? 'No' : null],
  ] : []

  return (
    <div className="page-wrap scan-page">
      <section className="scan-hero">
        <div className="hero-copy">
          <p className="eyebrow"><span className="eyebrow-line" /> CHECK BEFORE YOU CHOOSE</p>
          <h1>A clearer look at<br className="desktop-break" /> what’s on the label.</h1>
          <p className="hero-subtitle">Photograph a product label. Khati reads the dates and batch details, then shares what it finds.</p>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="art-ring ring-one" /><div className="art-ring ring-two" />
          <div className="art-label"><span className="art-small">KHATI CHECK</span><ShieldCheck size={46} /><span>LABEL<br />READER</span></div>
          <span className="art-spark spark-one">✳</span><span className="art-spark spark-two">+</span>
        </div>
      </section>

      <section className="scan-panel" aria-labelledby="capture-heading">
        <div className="section-heading-row">
          <div><p className="eyebrow">STEP 01 <span className="heading-separator">/</span> PHOTOGRAPH</p><h2 id="capture-heading">Add product photos</h2></div>
          <span className="photo-count"><ImagePlus size={15} /> {images.length} / 5</span>
        </div>
        <p className="section-intro">Clear, close-up photos help us read small print. You can add up to 5.</p>
        <div className="photo-grid">
          {PHOTO_SLOTS.map((slot, index) => <PhotoSlot key={slot.title} slot={slot} index={index} image={images.find((image) => image.slotIndex === index)} onChoose={addImage} onRemove={removeImage} disabled={busy} />)}
          {images.filter((image) => image.slotIndex >= 4).map((image) => (
            <div className="photo-slot has-image extra-slot" key={image.id}>
              <img className="photo-thumb" src={image.preview} alt="Additional product photo preview" />
              <div className="photo-slot-info"><strong>Additional photo</strong><span>Photo added</span></div>
              <button type="button" className="icon-button remove-photo" onClick={() => removeImage(image.id)} aria-label="Remove additional photo" disabled={busy}><Trash2 size={17} /></button>
            </div>
          ))}
          {images.length < 5 && (
            <label className="extra-photo-slot">
              <input className="visually-hidden" type="file" accept="image/*" capture="environment" onChange={(event) => { addImage(event.target.files?.[0], 4); event.target.value = '' }} disabled={busy} />
              <span className="extra-add-icon"><Upload size={19} /></span><span>Add another angle</span>
            </label>
          )}
        </div>
        <div className="scan-actions">
          <div className="privacy-hint"><ShieldCheck size={16} /><span>Photos are only used to read the label.</span></div>
          <button className="button button-primary check-button" type="button" disabled={!images.length || busy} onClick={checkProduct}>
            {busy ? <><LoaderCircle className="spin" size={18} /> Checking{elapsed > 0 ? ` · ${elapsed}s` : ''}</> : <>Check product <ChevronRight size={18} /></>}
          </button>
        </div>
        {busy && <div className="progress-note" role="status">{slow ? 'Waking up the server, this can take up to a minute on first use' : 'Reading your product label…'}</div>}
        {error && <div className="inline-alert error-alert" role="alert"><AlertTriangle size={18} /><span>{error}</span>{!busy && images.length > 0 && <button className="text-button" onClick={checkProduct}>Retry</button>}</div>}
      </section>

      {result && resultInfo && (
        <section className="result-section" aria-live="polite">
          <div className="section-heading-row result-section-heading"><div><p className="eyebrow">STEP 02 <span className="heading-separator">/</span> YOUR RESULT</p><h2>Here’s what we found</h2></div><button className="text-button quiet-button" onClick={startOver}><RotateCcw size={15} /> Start over</button></div>
          <article className="result-card">
            <div className={`verdict-banner ${resultInfo.className}`}><ResultIcon size={29} strokeWidth={2} /><div><span className="verdict-kicker">KHATI LABEL CHECK</span><h3>{resultInfo.title}</h3></div></div>
            <div className="result-content">
              {updated && <div className="updated-note"><Check size={16} /> Updated with your corrections</div>}
              {result.extracted.confidence < 0.7 && <div className="confidence-warning"><AlertTriangle size={17} /><span>Some text was hard to read, please check the details.</span></div>}
              <div className="details-grid">{fields.map(([label, value]) => <div className="detail-cell" key={label}><span>{label}</span><strong>{value == null || value === '' ? 'Not found' : value}</strong></div>)}</div>
              {result.reasons?.length > 0 && <div className="reasons-block"><h4>What informed this result</h4><ul>{result.reasons.map((reason, index) => <li key={`${reason}-${index}`}>{reason}</li>)}</ul></div>}
              <div className="confidence-row"><span>Reading confidence</span><div className="confidence-track" role="progressbar" aria-label="Reading confidence" aria-valuenow={Math.round(result.extracted.confidence * 100)} aria-valuemin="0" aria-valuemax="100"><span style={{ width: `${Math.max(0, Math.min(100, result.extracted.confidence * 100))}%` }} /></div><strong>{Math.round(result.extracted.confidence * 100)}%</strong></div>
              <div className="correction-block">
                <div className="correction-prompt"><div><strong>Is this correct?</strong><span>Check the details against the package.</span></div><div className="correction-actions"><button className={`button ${confirmed ? 'button-confirmed' : 'button-secondary'}`} onClick={() => setConfirmed(true)}><Check size={16} /> Yes, looks right</button><button className="text-button" onClick={() => setEditMode((value) => !value)}>{editMode ? 'Cancel edit' : 'Edit details'}</button></div></div>
                {editMode && <form className="edit-form" onSubmit={saveCorrections}>
                  <label>Batch no.<input value={edited.batch_no} onChange={(event) => setEdited({ ...edited, batch_no: event.target.value })} maxLength="50" /></label>
                  <label>Manufactured<input type="month" value={edited.mfg_date?.slice(0, 7) || ''} onChange={(event) => setEdited({ ...edited, mfg_date: event.target.value })} /></label>
                  <label>Expires<input type="month" value={edited.exp_date?.slice(0, 7) || ''} onChange={(event) => setEdited({ ...edited, exp_date: event.target.value })} /></label>
                  <button className="button button-primary" type="submit" disabled={savingEdit}>{savingEdit ? <LoaderCircle className="spin" size={17} /> : <Check size={17} />} Save corrections</button>
                </form>}
              </div>
              {batchReports.length > 0 && <div className="batch-alert"><div className="batch-alert-icon"><AlertTriangle size={20} /></div><div><strong>This batch was reported {batchReports.length} {batchReports.length === 1 ? 'time' : 'times'} by the community</strong><p>{batchReports.map((report) => <span className="batch-issue" key={report.id}>{issueLabel(report.issue_type)} {report.is_demo && <em>Demo</em>}</span>)}</p><Link to="/map" className="text-link">See reports on the map <ChevronRight size={15} /></Link></div></div>}
              <p className="limitations-note"><ShieldCheck size={17} /><span>Khati checks label text only. It cannot confirm a product is genuine. If in doubt, don’t use it and report it.</span></p>
              <div className="result-bottom-actions"><button className="button button-secondary" onClick={() => navigate('/report', { state: { product_name: result.extracted.product_name || '', batch_no: result.extracted.batch_no || '' } })}>Report this product <ChevronRight size={17} /></button><button className="button button-primary" onClick={startOver}>Scan another</button></div>
            </div>
          </article>
        </section>
      )}
    </div>
  )
}