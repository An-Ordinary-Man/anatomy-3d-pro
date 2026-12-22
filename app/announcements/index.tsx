import {useCallback, useEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {ExternalLink, Mail, Megaphone, Pin, Sparkles, X} from 'lucide-react';
import './announcements.css';

export interface AnnouncementHighlight {
  label: string;
  detail: string;
}

export interface AnnouncementLink {
  label: string;
  url: string;
}

export interface AnnouncementItem {
  id: string;
  date: string;
  version?: string;
  tag?: string;
  pinned?: boolean;
  title: string;
  summary: string;
  highlights?: AnnouncementHighlight[];
  links?: AnnouncementLink[];
  closing?: string;
  aside?: {
    title: string;
    intro: string;
    jokes: string[];
    finding: string;
    quote: string;
    closing: string[];
    signature: string;
  };
}

export interface AnnouncementsData {
  latestId: string;
  updatedAt: string;
  authorNote?: string;
  contact?: string;
  items: AnnouncementItem[];
}

const READ_KEY = 'anatomy-pro-read-announcement-id';

const FALLBACK_DATA: AnnouncementsData = {
  latestId: '2026-12-21-v1.1.0',
  updatedAt: '2026-12-21',
  authorNote:
    '感谢每一位同学、医学生和同行的支持、转发与宝贵反馈！正是大家的建议让这个免费开源图谱不断变精细。祝大家学业顺利、逢考必过、科研与临床一路顺风！',
  contact: 'senki@dotmail.com',
  items: [
    {
      id: '2026-12-21-v1.1.0',
      date: '2026-12-21',
      version: 'v1.1.0',
      tag: '重磅更新',
      pinned: true,
      title: '全身 111 个半透明筋膜系统上线、女性乳腺贴合重建 & 全平台安装包更新',
      summary:
        '针对大家集中反馈的「筋膜结构缺失」与「女性乳腺贴合度」问题完成了全面升级，并同步重新打包了 Android / Windows / macOS 离线安装包（v1.1.0）。',
      highlights: [
        {
          label: '全身筋膜系统（111 个 3D 实体，默认半透明开启）',
          detail:
            '补齐颈/胸/腹/背（胸腰筋膜完整三层）及上下肢深筋膜、全部肌间隔、支持带与滑膜腱鞘，默认半透明丝膜呈现，左侧新增独立「筋膜」系统树与一键视图。',
        },
        {
          label: '女性乳腺精细贴合重建 & 6 层组织着色',
          detail:
            '基于真实胸壁曲面贴合重建双侧乳腺，彻底修复悬浮问题，细腻呈现脂肪、乳腺叶、主输乳管、输乳窦、Cooper 悬韧带及乳晕乳头 6 层解剖结构。',
        },
        {
          label: 'v1.1.0 全平台离线安装包重新打包',
          detail:
            'Android (.apk)、Windows (.exe)、macOS (.dmg) 离线安装包同步升级至 v1.1.0，完整内置全部最新男女模型与筋膜系统，免网可用。',
        },
      ],
      links: [
        {
          label: '下载 v1.1.0 三端离线安装包 (GitHub Release)',
          url: 'https://github.com/Senki-zip/anatomy-3d-pro/releases/tag/v1.1.0',
        },
      ],
      closing:
        '再次感谢大家一直以来的鼓励与包容！后续所有更新都会第一时间在这里推送。祝大家学业顺利、一切顺心！',
    },
  ],
};

export function AuthorAnnouncements() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<AnnouncementsData>(FALLBACK_DATA);
  const [unread, setUnread] = useState(false);

  const checkUnread = useCallback((latestId: string) => {
    try {
      const seen = localStorage.getItem(READ_KEY);
      setUnread(!!latestId && seen !== latestId);
    } catch {
      setUnread(false);
    }
  }, []);

  const fetchAnnouncements = useCallback(() => {
    const base = import.meta.env.BASE_URL || '/';
    fetch(`${base}announcements.json?t=${Date.now()}`, {cache: 'no-store'})
      .then(r => (r.ok ? (r.json() as Promise<AnnouncementsData>) : null))
      .then(json => {
        if (json && Array.isArray(json.items) && json.items.length > 0) {
          setData(json);
          checkUnread(json.latestId || json.items[0].id);
        }
      })
      .catch(() => {
        checkUnread(FALLBACK_DATA.latestId);
      });
  }, [checkUnread]);

  useEffect(() => {
    fetchAnnouncements();
  }, [fetchAnnouncements]);

  const markRead = useCallback((latestId: string) => {
    setUnread(false);
    try {
      if (latestId) localStorage.setItem(READ_KEY, latestId);
    } catch {}
  }, []);

  const open = () => {
    fetchAnnouncements();
    markRead(data.latestId || data.items[0]?.id || '');
    dialog.current?.showModal();
  };

  const close = () => dialog.current?.close();

  return (
    <>
      <button
        type="button"
        className="ann-trigger"
        onClick={open}
        title="查看作者更新公告"
        aria-label="作者公告"
      >
        <Megaphone size={15} />
        <span>公告</span>
        {unread && <span className="ann-dot" aria-label="有未读更新公告" />}
      </button>

      {createPortal(
        <dialog
          ref={dialog}
          className="ann-dialog"
          aria-labelledby="ann-title"
          onClose={e => e.currentTarget.querySelectorAll('details[open]').forEach(el => el.removeAttribute('open'))}
          onClick={e => {
            if (e.target === dialog.current) close();
          }}
        >
          <section>
            <button type="button" className="dismiss" onClick={close} aria-label="关闭公告栏">
              <X size={18} />
            </button>

            <h2 id="ann-title">
              <Megaphone size={20} /> 作者公告栏
            </h2>
            <p className="ann-sub">
              版本更新、模型补全与离线包发布都将第一时间在这里同步 · 最近更新 {data.updatedAt}
            </p>

            {data.authorNote && (
              <div className="ann-note">
                <Sparkles size={15} className="ann-note-icon" />
                <span>{data.authorNote}</span>
              </div>
            )}

            <div className="ann-list">
              {data.items.map(item => (
                <article key={item.id} className={`ann-card ${item.pinned ? 'pinned' : ''}`}>
                  <div className="ann-card-head">
                    <div className="ann-badges">
                      {item.pinned && (
                        <span className="ann-badge pin">
                          <Pin size={11} /> 置顶
                        </span>
                      )}
                      {item.version && <span className="ann-badge ver">{item.version}</span>}
                      {item.tag && <span className="ann-badge tag">{item.tag}</span>}
                    </div>
                    <time className="ann-date">{item.date}</time>
                  </div>

                  <h3 className="ann-card-title">{item.title}</h3>
                  <p className="ann-card-summary">{item.summary}</p>

                  {item.highlights && item.highlights.length > 0 && (
                    <ul className="ann-highlights">
                      {item.highlights.map((h, i) => (
                        <li key={i}>
                          <strong>{h.label}</strong>
                          <span>{h.detail}</span>
                        </li>
                      ))}
                    </ul>
                  )}

                  {item.links && item.links.length > 0 && (
                    <div className="ann-links">
                      {item.links.map((lk, i) => (
                        <a
                          key={i}
                          href={lk.url}
                          target="_blank"
                          rel="noreferrer"
                          className="ann-link-btn"
                        >
                          <ExternalLink size={13} />
                          <span>{lk.label}</span>
                        </a>
                      ))}
                    </div>
                  )}

                  {item.closing && <p className="ann-closing">{item.closing}</p>}
                  {item.aside && (
                    <details className="ann-aside">
                      <summary>开发者彩蛋 · 致 Gemini Neon（含粗口）</summary>
                      <h4>{item.aside.title}</h4>
                      <p>{item.aside.intro}</p>
                      <ul>{item.aside.jokes.map(line => <li key={line}>{line}</li>)}</ul>
                      <p>{item.aside.finding}</p>
                      <blockquote>{item.aside.quote}</blockquote>
                      {item.aside.closing.map(line => <p key={line}>{line}</p>)}
                      <footer>{item.aside.signature}</footer>
                    </details>
                  )}
                </article>
              ))}
            </div>

            {data.contact && (
              <div className="ann-footer">
                <Mail size={13} />
                <span>
                  问题反馈与结构许愿：
                  <a href={`mailto:${data.contact}`}>{data.contact}</a>
                </span>
              </div>
            )}
          </section>
        </dialog>,
        document.body,
      )}
    </>
  );
}
