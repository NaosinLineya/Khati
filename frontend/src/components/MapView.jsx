import { useEffect } from 'react'
import { CircleMarker, MapContainer, Popup, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { issueColor, issueLabel } from '../utils/issues.js'
import { formatReportDate } from '../utils/dates.js'

function MapController({ target, onClick }) {
  const map = useMap()
  useEffect(() => {
    if (target) map.flyTo([target.lat, target.lng], Math.max(map.getZoom(), 12), { duration: 0.6 })
  }, [map, target])
  useMapEvents({ click: (event) => onClick?.(event.latlng) })
  return null
}

export default function MapView({ reports = [], height = '420px', target, onPinSelect, onClick, selectedPoint }) {
  return (
    <MapContainer center={[23.8103, 90.4125]} zoom={7} scrollWheelZoom className="leaflet-map" style={{ height }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <MapController target={target} onClick={onClick} />
      {reports.map((report) => (
        <CircleMarker
          key={report.id}
          center={[report.lat, report.lng]}
          radius={8}
          pathOptions={{ color: '#fff', weight: 2, fillColor: issueColor(report.issue_type), fillOpacity: 0.95 }}
          eventHandlers={{ click: () => onPinSelect?.(report) }}
        >
          <Popup>
            <div className="map-popup">
              <strong>{report.product_name}</strong>
              <span>{issueLabel(report.issue_type)}</span>
              <span>Batch: {report.batch_no || 'Not provided'}</span>
              {report.note && <span>{report.note}</span>}
              <span>{formatReportDate(report.created_at)}</span>
              {report.is_demo && <em>Demo data</em>}
            </div>
          </Popup>
        </CircleMarker>
      ))}
      {selectedPoint && (
        <CircleMarker center={[selectedPoint.lat, selectedPoint.lng]} radius={9} pathOptions={{ color: '#fff', weight: 3, fillColor: '#176e61', fillOpacity: 1 }} />
      )}
    </MapContainer>
  )
}