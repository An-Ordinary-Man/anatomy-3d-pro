import {useEffect, useRef, useState} from 'react';
import {Send, Sparkles, X} from 'lucide-react';
import {Button} from '@/components/ui/button';
import type {JointMotionId} from '../joint-motion';
import {labels, type Mode} from '../organ-relations';
import {
  AiTutorError,
  CONTACT_EMAIL,
  askAiTutor,
  beginSession,
  challenge,
  type Session,
  type AiAction,
  type AiContext,
  type AiPresetId,
  type AiQuota,
} from './client';
import './ai-tutor.css';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'error';
  text: string;
  badges?: Array<{label: string; rejected?: boolean}>;
}

const VALID_MOTIONS = new Set<JointMotionId>([
  'elbow_flex',
  'shoulder_abd',
  'shoulder_flex',
  'knee_flex',
  'hip_flex',
  'ankle_flex',
]);

const VALID_PRESETS = new Set<AiPresetId>([
  'full',
  'skeleton',
  'muscular',
  'fascia',
  'neurovasc',
  'viscera',
  'ent',
  'eye',
]);

const PRESET_LABELS: Record<AiPresetId, string> = {
  full: '全身视图',
  skeleton: '骨骼视图',
  muscular: '肌骨视图',
  fascia: '筋膜视图',
  neurovasc: '脉管神经视图',
  viscera: '内脏视图',
  ent: '耳鼻咽喉·气管食管',
  eye: '眼部专题',
};

const VALID_MODES = new Set<string>(['all', 'none', ...Object.keys(labels)]);

const STARTER_PROMPTS = [
  '当前选中的结构有哪些血供、神经和毗邻？',
  '演示一下肘关节屈伸的原动肌和拮抗肌',
  '帮我打开耳鼻咽喉·气管食管专题',
  '切到半透明筋膜视图',
];

export interface AiTutorProps {
  open: boolean;
  onToggle: () => void;
  context: AiContext;
  /** Must perform exact ID lookup only — return matched display label or null if missing. */
  onFocusId: (id: string) => string | null;
  onShowRelations: (mode: Mode) => boolean;
  onOpenMotion: (motionId: JointMotionId) => void;
  onOpenPreset: (preset: AiPresetId) => void;
}

