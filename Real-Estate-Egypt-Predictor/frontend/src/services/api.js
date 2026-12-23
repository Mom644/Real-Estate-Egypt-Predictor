import axios from 'axios'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000',
  timeout: 20000,
})

export const isCanceled = (err) => axios.isCancel(err) || err?.code === 'ERR_CANCELED'

/** Turn any failed request into one readable sentence. */
export function errorMessage(err) {
  if (!err.response) {
    return 'Cannot reach the server. Start the backend (uvicorn main:app --reload) and check VITE_API_BASE_URL.'
  }
  const d = err.response.data
  if (d?.message) return d.message
  if (Array.isArray(d?.detail)) {
    return d.detail.map((x) => `${(x.loc || []).slice(1).join('.')}: ${x.msg}`).join('; ')
  }
  if (typeof d?.detail === 'string') return d.detail
  return `Request failed (${err.response.status}).`
}
