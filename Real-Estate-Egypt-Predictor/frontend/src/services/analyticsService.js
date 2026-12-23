import { api } from './api'

const clean = (f) =>
  Object.fromEntries(Object.entries(f).filter(([, v]) => v !== '' && v != null))

const get = (path, params, signal) =>
  api.get(`/analytics/${path}`, { params: clean(params), signal }).then((r) => r.data.data)

export const getFilterOptions = (sector, signal) => get('filters', { sector }, signal)

/** All five dashboard datasets for the same filter set, fetched in parallel. */
export async function getDashboard(params, signal) {
  const [overview, prices, locations, properties, comparisons] = await Promise.all(
    ['overview', 'prices', 'locations', 'properties', 'comparisons'].map((p) => get(p, params, signal)),
  )
  return { overview, prices, locations, properties, comparisons }
}
