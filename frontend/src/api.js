const API_BASE_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(status, message, details = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options)
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, 'Could not reach Khati. Check your connection and try again.')
  }

  if (!response.ok) {
    let details = null
    try {
      details = await response.json()
    } catch {
      details = null
    }
    const message = details?.detail || `Request failed (${response.status}).`
    throw new ApiError(response.status, Array.isArray(message) ? message.map((item) => item.msg).join(', ') : String(message), details)
  }

  if (response.status === 204) return null
  return response.json()
}

export function analyzeImages(files, signal) {
  const formData = new FormData()
  files.forEach((file) => formData.append('images', file, file.name))
  return request('/analyze', { method: 'POST', body: formData, signal })
}

export function evaluateExtracted(extracted) {
  return request('/evaluate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ extracted }),
  })
}

export function getReports(batchNo) {
  const query = batchNo ? `?batch_no=${encodeURIComponent(batchNo)}` : ''
  return request(`/reports${query}`)
}

export function createReport(payload) {
  return request('/reports', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function getHealth() {
  return request('/health')
}