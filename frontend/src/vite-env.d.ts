/// <reference types="vite/client" />

declare interface ImportMetaEnv {
  // Canonical (Docker/compose/.env). Empty = same-origin via the nginx proxy.
  readonly VITE_API_BASE_URL: string;
  // Back-compat alias used by the local dev script (start-vigil.ps1).
  readonly VITE_API_URL: string;
}

declare interface ImportMeta {
  readonly env: ImportMetaEnv;
}
