export interface Env {
  QUOTA_KV: KVNamespace;
  BAILIAN_API_KEY: string;
  AI_BASE_URL: string;
  AI_MODEL: string;
  USER_DAILY_LIMIT: string;
  SITE_DAILY_LIMIT: string;
  CONTACT_EMAIL: string;
  ALLOWED_ORIGINS: string;
}

type AiAction =
  | {type: 'focus_structure'; id: string}
  | {type: 'show_relations'; mode: string}
  | {type: 'open_joint_motion'; motionId: string}
  | {type: 'open_preset'; preset: string};

interface QuotaStatus {
  remaining: number;
  limit: number;
  siteRemaining: number;
  siteLimit: number;
  resetAt: string;
}

const VALID_MOTIONS = new Set([
  'elbow_flex',
  'shoulder_abd',
  'shoulder_flex',
  'knee_flex',
  'hip_flex',
  'ankle_flex',
]);

const VALID_PRESETS = new Set([
  'full',
  'skeleton',
  'muscular',
  'fascia',
  'neurovasc',
  'viscera',
  'ent',
  'eye',
]);

const TOOLS = [
  {
    type: 'function',
    function: {
      name: 'focus_structure',
      description: '当用户明确提到某个已知精确结构 ID（如上下文中的 selectedId 或 FMA/FJ/SUP ID）时聚焦它。禁止编造不存在的 ID。',
      parameters: {
        type: 'object',
        properties: {id: {type: 'string', description: '精确结构 ID'}},
        required: ['id'],
        additionalProperties: false,
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'show_relations',
      description: '切换当前选中结构的权威关联高亮通道（数据由前端 FMA/独立结构 ID 表提供）。',
      parameters: {
        type: 'object',
        properties: {
          mode: {
            type: 'string',
            enum: ['all', 'artery', 'vein', 'motor', 'sensory', 'autonomic', 'nerve', 'neighbor', 'attachment', 'none'],
          },
        },
        required: ['mode'],
        additionalProperties: false,
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'open_joint_motion',
      description: '打开实时关节运动与肌肉舒缩仿真演示。',
      parameters: {
        type: 'object',
        properties: {
          motionId: {
            type: 'string',
            enum: ['elbow_flex', 'shoulder_abd', 'shoulder_flex', 'knee_flex', 'hip_flex', 'ankle_flex'],
          },
        },
        required: ['motionId'],
        additionalProperties: false,
      },
    },
  },
  {
    type: 'function',
    function: {
      name: 'open_preset',
      description: '切换解剖系统或专科专题预设视图。',
      parameters: {
        type: 'object',
        properties: {
          preset: {
            type: 'string',
            enum: ['full', 'skeleton', 'muscular', 'fascia', 'neurovasc', 'viscera', 'ent', 'eye'],
          },
        },
        required: ['preset'],
        additionalProperties: false,
      },
    },
  },
];

function bjtDayInfo(): {dayKey: string; resetAt: string} {
  const nowMs = Date.now();
  const bjtMs = nowMs + 8 * 3600 * 1000;
  const bjtDate = new Date(bjtMs);
  const y = bjtDate.getUTCFullYear();
  const m = String(bjtDate.getUTCMonth() + 1).padStart(2, '0');
  const d = String(bjtDate.getUTCDate()).padStart(2, '0');
  const nextMidnightBjtMs = Date.UTC(y, bjtDate.getUTCMonth(), bjtDate.getUTCDate() + 1, 0, 0, 0);
  const resetAt = new Date(nextMidnightBjtMs - 8 * 3600 * 1000).toISOString();
  return {dayKey: `${y}-${m}-${d}`, resetAt};
}

async function sha256Hex(input: string): Promise<string> {
  const data = new TextEncoder().encode(input);
  const digest = await crypto.subtle.digest('SHA-256', data);
  return [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 32);
}

function getCorsHeaders(req: Request, env: Env): Record<string, string> {
  const origin = req.headers.get('Origin') || '';
  const allowed = env.ALLOWED_ORIGINS.split(',').map(s => s.trim()).filter(Boolean);
  const match = allowed.includes(origin) ? origin : allowed[0] || '*';
  return {
    'Access-Control-Allow-Origin': match,
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Max-Age': '86400',
    Vary: 'Origin',
  };
}

function json(data: unknown, status: number, cors: Record<string, string>): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      ...cors,
    },
  });
}

