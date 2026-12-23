import { api } from './api'

export const getFeatures = () => api.get('/features').then((r) => r.data.data)
export const getModelInfo = () => api.get('/model-info').then((r) => r.data.data)
export const getLocations = (sector) =>
  api.get('/locations', { params: { sector } }).then((r) => r.data.data)
export const getHealth = () => api.get('/health').then((r) => r.data)
export const predictPrice = (payload) => api.post('/predict', payload).then((r) => r.data)
