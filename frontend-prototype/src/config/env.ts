export type ApiMode = 'auto' | 'real' | 'mock'

const rawMode = import.meta.env.VITE_API_MODE?.trim().toLowerCase()

export const env = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').trim().replace(/\/$/, ''),
  apiMode: (rawMode === 'auto' || rawMode === 'mock' ? rawMode : 'real') as ApiMode,
  apiTimeoutMs: Number(import.meta.env.VITE_API_TIMEOUT_MS ?? 10_000),
  fallbackToMock: import.meta.env.VITE_API_FALLBACK_TO_MOCK === 'true',
}

export const shouldUseMockOnly = env.apiMode === 'mock'
