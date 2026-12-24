import type {JointMotionId} from '../joint-motion';
import type {Mode} from '../organ-relations';
import type {Sex} from '../anatomy';

export type AiPresetId =
  | 'full'
  | 'skeleton'
  | 'muscular'
  | 'fascia'
  | 'neurovasc'
  | 'viscera'
  | 'ent'
  | 'eye';

export type AiAction =
  | {type: 'focus_structure'; id: string; label?: string}
  | {type: 'show_relations'; mode: Mode}
  | {type: 'open_joint_motion'; motionId: JointMotionId}
  | {type: 'open_preset'; preset: AiPresetId};

export interface AiQuota {
  remaining: number;
  limit: number;
  siteRemaining: number;
  siteLimit: number;
  resetAt: string;
}

export interface AiContext {
  sex: Sex;
  selectedId?: string;
  selectedName?: string;
  selectedEn?: string;
  selectedTa2?: string;
  relationsSummary?: string;
}

export interface AiChatResponse {
  reply: string;
  actions: AiAction[];
  quota: AiQuota;
}

const DEVICE_ID_KEY = 'anatomy_pro_device_id';
const DEFAULT_ENDPOINT = 'https://anatomy-ai-tutor.senki-anatomy.workers.dev/api/ai-tutor';
export const CONTACT_EMAIL = 'senki@dotmail.com';

export function getAiEndpoint(): string {
  const configured = (import.meta as ImportMeta & {env?: Record<string, string | undefined>}).env
    ?.VITE_AI_TUTOR_ENDPOINT;
  return (configured?.trim() || DEFAULT_ENDPOINT).replace(/\/+$/, '');
}

export function getDeviceId(): string {
  try {
    const existing = localStorage.getItem(DEVICE_ID_KEY);
    if (existing && /^[a-zA-Z0-9_-]{12,64}$/.test(existing)) return existing;
    const generated =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID().replace(/-/g, '')
        : `${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 14)}`;
    localStorage.setItem(DEVICE_ID_KEY, generated);
    return generated;
  } catch {
    return 'anonymous_session';
  }
}

export class AiTutorError extends Error {
  status: number;
  quota?: AiQuota;
  constructor(message: string, status: number, quota?: AiQuota) {
    super(message);
    this.status = status;
    this.quota = quota;
  }
}

export async function fetchAiQuota(signal?: AbortSignal): Promise<AiQuota> {
  const url = `${getAiEndpoint()}/quota?deviceId=${encodeURIComponent(getDeviceId())}`;
  const res = await fetch(url, {method: 'GET', signal});
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    throw new AiTutorError(
      `AI 助教后端接口尚未部署或未配置（可发邮件至 ${CONTACT_EMAIL} 联系）。`,
      res.status || 503,
    );
  }
  if (!res.ok || !data || typeof data !== 'object') {
    const msg =
      (data as {error?: string} | null)?.error ??
      `暂无法获取今日剩余额度，请稍后重试（需求申请：${CONTACT_EMAIL}）。`;
    throw new AiTutorError(msg, res.status || 500);
  }
  return data as AiQuota;
}

export async function askAiTutor(
  message: string,
  context: AiContext,
  signal?: AbortSignal,
): Promise<AiChatResponse> {
  const res = await fetch(getAiEndpoint(), {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      message,
      deviceId: getDeviceId(),
      context,
    }),
    signal,
  });
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    throw new AiTutorError(
      `AI 助教接口尚未部署到当前站点。如需试用或教学对接，请发邮件至 ${CONTACT_EMAIL}。`,
      res.status || 503,
    );
  }
  if (!res.ok || !data || typeof data !== 'object') {
    const payload = data as {error?: string; quota?: AiQuota} | null;
    const msg =
      payload?.error ??
      (res.status === 429
        ? `今日免费体验次数已用完，明日 0 点恢复；如用于教学或有更多调用需求，请发邮件至 ${CONTACT_EMAIL} 申请。`
        : 'AI 助教暂时不可用，请稍后重试。');
    throw new AiTutorError(msg, res.status || 500, payload?.quota);
  }
  const typed = data as Partial<AiChatResponse>;
  if (typeof typed.reply !== 'string' || !typed.quota) {
    throw new AiTutorError('AI 助教返回格式异常，请稍后重试。', 502);
  }
  return {
    reply: typed.reply,
    actions: Array.isArray(typed.actions) ? typed.actions : [],
    quota: typed.quota,
  };
}
