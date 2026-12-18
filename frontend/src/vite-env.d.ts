/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_STATIC_PAGES?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
