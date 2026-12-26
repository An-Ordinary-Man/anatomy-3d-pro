import {useEffect, useMemo, useState} from 'react';
import {
  ArrowLeft,
  ChevronDown,
  ChevronRight,
  Crosshair,
  Database,
  Eye,
  EyeOff,
  Focus,
  Layers,
  LayoutGrid,
  RefreshCw,
  RotateCcw,
  Scissors,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import type {Atlas, Sex} from '../anatomy';
import DetailedSceneCanvas, {type DetailedAppearanceMode} from './DetailedSceneCanvas';
import {fetchDetailedManifest, isVariantCached} from './loader';
import {
  DEFAULT_DETAILED_CLIP,
  type DetailedClipState,
  type DetailedNodeSpec,
  type DetailedOrganManifest,
  type DetailedRegistryOrgan,
  type Laterality,
} from './types';
import './detailed-anatomy.css';

interface Props {
  atlas?: Atlas | null;
  organ: DetailedRegistryOrgan;
  initialSex: Sex;
  initialSide?: Laterality;
  onClose: () => void;
  onOpenCatalog?: () => void;
  catalogCount?: number;
  disableEscape?: boolean;
}

type PresetId = 'layered' | 'solid' | 'coronal' | 'deep';

export default function DetailedAnatomyModal({
  atlas,
  organ,
  initialSex,
  initialSide,
  onClose,
  onOpenCatalog,
  catalogCount,
  disableEscape = false,
}: Props) {
  const [manifest, setManifest] = useState<DetailedOrganManifest | null>(null);
  const [manifestError, setManifestError] = useState<string | null>(null);

  const [sex, setSex] = useState<Sex>(initialSex);
  const [side, setSide] = useState<Laterality>(initialSide ?? 'left');

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredNode, setHoveredNode] = useState<DetailedNodeSpec | null>(null);
  const [hiddenIds, setHiddenIds] = useState<string[]>([]);
  const [isolateSelected, setIsolateSelected] = useState(false);
  const [appearance, setAppearance] = useState<DetailedAppearanceMode>('layered');
  const [explode, setExplode] = useState(0);
  const [clip, setClip] = useState<DetailedClipState>(DEFAULT_DETAILED_CLIP);
  const [activePreset, setActivePreset] = useState<PresetId>('layered');

  const [searchQuery, setSearchQuery] = useState('');
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});
  const [showClipPanel, setShowClipPanel] = useState(false);
  const [showTreePanel, setShowTreePanel] = useState(true);

  const [resetToken, setResetToken] = useState(0);
  const [focusToken, setFocusToken] = useState(0);
  const [retryToken, setRetryToken] = useState(0);

  const [loadState, setLoadState] = useState({
    loading: true,
    progress: 0,
    status: '正在加载器官清单…',
    fromCache: false,
  });
  const [loadError, setLoadError] = useState<string | null>(null);
  const [cachedOffline, setCachedOffline] = useState(false);

  // Load organ manifest (and reset transient state when switching organs)
  useEffect(() => {
    let active = true;
    setManifest(null);
    setManifestError(null);
    setLoadError(null);
    setSearchQuery('');
    setCollapsedGroups({});
    setSelectedId(null);
    setHoveredNode(null);
    setHiddenIds([]);
    setIsolateSelected(false);
    setExplode(0);
    setClip(DEFAULT_DETAILED_CLIP);
    setAppearance('layered');
    setActivePreset('layered');
    setSex(initialSex);
    if (initialSide) setSide(initialSide);
    setLoadState({
      loading: true,
      progress: 0,
      status: '正在加载器官清单…',
      fromCache: false,
    });
    fetchDetailedManifest(organ.manifestUrl)
      .then(m => {
        if (active) setManifest(m);
      })
      .catch(err => {
        if (active) setManifestError(err instanceof Error ? err.message : '器官精细解剖清单加载失败');
      });
    return () => {
      active = false;
    };
  }, [organ.manifestUrl, initialSex, initialSide]);

  // Escape key returns to whole-body view cleanly (paused while catalog modal is open)
  useEffect(() => {
    if (disableEscape) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (selectedId) setSelectedId(null);
        else onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose, selectedId, disableEscape]);

  const availableSexes = useMemo(() => {
    if (!manifest) return [] as Sex[];
    return Array.from(new Set(manifest.variants.map(v => v.sex)));
  }, [manifest]);

  const effectiveSex: Sex =
    availableSexes.length > 0 && !availableSexes.includes(sex) ? availableSexes[0] : sex;

  const availableSides = useMemo(() => {
    if (!manifest) return [] as Laterality[];
    return Array.from(new Set(manifest.variants.filter(v => v.sex === effectiveSex).map(v => v.side)));
  }, [manifest, effectiveSex]);

  const effectiveSide: Laterality =
    availableSides.length > 0 && !availableSides.includes(side) ? availableSides[0] : side;

  // Auto-sync sex/side when entering an organ whose variants don't include the current sex/side
  useEffect(() => {
    if (availableSexes.length > 0 && !availableSexes.includes(sex)) {
      setSex(availableSexes[0]);
    }
  }, [availableSexes, sex]);

  useEffect(() => {
    if (availableSides.length > 0 && !availableSides.includes(side)) {
      setSide(availableSides[0]);
    }
  }, [availableSides, side]);

  // Resolve active variant
  const variant = useMemo(() => {
    if (!manifest || manifest.variants.length === 0) return null;
    return (
      manifest.variants.find(v => v.sex === effectiveSex && v.side === effectiveSide) ??
      manifest.variants.find(v => v.sex === effectiveSex) ??
      manifest.variants[0]
    );
  }, [manifest, effectiveSex, effectiveSide]);

  const allNodes = useMemo<DetailedNodeSpec[]>(() => {
    if (!variant) return [];
    const base = variant.nodes;
    const ov = variant.atlasOverlay?.parts ?? [];
    if (ov.length === 0) return base;
    const mapped: DetailedNodeSpec[] = ov.map(op => ({
      id: op.id,
      assetId: 'main-atlas-overlay',
      nodeName: op.partId,
      zh: op.zh,
      en: op.en,
      la: op.la,
      groupId: op.groupId,
      layer: op.layer,
      uberonId: op.fmaId || op.partId,
      fmaId: op.fmaId,
      color: op.color,
      defaultOpacity: op.defaultOpacity,
      triangles: 0,
      bounds: variant.focusBounds,
      summary: op.summary,
      clinical: op.clinical,
    }));
    return [...base, ...mapped];
  }, [variant]);

  const defaultHiddenForVariant = useMemo(() => {
    if (!variant) return [] as string[];
    const hasCapsule = variant.nodes.some(n => n.groupId === 'capsule');
    if (!hasCapsule) return [] as string[];
    return variant.nodes.filter(n => n.groupId === 'surface').map(n => n.id);
  }, [variant]);

  const hasDeepLayer = useMemo(() => {
    if (allNodes.length === 0) return false;
    const hasOuter = allNodes.some(n => n.layer <= 1);
    const hasInner = allNodes.some(n => n.layer > 1);
    return hasOuter && hasInner;
  }, [allNodes]);

  // Reset per-variant selection/hidden when switching sex/side
  useEffect(() => {
    setSelectedId(null);
    setHiddenIds(defaultHiddenForVariant);
    setIsolateSelected(false);
    setExplode(0);
    setClip(DEFAULT_DETAILED_CLIP);
    setAppearance('layered');
    setActivePreset('layered');
    setHoveredNode(null);
  }, [variant?.id, defaultHiddenForVariant]);

  // Check offline cache status for badge
  useEffect(() => {
    if (!variant) return;
    let alive = true;
    isVariantCached(variant).then(ok => {
      if (alive) setCachedOffline(ok);
    });
    return () => {
      alive = false;
    };
  }, [variant, loadState.loading]);

  const selectedNode = useMemo(
    () => (selectedId ? allNodes.find(n => n.id === selectedId) ?? null : null),
    [allNodes, selectedId],
  );

  const groupedNodes = useMemo(() => {
    if (!manifest || !allNodes.length) return [];
    const q = searchQuery.trim().toLowerCase();
    return manifest.groups
      .map(g => {
        const items = allNodes.filter(n => {
          if (n.groupId !== g.id) return false;
          if (!q) return true;
          return (
            n.zh.toLowerCase().includes(q) ||
            n.en.toLowerCase().includes(q) ||
            (n.la?.toLowerCase().includes(q) ?? false) ||
            n.uberonId.toLowerCase().includes(q)
          );
        });
        return {group: g, items};
      })
      .filter(entry => entry.items.length > 0);
  }, [manifest, allNodes, searchQuery]);

  const hiddenSet = useMemo(() => new Set(hiddenIds), [hiddenIds]);

  const toggleNodeVisible = (nodeId: string) => {
    setHiddenIds(prev => (prev.includes(nodeId) ? prev.filter(x => x !== nodeId) : [...prev, nodeId]));
  };

  const toggleGroupVisible = (groupId: string) => {
    if (!allNodes.length) return;
    const ids = allNodes.filter(n => n.groupId === groupId).map(n => n.id);
    const allHidden = ids.every(id => hiddenSet.has(id));
    setHiddenIds(prev => {
      if (allHidden) return prev.filter(id => !ids.includes(id));
      const s = new Set(prev);
      for (const id of ids) s.add(id);
      return Array.from(s);
    });
  };

  const applyPreset = (preset: PresetId) => {
    if (!variant) return;
    setActivePreset(preset);
    setIsolateSelected(false);
    if (preset === 'layered') {
      setHiddenIds(defaultHiddenForVariant);
      setAppearance('layered');
      setClip(DEFAULT_DETAILED_CLIP);
      setExplode(0);
    } else if (preset === 'solid') {
      setHiddenIds(defaultHiddenForVariant);
      setAppearance('solid');
      setClip(DEFAULT_DETAILED_CLIP);
      setExplode(0);
    } else if (preset === 'coronal') {
      setHiddenIds(defaultHiddenForVariant);
      setAppearance('solid');
      setClip({
        ...DEFAULT_DETAILED_CLIP,
        coronal: {enabled: true, pos: 0.52, flip: false},
      });
      setShowClipPanel(true);
      setExplode(0);
    } else if (preset === 'deep') {
      const hasOverlay = (variant.atlasOverlay?.parts.length ?? 0) > 0;
      const cutoff = hasOverlay && allNodes.some(n => n.layer >= 3) ? 2 : 1;
      const toHide = allNodes.filter(n => n.layer <= cutoff).map(n => n.id);
      setHiddenIds(toHide);
      setAppearance('solid');
      setClip(DEFAULT_DETAILED_CLIP);
      setExplode(0);
    }
  };

  return (
    <div className="detailed-overlay" role="dialog" aria-modal="true" aria-label={organ.titleZh}>
      {/* Top Bar */}
      <header className="detailed-topbar">
        <div className="detailed-topbar-left">
          <button type="button" className="detailed-back-btn" onClick={onClose}>
            <ArrowLeft size={16} />
            <span>返回全身视图</span>
          </button>
          <div className="detailed-title-block">
            <div className="detailed-title-row">
              <h2>{organ.titleZh}</h2>
              <span className="detailed-badge">精细解剖</span>
            </div>
            <p className="detailed-subtitle">{organ.subtitleZh}</p>
          </div>
        </div>

        <div className="detailed-topbar-right">
          {onOpenCatalog && (
            <button
              type="button"
              className="detailed-switch-btn"
              onClick={onOpenCatalog}
              title="打开精细器官库切换其他器官"
            >
              <LayoutGrid size={14} />
              <span>切换器官</span>
              {typeof catalogCount === 'number' && catalogCount > 1 && (
                <span className="detailed-switch-count">{catalogCount}</span>
              )}
            </button>
          )}

          {/* Sex Switch (adapts to single-sex organs) */}
          {availableSexes.length > 1 ? (
            <div className="detailed-seg" role="radiogroup" aria-label="性别选择">
              {availableSexes.includes('male') && (
                <button
                  type="button"
                  className={effectiveSex === 'male' ? 'active' : ''}
                  onClick={() => setSex('male')}
                >
                  男性
                </button>
              )}
              {availableSexes.includes('female') && (
                <button
                  type="button"
                  className={effectiveSex === 'female' ? 'active' : ''}
                  onClick={() => setSex('female')}
                >
                  女性
                </button>
              )}
            </div>
          ) : availableSexes.length === 1 ? (
            <span className="detailed-sex-readonly" title="该器官仅提供单一性别模型">
              {availableSexes[0] === 'male' ? '仅男性' : '仅女性'}
            </span>
          ) : null}

          {/* Side Switch (hidden for midline-only organs) */}
          {availableSides.length > 1 && (
            <div className="detailed-seg" role="radiogroup" aria-label="侧别选择">
              {availableSides.includes('left') && (
                <button
                  type="button"
                  className={effectiveSide === 'left' ? 'active' : ''}
                  onClick={() => setSide('left')}
                >
                  左侧
                </button>
              )}
              {availableSides.includes('right') && (
                <button
                  type="button"
                  className={effectiveSide === 'right' ? 'active' : ''}
                  onClick={() => setSide('right')}
                >
                  右侧
                </button>
              )}
              {availableSides.includes('midline') && (
                <button
                  type="button"
                  className={effectiveSide === 'midline' ? 'active' : ''}
                  onClick={() => setSide('midline')}
                >
                  中线
                </button>
              )}
            </div>
          )}

          {/* Offline Cache Status */}
          {variant && (
            <div
              className={`detailed-cache-pill ${cachedOffline || loadState.fromCache ? 'cached' : ''}`}
              title="模型按需下载并持久化保存在本地浏览器缓存，二次打开支持离线查看"
            >
              <Database size={13} />
              <span>
                {cachedOffline || loadState.fromCache
                  ? '已本地缓存 · 离线可用'
                  : `按需加载 ${(variant.totalBytes / (1024 * 1024)).toFixed(2)} MB`}
              </span>
            </div>
          )}

          <button
            type="button"
            className={`detailed-icon-btn ${showTreePanel ? 'active' : ''}`}
            onClick={() => setShowTreePanel(v => !v)}
            title="显示/隐藏结构树"
          >
            <Layers size={16} />
          </button>
        </div>
      </header>

      {/* Main 3D Stage */}
      <div className="detailed-stage">
        {variant && !manifestError && (
          <DetailedSceneCanvas
            atlas={atlas}
            variant={variant}
            selectedId={selectedId}
            hiddenIds={hiddenIds}
            isolateSelected={isolateSelected}
            appearance={appearance}
            explode={explode}
            clip={clip}
            resetToken={resetToken}
            focusToken={focusToken}
            retryToken={retryToken}
            onSelect={id => {
              setSelectedId(id);
              if (!id) setIsolateSelected(false);
            }}
            onHover={setHoveredNode}
            onLoadingChange={setLoadState}
            onError={setLoadError}
          />
        )}

        {/* Hover Pill */}
        {hoveredNode && !loadState.loading && (
          <div className="detailed-hover-pill">
            <span className="detailed-dot" style={{background: hoveredNode.color}} />
            <strong>{hoveredNode.zh}</strong>
            <span className="detailed-hover-en">{hoveredNode.en}</span>
          </div>
        )}

        {/* Loading Overlay */}
        {(loadState.loading || (!manifest && !manifestError)) && !loadError && (
          <div className="detailed-status-card">
            <div className="detailed-spinner" />
            <div className="detailed-status-title">{loadState.status || '正在加载精细解剖模型…'}</div>
            <div className="detailed-progress-track">
              <div
                className="detailed-progress-bar"
                style={{width: `${Math.round(loadState.progress * 100)}%`}}
              />
            </div>
            <div className="detailed-status-sub">
              {Math.round(loadState.progress * 100)}% · 首次加载后将自动缓存在本地，后续离线秒开
            </div>
          </div>
        )}

        {/* Error / Offline Fallback Overlay */}
        {(manifestError || loadError) && (
          <div className="detailed-status-card is-error">
            <div className="detailed-status-title">无法加载精细解剖模型</div>
            <p className="detailed-error-msg">{manifestError || loadError}</p>
            <div className="detailed-error-actions">
              <button
                type="button"
                className="detailed-btn-primary"
                onClick={() => {
                  setLoadError(null);
                  setRetryToken(t => t + 1);
                }}
              >
                <RefreshCw size={14} /> 重试下载
              </button>
              <button type="button" className="detailed-btn-ghost" onClick={onClose}>
                <ArrowLeft size={14} /> 返回全身视图
              </button>
            </div>
          </div>
        )}

        {/* Left Structure Tree Panel */}
        {showTreePanel && manifest && variant && (
          <aside className="detailed-tree-panel">
            <div className="detailed-tree-head">
              <div className="detailed-tree-title">
                <span>解剖结构树</span>
                <span className="detailed-count">{allNodes.length} 个可选网格</span>
              </div>
              {hiddenIds.length > 0 && (
                <button type="button" className="detailed-link-btn" onClick={() => setHiddenIds([])}>
                  全部显示
                </button>
              )}
            </div>

            <div className="detailed-search-box">
              <Search size={14} />
              <input
                type="text"
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                placeholder="搜索内部结构中英文名 / UBERON…"
              />
              {searchQuery && (
                <button type="button" onClick={() => setSearchQuery('')} aria-label="清除搜索">
                  <X size={13} />
                </button>
              )}
            </div>

            <div className="detailed-tree-scroll">
              {groupedNodes.map(({group, items}) => {
                const collapsed = !!collapsedGroups[group.id];
                const allGroupHidden = items.every(i => hiddenSet.has(i.id));
                return (
                  <div className="detailed-group" key={group.id}>
                    <div className="detailed-group-row">
                      <button
                        type="button"
                        className="detailed-group-toggle"
                        onClick={() =>
                          setCollapsedGroups(prev => ({...prev, [group.id]: !prev[group.id]}))
                        }
                      >
                        {collapsed ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
                        <span className="detailed-dot" style={{background: group.color}} />
                        <span className="detailed-group-name">{group.zh}</span>
                        <span className="detailed-group-count">{items.length}</span>
                      </button>
                      <button
                        type="button"
                        className={`detailed-eye-btn ${allGroupHidden ? 'is-hidden' : ''}`}
                        onClick={() => toggleGroupVisible(group.id)}
                        title={allGroupHidden ? '显示整组' : '隐藏整组'}
                      >
                        {allGroupHidden ? <EyeOff size={13} /> : <Eye size={13} />}
                      </button>
                    </div>

                    {!collapsed && (
                      <div className="detailed-node-list">
                        {items.map(node => {
                          const isHidden = hiddenSet.has(node.id);
                          const isSelected = selectedId === node.id;
                          return (
                            <div
                              key={node.id}
                              className={`detailed-node-row ${isSelected ? 'is-selected' : ''} ${isHidden ? 'is-hidden' : ''}`}
                            >
                              <button
                                type="button"
                                className="detailed-node-pick"
                                onClick={() => {
                                  if (isHidden) {
                                    setHiddenIds(prev => prev.filter(x => x !== node.id));
                                  }
                                  setSelectedId(node.id);
                                  setFocusToken(t => t + 1);
                                }}
                              >
                                <span className="detailed-node-zh">{node.zh}</span>
                                <span className="detailed-node-en">{node.en}</span>
                              </button>
                              <button
                                type="button"
                                className="detailed-eye-btn"
                                onClick={() => toggleNodeVisible(node.id)}
                                title={isHidden ? '显示' : '隐藏'}
                              >
                                {isHidden ? <EyeOff size={13} /> : <Eye size={13} />}
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="detailed-attribution">
              <span>{manifest.license}</span>
              <span>·</span>
              <a href={variant.assets[0]?.sourcePage} target="_blank" rel="noreferrer">
                HRA 3D Reference Library
              </a>
            </div>
          </aside>
        )}

        {/* Right Selected Node Inspector */}
        {selectedNode && (
          <aside className="detailed-inspector">
            <div className="detailed-inspector-head">
              <div>
                <div className="detailed-eyebrow">
                  <span className="detailed-dot" style={{background: selectedNode.color}} />
                  <span>{manifest?.groups.find(g => g.id === selectedNode.groupId)?.zh}</span>
                </div>
                <h3>{selectedNode.zh}</h3>
                <div className="detailed-inspector-en">{selectedNode.en}</div>
                {selectedNode.la && <div className="detailed-inspector-la">{selectedNode.la}</div>}
              </div>
              <button
                type="button"
                className="detailed-close-btn"
                onClick={() => {
                  setSelectedId(null);
                  setIsolateSelected(false);
                }}
                aria-label="关闭结构详情"
              >
                <X size={15} />
              </button>
            </div>

            <div className="detailed-id-row">
              <span className="detailed-id-tag">{selectedNode.uberonId}</span>
              {selectedNode.fmaId && <span className="detailed-id-tag">{selectedNode.fmaId}</span>}
              <span className="detailed-id-tag">{selectedNode.triangles.toLocaleString()} 面</span>
            </div>

            <div className="detailed-inspector-body">
              <div className="detailed-card-block">
                <span className="detailed-card-label">解剖特征</span>
                <p>{selectedNode.summary}</p>
              </div>
              {selectedNode.clinical && (
                <div className="detailed-card-block is-clinical">
                  <span className="detailed-card-label">临床关联</span>
                  <p>{selectedNode.clinical}</p>
                </div>
              )}
            </div>

            <div className="detailed-inspector-actions">
              <button
                type="button"
                className="detailed-btn-ghost"
                onClick={() => setFocusToken(t => t + 1)}
              >
                <Crosshair size={14} /> 聚焦
              </button>
              <button
                type="button"
                className={`detailed-btn-ghost ${isolateSelected ? 'active' : ''}`}
                onClick={() => setIsolateSelected(v => !v)}
              >
                <Focus size={14} /> {isolateSelected ? '显示周围' : '孤立显示'}
              </button>
              <button
                type="button"
                className="detailed-btn-ghost"
                onClick={() => {
                  toggleNodeVisible(selectedNode.id);
                  setSelectedId(null);
                  setIsolateSelected(false);
                }}
              >
                <EyeOff size={14} /> 剥离
              </button>
            </div>
          </aside>
        )}

        {/* Clipping Popover */}
        {showClipPanel && (
          <div className="detailed-clip-panel">
            <div className="detailed-clip-head">
              <span>三轴精准剖切</span>
              <button
                type="button"
                className="detailed-link-btn"
                onClick={() => setClip(DEFAULT_DETAILED_CLIP)}
              >
                重置剖切
              </button>
            </div>
            {(
              [
                ['coronal', '冠状面（前后剖开）'],
                ['sagittal', '矢状面（左右剖开）'],
                ['transverse', '横断面（上下剖开）'],
              ] as const
            ).map(([axis, label]) => {
              const st = clip[axis];
              return (
                <div className="detailed-clip-row" key={axis}>
                  <label className="detailed-clip-check">
                    <input
                      type="checkbox"
                      checked={st.enabled}
                      onChange={e =>
                        setClip(prev => ({
                          ...prev,
                          [axis]: {...prev[axis], enabled: e.target.checked},
                        }))
                      }
                    />
                    <span>{label}</span>
                  </label>
                  <input
                    type="range"
                    min={0.05}
                    max={0.95}
                    step={0.01}
                    disabled={!st.enabled}
                    value={st.pos}
                    onChange={e =>
                      setClip(prev => ({
                        ...prev,
                        [axis]: {...prev[axis], pos: parseFloat(e.target.value)},
                      }))
                    }
                  />
                  <button
                    type="button"
                    className={`detailed-flip-btn ${st.flip ? 'active' : ''}`}
                    disabled={!st.enabled}
                    onClick={() =>
                      setClip(prev => ({
                        ...prev,
                        [axis]: {...prev[axis], flip: !prev[axis].flip},
                      }))
                    }
                  >
                    翻转
                  </button>
                </div>
              );
            })}
          </div>
        )}

        {/* Bottom Dock Controls */}
        <div className="detailed-dock">
          <div className="detailed-presets">
            <button
              type="button"
              className={activePreset === 'layered' ? 'active' : ''}
              onClick={() => applyPreset('layered')}
            >
              <Sparkles size={13} /> 透视分层
            </button>
            <button
              type="button"
              className={activePreset === 'solid' ? 'active' : ''}
              onClick={() => applyPreset('solid')}
            >
              完整外观
            </button>
            <button
              type="button"
              className={activePreset === 'coronal' ? 'active' : ''}
              onClick={() => applyPreset('coronal')}
            >
              <Scissors size={13} /> 冠状剖面
            </button>
            {hasDeepLayer && (
              <button
                type="button"
                className={activePreset === 'deep' ? 'active' : ''}
                onClick={() => applyPreset('deep')}
              >
                {manifest?.deepPresetLabelZh ?? '核心深层'}
              </button>
            )}
          </div>

          <div className="detailed-divider" />

          <label className="detailed-slider-control">
            <span>拆解</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={explode}
              onChange={e => setExplode(parseFloat(e.target.value))}
            />
          </label>

          <button
            type="button"
            className={`detailed-dock-btn ${showClipPanel || clip.coronal.enabled || clip.sagittal.enabled || clip.transverse.enabled ? 'active' : ''}`}
            onClick={() => setShowClipPanel(v => !v)}
          >
            <Scissors size={14} /> 剖切
          </button>

          <button
            type="button"
            className="detailed-dock-btn"
            onClick={() => {
              setResetToken(t => t + 1);
            }}
            title="重置视角"
          >
            <RotateCcw size={14} /> 复位
          </button>
        </div>
      </div>
    </div>
  );
}
