/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  readonly VITE_API_MODE?: 'auto' | 'real' | 'mock'
  readonly VITE_API_TIMEOUT_MS?: string
  readonly VITE_API_FALLBACK_TO_MOCK?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
