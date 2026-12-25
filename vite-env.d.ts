/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_ICP_BEIAN?: string;
  readonly VITE_MPS_BEIAN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