async function readCount(kv: KVNamespace, key: string): Promise<number> {
  const v = await kv.get(key);
  const n = v ? Number.parseInt(v, 10) : 0;
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

function buildQuota(userUsed: number, userLimit: number, siteUsed: number, siteLimit: number, resetAt: string): QuotaStatus {
  return {
    remaining: Math.max(0, userLimit - userUsed),
    limit: userLimit,
    siteRemaining: Math.max(0, siteLimit - siteUsed),
    siteLimit,
    resetAt,
  };
}

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const cors = getCorsHeaders(req, env);
    if (req.method === 'OPTIONS') return new Response(null, {status: 204, headers: cors});

    const url = new URL(req.url);
    const userLimit = Math.max(1, Number.parseInt(env.USER_DAILY_LIMIT || '10', 10));
    const siteLimit = Math.max(1, Number.parseInt(env.SITE_DAILY_LIMIT || '200', 10));
    const contact = env.CONTACT_EMAIL || 'senki@dotmail.com';
    const {dayKey, resetAt} = bjtDayInfo();

    const ip = req.headers.get('CF-Connecting-IP') || 'local';

    if (req.method === 'GET' && url.pathname.endsWith('/quota')) {
      const deviceId = (url.searchParams.get('deviceId') || 'anonymous').slice(0, 64);
      const userHash = await sha256Hex(`${ip}|${deviceId}`);
      const [userUsed, siteUsed] = await Promise.all([
        readCount(env.QUOTA_KV, `u:${dayKey}:${userHash}`),
        readCount(env.QUOTA_KV, `s:${dayKey}`),
      ]);
      return json(buildQuota(userUsed, userLimit, siteUsed, siteLimit, resetAt), 200, cors);
    }

    if (req.method !== 'POST' || !url.pathname.endsWith('/ai-tutor')) {
      return json({error: 'Not Found'}, 404, cors);
    }

    if (!env.BAILIAN_API_KEY) {
      return json({error: `服务端尚未配置 API Key（管理员请联系 ${contact}）。`}, 503, cors);
    }

    let body: {message?: unknown; deviceId?: unknown; context?: Record<string, unknown>};
    try {
      body = (await req.json()) as typeof body;
    } catch {
      return json({error: '请求体必须是合法 JSON。'}, 400, cors);
    }

    const message = typeof body.message === 'string' ? body.message.trim() : '';
    if (!message || message.length > 600) {
      return json({error: '问题长度需在 1–600 字之间。'}, 400, cors);
    }

    const deviceId = typeof body.deviceId === 'string' ? body.deviceId.slice(0, 64) : 'anonymous';
    const userHash = await sha256Hex(`${ip}|${deviceId}`);
    const userKey = `u:${dayKey}:${userHash}`;
    const siteKey = `s:${dayKey}`;

    const [userUsed, siteUsed] = await Promise.all([
      readCount(env.QUOTA_KV, userKey),
      readCount(env.QUOTA_KV, siteKey),
    ]);

    if (userUsed >= userLimit || siteUsed >= siteLimit) {
      const reason =
        siteUsed >= siteLimit
          ? `今日全站免费体验总额度已用完，明日 0 点恢复；如有教学或更多调用需求，请发邮件至 ${contact} 申请。`
          : `今日个人免费次数（${userLimit} 次）已用完，明日 0 点恢复；如有教学或更多调用需求，请发邮件至 ${contact} 申请。`;
      console.log(JSON.stringify({event: 'quota_blocked', dayKey, userLimitHit: userUsed >= userLimit, siteLimitHit: siteUsed >= siteLimit}));
      return json({error: reason, quota: buildQuota(userUsed, userLimit, siteUsed, siteLimit, resetAt)}, 429, cors);
    }

    const ctx = body.context && typeof body.context === 'object' ? body.context : {};
    const systemPrompt = [
      '你是「人体图谱 PRO · 三维精密解剖」的 AI 3D 解剖学习助教。',
      '必须遵守以下医学严谨性原则：',
      '1. 只依据当前上下文提供的 FMA 5.1.0 / TA2 / 权威关联记录与标准解剖学教材知识作答，绝不猜测或编造不存在的血供/神经支配关系。',
      '2. 若用户询问的细小分支不在当前模型或记录中，直接如实说明“当前图谱暂无该记录，请结合教材核对”。',
      '3. 调用工具时，只允许传入上下文里已确认的精确结构 ID，绝不自行编造 ID。',
      '4. 回答简洁清晰，末尾可简短提示“仅供学习参考，不作为临床诊断依据”。',
      `当前图谱性别：${ctx.sex === 'female' ? '女性' : '男性'}`,
      ctx.selectedId ? `当前选中结构 ID：${String(ctx.selectedId)}` : '当前未选中结构',
      ctx.selectedName ? `当前选中结构名称：${String(ctx.selectedName)}` : '',
      ctx.selectedTa2 ? `TA2：${String(ctx.selectedTa2)}` : '',
      ctx.relationsSummary ? `当前选中结构已核对关系摘要：\n${String(ctx.relationsSummary).slice(0, 1200)}` : '',
    ]
      .filter(Boolean)
      .join('\n');

    const upstreamUrl = `${env.AI_BASE_URL.replace(/\/+$/, '')}/chat/completions`;
    let upstreamRes: Response;
    try {
      upstreamRes = await fetch(upstreamUrl, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${env.BAILIAN_API_KEY}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          model: env.AI_MODEL || 'qwen-plus',
          temperature: 0.2,
          max_tokens: 600,
          tools: TOOLS,
          tool_choice: 'auto',
          messages: [
            {role: 'system', content: systemPrompt},
            {role: 'user', content: message},
          ],
        }),
      });
    } catch (err) {
      console.error(JSON.stringify({event: 'upstream_network_error', msg: String(err)}));
      return json({error: '模型服务连接失败，请稍后重试。'}, 502, cors);
    }

    if (!upstreamRes.ok) {
      const errText = await upstreamRes.text().catch(() => '');
      console.error(JSON.stringify({event: 'upstream_http_error', status: upstreamRes.status, body: errText.slice(0, 240)}));
      return json({error: `模型服务暂不可用（HTTP ${upstreamRes.status}），请稍后重试。`}, 502, cors);
    }

    const data = (await upstreamRes.json()) as {
      choices?: Array<{
        message?: {
          content?: string | null;
          tool_calls?: Array<{function?: {name?: string; arguments?: string}}>;
        };
      }>;
    };

    const msg = data.choices?.[0]?.message;
    const actions: AiAction[] = [];

    for (const tc of msg?.tool_calls ?? []) {
      const fn = tc.function?.name;
      if (!fn || !tc.function?.arguments) continue;
      try {
        const args = JSON.parse(tc.function.arguments) as Record<string, unknown>;
        if (fn === 'focus_structure' && typeof args.id === 'string' && args.id.trim()) {
          actions.push({type: 'focus_structure', id: args.id.trim()});
        } else if (fn === 'show_relations' && typeof args.mode === 'string') {
          actions.push({type: 'show_relations', mode: args.mode});
        } else if (fn === 'open_joint_motion' && typeof args.motionId === 'string' && VALID_MOTIONS.has(args.motionId)) {
          actions.push({type: 'open_joint_motion', motionId: args.motionId});
        } else if (fn === 'open_preset' && typeof args.preset === 'string' && VALID_PRESETS.has(args.preset)) {
          actions.push({type: 'open_preset', preset: args.preset});
        }
      } catch {
        // Ignore malformed tool args
      }
    }

    const reply =
      (msg?.content && msg.content.trim()) ||
      (actions.length > 0 ? '已为你执行对应三维操作，你可以在视图中继续查看。' : '暂未生成有效回复，请换个问法试试。');

    // Charge quota only after a successful upstream response
    const nextUser = userUsed + 1;
    const nextSite = siteUsed + 1;
    await Promise.all([
      env.QUOTA_KV.put(userKey, String(nextUser), {expirationTtl: 172800}),
      env.QUOTA_KV.put(siteKey, String(nextSite), {expirationTtl: 172800}),
    ]);

    console.log(JSON.stringify({event: 'chat_ok', dayKey, model: env.AI_MODEL, actionsCount: actions.length}));
    return json(
      {
        reply,
        actions,
        quota: buildQuota(nextUser, userLimit, nextSite, siteLimit, resetAt),
      },
      200,
      cors,
    );
  },
};
