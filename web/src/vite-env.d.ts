/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_BACKEND_URL?: string;
  /** "true" shows the dev pages (/dev/composants) in a build: Preview only, never Production. */
  readonly VITE_SHOW_DEV_PAGES?: string;
}
