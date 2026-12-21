/** 将模型目录中的路径解析为兼容 GitHub Pages 子路径的资源地址。 */
export function resolveModelAssetUrl(url: string): string {
  if (/^https?:\/\//i.test(url)) return url;
  return `${import.meta.env.BASE_URL}${url.replace(/^\/+/, '')}`;
}

export interface RetryFetchOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  retries?: number;
  onRetry?: (attempt: number) => void;
}

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const t = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(t);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', onAbort, {once: true});
  });

/** 带独立超时的 fetch，防止手机端/内置浏览器单连接无限挂死。 */
export async function fetchWithTimeout(
  url: string,
  init: RequestInit & {timeoutMs?: number} = {},
): Promise<Response> {
  const {timeoutMs = 20000, signal: parentSignal, ...rest} = init;
  const ctrl = new AbortController();
  let timedOut = false;
  const onParentAbort = () => ctrl.abort();
  if (parentSignal) {
    if (parentSignal.aborted) {
      throw new DOMException('Aborted', 'AbortError');
    }
    parentSignal.addEventListener('abort', onParentAbort, {once: true});
  }
  const timer = setTimeout(() => {
    timedOut = true;
    ctrl.abort();
  }, timeoutMs);
  try {
    return await fetch(url, {...rest, signal: ctrl.signal});
  } catch (err) {
    if (timedOut) {
      throw new Error('网络连接超时，正在重试…');
    }
    throw err;
  } finally {
    clearTimeout(timer);
    parentSignal?.removeEventListener('abort', onParentAbort);
  }
}

/** 带指数退避重试的 JSON 拉取。 */
export async function fetchJsonWithRetry<T>(url: string, opts: RetryFetchOptions = {}): Promise<T> {
  const {signal, timeoutMs = 15000, retries = 3, onRetry} = opts;
  let lastErr: unknown = null;
  for (let attempt = 0; attempt < retries; attempt++) {
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    if (attempt > 0) {
      onRetry?.(attempt);
      await sleep(600 * attempt, signal);
    }
    try {
      const resp = await fetchWithTimeout(url, {
        signal,
        timeoutMs,
        cache: attempt > 0 ? 'reload' : 'default',
      });
      if (!resp.ok) throw new Error(`目录加载失败 (${resp.status})`);
      return (await resp.json()) as T;
    } catch (err) {
      if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) throw err;
      lastErr = err;
    }
  }
  throw lastErr instanceof Error ? lastErr : new Error('无法加载解剖结构目录，请检查网络后重试。');
}

/** 带超时保护的 gzip 解压，防止部分手机 WebView 的 DecompressionStream 卡死。 */
async function gunzipWithTimeout(payload: ArrayBuffer, timeoutMs = 12000): Promise<ArrayBuffer> {
  const decompressPromise = new Response(
    new Blob([payload]).stream().pipeThrough(new DecompressionStream('gzip')),
  ).arrayBuffer();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeoutPromise = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error('GZIP_DECODE_TIMEOUT')), timeoutMs);
  });
  try {
    return await Promise.race([decompressPromise, timeoutPromise]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}

/** 静态托管服务可能将 .gz 作为压缩响应或 gzip 文件提供。
 * fetch API 已经会解码 Content-Encoding，因此先检查载荷，避免重复解码。
 */
export async function decodeModelResponse(
  response: Response,
  expectedBytes: number,
  compressed: boolean,
): Promise<ArrayBuffer> {
  if (!response.ok) throw new Error(`无法加载解剖模型文件 (${response.status})。`);
  const payload = await response.arrayBuffer();
  const signature = new Uint8Array(payload, 0, Math.min(2, payload.byteLength));
  const gzip = compressed && signature[0] === 0x1f && signature[1] === 0x8b;
  const buffer = gzip ? await gunzipWithTimeout(payload) : payload;
  if (buffer.byteLength !== expectedBytes) {
    throw new Error('解剖模型分片不完整。');
  }
  return buffer;
}

/** 带超时、自动重试与 .bin 降级兜底的模型分片加载。 */
export async function fetchModelChunk(
  chunk: {url: string; gzip?: string; bytes: number},
  opts: {signal?: AbortSignal; onRetry?: (msg: string) => void} = {},
): Promise<ArrayBuffer> {
  const {signal, onRetry} = opts;
  const canGunzip = !!chunk.gzip && typeof DecompressionStream !== 'undefined';

  // 先尝试 gzip 压缩分片（体积小近一半），若解压不兼容或失败则自动回退到未压缩 .bin
  const plans: {url: string; compressed: boolean; timeoutMs: number; label: string}[] = [];
  if (canGunzip && chunk.gzip) {
    plans.push({url: chunk.gzip, compressed: true, timeoutMs: 20000, label: '压缩分片'});
    plans.push({url: chunk.gzip, compressed: true, timeoutMs: 24000, label: '重试压缩分片'});
  }
  plans.push({url: chunk.url, compressed: false, timeoutMs: 26000, label: '兼容分片'});
  plans.push({url: chunk.url, compressed: false, timeoutMs: 30000, label: '备用重试'});

  let lastErr: unknown = null;
  for (let i = 0; i < plans.length; i++) {
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    const plan = plans[i];
    if (i > 0) {
      onRetry?.(`网络波动，正在自动切换${plan.label}…`);
      await sleep(500 * i, signal);
    }
    try {
      const resp = await fetchWithTimeout(resolveModelAssetUrl(plan.url), {
        signal,
        timeoutMs: plan.timeoutMs,
        cache: i > 0 ? 'reload' : 'default',
      });
      return await decodeModelResponse(resp, chunk.bytes, plan.compressed);
    } catch (err) {
      if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) throw err;
      lastErr = err;
      // 若浏览器 gzip 解压本身异常，直接跳过后续 gzip 重试，立即降级到 .bin
      const msg = err instanceof Error ? err.message : '';
      if (plan.compressed && (msg.includes('GZIP_DECODE_TIMEOUT') || msg.toLowerCase().includes('decompress'))) {
        while (i + 1 < plans.length && plans[i + 1].compressed) i++;
      }
    }
  }
  throw lastErr instanceof Error ? lastErr : new Error('网络连接中断，无法完成模型加载，请点击重试。');
}
