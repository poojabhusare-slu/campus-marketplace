const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export function apiAssetUrl(path) {
  if (!path) return ''
  return new URL(path, API_BASE_URL).toString()
}

export async function apiRequest(path, options = {}) {
  const token = localStorage.getItem('campus_marketplace_token')
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData
  const headers = {
    ...(options.body && !isFormData ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers })
  } catch {
    throw new Error('Could not reach the marketplace API. Check that the backend is running.')
  }

  const data = response.status === 204
    ? null
    : await response.json().catch(() => null)

  if (!response.ok) {
    const detail = typeof data?.detail === 'string'
      ? data.detail
      : `Request failed (${response.status})`
    const error = new Error(detail)
    error.status = response.status
    throw error
  }

  return data
}
