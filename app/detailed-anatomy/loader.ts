import {fetchJsonWithRetry, fetchWithTimeout, resolveModelAssetUrl} from '../model-download';
import type {
  DetailedAssetSpec,
  DetailedOrganManifest,
  DetailedRegistry,
  DetailedRegistryOrgan,
  DetailedVariantSpec,
  Laterality,
} from './types';

const CACHE_NAME = 'anatomy-detailed-glb-v1';

let registryPromise: Promise<DetailedRegistry> | null = null;
const manifestCache = new Map<string, Promise<DetailedOrganManifest>>();

export function fetchDetailedRegistry(): Promise<DetailedRegistry> {
  if (!registryPromise) {
    registryPromise = fetchJsonWithRetry<DetailedRegistry>(
      resolveModelAssetUrl('models/detailed/registry.json'),
      {timeoutMs: 12000, retries: 2},
    ).catch(err => {
      registryPromise = null;
      throw err;
    });
  }
  return registryPromise;
}

export function fetchDetailedManifest(manifestUrl: string): Promise<DetailedOrganManifest> {
  const existing = manifestCache.get(manifestUrl);
  if (existing) return existing;
  const p = fetchJsonWithRetry<DetailedOrganManifest>(resolveModelAssetUrl(manifestUrl), {
    timeoutMs: 15000,
    retries: 2,
  }).catch(err => {
    manifestCache.delete(manifestUrl);
    throw err;
  });
  manifestCache.set(manifestUrl, p);
  return p;
}

/** Match a selected whole-body partId or conceptId to a registered detailed organ + default side. */
export function matchDetailedOrgan(
  registry: DetailedRegistry | null,
  partIds: string[],
  conceptId?: string,
): {organ: DetailedRegistryOrgan; preferredSide?: Laterality} | null {
  if (!registry) return null;
  for (const organ of registry.organs) {
    for (const pid of partIds) {
      if (organ.triggerPartIds.includes(pid)) {
        return {organ, preferredSide: organ.defaultVariantByTrigger?.[pid]};
      }
    }
    if (conceptId && organ.triggerConceptIds.includes(conceptId)) {
      return {organ, preferredSide: organ.defaultVariantByTrigger?.[conceptId]};
    }
  }
  return null;
}

function getCacheKey(asset: DetailedAssetSpec): string {
  return `https://detailed-cache.anatomy.local/${asset.id}/${asset.file}`;
}

async function openAssetCache(): Promise<Cache | null> {
  if (typeof window === 'undefined' || !('caches' in window)) return null;
  try {
    return await window.caches.open(CACHE_NAME);
  } catch {
    return null;
  }
}

export async function isVariantCached(variant: DetailedVariantSpec): Promise<boolean> {
  if (!variant.assets || variant.assets.length === 0) return true;
  const cache = await openAssetCache();
  if (!cache) return false;
  try {
    for (const asset of variant.assets) {
      const hit = await cache.match(getCacheKey(asset));
      if (!hit) return false;
    }
    return true;
  } catch {
    return false;
  }
}

export async function clearDetailedAssetCache(): Promise<void> {
  if (typeof window === 'undefined' || !('caches' in window)) return;
  try {
    await window.caches.delete(CACHE_NAME);
  } catch {
    // ignore storage errors
  }
}

async function readResponseWithProgress(
  resp: Response,
  expectedBytes: number,
  onBytes?: (loaded: number) => void,
): Promise<ArrayBuffer> {
  if (!resp.body || !onBytes) {
    const buf = await resp.arrayBuffer();
    onBytes?.(buf.byteLength);
    return buf;
  }
  const reader = resp.body.getReader();
  const chunks: Uint8Array[] = [];
  let loaded = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    if (value) {
      chunks.push(value);
      loaded += value.byteLength;
      onBytes(loaded);
    }
  }
  const total = loaded || expectedBytes;
  const out = new Uint8Array(total);
  let offset = 0;
  for (const c of chunks) {
    out.set(c, offset);
    offset += c.byteLength;
  }
  return out.buffer;
}

export interface LoadedAssetBuffer {
  asset: DetailedAssetSpec;
  buffer: ArrayBuffer;
  fromCache: boolean;
}

export async function loadDetailedAssetBuffer(
  asset: DetailedAssetSpec,
  opts: {
    signal?: AbortSignal;
    onBytes?: (loaded: number) => void;
    onStatus?: (msg: string) => void;
  } = {},
): Promise<LoadedAssetBuffer> {
  const {signal, onBytes, onStatus} = opts;
  const cache = await openAssetCache();
  const cacheKey = getCacheKey(asset);

  if (cache) {
    try {
      const cached = await cache.match(cacheKey);
      if (cached) {
        const buffer = await cached.arrayBuffer();
        if (buffer.byteLength > 0) {
          onBytes?.(buffer.byteLength);
          return {asset, buffer, fromCache: true};
        }
      }
    } catch {
      // Cache read failure falls back to network
    }
  }

  let lastErr: unknown = null;
  for (let i = 0; i < asset.urls.length; i++) {
    const rawUrl = asset.urls[i];
    const url = resolveModelAssetUrl(rawUrl);
    for (let attempt = 0; attempt < 2; attempt++) {
      if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
      if (attempt > 0) {
        onStatus?.(`网络波动，正在重试下载 ${asset.file}…`);
      }
      try {
        const resp = await fetchWithTimeout(url, {
          signal,
          timeoutMs: 30000,
          mode: 'cors',
          cache: attempt > 0 ? 'reload' : 'default',
        });
        if (!resp.ok) {
          throw new Error(`模型下载失败 (${resp.status})`);
        }
        const buffer = await readResponseWithProgress(resp, asset.bytes, onBytes);
        if (buffer.byteLength < 1024) {
          throw new Error('下载的模型文件不完整');
        }
        if (cache) {
          try {
            await cache.put(
              cacheKey,
              new Response(buffer.slice(0), {
                headers: {
                  'Content-Type': 'model/gltf-binary',
                  'X-Asset-Id': asset.id,
                },
              }),
            );
          } catch {
            // Quota or private-browsing storage failure shouldn't block rendering
          }
        }
        return {asset, buffer, fromCache: false};
      } catch (err) {
        if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) throw err;
        lastErr = err;
      }
    }
  }

  throw lastErr instanceof Error
    ? lastErr
    : new Error('无法下载精细解剖模型，请检查网络连接后重试。');
}

export async function loadDetailedVariantBuffers(
  variant: DetailedVariantSpec,
  opts: {
    signal?: AbortSignal;
    onProgress?: (loadedBytes: number, totalBytes: number) => void;
    onStatus?: (msg: string) => void;
  } = {},
): Promise<{buffers: LoadedAssetBuffer[]; allFromCache: boolean}> {
  const loadedPerAsset = new Array<number>(variant.assets.length).fill(0);
  const totalBytes = variant.totalBytes || variant.assets.reduce((a, b) => a + b.bytes, 0);

  const buffers = await Promise.all(
    variant.assets.map((asset, idx) =>
      loadDetailedAssetBuffer(asset, {
        signal: opts.signal,
        onStatus: opts.onStatus,
        onBytes: bytes => {
          loadedPerAsset[idx] = bytes;
          const sum = loadedPerAsset.reduce((a, b) => a + b, 0);
          opts.onProgress?.(Math.min(sum, totalBytes), totalBytes);
        },
      }),
    ),
  );

  return {
    buffers,
    allFromCache: buffers.every(b => b.fromCache),
  };
}
