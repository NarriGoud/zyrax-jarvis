const DEFAULT_API_BASE = 'http://127.0.0.1:8787';

function normalizeBase(url, fallback) {
  const raw = typeof url === 'string' && url.trim() ? url.trim() : fallback;
  return raw.replace(/\/+$/, '');
}

function deriveWsBase(apiBase) {
  if (apiBase.startsWith('https://')) return 'wss://' + apiBase.slice('https://'.length);
  if (apiBase.startsWith('http://')) return 'ws://' + apiBase.slice('http://'.length);
  return apiBase;
}

export function getRuntimeConfig() {
  const cfg = (typeof window !== 'undefined' && window.__ZYRAX_CONFIG__) || {};
  const apiBaseUrl = normalizeBase(cfg.API_BASE_URL, DEFAULT_API_BASE);
  const wsBaseUrl = cfg.WS_BASE_URL
    ? normalizeBase(cfg.WS_BASE_URL, deriveWsBase(apiBaseUrl))
    : deriveWsBase(apiBaseUrl);
  return { API_BASE_URL: apiBaseUrl, WS_BASE_URL: wsBaseUrl };
}

export const { API_BASE_URL, WS_BASE_URL } = getRuntimeConfig();