export function AiTutor({
  open,
  onToggle,
  context,
  onFocusId,
  onShowRelations,
  onOpenMotion,
  onOpenPreset,
}: AiTutorProps) {
  const [quota, setQuota] = useState<AiQuota | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState('');
  const [loading, setLoading] = useState(false);
  const [serviceNote, setServiceNote] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);

  const host = useRef<HTMLDivElement>(null);
  const [session,setSession] = useState<Session|null>(null);
  const [retry,setRetry] = useState(0);
  const current = useRef('');
  current.current = open ? JSON.stringify([context.sex,context.selectedId]) : '';

  useEffect(() => {
    if (!open) return;
    if (session) {
      const timer=setTimeout(()=>setSession(null),Math.max(0,session.expires-Date.now()-5000));
      return ()=>clearTimeout(timer);
    }
    const ac=new AbortController();
    const fail=(message:string)=>{if(!ac.signal.aborted)setServiceNote(message)};
    setServiceNote(null);
    const stop=challenge(host.current!,proof=>{
      beginSession(proof,ac.signal).then(next=>{
        if(ac.signal.aborted)return;
        setServiceNote(null);
        setSession(next);
        setQuota(next.quota);
      }).catch(err=>fail(err instanceof AiTutorError ? err.message : '联网验证失败，请重试。'));
    },fail);
    return ()=>{ac.abort();stop()};
  },[open,session,retry]);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, loading]);

  function applyActions(actions: AiAction[]): Array<{label: string; rejected?: boolean}> {
    const badges: Array<{label: string; rejected?: boolean}> = [];
    if (actions.length !== 1 || !actions[0]) return badges;
    for (const act of actions) {
      if (!act || typeof act !== 'object') continue;
      if (act.type === 'focus_structure' && typeof act.id === 'string') {
        const matched = onFocusId(act.id.trim());
        if (matched) badges.push({label: `已聚焦：${matched}`});
        else badges.push({label: `已拦截无效 ID：${act.id}`, rejected: true});
      } else if (act.type === 'show_relations' && typeof act.mode === 'string' && VALID_MODES.has(act.mode)) {
        const ok = onShowRelations(act.mode as Mode);
        if (ok) {
          const text = act.mode === 'all' ? '全部关联透视' : act.mode === 'none' ? '关闭关联' : labels[act.mode as keyof typeof labels];
          badges.push({label: `已切换：${text}`});
        }
      } else if (act.type === 'open_joint_motion' && VALID_MOTIONS.has(act.motionId)) {
        onOpenMotion(act.motionId);
        badges.push({label: `已打开关节运动：${act.motionId}`});
      } else if (act.type === 'open_preset' && VALID_PRESETS.has(act.preset)) {
        onOpenPreset(act.preset);
        badges.push({label: `已切换：${PRESET_LABELS[act.preset]}`});
      }
    }
    return badges;
  }

  async function send(raw?: string) {
    const text = (raw ?? draft).trim();
    if (!text || loading) return;
    if (!session) return;
    const source=current.current;

    setDraft('');
    setMessages(prev => [...prev, {id: `u_${Date.now()}`, role: 'user', text}]);
    setLoading(true);
    try {
      const res = await askAiTutor(text, context, session.token);
      setQuota(res.quota);
      setServiceNote(null);
      const badges = source === current.current ? applyActions(res.actions) : [];
      setMessages(prev => [
        ...prev,
        {id: `a_${Date.now()}`, role: 'assistant', text: res.reply, badges},
      ]);
    } catch (err) {
      if (err instanceof AiTutorError && err.status === 401) {setSession(null);setDraft(text)}
      if (err instanceof AiTutorError && err.quota) setQuota(err.quota);
      setMessages(prev => [
        ...prev,
        {
          id: `e_${Date.now()}`,
          role: 'error',
          text: err instanceof Error ? err.message : '请求失败，请稍后重试。',
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  const exhausted = quota !== null && quota.remaining <= 0;

  return (
    <>
      <Button
        variant="ghost"
        className={`ai-tutor-trigger ${open ? 'active' : ''}`}
        onClick={onToggle}
        title="AI 3D 解剖助教（每日免费限额）"
        aria-label="打开 AI 3D 解剖助教"
      >
        <Sparkles size={15} />
        <span>AI 助教</span>
      </Button>

      {open && (
        <section className="ai-tutor-panel" aria-label="AI 3D 解剖助教">
          <header className="ai-tutor-head">
            <div className="ai-tutor-title">
              <Sparkles size={16} />
              <span>AI 3D 解剖助教</span>
            </div>
            <div className="ai-head-right">
              <span className={`ai-quota-pill ${exhausted ? 'empty' : ''}`}>
                {quota ? `今日剩余 ${quota.remaining}/${quota.limit}` : '每日 10 次免费'}
              </span>
              <button
                type="button"
                className="ai-close-btn"
                onClick={onToggle}
                aria-label="关闭 AI 助教"
              >
                <X size={16} />
              </button>
            </div>
          </header>

          <div className="ai-tutor-body" ref={listRef}>
            <div className="ai-welcome">
              <strong>受 FMA 5.1.0 结构 ID 约束</strong>：查表与视图操作不扣 AI 次数。讲解、复习和出题由百炼基于图谱资料整理。问题发送到项目服务端，请勿填写个人病情或身份信息。
              {context.selectedName && (
                <div style={{marginTop: 4}}>
                  当前选中：<strong>{context.selectedName}</strong>
                  {context.selectedTa2 ? `（${context.selectedTa2}）` : ''}
                </div>
              )}
            </div>



            {messages.length === 0 && (
              <div className="ai-prompts">
                {STARTER_PROMPTS.map(prompt => (
                  <button
                    key={prompt}
                    type="button"
                    className="ai-prompt-btn"
                    disabled={loading || !session}
                    onClick={() => void send(prompt)}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            )}

            {messages.map(m => (
              <div key={m.id} className={`ai-msg ${m.role}`}>
                <div>{m.text}</div>
                {m.badges && m.badges.length > 0 && (
                  <div className="ai-action-tags">
                    {m.badges.map((b, i) => (
                      <span key={i} className={`ai-action-tag ${b.rejected ? 'rejected' : ''}`}>
                        {b.label}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}

            {loading && <div className="ai-msg assistant">正在思考并核对结构 ID…</div>}

            {exhausted && (
              <div className="ai-msg error">
                今日 AI 整理次数已用完，仍可查表，明日 0 点恢复。如有教学、科研或更大调用需求，欢迎发邮件至{' '}
                <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> 申请。
              </div>
            )}
          </div>

          <footer className="ai-tutor-foot">
            {!session && <div className="ai-verification">
              <div ref={host} />
              <div role="status">{serviceNote || '正在验证，首次使用可能需要点击下方验证框…'}</div>
              {serviceNote && <button type="button" onClick={()=>setRetry(n=>n+1)}>重新验证</button>}
            </div>}
            <div className="ai-input-row">
              <textarea
                className="ai-input"
                rows={1}
                value={draft}
                disabled={loading || !session}
                maxLength={600}
                placeholder={!session ? '请先完成验证' : '问血供、神经、毗邻或切换专题…'}
                onChange={e => setDraft(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    void send();
                  }
                }}
              />
              <button
                type="button"
                className="ai-send-btn"
                disabled={loading || !session || !draft.trim()}
                onClick={() => void send()}
                aria-label="发送问题"
              >
                <Send size={14} />
              </button>
            </div>
            <div className="ai-disclaimer">
              <span>仅用于学习参考，不作为临床诊断依据</span>
              <span>
                更多额度需求：<a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>
              </span>
            </div>
          </footer>
        </section>
      )}
    </>
  );
}
