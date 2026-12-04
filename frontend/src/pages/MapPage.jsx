import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ChevronRight, LoaderCircle, MapPin, Search, WifiOff } from 'lucide-react'
import MapView from '../components/MapView.jsx'
import { getReports } from '../api.js'
import { formatReportDate } from '../utils/dates.js'
import { ISSUE_TYPES, issueColor, issueLabel } from '../utils/issues.js'

export default function MapPage() {
  const [reports, setReports] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [activeIssue, setActiveIssue] = useState('all')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState(null)

  async function loadReports() {
    setLoading(true)
    setError('')
    try {
      setReports(await getReports())
    } catch {
      setError('We couldn’t load community reports. Check your connection and try again.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadReports() }, [])

  const filteredReports = useMemo(() => reports.filter((report) => {
    const matchesIssue = activeIssue === 'all' || report.issue_type === activeIssue
    const query = search.trim().toLowerCase()
    const matchesSearch = !query || `${report.product_name || ''} ${report.batch_no || ''}`.toLowerCase().includes(query)
    return matchesIssue && matchesSearch
  }), [reports, activeIssue, search])

  return (
    <div className="map-page">
      <div className="page-wrap map-heading-wrap">
        <div className="page-title-row"><div><p className="eyebrow"><span className="eyebrow-line" /> COMMUNITY SIGNALS</p><h1>Reports near and far</h1><p className="page-subtitle">Explore what shoppers have noticed across Bangladesh.</p></div><div className="report-count"><strong>{reports.length}</strong><span>reports<br />shared</span></div></div>
      </div>
      <section className="map-banner"><div><AlertTriangle size={18} /><span>Demo data is shown for illustration. Real community reports appear alongside it.</span></div><span className="demo-key"><i /> Demo report</span></section>
      <section className="map-main-area">
        <div className="map-toolbar page-wrap">
          <div className="filter-chips" role="group" aria-label="Filter reports by issue type">
            <button type="button" className={`filter-chip${activeIssue === 'all' ? ' selected' : ''}`} onClick={() => setActiveIssue('all')}>All reports</button>
            {ISSUE_TYPES.map((issue) => <button key={issue.value} type="button" className={`filter-chip${activeIssue === issue.value ? ' selected' : ''}`} onClick={() => setActiveIssue(issue.value)}><i style={{ backgroundColor: issue.color }} />{issue.label}</button>)}
          </div>
          <label className="map-search"><Search size={17} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search product or batch" aria-label="Search by product or batch number" />{search && <button type="button" aria-label="Clear search" onClick={() => setSearch('')}>×</button>}</label>
        </div>
        <div className="map-frame page-wrap">
          {loading ? <div className="map-loading" aria-label="Loading map"><div className="skeleton-map" /><div className="skeleton-row" /><div className="skeleton-row short" /></div> : error ? <div className="map-error"><WifiOff size={27} /><h2>Reports unavailable</h2><p>{error}</p><button className="button button-secondary" onClick={loadReports}>Try again</button></div> : (
            <MapView reports={filteredReports} height="440px" target={selected && { lat: selected.lat, lng: selected.lng }} onPinSelect={setSelected} />
          )}
        </div>
      </section>
      <section className="reports-list-section page-wrap">
        <div className="list-heading"><div><p className="eyebrow">LATEST FROM THE COMMUNITY</p><h2>Recent reports <span>{filteredReports.length}</span></h2></div><span className="sort-label">Newest first</span></div>
        {loading ? <div className="report-skeleton-list" aria-label="Loading reports"><div /><div /><div /></div> : error ? null : filteredReports.length === 0 ? (
          <div className="empty-reports"><span><MapPin size={23} /></span><h3>No matching reports</h3><p>Try a different filter, or share a report with the community.</p></div>
        ) : (
          <div className="report-list">
            {filteredReports.map((report) => <button className={`report-list-item${selected?.id === report.id ? ' selected' : ''}`} key={report.id} onClick={() => setSelected(report)}>
              <span className="report-pin-dot" style={{ backgroundColor: issueColor(report.issue_type) }} />
              <span className="report-list-main"><strong>{report.product_name}</strong><span>{issueLabel(report.issue_type)} <i /> {report.batch_no ? `Batch ${report.batch_no}` : 'No batch listed'}</span></span>
              <span className="report-list-date">{formatReportDate(report.created_at)}{report.is_demo && <em>Demo</em>}</span>
              <ChevronRight className="list-chevron" size={17} />
            </button>)}
          </div>
        )}
      </section>
    </div>
  )
}