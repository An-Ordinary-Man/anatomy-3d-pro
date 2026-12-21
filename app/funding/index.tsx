import {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {CheckCircle2, Clock, Heart, Target, Users, X} from 'lucide-react';
import './funding.css';

export interface FundingMilestone {
  id: string;
  stage: string;
  title: string;
  target: number;
  desc: string;
}

export interface FundingDonor {
  name: string;
  amount: number;
  date?: string;
  note?: string;
}

export interface FundingData {
  updatedAt: string;
  currency?: string;
  milestones: FundingMilestone[];
  donors: FundingDonor[];
}

const DEFAULT_DATA: FundingData = {
  updatedAt: '2026-12-21',
  currency: '¥',
  milestones: [
    {
      id: 'domain',
      stage: '阶段一',
      title: '购置专属独立域名',
      target: 75,
      desc: '绑定独立域名接入全球加速，解决国内部分网络打不开默认域名的问题',
    },
    {
      id: 'ios',
      stage: '阶段二',
      title: '上架 iOS App Store',
      target: 750,
      desc: '支付苹果开发者账号年费（$99），让 iPhone / iPad 用户可直接在商店免费下载',
    },
  ],
  donors: [],
};

function fmtMoney(n: number) {
  return Number.isInteger(n) ? String(n) : n.toFixed(2).replace(/\.?0+$/, '');
}

export function FundingTracker() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<FundingData>(DEFAULT_DATA);
  const [sortBy, setSortBy] = useState<'recent' | 'amount'>('recent');

  const fetchFunding = useCallback(() => {
    const base = import.meta.env.BASE_URL || '/';
    fetch(`${base}funding.json?t=${Date.now()}`, {cache: 'no-store'})
      .then(r => (r.ok ? (r.json() as Promise<FundingData>) : null))
      .then(json => {
        if (json && Array.isArray(json.milestones) && Array.isArray(json.donors)) {
          setData(json);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetchFunding();
  }, [fetchFunding]);

  const currency = data.currency || '¥';
  const stage1 = data.milestones[0] ?? DEFAULT_DATA.milestones[0];
  const stage2 = data.milestones[1] ?? DEFAULT_DATA.milestones[1];

  const totalRaised = useMemo(
    () => Math.round(data.donors.reduce((sum, d) => sum + (Number(d.amount) || 0), 0) * 100) / 100,
    [data.donors],
  );

  // Two-stage visual percentages: Stage 1 (0 -> target1) and Stage 2 (target1 -> target2)
  const s1Pct = Math.min(100, stage1.target > 0 ? (totalRaised / stage1.target) * 100 : 0);
  const s2Span = Math.max(1, stage2.target - stage1.target);
  const s2Pct = Math.min(100, Math.max(0, ((totalRaised - stage1.target) / s2Span) * 100));
  const overallPct = Math.min(100, stage2.target > 0 ? (totalRaised / stage2.target) * 100 : 0);

  const sortedDonors = useMemo(() => {
    const list = data.donors.map((d, idx) => ({...d, _idx: idx}));
    if (sortBy === 'amount') {
      list.sort((a, b) => b.amount - a.amount || a._idx - b._idx);
    }
    return list;
  }, [data.donors, sortBy]);

  const openModal = () => {
    fetchFunding();
    dialog.current?.showModal();
  };

  const openSupport = () => {
    dialog.current?.close();
    window.dispatchEvent(new CustomEvent('open-author-support'));
  };

  return (
    <>
      <button
        type="button"
        className="funding-trigger"
        aria-label="集款进度与鸣谢榜"
        title="查看域名与 iOS 上架集款进度及支持者名单"
        aria-haspopup="dialog"
        onClick={openModal}
      >
        <Target size={17} />
        <span>集款</span>
      </button>

      {createPortal(
        <dialog
          ref={dialog}
          className="funding-dialog"
          aria-labelledby="funding-heading"
          onKeyDown={e => e.stopPropagation()}
          onClick={e => {
            if (e.target === e.currentTarget) dialog.current?.close();
          }}
        >
          <section>
            <button
              type="button"
              className="dismiss"
              aria-label="关闭集款进度窗口"
              onClick={() => dialog.current?.close()}
            >
              <X size={19} />
            </button>

            <h2 id="funding-heading">
              <Target size={22} />
              项目集款进度
            </h2>
            <p className="funding-lead">
              图谱永久免费开源。所有赞赏用于覆盖基础设施成本，每笔收款由作者核对后透明登记。
            </p>

            {/* Hero summary + two-segment visual bar */}
            <div className="funding-hero">
              <div className="funding-hero-top">
                <div>
                  <span className="funding-raised">
                    {currency}
                    {fmtMoney(totalRaised)}
                  </span>
                  <span className="funding-goal">
                    {' '}
                    / {currency}
                    {fmtMoney(stage2.target)}
                  </span>
                </div>
                <span className="funding-badge">
                  <Users size={13} />
                  {data.donors.length} 位支持者 · {Math.round(overallPct)}%
                </span>
              </div>

              <div
                className="funding-dual-track"
                role="progressbar"
                aria-valuenow={totalRaised}
                aria-valuemin={0}
                aria-valuemax={stage2.target}
                aria-label="两段里程碑总进度"
              >
                <div className="track-seg seg-1">
                  <div className="track-fill fill-1" style={{width: `${s1Pct}%`}} />
                </div>
                <div className="track-divider" title={`阶段一目标 ${currency}${stage1.target}`} />
                <div className="track-seg seg-2">
                  <div className="track-fill fill-2" style={{width: `${s2Pct}%`}} />
                </div>
              </div>
              <div className="funding-track-labels">
                <span>{currency}0</span>
                <span className={totalRaised >= stage1.target ? 'reached' : ''}>
                  {stage1.stage} {currency}
                  {stage1.target}
                </span>
                <span className={totalRaised >= stage2.target ? 'reached' : ''}>
                  {stage2.stage} {currency}
                  {stage2.target}
                </span>
              </div>
            </div>

            {/* Milestone Cards */}
            <div className="funding-milestones">
              {[
                {m: stage1, pct: s1Pct, done: totalRaised >= stage1.target, active: totalRaised < stage1.target},
                {
                  m: stage2,
                  pct: s2Pct,
                  done: totalRaised >= stage2.target,
                  active: totalRaised >= stage1.target && totalRaised < stage2.target,
                },
              ].map(({m, pct, done, active}) => (
                <div key={m.id} className={`milestone-card ${done ? 'is-done' : active ? 'is-active' : ''}`}>
                  <div className="milestone-head">
                    <div className="milestone-title-row">
                      <span className="milestone-tag">{m.stage}</span>
                      <strong>{m.title}</strong>
                    </div>
                    <span className={`milestone-status ${done ? 'done' : ''}`}>
                      {done ? (
                        <>
                          <CheckCircle2 size={13} /> 已达成
                        </>
                      ) : (
                        <>
                          {currency}
                          {fmtMoney(m.target)} · {Math.round(pct)}%
                        </>
                      )}
                    </span>
                  </div>
                  <p className="milestone-desc">{m.desc}</p>
                </div>
              ))}
            </div>

            {/* Donor Wall */}
            <div className="donor-section">
              <div className="donor-header">
                <h3>
                  支持者鸣谢榜 <span>({data.donors.length})</span>
                </h3>
                {data.donors.length > 1 && (
                  <div className="donor-sort" role="group" aria-label="排序方式">
                    <button
                      type="button"
                      aria-pressed={sortBy === 'recent'}
                      onClick={() => setSortBy('recent')}
                    >
                      最新
                    </button>
                    <button
                      type="button"
                      aria-pressed={sortBy === 'amount'}
                      onClick={() => setSortBy('amount')}
                    >
                      金额
                    </button>
                  </div>
                )}
              </div>

              {sortedDonors.length === 0 ? (
                <div className="donor-empty">
                  筹款刚刚开启，欢迎成为第 1 位登上鸣谢榜的支持者！
                  <br />
                  付款时在备注里写上你想展示的<strong>昵称或姓名</strong>即可登记入榜。
                </div>
              ) : (
                <ul className="donor-list">
                  {sortedDonors.map((d, i) => (
                    <li key={`${d.name}-${d.date ?? ''}-${i}`} className="donor-item">
                      <div className="donor-avatar" aria-hidden="true">
                        {(d.name || '匿').trim().slice(0, 1)}
                      </div>
                      <div className="donor-info">
                        <div className="donor-name-row">
                          <span className="donor-name">{d.name || '匿名支持者'}</span>
                          {d.date && <span className="donor-date">{d.date}</span>}
                        </div>
                        {d.note && <div className="donor-note">{d.note}</div>}
                      </div>
                      <div className="donor-amount">
                        {currency}
                        {fmtMoney(d.amount)}
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              <div className="donor-footnote">
                <Clock size={12} />
                <span>
                  人工核对更新于 {data.updatedAt} · 未备注昵称默认记为「匿名支持者」，如需补登或修改可联系{' '}
                  <a href="mailto:senki.z1p@foxmail.com?subject=人体图谱PRO鸣谢榜登记">senki.z1p@foxmail.com</a>
                </span>
              </div>
            </div>

            <button type="button" className="funding-cta" onClick={openSupport}>
              <Heart size={16} />
              参与集款（微信 / 支付宝）
            </button>
          </section>
        </dialog>,
        document.body,
      )}
    </>
  );
}
