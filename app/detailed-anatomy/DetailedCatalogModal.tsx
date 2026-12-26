import {useEffect, useMemo, useState} from 'react';
import {ArrowRight, Database, Layers, Scale, Search, Sparkles, X} from 'lucide-react';
import {SYSTEMS, type SystemId} from '../anatomy';
import type {DetailedRegistryOrgan} from './types';
import './detailed-anatomy.css';

interface Props {
  organs: DetailedRegistryOrgan[];
  activeOrganId?: string | null;
  onSelect: (organ: DetailedRegistryOrgan) => void;
  onClose: () => void;
}

type CategoryId =
  | 'all'
  | 'digestive'
  | 'urinary'
  | 'reproductive'
  | 'respiratory'
  | 'circulatory'
  | 'immune'
  | 'sensory'
  | 'neuro_locomotor';

interface CategorySpec {
  id: CategoryId;
  label: string;
  systems: SystemId[];
  color: string;
}

const CATEGORIES: CategorySpec[] = [
  {id: 'all', label: '全部', systems: [], color: '#dfd095'},
  {id: 'digestive', label: '消化', systems: ['digestive'], color: '#b8916b'},
  {id: 'urinary', label: '泌尿', systems: ['urinary'], color: '#b47961'},
  {id: 'reproductive', label: '生殖', systems: ['reproductive', 'mammary', 'pregnancy'], color: '#bda098'},
  {id: 'respiratory', label: '呼吸', systems: ['respiratory'], color: '#b98991'},
  {id: 'circulatory', label: '循环', systems: ['cardiac', 'arterial', 'venous'], color: '#c05245'},
  {id: 'immune', label: '免疫', systems: ['lymphatic', 'endocrine'], color: '#879f7c'},
  {id: 'sensory', label: '感觉', systems: ['sensory'], color: '#b0c8ce'},
  {
    id: 'neuro_locomotor',
    label: '运动神经',
    systems: ['skeletal', 'muscular', 'fascia', 'connective', 'nervous', 'brain', 'integumentary'],
    color: '#d8b565',
  },
];

const SYSTEM_META_BY_ID = new Map(SYSTEMS.map(s => [s.id, s]));

export default function DetailedCatalogModal({organs, activeOrganId, onSelect, onClose}: Props) {
  const [category, setCategory] = useState<CategoryId>('all');
  const [query, setQuery] = useState('');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const categoryCounts = useMemo(() => {
    const map: Record<CategoryId, number> = {
      all: organs.length,
      digestive: 0,
      urinary: 0,
      reproductive: 0,
      respiratory: 0,
      circulatory: 0,
      immune: 0,
      sensory: 0,
      neuro_locomotor: 0,
    };
    for (const organ of organs) {
      for (const cat of CATEGORIES) {
        if (cat.id === 'all') continue;
        if (cat.systems.includes(organ.system)) {
          map[cat.id] += 1;
          break;
        }
      }
    }
    return map;
  }, [organs]);

  const filteredOrgans = useMemo(() => {
    const activeCat = CATEGORIES.find(c => c.id === category);
    const q = query.trim().toLowerCase();
    return organs.filter(organ => {
      if (activeCat && activeCat.id !== 'all' && !activeCat.systems.includes(organ.system)) {
        return false;
      }
      if (!q) return true;
      const sysName = SYSTEM_META_BY_ID.get(organ.system)?.name ?? '';
      return (
        organ.titleZh.toLowerCase().includes(q) ||
        organ.titleEn.toLowerCase().includes(q) ||
        organ.subtitleZh.toLowerCase().includes(q) ||
        organ.id.toLowerCase().includes(q) ||
        sysName.toLowerCase().includes(q)
      );
    });
  }, [organs, category, query]);

  return (
    <div
      className="detailed-catalog-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="精细器官库"
      onClick={e => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="detailed-catalog-modal">
        <header className="detailed-catalog-header">
          <div className="detailed-catalog-heading">
            <div className="detailed-catalog-title-row">
              <Sparkles size={17} className="detailed-catalog-sparkle" />
              <h2>精细器官库</h2>
              <span className="detailed-catalog-total">{organs.length} 个精细器官</span>
            </div>
            <p className="detailed-catalog-desc">
              按需下载单器官高精度三维模型，支持内部结构分层、三轴精准剖切、爆炸拆解与离线缓存
            </p>
          </div>
          <button
            type="button"
            className="detailed-close-btn"
            onClick={onClose}
            aria-label="关闭精细器官库"
          >
            <X size={16} />
          </button>
        </header>

        <div className="detailed-catalog-toolbar">
          <div className="detailed-catalog-search">
            <Search size={15} />
            <input
              type="text"
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder="搜索器官中英文名，如 肾脏、肝脏、Heart、Prostate…"
              autoFocus
            />
            {query && (
              <button type="button" onClick={() => setQuery('')} aria-label="清除搜索">
                <X size={14} />
              </button>
            )}
          </div>

          <div className="detailed-catalog-tabs" role="tablist" aria-label="按系统筛选器官">
            {CATEGORIES.map(cat => {
              const count = categoryCounts[cat.id];
              const isActive = category === cat.id;
              return (
                <button
                  key={cat.id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  className={`detailed-catalog-tab ${isActive ? 'active' : ''} ${count === 0 && cat.id !== 'all' ? 'is-empty' : ''}`}
                  onClick={() => setCategory(cat.id)}
                >
                  <span className="detailed-dot" style={{background: cat.color}} />
                  <span>{cat.label}</span>
                  <span className="detailed-catalog-tab-count">{count}</span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="detailed-catalog-body">
          {filteredOrgans.length === 0 ? (
            <div className="detailed-catalog-empty">
              <p>未找到匹配的精细器官</p>
              <button
                type="button"
                className="detailed-btn-ghost"
                onClick={() => {
                  setCategory('all');
                  setQuery('');
                }}
              >
                重置筛选条件
              </button>
            </div>
          ) : (
            <div className="detailed-catalog-grid">
              {filteredOrgans.map(organ => {
                const sysMeta = SYSTEM_META_BY_ID.get(organ.system);
                const sysColor = sysMeta?.color ?? '#dfd095';
                const sysName = sysMeta?.name ?? organ.system;
                const isCurrent = activeOrganId === organ.id;
                const isBuiltIn = organ.mode === 'whole-body-subtree' || organ.approxDownloadMb <= 0;
                const sizeLabel = isBuiltIn
                  ? '内置秒开'
                  : `~${organ.approxDownloadMb >= 10 ? organ.approxDownloadMb.toFixed(1) : organ.approxDownloadMb.toFixed(2)} MB`;

                return (
                  <button
                    key={organ.id}
                    type="button"
                    className={`detailed-catalog-card ${isCurrent ? 'is-current' : ''}`}
                    style={{'--organ-accent': sysColor} as React.CSSProperties}
                    onClick={() => onSelect(organ)}
                  >
                    <div className="detailed-catalog-card-top">
                      <span className="detailed-catalog-sys-pill">
                        <span className="detailed-dot" style={{background: sysColor}} />
                        <span>{sysName}</span>
                      </span>
                      {isCurrent ? (
                        <span className="detailed-catalog-current-tag">当前查看</span>
                      ) : (
                        <span className="detailed-catalog-enter-icon">
                          <ArrowRight size={14} />
                        </span>
                      )}
                    </div>

                    <div className="detailed-catalog-card-title">{organ.titleZh}</div>
                    <div className="detailed-catalog-card-en">{organ.titleEn}</div>
                    <p className="detailed-catalog-card-sub">{organ.subtitleZh}</p>

                    <div className="detailed-catalog-card-meta">
                      <span className="detailed-catalog-meta-chip" title="可用性别/侧别变体数">
                        <Layers size={11} />
                        <span>{organ.variantCount} 变体</span>
                      </span>
                      <span className="detailed-catalog-meta-chip" title={isBuiltIn ? '复用本地全身模型，零额外下载' : '预计按需下载体积'}>
                        <Database size={11} />
                        <span>{sizeLabel}</span>
                      </span>
                      <span className="detailed-catalog-meta-chip" title="模型开源协议">
                        <Scale size={11} />
                        <span>{organ.license}</span>
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
