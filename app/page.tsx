import {AuthorAnnouncements} from './announcements';
import {AuthorSupport} from './support';
import {FundingTracker} from './funding';
import {AiTutor} from './ai-tutor';
import type {AiContext, AiPresetId} from './ai-tutor/client';
import {
  DEFAULT_MOTION_STATE,
  JOINT_MOTIONS,
  classifyMuscleState,
  computeMuscleStrain,
  getMotionPreset,
  type JointMotionId,
} from './joint-motion';
import './motion-panel.css';
import {flushSync} from 'react-dom';
import {registerAtlasTools} from './agent-tools';
import {Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {
  Activity,
  ArrowLeftRight,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Crosshair,
  Download,
  Eye,
  EyeOff,
  Focus,
  Hand,
  Info,
  Layers3,
  ListChecks,
  Mail,
  MapPin,
  Pause,
  Play,
  Plus,
  Rotate3d,
  RotateCcw,
  RotateCw,
  Scissors,
  Search,
  Sparkles,
  Trash2,
  Undo2,
  X,
} from 'lucide-react';
import {Button} from '@/components/ui/button';
import {Badge} from '@/components/ui/badge';
import {Slider} from '@/components/ui/slider';
import {Switch} from '@/components/ui/switch';
import {Sheet, SheetContent, SheetTitle, SheetDescription} from '@/components/ui/sheet';
import {Combobox, ComboboxInput, ComboboxContent, ComboboxList, ComboboxItem, ComboboxEmpty} from '@/components/ui/combobox';
import AnatomyScene from './scene';
import {fetchDetailedRegistry, matchDetailedOrgan} from './detailed-anatomy/loader';
import type {DetailedRegistry, DetailedRegistryOrgan, Laterality} from './detailed-anatomy/types';
import './detailed-anatomy/detailed-anatomy.css';

const DetailedAnatomyModal = lazy(() => import('./detailed-anatomy/DetailedAnatomyModal'));
const DetailedCatalogModal = lazy(() => import('./detailed-anatomy/DetailedCatalogModal'));
import {fetchJsonWithRetry} from './model-download';
import {relationGraph, highlight, type Mode} from './organ-relations';
import {RelationCard} from './relation-card';
import {
  DEFAULT_VISIBLE,
  DEFAULT_VISIBLE_FEMALE,
  SYSTEMS,
  EXPLANATIONS,
  explanation,
  type Atlas,
  type Concept,
  type SceneState,
  type Sex,
  type SystemId,
  type View,
} from './anatomy';
import {
  DEFAULT_CLIPPING,
  getConceptMeta,
  getConceptZh,
  getPartMeta,
  getPartZh,
  type ClippingState,
  type MedicalKB,
} from './medical-kb';
import {
  LANDMARK_CATEGORY_META,
  SUPPLEMENT_GROUP_META,
  loadCustomLandmarks,
  saveCustomLandmarks,
  searchUnified,
  type LandmarkCategory,
  type LandmarkItem,
  type LandmarksDataset,
  type SupplementGroup,
  type SupplementalItem,
  type UnifiedSearchItem,
} from './landmarks';

const ALL_SUP_GROUPS: SupplementGroup[] = ['fascia', 'eye_orbit', 'pharynx', 'head_muscle', 'head_artery', 'head_vein', 'inguinal_abdomen', 'cranial_nerve', 'lymph_nodes', 'joint_ligament', 'viscera_gland', 'peripheral_nerve', 'ligament', 'fascia_bursa'];
const DEFAULT_SUP_GROUPS: SupplementGroup[] = ['fascia', 'eye_orbit', 'pharynx', 'head_muscle', 'head_artery', 'head_vein', 'inguinal_abdomen', 'cranial_nerve', 'lymph_nodes', 'joint_ligament', 'viscera_gland', 'peripheral_nerve', 'ligament'];

const initial: SceneState = {
  explode: 0,
  visible: DEFAULT_VISIBLE,
  selected: [],
  isolate: false,
  view: 'three-quarter',
  rotate: false,
  reset: 0,
  hiddenParts: [],
  ghostSystems: [],
  xrayOthers: false,
  peelMode: false,
  multiSelect: false,
  panMode: false,
  focusRequest: 0,
  relatedContext: [],
  relatedArteries: [],
  relatedNerves: [],
  clipping: DEFAULT_CLIPPING,
  showLandmarks: false,
  landmarkFilter: 'curated',
  selectedLandmarkId: null,
  selectedSupplementId: null,
  supplementGroups: DEFAULT_SUP_GROUPS,
  pinMode: false,
  motion: DEFAULT_MOTION_STATE,
};

type ClipKey = 'sagittal' | 'coronal' | 'transverse';
const CLIP_AXES: {key: ClipKey; label: string; sub: string}[] = [
  {key: 'sagittal', label: '矢状面', sub: '左右剖切 (X)'},
  {key: 'coronal', label: '冠状面', sub: '前后剖切 (Z)'},
  {key: 'transverse', label: '横断面', sub: '上下剖切 (Y)'},
];

const ICP_BEIAN = import.meta.env.VITE_ICP_BEIAN?.trim() || '';
const MPS_BEIAN = import.meta.env.VITE_MPS_BEIAN?.trim() || '';
const MPS_CODE = MPS_BEIAN.replace(/\D/g, '');
const MPS_HREF = MPS_CODE
  ? `https://beian.mps.gov.cn/#/query/webSearch?code=${MPS_CODE}`
  : 'https://beian.mps.gov.cn/#/query/webSearch';

export default function Home() {
  const detailTitle = useRef<HTMLHeadingElement>(null);
  const [sex, setSex] = useState<Sex>('male');
  const [atlas, setAtlas] = useState<Atlas | null>(null);
  const [kb, setKb] = useState<MedicalKB | null>(null);
  const [landmarksData, setLandmarksData] = useState<LandmarksDataset | null>(null);
  const [customLandmarks, setCustomLandmarks] = useState<LandmarkItem[]>(() => loadCustomLandmarks());
  const [state, setState] = useState<SceneState>(initial);
  const [progress, setProgress] = useState(0);
  const [loadStatus, setLoadStatus] = useState('');
  const [loadElapsed, setLoadElapsed] = useState(0);
  const [retrySeed, setRetrySeed] = useState(0);
  const [error, setError] = useState('');
  const isInAppBrowser = useMemo(
    () => typeof navigator !== 'undefined' && /aweme|bytedance|toutiao|micromessenger|qq\//i.test(navigator.userAgent),
    [],
  );
  const [panel, setPanel] = useState<'layers' | 'search' | 'clip' | 'landmarks' | 'motion' | 'ai' | null>(null);
  const [expandedSystem, setExpandedSystem] = useState<SystemId | null>(null);
  const [systemFilter, setSystemFilter] = useState('');
  const [lmSearch, setLmSearch] = useState('');
  const [details, setDetails] = useState(false);
  const [detailedRegistry, setDetailedRegistry] = useState<DetailedRegistry | null>(null);
  const [detailedCatalogOpen, setDetailedCatalogOpen] = useState(false);
  const [activeDetailed, setActiveDetailed] = useState<{
    organ: DetailedRegistryOrgan;
    side?: Laterality;
  } | null>(null);

  useEffect(() => {
    fetchDetailedRegistry()
      .then(setDetailedRegistry)
      .catch(() => {
        // Non-blocking: detailed registry is optional enhancement
      });
  }, []);
  const [about, setAbout] = useState(false);
  const [installTip, setInstallTip] = useState(false);
  const [deferredInstall, setDeferredInstall] = useState<any>(null);
  const [isStandalone, setIsStandalone] = useState(false);

  useEffect(() => {
    const standalone = window.matchMedia?.('(display-mode: standalone)').matches || (navigator as any).standalone === true || location.hostname === '127.0.0.1';
    setIsStandalone(!!standalone);
    const onPrompt = (e: Event) => {
      e.preventDefault();
      setDeferredInstall(e);
    };
    window.addEventListener('beforeinstallprompt', onPrompt);
    return () => window.removeEventListener('beforeinstallprompt', onPrompt);
  }, []);

  const handleInstallApp = async () => {
    if (deferredInstall) {
      deferredInstall.prompt();
      try { await deferredInstall.userChoice; } catch {}
      setDeferredInstall(null);
    } else {
      setInstallTip(true);
    }
  };
  const [query, setQuery] = useState('');
  const [chosen, setChosen] = useState<Concept | null>(null);
  const [chosenLandmark, setChosenLandmark] = useState<LandmarkItem | null>(null);
  const [chosenSupplement, setChosenSupplement] = useState<SupplementalItem | null>(null);
  const [autoClippedNotice, setAutoClippedNotice] = useState(false);
  const [activeRelMode, setActiveRelMode] = useState<Mode>('none');
  const [selectedListExpanded, setSelectedListExpanded] = useState(false);

  // Collapse "已选结构" by default whenever switching to a different structure
  useEffect(() => {
    setSelectedListExpanded(false);
  }, [chosen?.id, chosenSupplement?.id, chosenLandmark?.id]);

  // 3D Pin Calibrator draft state
  const [pendingPinPos, setPendingPinPos] = useState<[number, number, number] | null>(null);
  const [pinZh, setPinZh] = useState('');
  const [pinEn, setPinEn] = useState('');
  const [pinNote, setPinNote] = useState('');

  useEffect(() => {
    if (progress >= 100 || error) return;
    const t = setInterval(() => setLoadElapsed(s => s + 1), 1000);
    return () => clearInterval(t);
  }, [progress, error, sex, retrySeed]);

  useEffect(() => {
    const abort = new AbortController();
    const isFemale = sex === 'female';
    setProgress(0);
    setLoadStatus('');
    setLoadElapsed(0);
    setError('');
    setAtlas(null);
    setKb(null);
    setLandmarksData(null);
    setChosen(null);
    setChosenLandmark(null);
    setChosenSupplement(null);
    setAutoClippedNotice(false);
    setDetails(false);
    setPanel(null);
    setExpandedSystem(null);
    setActiveRelMode('none');
    setState({...initial, visible: isFemale ? DEFAULT_VISIBLE_FEMALE : DEFAULT_VISIBLE});

    const base = import.meta.env.BASE_URL;
    fetchJsonWithRetry<Atlas>(`${base}models/${isFemale ? 'atlas-female.json' : 'atlas.json'}`, {
      signal: abort.signal,
      timeoutMs: 16000,
      retries: 3,
      onRetry: attempt => setLoadStatus(`目录加载较慢，正在自动重试 (${attempt}/2)…`),
    })
      .then(data => {
        setLoadStatus('');
        setAtlas(data);
      })
      .catch(e => {
        if (e.name !== 'AbortError') setError(e.message || '无法加载解剖结构目录，请检查网络后重试。');
      });

    fetchJsonWithRetry<MedicalKB>(`${base}models/${isFemale ? 'medical-kb-female.json' : 'medical-kb.json'}`, {
      signal: abort.signal,
      timeoutMs: 16000,
      retries: 2,
    })
      .then(data => setKb(data))
      .catch(() => {});

    fetchJsonWithRetry<LandmarksDataset>(`${base}models/${isFemale ? 'landmarks-female.json' : 'landmarks.json'}`, {
      signal: abort.signal,
      timeoutMs: 16000,
      retries: 2,
    })
      .then(data => setLandmarksData(data))
      .catch(() => {});

    return () => abort.abort();
  }, [sex, retrySeed]);

  const undoPeel = useCallback(() => {
    setState(s => {
      const hidden = s.hiddenParts ?? [];
      if (hidden.length === 0) return s;
      return {...s, hiddenParts: hidden.slice(0, -1)};
    });
  }, []);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
      if (typing) return;
      if (e.key === '/') {
        e.preventDefault();
        setPanel('search');
        setDetails(false);
      } else if (e.key === 'l' || e.key === 'L') {
        e.preventDefault();
        setPanel(p => (p === 'landmarks' ? null : 'landmarks'));
      } else if (e.key === 'p' || e.key === 'P') {
        e.preventDefault();
        setState(s => ({...s, peelMode: !s.peelMode, pinMode: false, multiSelect: false}));
      } else if (e.key === 'm' || e.key === 'M') {
        e.preventDefault();
        setState(s => ({...s, panMode: !s.panMode, rotate: false}));
      } else if (e.key === 'x' || e.key === 'X') {
        e.preventDefault();
        setState(s => ({...s, xrayOthers: !s.xrayOthers}));
      } else if (e.key === 'c' || e.key === 'C') {
        e.preventDefault();
        setPanel(p => (p === 'clip' ? null : 'clip'));
      } else if ((e.metaKey || e.ctrlKey) && (e.key === 'z' || e.key === 'Z')) {
        e.preventDefault();
        undoPeel();
      } else if (e.key === 'Escape') {
        setPanel(null);
        setPendingPinPos(null);
        setState(s => (s.peelMode || s.pinMode || s.multiSelect ? {...s, peelMode: false, pinMode: false, multiSelect: false} : s));
      }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [undoPeel]);

  const parts = useMemo(() => new Map(atlas?.parts.map(p => [p.id, p])), [atlas]);
  const bodyBounds = useMemo(() => {
    if (!atlas || atlas.parts.length === 0) {
      return {min: [-0.34, 0, -0.15], max: [0.34, 1.73, 0.15]};
    }
    const min = [Infinity, Infinity, Infinity];
    const max = [-Infinity, -Infinity, -Infinity];
    for (const p of atlas.parts) {
      for (let i = 0; i < 3; i++) {
        if (p.bounds[0][i] < min[i]) min[i] = p.bounds[0][i];
        if (p.bounds[1][i] > max[i]) max[i] = p.bounds[1][i];
      }
    }
    return {min, max};
  }, [atlas]);

  const computePartAnchor = useCallback(
    (partIds: string[]): {origin: [number, number, number]; spanMm: number} | null => {
      let has = false;
      const min = [Infinity, Infinity, Infinity];
      const max = [-Infinity, -Infinity, -Infinity];
      for (const id of partIds) {
        const p = parts.get(id);
        if (!p) continue;
        has = true;
        for (let i = 0; i < 3; i++) {
          if (p.bounds[0][i] < min[i]) min[i] = p.bounds[0][i];
          if (p.bounds[1][i] > max[i]) max[i] = p.bounds[1][i];
        }
      }
      if (!has) return null;
      const origin: [number, number, number] = [
        Number(((min[0] + max[0]) / 2).toFixed(4)),
        Number(((min[1] + max[1]) / 2).toFixed(4)),
        Number(((min[2] + max[2]) / 2).toFixed(4)),
      ];
      const maxDim = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2]);
      const spanMm = Math.max(120, Math.min(450, Math.ceil((maxDim * 850) / 10) * 10));
      return {origin, spanMm};
    },
    [parts],
  );

  const anchorClipping = useCallback(
    (curr: ClippingState | undefined, origin: [number, number, number] | null, originLabel: string, spanMm = 120): ClippingState => {
      const base = curr ?? DEFAULT_CLIPPING;
      return {
        ...base,
        origin,
        originLabel,
        spanMm,
        sagittal: {...base.sagittal, offsetMm: 0},
        coronal: {...base.coronal, offsetMm: 0},
        transverse: {...base.transverse, offsetMm: 0},
      };
    },
    [],
  );
  const conceptsById = useMemo(() => new Map(atlas?.concepts.map(c => [c.id, c])), [atlas]);
  const graph = useMemo(() => atlas ? relationGraph(atlas, landmarksData) : null, [atlas, landmarksData]);
  const counts = useMemo(
    () =>
      Object.fromEntries(
        SYSTEMS.map(s => [
          s.id,
          (atlas?.parts.filter(p => p.system === s.id).length ?? 0) +
            (landmarksData?.supplements.filter(sp => sp.system === s.id).length ?? 0),
        ]),
      ),
    [atlas, landmarksData],
  );
  const activeSystems = SYSTEMS.filter(s => counts[s.id] > 0);
  const supById = useMemo(
    () => new Map((landmarksData?.supplements ?? []).map(sp => [sp.id, sp])),
    [landmarksData],
  );
  const [multiListOpen, setMultiListOpen] = useState(true);
  const selectedParts = state.selected.map(id => parts.get(id)).filter((p): p is NonNullable<typeof p> => !!p);
  const selectedEntries = useMemo(
    () =>
      state.selected
        .map(id => {
          const p = parts.get(id);
          if (p) {
            const sysColor = SYSTEMS.find(s => s.id === p.system)?.color ?? '#458a85';
            return {id, zh: getPartMeta(p, kb).zh, isPart: true, color: sysColor};
          }
          const sp = supById.get(id);
          if (sp) return {id, zh: sp.zh, isPart: false, color: sp.color || '#458a85'};
          return null;
        })
        .filter((x): x is {id: string; zh: string; isPart: boolean; color: string} => !!x),
    [state.selected, parts, supById, kb],
  );
  const selected = selectedParts[0];
  const system = SYSTEMS.find(s => s.id === selected?.system);
  const hiddenSet = useMemo(() => new Set(state.hiddenParts ?? []), [state.hiddenParts]);

  const allLandmarks = useMemo(
    () => [...customLandmarks, ...(landmarksData?.landmarks ?? [])],
    [customLandmarks, landmarksData],
  );

  const visibleCount = useMemo(() => {
    if (!atlas) return 0;
    const relSet = new Set([...(state.relatedContext ?? []), ...(state.relatedArteries ?? []), ...(state.relatedNerves ?? [])]);
    const baseVis = atlas.parts.filter(p => {
      if (hiddenSet.has(p.id)) return false;
      const hi = state.selected.includes(p.id) || relSet.has(p.id);
      return state.isolate ? hi : state.visible.includes(p.system) || hi;
    }).length;
    const supGroupSet = new Set(state.supplementGroups ?? DEFAULT_SUP_GROUPS);
    const supVis = (landmarksData?.supplements ?? []).filter(sp => {
      if (hiddenSet.has(sp.id)) return false;
      if (state.selectedSupplementId === sp.id || relSet.has(sp.id)) return true;
      if (state.isolate) return false;
      return supGroupSet.has(sp.group) && (!sp.system || state.visible.includes(sp.system));
    }).length;
    return baseVis + supVis;
  }, [atlas, landmarksData, state, hiddenSet]);

  const unifiedResults = useMemo(() => {
    if (!atlas) return [];
    return searchUnified(atlas, kb, landmarksData, customLandmarks, query);
  }, [atlas, kb, landmarksData, customLandmarks, query]);

  const filteredLandmarksList = useMemo(() => {
    const f = state.landmarkFilter ?? 'curated';
    const q = lmSearch.toLowerCase().trim();
    return allLandmarks
      .filter(lm => {
        if (q) {
          return (
            lm.zh.toLowerCase().includes(q) ||
            lm.en.toLowerCase().includes(q) ||
            lm.la.toLowerCase().includes(q) ||
            lm.ta2.toLowerCase().includes(q) ||
            (lm.aliases ?? []).some(a => a.toLowerCase().includes(q))
          );
        }
        if (f === 'curated') return lm.curated || lm.category === 'custom';
        if (f === 'all') return true;
        return lm.category === f;
      })
      .slice(0, 120);
  }, [allLandmarks, state.landmarkFilter, lmSearch]);

  const expandedSystemParts = useMemo(() => {
    if (!atlas || !expandedSystem) return [];
    const term = systemFilter.toLowerCase().trim();
    return atlas.parts
      .filter(p => {
        if (p.system !== expandedSystem) return false;
        if (!term) return true;
        const m = getPartMeta(p, kb);
        return (
          m.zh.toLowerCase().includes(term) ||
          m.en.toLowerCase().includes(term) ||
          m.la.toLowerCase().includes(term) ||
          p.name.toLowerCase().includes(term)
        );
      })
      .slice(0, 80);
  }, [atlas, kb, expandedSystem, systemFilter]);

  const expandedSystemSupplements = useMemo(() => {
    if (!landmarksData || !expandedSystem) return [];
    const term = systemFilter.toLowerCase().trim();
    return landmarksData.supplements
      .filter(sp => {
        if (sp.system !== expandedSystem) return false;
        if (!term) return true;
        return (
          sp.zh.toLowerCase().includes(term) ||
          sp.en.toLowerCase().includes(term) ||
          sp.la.toLowerCase().includes(term) ||
          sp.ta2.toLowerCase().includes(term)
        );
      })
      .slice(0, 120);
  }, [landmarksData, expandedSystem, systemFilter]);

  const clearRelations = () => {
    setActiveRelMode('none');
    setState(s => ({...s, relatedContext: [], relatedArteries: [], relatedNerves: []}));
  };

  const choose = useCallback(
    (c: Concept, autoFocus = true) => {
      setChosen(c);
      setChosenLandmark(null);
      setChosenSupplement(null);
      setAutoClippedNotice(false);
      setActiveRelMode('none');
      const anchor = computePartAnchor(c.elements);
      const label = getConceptZh(c, kb);
      setState(s => ({
        ...s,
        selected: c.elements,
        selectedLandmarkId: null,
        selectedSupplementId: null,
        hiddenParts: (s.hiddenParts ?? []).filter(id => !c.elements.includes(id)),
        relatedContext: [],
        relatedArteries: [],
        relatedNerves: [],
        isolate: false,
        rotate: false,
        clipping: anchor ? anchorClipping(s.clipping, anchor.origin, label, anchor.spanMm) : s.clipping,
        focusRequest: autoFocus ? (s.focusRequest ?? 0) + 1 : s.focusRequest,
      }));
      setDetails(true);
      setPanel(null);
    },
    [computePartAnchor, anchorClipping, kb],
  );

  useEffect(() => {
    if (!atlas) return;
    return registerAtlasTools(atlas, c => flushSync(() => choose(c)));
  }, [atlas, choose]);

  const choosePart = useCallback(
    (id: string, autoFocus = false, additive = false) => {
      const p = parts.get(id);
      if (!p) return;
      if (additive) {
        const exists = state.selected.includes(id);
        const nextSelected = exists ? state.selected.filter(x => x !== id) : [...state.selected, id];
        const primaryId = nextSelected.length > 0 ? nextSelected[nextSelected.length - 1] : null;
        const primaryPart = primaryId ? parts.get(primaryId) : null;
        if (primaryPart) {
          const pc = conceptsById.get(primaryPart.conceptId);
          setChosen(
            pc ? {...pc, elements: nextSelected} : {id: primaryPart.conceptId, name: primaryPart.name, elements: nextSelected},
          );
        } else {
          setChosen(null);
        }
        setChosenLandmark(null);
        setChosenSupplement(null);
        setAutoClippedNotice(false);
        setActiveRelMode('none');
        setState(s => ({
          ...s,
          selected: nextSelected,
          selectedLandmarkId: null,
          selectedSupplementId: null,
          hiddenParts: (s.hiddenParts ?? []).filter(hid => hid !== id),
          relatedContext: [],
          relatedArteries: [],
          relatedNerves: [],
          isolate: nextSelected.length === 0 ? false : s.isolate,
          rotate: false,
          focusRequest: autoFocus ? (s.focusRequest ?? 0) + 1 : s.focusRequest,
        }));
        if (nextSelected.length === 0) setDetails(false);
        setPanel(null);
        return;
      }
      const concept = conceptsById.get(p.conceptId);
      setChosen(concept ? {...concept, elements: [id]} : {id: p.conceptId, name: p.name, elements: [id]});
      setChosenLandmark(null);
      setChosenSupplement(null);
      setAutoClippedNotice(false);
      setActiveRelMode('none');
      const anchor = computePartAnchor([id]);
      const label = getPartZh(p, kb);
      setState(s => ({
        ...s,
        selected: [id],
        selectedLandmarkId: null,
        selectedSupplementId: null,
        hiddenParts: (s.hiddenParts ?? []).filter(hid => hid !== id),
        relatedContext: [],
        relatedArteries: [],
        relatedNerves: [],
        isolate: false,
        rotate: false,
        clipping: anchor ? anchorClipping(s.clipping, anchor.origin, label, anchor.spanMm) : s.clipping,
        focusRequest: autoFocus ? (s.focusRequest ?? 0) + 1 : s.focusRequest,
      }));
      setDetails(true);
      setPanel(null);
    },
    [parts, state.selected, conceptsById, computePartAnchor, anchorClipping, kb],
  );

  const addToSelection = useCallback(
    (incomingIds: string[], autoFocus = true) => {
      const validIds = incomingIds.filter(id => parts.has(id) || supById.has(id));
      if (validIds.length === 0) return;
      const base =
        state.selected.length > 0
          ? state.selected
          : state.selectedSupplementId
            ? [state.selectedSupplementId]
            : [];
      const nextSelected = [...base];
      for (const id of validIds) {
        if (!nextSelected.includes(id)) nextSelected.push(id);
      }
      const primaryId = nextSelected[nextSelected.length - 1];
      const primaryPart = parts.get(primaryId);
      const primarySup = supById.get(primaryId);
      if (primaryPart) {
        const pc = conceptsById.get(primaryPart.conceptId);
        setChosen(pc ? {...pc, elements: nextSelected} : {id: primaryPart.conceptId, name: primaryPart.name, elements: nextSelected});
      } else if (primarySup) {
        setChosen({id: primarySup.id, name: primarySup.zh, elements: nextSelected});
      }
      setChosenLandmark(null);
      setChosenSupplement(null);
      setAutoClippedNotice(false);
      setActiveRelMode('none');
      setMultiListOpen(true);

      const addedSystems = new Set<SystemId>();
      const addedSupGroups = new Set<SupplementGroup>();
      for (const id of validIds) {
        const p = parts.get(id);
        if (p) addedSystems.add(p.system);
        const sp = supById.get(id);
        if (sp) {
          if (sp.system) addedSystems.add(sp.system);
          addedSupGroups.add(sp.group);
        }
      }

      setState(s => ({
        ...s,
        selected: nextSelected,
        selectedLandmarkId: null,
        selectedSupplementId: null,
        visible: Array.from(new Set([...s.visible, ...addedSystems])),
        supplementGroups: Array.from(new Set([...(s.supplementGroups ?? DEFAULT_SUP_GROUPS), ...addedSupGroups])),
        hiddenParts: (s.hiddenParts ?? []).filter(hid => !validIds.includes(hid)),
        relatedContext: [],
        relatedArteries: [],
        relatedNerves: [],
        rotate: false,
        focusRequest: autoFocus ? (s.focusRequest ?? 0) + 1 : s.focusRequest,
      }));
      setPanel(null);
    },
    [state.selected, state.selectedSupplementId, parts, supById, conceptsById],
  );

  const removeSelectedPart = useCallback(
    (id: string) => {
      const nextSelected = state.selected.filter(x => x !== id);
      const primaryId = nextSelected.length > 0 ? nextSelected[nextSelected.length - 1] : null;
      const primaryPart = primaryId ? parts.get(primaryId) : null;
      const primarySup = primaryId ? supById.get(primaryId) : null;
      if (primaryPart) {
        const pc = conceptsById.get(primaryPart.conceptId);
        setChosen(pc ? {...pc, elements: nextSelected} : {id: primaryPart.conceptId, name: primaryPart.name, elements: nextSelected});
      } else if (primarySup) {
        setChosen({id: primarySup.id, name: primarySup.zh, elements: nextSelected});
      } else {
        setChosen(null);
        setDetails(false);
      }
      setState(s => ({
        ...s,
        selected: nextSelected,
        isolate: nextSelected.length === 0 ? false : s.isolate,
      }));
    },
    [state.selected, parts, supById, conceptsById],
  );

  const chooseLandmark = useCallback(
    (lm: LandmarkItem) => {
      setChosen(null);
      setChosenSupplement(null);
      setChosenLandmark(lm);
      setActiveRelMode('none');

      const neighborEls = (lm.neighbors ?? []).filter(id => graph?.mesh.has(id));
      const hasAutoClip = !!lm.recommendedClip && [lm.recommendedClip.sagittal, lm.recommendedClip.coronal, lm.recommendedClip.transverse].some(a => a?.enabled);
      setAutoClippedNotice(hasAutoClip);

      const worldFromPos = (axisIdx: 0 | 1 | 2, posNorm: number) =>
        bodyBounds.min[axisIdx] - 0.01 + (bodyBounds.max[axisIdx] - bodyBounds.min[axisIdx] + 0.02) * posNorm;

      const makeAxis = (recAxis: ClippingState['sagittal'] | undefined, axisIdx: 0 | 1 | 2) => {
        if (!recAxis) return {enabled: false, pos: 0.5, offsetMm: 0, flip: false};
        const offsetMm =
          recAxis.offsetMm !== undefined
            ? recAxis.offsetMm
            : recAxis.enabled
              ? Number(((worldFromPos(axisIdx, recAxis.pos) - lm.pos[axisIdx]) * 1000).toFixed(1))
              : 0;
        return {...recAxis, offsetMm};
      };

      setState(s => {
        const nextClip: ClippingState = lm.recommendedClip
          ? {
              origin: lm.pos,
              originLabel: lm.zh,
              spanMm: 120,
              sagittal: makeAxis(lm.recommendedClip.sagittal, 0),
              coronal: makeAxis(lm.recommendedClip.coronal, 2),
              transverse: makeAxis(lm.recommendedClip.transverse, 1),
            }
          : anchorClipping(s.clipping, lm.pos, lm.zh, 120);
        const isInguinalLm = lm.id.includes('INGUINAL') || lm.id.includes('HESSELBACH') || lm.id.includes('FEMORAL_RING');
        const neededGroups: SupplementGroup[] = isInguinalLm || lm.id.includes('FEMORAL')
          ? ['inguinal_abdomen']
          : ['pharynx'];
        const curSups = s.supplementGroups ?? DEFAULT_SUP_GROUPS;
        const nextSupGroups = [...new Set([...curSups, ...neededGroups])];
        const nextVisible = isInguinalLm && lm.recommendedSystems
          ? lm.recommendedSystems
          : (lm.recommendedSystems ? Array.from(new Set([...s.visible, ...lm.recommendedSystems])) : s.visible);
        const nextGhost = isInguinalLm ? ['muscular' as SystemId] : (s.ghostSystems ?? []);

        return {
          ...s,
          explode: 0,
          isolate: false,
          rotate: false,
          selected: [],
          selectedSupplementId: null,
          selectedLandmarkId: lm.id,
          relatedContext: neighborEls,
          relatedArteries: [],
          relatedNerves: [],
          visible: nextVisible,
          ghostSystems: nextGhost,
          supplementGroups: nextSupGroups,
          clipping: nextClip,
          focusRequest: (s.focusRequest ?? 0) + 1,
        };
      });
      setDetails(true);
      setPanel(null);
    },
    [atlas, graph, bodyBounds, anchorClipping],
  );

  const chooseSupplement = useCallback(
    (sp: SupplementalItem, additive = false) => {
      if (additive) {
        const exists = state.selected.includes(sp.id);
        const nextSelected = exists ? state.selected.filter(x => x !== sp.id) : [...state.selected, sp.id];
        const primaryId = nextSelected.length > 0 ? nextSelected[nextSelected.length - 1] : null;
        const primaryPart = primaryId ? parts.get(primaryId) : null;
        const primarySup = primaryId ? supById.get(primaryId) : null;
        if (primaryPart) {
          const pc = conceptsById.get(primaryPart.conceptId);
          setChosen(pc ? {...pc, elements: nextSelected} : {id: primaryPart.conceptId, name: primaryPart.name, elements: nextSelected});
          setChosenSupplement(null);
        } else if (primarySup) {
          setChosen({id: primarySup.id, name: primarySup.zh, elements: nextSelected});
          setChosenSupplement(null);
        } else {
          setChosen(null);
          setChosenSupplement(null);
        }
        setChosenLandmark(null);
        setAutoClippedNotice(false);
        setActiveRelMode('none');
        setState(s => ({
          ...s,
          selected: nextSelected,
          selectedLandmarkId: null,
          selectedSupplementId: null,
          relatedContext: [],
          relatedArteries: [],
          relatedNerves: [],
          isolate: nextSelected.length === 0 ? false : s.isolate,
          rotate: false,
          hiddenParts: (s.hiddenParts ?? []).filter(id => id !== sp.id),
        }));
        if (nextSelected.length === 0) setDetails(false);
        setPanel(null);
        return;
      }
      setChosen(null);
      setChosenLandmark(null);
      setChosenSupplement(sp);
      setAutoClippedNotice(false);
      setActiveRelMode('none');
      const b0 = sp.bounds[0];
      const b1 = sp.bounds[1];
      const maxDim = Math.max(b1[0] - b0[0], b1[1] - b0[1], b1[2] - b0[2]);
      const spanMm = Math.max(120, Math.min(450, Math.ceil((maxDim * 850) / 10) * 10));
      setState(s => ({
        ...s,
        explode: 0,
        isolate: false,
        rotate: false,
        selected: [],
        selectedLandmarkId: null,
        selectedSupplementId: sp.id,
        relatedContext: [],
        relatedArteries: [],
        relatedNerves: [],
        visible: sp.system && !s.visible.includes(sp.system) ? [...s.visible, sp.system] : s.visible,
        hiddenParts: (s.hiddenParts ?? []).filter(id => id !== sp.id),
        supplementGroups: (s.supplementGroups ?? DEFAULT_SUP_GROUPS).includes(sp.group)
          ? s.supplementGroups
          : [...(s.supplementGroups ?? DEFAULT_SUP_GROUPS), sp.group],
        clipping: anchorClipping(s.clipping, sp.center, sp.zh, spanMm),
        focusRequest: (s.focusRequest ?? 0) + 1,
      }));
      setDetails(true);
      setPanel(null);
    },
    [state.selected, parts, supById, conceptsById, anchorClipping],
  );

  const handlePeelPart = useCallback((id: string) => {
    setState(s => {
      const prev = s.hiddenParts ?? [];
      if (prev.includes(id)) return s;
      return {
        ...s,
        hiddenParts: [...prev, id],
        selected: s.selected.filter(x => x !== id),
        selectedSupplementId: s.selectedSupplementId === id ? null : s.selectedSupplementId,
      };
    });
  }, []);

  const handleSaveCustomPin = () => {
    if (!pendingPinPos || !pinZh.trim()) return;
    const clip = state.clipping ?? DEFAULT_CLIPPING;
    const hasClip = clip.sagittal.enabled || clip.coronal.enabled || clip.transverse.enabled;
    const newItem: LandmarkItem = {
      id: `CUSTOM_${Date.now()}`,
      zh: pinZh.trim(),
      en: pinEn.trim() || pinZh.trim(),
      la: '',
      ta2: '',
      category: 'custom',
      curated: true,
      pos: pendingPinPos,
      radius: 0.009,
      recommendedClip: hasClip ? JSON.parse(JSON.stringify(clip)) : null,
      med: pinNote.trim()
        ? {
            location: `自定义 3D 坐标 (${pendingPinPos.join(', ')})`,
            boundaries: '用户标定解剖地标',
            relations: '可随时在剖切视图下复查周围毗邻',
            clinical: pinNote.trim(),
          }
        : undefined,
    };
    const next = [newItem, ...customLandmarks];
    setCustomLandmarks(next);
    saveCustomLandmarks(next);
    setPendingPinPos(null);
    setPinZh('');
    setPinEn('');
    setPinNote('');
    setState(s => ({...s, pinMode: false, showLandmarks: true, selectedLandmarkId: newItem.id}));
    setChosenLandmark(newItem);
    setChosen(null);
    setChosenSupplement(null);
    setDetails(true);
  };

  const deleteCustomPin = (id: string) => {
    const next = customLandmarks.filter(x => x.id !== id);
    setCustomLandmarks(next);
    saveCustomLandmarks(next);
    if (chosenLandmark?.id === id) {
      setChosenLandmark(null);
      setDetails(false);
      setState(s => ({...s, selectedLandmarkId: null}));
    }
  };

  const exportCustomPins = () => {
    const blob = new Blob([JSON.stringify(customLandmarks, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'custom-landmarks.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const toggle = (id: SystemId) => {
    setDetails(false);
    setState(s => ({
      ...s,
      selected: [],
      relatedContext: [],
      relatedArteries: [],
      relatedNerves: [],
      isolate: false,
      visible: s.visible.includes(id) ? s.visible.filter(x => x !== id) : [...s.visible, id],
    }));
  };

  const toggleGhostSystem = (id: SystemId) => {
    setState(s => {
      const prev = s.ghostSystems ?? [];
      const next = prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id];
      const vis = s.visible.includes(id) ? s.visible : [...s.visible, id];
      return {...s, visible: vis, ghostSystems: next};
    });
  };

  const toggleSupGroup = (g: SupplementGroup) => {
    setState(s => {
      const prev = s.supplementGroups ?? DEFAULT_SUP_GROUPS;
      const next = prev.includes(g) ? prev.filter(x => x !== g) : [...prev, g];
      return {...s, supplementGroups: next};
    });
  };

  const updateClip = (axis: ClipKey, patch: Partial<ClippingState[ClipKey]>) => {
    setState(s => {
      const curr = s.clipping ?? DEFAULT_CLIPPING;
      return {
        ...s,
        clipping: {
          ...curr,
          [axis]: {...curr[axis], ...patch},
        },
      };
    });
  };

  const activeClipCount = useMemo(() => {
    const c = state.clipping ?? DEFAULT_CLIPPING;
    return [c.sagittal, c.coronal, c.transverse].filter(x => x.enabled).length;
  }, [state.clipping]);

  const chosenMeta = useMemo(() => getConceptMeta(chosen?.id, kb), [chosen, kb]);
  const chosenDisplayZh = useMemo(() => {
    if (!chosen) return '';
    if (selected && state.selected.length === 1) return getPartZh(selected, kb);
    return getConceptZh(chosen, kb);
  }, [chosen, selected, state.selected.length, kb]);

  const activeRelations = useMemo(() => {
    if (!graph || chosenLandmark) return [];
    if (chosenSupplement) return graph.select([chosenSupplement.id]);
    return chosen ? graph.select(chosen.elements, chosen.id) : [];
  }, [graph, chosenLandmark, chosenSupplement, chosen]);

  const applyRelationHighlight = (mode: Mode) => {
    if (activeRelMode === mode) return clearRelations();
    const selectedRelations = highlight(activeRelations, mode);
    const reveal = new Set(Object.values(selectedRelations).flat());
    setActiveRelMode(mode);
    setState(s => ({
      ...s, ...selectedRelations, explode: 0, xrayOthers: true, isolate: false,
      hiddenParts: (s.hiddenParts ?? []).filter(id => !reveal.has(id)),
      focusRequest: (s.focusRequest ?? 0) + 1,
    }));
  };
  const relationCard = <RelationCard sections={activeRelations} mode={activeRelMode}
    onPick={applyRelationHighlight} region={selected && graph?.region(selected.id)}
    combined={!chosenSupplement && state.selected.length > 1}/>;

  const aiContext = useMemo<AiContext>(() => {
    const selectedId = chosenLandmark?.id ?? chosenSupplement?.id ??
      (chosen && chosen.elements.length > 1 ? chosen.id : selected?.id ?? chosen?.id);
    return {
      sex, selectedId,
      selectedName: chosenLandmark?.zh ?? chosenSupplement?.zh ?? chosenDisplayZh,
      selectedTa2: chosenLandmark?.ta2 ?? chosenSupplement?.ta2 ?? chosenMeta?.ta2,
    };
  }, [sex, chosenLandmark, chosenSupplement, chosen, selected, chosenDisplayZh, chosenMeta]);

  const handleAiFocusId = useCallback((id: string): string | null => {
    const exactId = id.trim();
    if (!exactId || !atlas) return null;
    const sp = landmarksData?.supplements.find(item => item.id === exactId);
    if (sp) {
      chooseSupplement(sp);
      return sp.zh;
    }
    const lm = landmarksData?.landmarks.find(item => item.id === exactId);
    if (lm) {
      chooseLandmark(lm);
      return lm.zh;
    }
    const concept = conceptsById.get(exactId);
    if (concept) {
      choose(concept, true);
      return getConceptZh(concept, kb);
    }
    const part = parts.get(exactId);
    if (part) {
      choosePart(part.id, true);
      return getPartZh(part, kb);
    }
    return null;
  }, [atlas, landmarksData, conceptsById, parts, kb, chooseSupplement, chooseLandmark, choose, choosePart]);

  const handleAiOpenPreset = useCallback((preset: AiPresetId) => {
    if (preset === 'full') {
      setState(s => ({...s, selected: [], isolate: false, regionFocus: null, ghostSystems: [], visible: sex === 'female' ? DEFAULT_VISIBLE_FEMALE : DEFAULT_VISIBLE, reset: s.reset + 1}));
    } else if (preset === 'skeleton') {
      setState(s => ({...s, selected: [], isolate: false, regionFocus: null, ghostSystems: [], visible: ['skeletal']}));
    } else if (preset === 'muscular') {
      setState(s => ({...s, selected: [], isolate: false, ghostSystems: [], regionFocus: null, visible: ['skeletal', 'muscular', 'fascia', 'connective']}));
    } else if (preset === 'fascia') {
      setState(s => ({
        ...s,
        selected: [],
        selectedLandmarkId: null,
        selectedSupplementId: null,
        isolate: false,
        regionFocus: null,
        ghostSystems: [],
        visible: ['skeletal', 'fascia'],
        supplementGroups: [...new Set([...(s.supplementGroups ?? DEFAULT_SUP_GROUPS), 'fascia' as SupplementGroup])],
      }));
    } else if (preset === 'neurovasc') {
      setState(s => ({...s, selected: [], isolate: false, ghostSystems: [], regionFocus: null, visible: ['cardiac', 'arterial', 'venous', 'nervous']}));
    } else if (preset === 'viscera') {
      setState(s => ({...s, selected: [], isolate: false, regionFocus: null, ghostSystems: [], visible: ['cardiac', 'respiratory', 'digestive', 'urinary', 'reproductive', 'endocrine']}));
    } else if (preset === 'ent') {
      setState(s => ({
        ...s,
        explode: 0,
        selected: [],
        selectedLandmarkId: null,
        selectedSupplementId: null,
        isolate: false,
        regionFocus: 'ent_aerodigestive',
        ghostSystems: [],
        visible: ['sensory', 'skeletal', 'muscular', 'connective', 'respiratory', 'digestive', 'endocrine', 'arterial', 'venous', 'nervous', 'lymphatic'],
        supplementGroups: [
          ...new Set([
            ...(s.supplementGroups ?? DEFAULT_SUP_GROUPS),
            'pharynx' as SupplementGroup,
            'viscera_gland' as SupplementGroup,
            'cranial_nerve' as SupplementGroup,
            'head_artery' as SupplementGroup,
            'head_vein' as SupplementGroup,
            'head_muscle' as SupplementGroup,
            'lymph_nodes' as SupplementGroup,
          ]),
        ],
        clipping: anchorClipping(s.clipping, [0, 1.445, 0.012], '耳鼻咽喉·气管食管中心', 90),
        focusRequest: (s.focusRequest ?? 0) + 1,
      }));
    } else if (preset === 'eye') {
      setState(s => ({
        ...s,
        explode: 0,
        selected: [],
        selectedLandmarkId: null,
        selectedSupplementId: null,
        isolate: false,
        regionFocus: 'eye_orbit',
        ghostSystems: [],
        visible: ['sensory', 'muscular', 'connective', 'fascia', 'nervous', 'arterial', 'venous'],
        supplementGroups: [...new Set([...(s.supplementGroups ?? DEFAULT_SUP_GROUPS), 'eye_orbit' as SupplementGroup, 'cranial_nerve' as SupplementGroup, 'head_artery' as SupplementGroup, 'head_vein' as SupplementGroup, 'fascia' as SupplementGroup])],
        clipping: anchorClipping(s.clipping, [0, 1.596, 0.045], '眼眶与眼球中心', 90),
        focusRequest: (s.focusRequest ?? 0) + 1,
      }));
    }
  }, [sex, anchorClipping]);

  const reset = () => {
    setState(s => ({...initial, visible: sex === 'female' ? DEFAULT_VISIBLE_FEMALE : DEFAULT_VISIBLE, reset: s.reset + 1}));
    setChosen(null);
    setChosenLandmark(null);
    setChosenSupplement(null);
    setAutoClippedNotice(false);
    setDetails(false);
    setPanel(null);
    setPendingPinPos(null);
    setActiveRelMode('none');
  };

  // Smooth sinusoidal joint-motion animation loop when playing
  const motionPhaseRef = useRef(0);
  useEffect(() => {
    const m = state.motion;
    if (!m?.active || !m.playing) return;
    const preset = getMotionPreset(m.motionId);
    const span = preset.maxDeg - preset.minDeg;
    if (span > 0) {
      const norm01 = Math.max(0, Math.min(1, (m.angleDeg - preset.minDeg) / span));
      motionPhaseRef.current = Math.acos(1 - 2 * norm01);
    }
    let raf = 0;
    let lastTs = performance.now();
    const step = (ts: number) => {
      const dt = Math.min(0.05, (ts - lastTs) / 1000);
      lastTs = ts;
      motionPhaseRef.current += dt * 1.45 * (m.speed || 1);
      const frac = 0.5 - 0.5 * Math.cos(motionPhaseRef.current);
      const nextAngle = preset.minDeg + frac * span;
      setState(s =>
        s.motion?.active && s.motion.playing && s.motion.motionId === preset.id
          ? {...s, motion: {...s.motion, angleDeg: nextAngle}}
          : s,
      );
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [state.motion?.active, state.motion?.playing, state.motion?.motionId, state.motion?.speed]);

  const toggleMotionLab = () => {
    const nextActive = !state.motion?.active;
    if (nextActive) {
      setDetails(false);
      setPanel('motion');
      const preset = getMotionPreset(state.motion?.motionId ?? 'elbow_flex');
      setState(s => ({
        ...s,
        explode: 0,
        isolate: false,
        rotate: false,
        pinMode: false,
        peelMode: false,
        regionFocus: null,
        clipping: DEFAULT_CLIPPING,
        motion: {
          ...(s.motion ?? DEFAULT_MOTION_STATE),
          active: true,
          playing: true,
          angleDeg: preset.defaultDeg,
          focusedMuscleId: null,
        },
      }));
    } else {
      setPanel(p => (p === 'motion' ? null : p));
      setState(s => ({
        ...s,
        motion: {...(s.motion ?? DEFAULT_MOTION_STATE), active: false, playing: false, focusedMuscleId: null},
        reset: s.reset + 1,
      }));
    }
  };

  const selectJointMotion = (motionId: JointMotionId) => {
    const preset = getMotionPreset(motionId);
    motionPhaseRef.current = 0;
    setState(s => ({
      ...s,
      motion: {
        ...(s.motion ?? DEFAULT_MOTION_STATE),
        active: true,
        motionId,
        angleDeg: preset.defaultDeg,
        playing: true,
        focusedMuscleId: null,
      },
    }));
  };

  const openPanel = (next: 'layers' | 'search' | 'clip' | 'landmarks' | 'ai') => {
    if (state.motion?.active) {
      setState(s => ({...s, motion: {...(s.motion ?? DEFAULT_MOTION_STATE), active: false, playing: false}}));
    }
    if (next !== 'clip') setDetails(false);
    setPanel(p => (p === next ? null : next));
  };

  const hiddenCount = state.hiddenParts?.length ?? 0;
  const inspectorHasContent = (selectedEntries.length > 0 && !!chosen) || !!chosenLandmark || !!chosenSupplement;

  return (
    <main className="studio">
      {atlas && (
        <AnatomyScene
          key={`${sex}-${retrySeed}`}
          atlas={atlas}
          kb={kb}
          landmarksData={landmarksData}
          customLandmarks={customLandmarks}
          state={{...state, inspectorOpen: details && inspectorHasContent}}
          onSelect={(id, additive) => choosePart(id, false, additive)}
          onSelectLandmark={chooseLandmark}
          onSelectSupplement={(sp, additive) => chooseSupplement(sp, additive)}
          onPickPoint={pos => setPendingPinPos(pos)}
          onPeel={handlePeelPart}
          onProgress={n => {
            setProgress(n);
            if (n === 100) {
              setError('');
              setLoadStatus('');
            }
          }}
          onStatus={setLoadStatus}
          onError={setError}
        />
      )}
      <div className="vignette" />

      <header className="identity">
        <div className="eyebrow">
          <span className="status-dot" /> 精密三维人体解剖工作台
        </div>
        <div className="identity-title-row">
          <h1>
            人体图谱<Badge variant="outline" className="edition">PRO · TA2</Badge>
          </h1>
          <div className="sex-switch glass" role="radiogroup" aria-label="选择人体性别模型">
            <button
              type="button"
              role="radio"
              aria-checked={sex === 'male'}
              className={sex === 'male' ? 'active' : ''}
              onClick={() => setSex('male')}
            >
              男性
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={sex === 'female'}
              className={sex === 'female' ? 'active' : ''}
              onClick={() => setSex('female')}
            >
              女性
            </button>
          </div>
        </div>
        <div className="identity-meta">
          {sex === 'female' ? '成年女性 · 全身满配融合版' : '成年男性 · BodyParts3D + Z-Anatomy'} <span>·</span>{' '}
          {((atlas?.parts.length ?? 0) + (landmarksData?.stats.supplementalMeshes ?? 0)).toLocaleString()} 实体 <span>·</span>{' '}
          {allLandmarks.length.toLocaleString()} 地标
        </div>
      </header>

      <nav className="top-actions" aria-label="探索面板">
        <AuthorAnnouncements/>
        <Button
          variant="ghost"
          className={`motion-trigger ${state.motion?.active ? 'active' : ''}`}
          onClick={toggleMotionLab}
          title="实时关节运动与肌肉舒张/收缩仿真"
        >
          <Activity size={16} />
          <span>关节运动</span>
        </Button>
        <Button
          variant="ghost"
          className={panel === 'search' ? 'active' : ''}
          onClick={() => openPanel('search')}
          aria-label="三语搜索解剖结构与隐窝地标"
        >
          <Search size={17} />
          <span>三语检索</span>
          <kbd>/</kbd>
        </Button>
        <Button
          variant="ghost"
          className={panel === 'landmarks' || state.showLandmarks || state.pinMode ? 'active' : ''}
          onClick={() => openPanel('landmarks')}
          title="隐窝 / 孔裂 / 骨性标志与补充实体 (快捷键 L)"
        >
          <MapPin size={17} />
          <span>地标与补充</span>
        </Button>
        <Button
          variant="ghost"
          className={panel === 'clip' || activeClipCount > 0 ? 'active' : ''}
          onClick={() => openPanel('clip')}
          title="实时三轴剖切平面 (快捷键 C)"
        >
          <Scissors size={17} />
          <span>剖切{activeClipCount > 0 ? ` (${activeClipCount})` : ''}</span>
        </Button>
        <Button
          variant="ghost"
          className={state.peelMode ? 'active peel-active' : ''}
          onClick={() => setState(s => ({...s, peelMode: !s.peelMode, pinMode: false, multiSelect: false}))}
          title="洋葱式逐层剥离模式 (快捷键 P)"
        >
          <EyeOff size={17} />
          <span>剥离{hiddenCount > 0 ? ` (${hiddenCount})` : ''}</span>
        </Button>
        <Button
          variant="ghost"
          className={state.multiSelect ? 'active' : ''}
          aria-pressed={!!state.multiSelect}
          onClick={() => {
            if (!state.multiSelect) {
              setMultiListOpen(true);
              if (state.selectedSupplementId && state.selected.length === 0) {
                const sp = supById.get(state.selectedSupplementId);
                if (sp) {
                  setChosen({id: sp.id, name: sp.zh, elements: [sp.id]});
                  setChosenSupplement(null);
                }
                setState(s => ({
                  ...s,
                  multiSelect: true,
                  peelMode: false,
                  pinMode: false,
                  selected: s.selectedSupplementId ? [s.selectedSupplementId] : s.selected,
                  selectedSupplementId: null,
                }));
                return;
              }
            }
            setState(s => ({...s, multiSelect: !s.multiSelect, peelMode: false, pinMode: false}));
          }}
          title="多选模式：点击或搜索结构累加选中（桌面端也可按住 Shift 点击）"
        >
          <ListChecks size={17} />
          <span>多选{state.multiSelect && state.selected.length > 0 ? ` (${state.selected.length})` : ''}</span>
        </Button>
        <Button
          variant="ghost"
          className={state.xrayOthers ? 'active' : ''}
          onClick={() => setState(s => ({...s, xrayOthers: !s.xrayOthers}))}
          title="幽灵透视周围结构 (快捷键 X)"
        >
          <Eye size={17} />
          <span>幽灵</span>
        </Button>
        <AiTutor
          open={panel === 'ai'}
          onToggle={() => openPanel('ai')}
          context={aiContext}
          onFocusId={handleAiFocusId}
          onShowRelations={mode => {
            if (mode === 'none') { clearRelations(); return true; }
            if (!activeRelations.some(row => row.ids.length && (mode === 'all' || row.kind === mode))) return false;
            if (activeRelMode === mode) return true;
            applyRelationHighlight(mode);
            return true;
          }}
          onOpenMotion={motionId => selectJointMotion(motionId)}
          onOpenPreset={handleAiOpenPreset}
        />
        <FundingTracker/>
        <AuthorSupport/>
        <Button
          variant="ghost"
          className="icon-button"
          aria-label="关于本图谱"
          onClick={() => {
            setDetails(false);
            setPanel(null);
            setAbout(true);
          }}
        >
          <Info size={18} />
        </Button>
      </nav>

      {/* Floating Peel / Multi-Select / Pin Calibrator Status Bar */}
      {(state.peelMode || state.pinMode || state.multiSelect || hiddenCount > 0) && (
        <div className="peel-banner glass" role="status">
          <span className={`peel-dot ${state.peelMode || state.pinMode || state.multiSelect ? 'live' : ''}`} />
          <span>
            {state.pinMode
              ? '3D 标点校准模式：切开任意剖面并点击模型表面，即可定位新增解剖地标'
              : state.peelMode
                ? '逐层剥离模式：点击任意组织即剥离（Shift+点击查看）'
                : state.multiSelect
                  ? `多选模式：点击或搜索加入（已选 ${state.selected.length} 个）`
                  : `已剥离隐藏 ${hiddenCount} 个结构`}
          </span>
          {state.multiSelect && !state.pinMode && !state.peelMode && (
            <>
              <Button
                variant="ghost"
                className={`peel-btn ${multiListOpen ? 'peel-btn-on' : ''}`}
                onClick={() => setMultiListOpen(o => !o)}
                title="展开或收起已选结构编辑列表"
              >
                {multiListOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />} 已选列表 ({state.selected.length})
              </Button>
              {state.selected.length > 0 && (
                <>
                  <Button
                    variant="ghost"
                    className="peel-btn"
                    onClick={() => setState(s => ({...s, focusRequest: (s.focusRequest ?? 0) + 1, isolate: false}))}
                    title="聚焦所有已选结构"
                  >
                    <Crosshair size={13} /> 聚焦
                  </Button>
                  <Button
                    variant="ghost"
                    className="peel-btn"
                    onClick={() => setState(s => ({...s, isolate: !s.isolate, explode: 0}))}
                    title="孤立显示已选结构"
                  >
                    <Focus size={13} /> {state.isolate ? '显示全部' : '孤立'}
                  </Button>
                  <Button
                    variant="ghost"
                    className="peel-btn"
                    onClick={() => setDetails(true)}
                  >
                    详情
                  </Button>
                  <Button
                    variant="ghost"
                    className="peel-btn"
                    onClick={() => {
                      setChosen(null);
                      setDetails(false);
                      setState(s => ({...s, selected: [], isolate: false}));
                    }}
                  >
                    清空
                  </Button>
                </>
              )}
              <Button variant="ghost" className="peel-btn peel-done" onClick={() => setState(s => ({...s, multiSelect: false}))}>
                退出多选
              </Button>
            </>
          )}
          {hiddenCount > 0 && !state.pinMode && !state.multiSelect && (
            <>
              <Button variant="ghost" className="peel-btn" onClick={undoPeel} title="撤销上一步剥离 (Ctrl+Z)">
                <Undo2 size={14} /> 撤销 ({hiddenCount})
              </Button>
              <Button variant="ghost" className="peel-btn" onClick={() => setState(s => ({...s, hiddenParts: []}))}>
                全部复原
              </Button>
            </>
          )}
          {state.peelMode && (
            <Button variant="ghost" className="peel-btn peel-done" onClick={() => setState(s => ({...s, peelMode: false}))}>
              退出剥离
            </Button>
          )}
          {state.pinMode && (
            <Button
              variant="ghost"
              className="peel-btn peel-done"
              onClick={() => {
                setPendingPinPos(null);
                setState(s => ({...s, pinMode: false}));
              }}
            >
              退出标点
            </Button>
          )}
        </div>
      )}

      {/* Editable Multi-Select List Tray */}
      {state.multiSelect && multiListOpen && !state.pinMode && !state.peelMode && !details && panel !== 'search' && panel !== 'clip' && panel !== 'landmarks' && panel !== 'ai' && (
        <aside className="multi-select-panel glass" aria-label="多选已选结构列表">
          <div className="multi-panel-head">
            <span>已选结构 ({selectedEntries.length})</span>
            <div className="multi-panel-actions">
              {selectedEntries.length > 0 && (
                <button
                  type="button"
                  className="multi-panel-clear"
                  onClick={() => {
                    setChosen(null);
                    setDetails(false);
                    setState(s => ({...s, selected: [], isolate: false}));
                  }}
                >
                  清空
                </button>
              )}
              <button
                type="button"
                className="multi-panel-close"
                aria-label="收起已选列表"
                title="收起列表"
                onClick={() => setMultiListOpen(false)}
              >
                <X size={14} />
              </button>
            </div>
          </div>
          {selectedEntries.length === 0 ? (
            <p className="multi-panel-empty">点击 3D 结构或通过「三语检索」搜索，选中的结构将自动加入此列表。</p>
          ) : (
            <div className="multi-panel-list">
              {selectedEntries.map(item => (
                <div className="multi-panel-row" key={item.id}>
                  <button
                    type="button"
                    className="multi-panel-pick"
                    title="定位并高亮该结构"
                    onClick={() => {
                      const p = parts.get(item.id);
                      const sp = supById.get(item.id);
                      if (p) {
                        const pc = conceptsById.get(p.conceptId);
                        setChosen(pc ? {...pc, elements: state.selected} : {id: p.conceptId, name: p.name, elements: state.selected});
                      } else if (sp) {
                        setChosen({id: sp.id, name: sp.zh, elements: state.selected});
                      }
                      setState(s => ({...s, focusRequest: (s.focusRequest ?? 0) + 1}));
                    }}
                  >
                    <span className="multi-panel-dot" style={{background: item.color}} />
                    <span className="multi-panel-name">{item.zh}</span>
                  </button>
                  <button
                    type="button"
                    className="multi-panel-remove"
                    aria-label={`从多选列表删除 ${item.zh}`}
                    title="移出列表"
                    onClick={() => removeSelectedPart(item.id)}
                  >
                    <X size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>
      )}

      {/* Pin Calibrator Save Popup */}
      {pendingPinPos && (
        <div className="pin-dialog glass">
          <div className="panel-heading">
            <span>新增自定义 3D 解剖地标</span>
            <Button variant="ghost" className="icon-button" onClick={() => setPendingPinPos(null)}>
              <X size={16} />
            </Button>
          </div>
          <div className="pin-coords">
            坐标: X {pendingPinPos[0]} · Y {pendingPinPos[1]} · Z {pendingPinPos[2]}
            {activeClipCount > 0 ? ` · 自动绑定当前 ${activeClipCount} 个剖切面` : ''}
          </div>
          <input
            className="sublist-filter"
            autoFocus
            placeholder="中文名称（如：咽鼓管咽口 / 海氏三角）*"
            value={pinZh}
            onChange={e => setPinZh(e.target.value)}
          />
          <input
            className="sublist-filter"
            placeholder="英文 / 拉丁名（选填）"
            value={pinEn}
            onChange={e => setPinEn(e.target.value)}
          />
          <input
            className="sublist-filter"
            placeholder="位置/边界/临床要点备注（选填）"
            value={pinNote}
            onChange={e => setPinNote(e.target.value)}
          />
          <div className="detail-action-row">
            <Button variant="ghost" className="secondary-action" onClick={() => setPendingPinPos(null)}>
              取消
            </Button>
            <Button className="primary-action" disabled={!pinZh.trim()} onClick={handleSaveCustomPin}>
              <Plus size={14} /> 保存到 3D 场景
            </Button>
          </div>
        </div>
      )}

      {/* Left Panel: Systems & Expandable Structure Tree */}
      <section className={`layers-panel glass ${panel === 'layers' ? 'mobile-open' : ''}`} aria-label="解剖层次">
        <div className="panel-heading">
          <span>解剖系统与结构树</span>
          <Button variant="ghost" className="mobile-only icon-button" onClick={() => setPanel(null)} aria-label="关闭系统面板">
            <X size={18} />
          </Button>
          <Badge variant="secondary" className="desktop-only small-number">
            {activeSystems.length}
          </Badge>
        </div>

        <div className="layer-presets">
          <Button
            variant="ghost"
            onClick={() => setState(s => ({...s, selected: [], isolate: false, regionFocus: null, ghostSystems: [], visible: sex === 'female' ? DEFAULT_VISIBLE_FEMALE : DEFAULT_VISIBLE, reset: s.reset + 1}))}
          >
            全身
          </Button>
          <Button
            variant="ghost"
            onClick={() => setState(s => ({...s, selected: [], isolate: false, regionFocus: null, ghostSystems: [], visible: ['skeletal']}))}
          >
            骨骼
          </Button>
          <Button
            variant="ghost"
            onClick={() =>
              setState(s => ({
                ...s,
                selected: [],
                isolate: false,
                ghostSystems: [],
                regionFocus: null,
                visible: ['skeletal', 'muscular', 'fascia', 'connective'],
              }))
            }
          >
            肌骨
          </Button>
          <Button
            variant="ghost"
            onClick={() =>
              setState(s => ({
                ...s,
                selected: [],
                selectedLandmarkId: null,
                selectedSupplementId: null,
                isolate: false,
                regionFocus: null,
                ghostSystems: [],
                visible: ['skeletal', 'fascia'],
                supplementGroups: [...new Set([...(s.supplementGroups ?? DEFAULT_SUP_GROUPS), 'fascia' as SupplementGroup])],
              }))
            }
          >
            筋膜
          </Button>
          <Button
            variant="ghost"
            onClick={() =>
              setState(s => ({
                ...s,
                selected: [],
                isolate: false,
                ghostSystems: [],
                regionFocus: null,
                visible: ['cardiac', 'arterial', 'venous', 'nervous'],
              }))
            }
          >
            脉管神经
          </Button>
          <Button
            variant="ghost"
            onClick={() =>
              setState(s => ({
                ...s,
                selected: [],
                isolate: false,
                regionFocus: null,
                ghostSystems: [],
                visible: ['cardiac', 'respiratory', 'digestive', 'urinary', 'reproductive', 'endocrine'],
              }))
            }
          >
            内脏
          </Button>
          <Button
            variant="ghost"
            className={state.regionFocus === 'ent_aerodigestive' || state.regionFocus === 'pharynx_larynx' ? 'preset-active' : ''}
            onClick={() =>
              setState(s => ({
                ...s,
                explode: 0,
                selected: [],
                selectedLandmarkId: null,
                selectedSupplementId: null,
                isolate: false,
                regionFocus: 'ent_aerodigestive',
                ghostSystems: [],
                visible: ['sensory', 'skeletal', 'muscular', 'connective', 'respiratory', 'digestive', 'endocrine', 'arterial', 'venous', 'nervous', 'lymphatic'],
                supplementGroups: [
                  ...new Set([
                    ...(s.supplementGroups ?? DEFAULT_SUP_GROUPS),
                    'pharynx' as SupplementGroup,
                    'viscera_gland' as SupplementGroup,
                    'cranial_nerve' as SupplementGroup,
                    'head_artery' as SupplementGroup,
                    'head_vein' as SupplementGroup,
                    'head_muscle' as SupplementGroup,
                    'lymph_nodes' as SupplementGroup,
                  ]),
                ],
                clipping: anchorClipping(s.clipping, [0, 1.445, 0.012], '耳鼻咽喉·气管食管中心', 90),
                focusRequest: (s.focusRequest ?? 0) + 1,
              }))
            }
          >
            耳鼻咽喉·气管食管
          </Button>
          <Button
            variant="ghost"
            className={state.regionFocus === 'eye_orbit' ? 'preset-active' : ''}
            onClick={() =>
              setState(s => ({
                ...s,
                explode: 0,
                selected: [],
                selectedLandmarkId: null,
                selectedSupplementId: null,
                isolate: false,
                regionFocus: 'eye_orbit',
                ghostSystems: [],
                visible: ['sensory', 'muscular', 'connective', 'fascia', 'nervous', 'arterial', 'venous'],
                supplementGroups: [...new Set([...(s.supplementGroups ?? DEFAULT_SUP_GROUPS), 'eye_orbit' as SupplementGroup, 'cranial_nerve' as SupplementGroup, 'head_artery' as SupplementGroup, 'head_vein' as SupplementGroup, 'fascia' as SupplementGroup])],
                clipping: anchorClipping(s.clipping, [0, 1.596, 0.045], '眼眶与眼球中心', 90),
                focusRequest: (s.focusRequest ?? 0) + 1,
              }))
            }
          >
            眼部
          </Button>
          {detailedRegistry && detailedRegistry.organs.length > 0 && (
            <Button
              variant="ghost"
              className={`detailed-catalog-trigger ${detailedCatalogOpen || activeDetailed ? 'preset-active' : ''}`}
              onClick={() => setDetailedCatalogOpen(true)}
            >
              <Sparkles size={13} />
              <span>精细器官库</span>
              <span className="detailed-catalog-trigger-badge">{detailedRegistry.organs.length}</span>
            </Button>
          )}
        </div>

        <div className="system-list">
          {activeSystems.map(s => {
            const isVis = state.visible.includes(s.id);
            const isGhost = (state.ghostSystems ?? []).includes(s.id);
            const isExp = expandedSystem === s.id;
            return (
              <div key={s.id} className="system-group">
                <div className={`system-row ${isVis ? 'enabled' : ''}`}>
                  <Button
                    variant="ghost"
                    className="system-expand"
                    aria-label={`展开${s.name}结构列表`}
                    onClick={() => {
                      setExpandedSystem(isExp ? null : s.id);
                      setSystemFilter('');
                    }}
                  >
                    {isExp ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                  </Button>
                  <Button
                    variant="ghost"
                    className="system-name"
                    onClick={() => {
                      setExpandedSystem(isExp ? null : s.id);
                      setSystemFilter('');
                    }}
                  >
                    <span className="system-dot" style={{background: s.color}} />
                    {s.name}
                    <span className="system-count">{counts[s.id]}</span>
                  </Button>
                  <Button
                    variant="ghost"
                    className={`ghost-toggle ${isGhost ? 'active' : ''}`}
                    title={isGhost ? `恢复${s.name}实心显示` : `将${s.name}设为幽灵透视`}
                    onClick={() => toggleGhostSystem(s.id)}
                  >
                    <Eye size={13} />
                  </Button>
                  <Switch checked={isVis} onCheckedChange={() => toggle(s.id)} aria-label={`显示${s.name}`} />
                </div>

                {isExp && (
                  <div className="system-sublist">
                    <input
                      className="sublist-filter"
                      placeholder={`筛选${s.name}（中/英/拉）…`}
                      value={systemFilter}
                      onChange={e => setSystemFilter(e.target.value)}
                    />
                    <div className="sublist-items">
                      {expandedSystemParts.map(p => {
                        const meta = getPartMeta(p, kb);
                        const isPeeled = hiddenSet.has(p.id);
                        return (
                          <button
                            key={p.id}
                            className={`sublist-item ${state.selected.includes(p.id) ? 'selected' : ''} ${isPeeled ? 'peeled' : ''}`}
                            onClick={() => (state.multiSelect ? addToSelection([p.id], true) : choosePart(p.id, true))}
                          >
                            <span className="sublist-zh">{meta.zh}</span>
                            {meta.en && <span className="sublist-en">{meta.en}</span>}
                          </button>
                        );
                      })}
                      {expandedSystemSupplements.map(sp => {
                        const isPeeled = hiddenSet.has(sp.id);
                        return (
                          <button
                            key={sp.id}
                            className={`sublist-item ${state.selectedSupplementId === sp.id || state.selected.includes(sp.id) ? 'selected' : ''} ${isPeeled ? 'peeled' : ''}`}
                            onClick={() => (state.multiSelect ? addToSelection([sp.id], true) : chooseSupplement(sp))}
                          >
                            <span className="sublist-zh">{sp.zh}</span>
                            {sp.en && <span className="sublist-en">{sp.en}</span>}
                          </button>
                        );
                      })}
                      {expandedSystemParts.length === 0 && expandedSystemSupplements.length === 0 && (
                        <div className="sublist-empty">无匹配结构</div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <div className="panel-foot">
          <span>显示 {visibleCount.toLocaleString()} 个结构</span>
          <Button
            variant="ghost"
            onClick={() => setState(s => ({...s, visible: [], selected: [], isolate: false, ghostSystems: []}))}
          >
            全部隐藏
          </Button>
        </div>
      </section>

      {/* Landmarks & Z-Anatomy Supplemental Entities Panel */}
      {panel === 'landmarks' && (
        <section className="landmarks-panel glass" aria-label="解剖地标与补充实体">
          <div className="panel-heading">
            <span>隐窝 / 孔裂 / 骨性标志 & 补充实体</span>
            <Button variant="ghost" className="icon-button" onClick={() => setPanel(null)}>
              <X size={18} />
            </Button>
          </div>

          {/* Supplemental Z-Anatomy Entity Packs */}
          <div className="sup-section">
            <div className="sup-section-title">Z-Anatomy 缺失实体补充包（{landmarksData?.supplements.length ?? 231} 个 3D 实体）</div>
            <div className="sup-toggles">
              {ALL_SUP_GROUPS.map(g => {
                const on = (state.supplementGroups ?? DEFAULT_SUP_GROUPS).includes(g);
                const meta = SUPPLEMENT_GROUP_META[g];
                const cnt = landmarksData?.supplements.filter(s => s.group === g).length ?? 0;
                return (
                  <div key={g} className="sup-row">
                    <span className="system-dot" style={{background: meta.color}} />
                    <span className="sup-label">
                      {meta.label} <small>({cnt})</small>
                    </span>
                    <Switch checked={on} onCheckedChange={() => toggleSupGroup(g)} />
                  </div>
                );
              })}
            </div>
          </div>

          {/* 3D Pin Display Toggle & Pin Calibrator */}
          <div className="lm-toolbar">
            <label className="lm-pin-switch">
              <span>在 3D 中显示地标钉标</span>
              <Switch
                checked={!!state.showLandmarks}
                onCheckedChange={checked => setState(s => ({...s, showLandmarks: checked}))}
              />
            </label>
            <div className="lm-calibrator-row">
              <Button
                variant="ghost"
                className={`rel-btn ${state.pinMode ? 'active' : ''}`}
                onClick={() => {
                  setPanel(null);
                  setState(s => ({...s, pinMode: !s.pinMode, peelMode: false, multiSelect: false, showLandmarks: true}));
                }}
              >
                <Plus size={13} /> 3D 标点校准模式
              </Button>
              {customLandmarks.length > 0 && (
                <Button variant="ghost" className="rel-btn" onClick={exportCustomPins} title="导出自定义地标 JSON">
                  <Download size={13} /> 导出 ({customLandmarks.length})
                </Button>
              )}
            </div>
          </div>

          {/* Category filter chips */}
          <div className="lm-chips">
            {([
              ['curated', '临床精选'],
              ['recess', '隐窝腔隙'],
              ['foramen', '孔裂管道'],
              ['triangle', '三角标志'],
              ['bony', '骨性标志'],
              ['all', `全部(${allLandmarks.length})`],
            ] as const).map(([key, label]) => (
              <button
                key={key}
                className={`lm-chip ${(state.landmarkFilter ?? 'curated') === key ? 'active' : ''}`}
                onClick={() => setState(s => ({...s, landmarkFilter: key, showLandmarks: true}))}
              >
                {label}
              </button>
            ))}
          </div>

          <input
            className="sublist-filter"
            placeholder="筛选地标：如 咽隐窝、梨状隐窝、破裂孔、foramen…"
            value={lmSearch}
            onChange={e => setLmSearch(e.target.value)}
          />

          <div className="lm-list">
            {filteredLandmarksList.map(lm => {
              const cat = LANDMARK_CATEGORY_META[lm.category];
              return (
                <button
                  key={lm.id}
                  className={`lm-item ${state.selectedLandmarkId === lm.id ? 'selected' : ''}`}
                  onClick={() => chooseLandmark(lm)}
                >
                  <span className="lm-dot" style={{background: cat.color}} />
                  <div className="lm-item-body">
                    <span className="lm-item-zh">
                      {lm.zh}
                      {lm.recommendedClip && <span className="clip-badge">自动剖切</span>}
                    </span>
                    <span className="lm-item-en">
                      {lm.en}
                      {lm.ta2 ? ` · ${lm.ta2}` : ''}
                    </span>
                  </div>
                </button>
              );
            })}
            {filteredLandmarksList.length === 0 && <div className="sublist-empty">无匹配解剖地标</div>}
          </div>
        </section>
      )}

      {/* Real-time Joint Motion & Muscle Contraction/Relaxation Lab Panel */}
      {panel === 'motion' && state.motion?.active && (() => {
        const mState = state.motion;
        const preset = getMotionPreset(mState.motionId);
        const angle = mState.angleDeg;
        const angleLabel =
          angle < -1 && preset.negativeLabel
            ? `${preset.negativeLabel} ${Math.abs(Math.round(angle))}°`
            : `${preset.positiveLabel} ${Math.round(Math.max(0, angle))}°`;
        const liveRows = preset.muscles.map(spec => {
          const strain = computeMuscleStrain(spec, angle, preset);
          const st = classifyMuscleState(strain);
          return {spec, strain, st};
        });
        const contracting = liveRows.filter(r => r.st.kind === 'contract').sort((a, b) => a.strain - b.strain);
        const stretching = liveRows.filter(r => r.st.kind === 'stretch').sort((a, b) => b.strain - a.strain);
        const neutral = liveRows.filter(r => r.st.kind === 'neutral');
        const renderMuscleRow = (r: (typeof liveRows)[number]) => {
          const isFocused = mState.focusedMuscleId === r.spec.id;
          const pctWidth = Math.min(100, (Math.abs(r.strain) / 30) * 100);
          return (
            <button
              key={r.spec.id}
              type="button"
              className={`motion-muscle-card ${isFocused ? 'focused' : ''}`}
              onClick={() =>
                setState(s => ({
                  ...s,
                  motion: {
                    ...(s.motion ?? DEFAULT_MOTION_STATE),
                    focusedMuscleId: s.motion?.focusedMuscleId === r.spec.id ? null : r.spec.id,
                  },
                }))
              }
            >
              <div className="motion-muscle-top">
                <span className="motion-muscle-name">{r.spec.name}</span>
                <span className={`motion-strain-badge ${r.st.kind}`}>
                  {r.strain > 0 ? '+' : ''}
                  {r.strain.toFixed(1)}% · {r.st.label}
                </span>
              </div>
              <div className="motion-bar-track">
                <div className={`motion-bar-fill ${r.st.kind}`} style={{width: `${Math.max(6, pctWidth)}%`}} />
              </div>
              <div className="motion-muscle-note">{r.spec.note}</div>
            </button>
          );
        };
        return (
          <section className="motion-panel glass" aria-label="关节运动与肌肉舒缩仿真">
            <div className="panel-heading">
              <span>关节运动 · 肌肉舒缩仿真</span>
              <Button variant="ghost" className="icon-button" onClick={toggleMotionLab} aria-label="退出关节运动模式">
                <X size={18} />
              </Button>
            </div>

            <div className="motion-body">
              <div className="motion-presets">
                {JOINT_MOTIONS.map(jm => (
                  <button
                    key={jm.id}
                    type="button"
                    className={`motion-chip ${jm.id === preset.id ? 'active' : ''}`}
                    onClick={() => selectJointMotion(jm.id)}
                  >
                    {jm.shortTitle}
                  </button>
                ))}
              </div>

              <div className="motion-stage-card">
                <div className="motion-stage-head">
                  <span className="motion-stage-title">{preset.title}</span>
                  <span className="motion-angle-readout">
                    <small>{angle < -1 && preset.negativeLabel ? preset.negativeLabel : preset.positiveLabel}</small>
                    {Math.abs(Math.round(angle))}°
                  </span>
                </div>
                <div className="motion-stage-sub">{preset.subtitle}（{angleLabel}）</div>

                <div className="motion-slider-row">
                  <span className="motion-bound">{preset.minDeg}°</span>
                  <input
                    type="range"
                    min={preset.minDeg}
                    max={preset.maxDeg}
                    step={0.5}
                    value={angle}
                    onChange={e =>
                      setState(s => ({
                        ...s,
                        motion: {
                          ...(s.motion ?? DEFAULT_MOTION_STATE),
                          playing: false,
                          angleDeg: Number(e.target.value),
                        },
                      }))
                    }
                  />
                  <span className="motion-bound">{preset.maxDeg}°</span>
                </div>

                <div className="motion-controls">
                  <button
                    type="button"
                    className="motion-play-btn"
                    onClick={() =>
                      setState(s => ({
                        ...s,
                        motion: {...(s.motion ?? DEFAULT_MOTION_STATE), playing: !s.motion?.playing},
                      }))
                    }
                  >
                    {mState.playing ? <Pause size={14} /> : <Play size={14} />}
                    <span>{mState.playing ? '暂停动画' : '循环播放'}</span>
                  </button>
                  {[0.5, 1, 1.5].map(sp => (
                    <button
                      key={sp}
                      type="button"
                      className={`motion-mini-btn ${mState.speed === sp ? 'active' : ''}`}
                      onClick={() =>
                        setState(s => ({
                          ...s,
                          motion: {...(s.motion ?? DEFAULT_MOTION_STATE), speed: sp},
                        }))
                      }
                    >
                      {sp}x
                    </button>
                  ))}
                  <button
                    type="button"
                    className="motion-mini-btn"
                    title="复位至 0° 解剖位"
                    onClick={() =>
                      setState(s => ({
                        ...s,
                        motion: {...(s.motion ?? DEFAULT_MOTION_STATE), playing: false, angleDeg: 0},
                      }))
                    }
                  >
                    0°
                  </button>
                </div>
              </div>

              <div className="motion-toggles">
                <label className="motion-toggle-item">
                  <span>收缩/舒张热力着色</span>
                  <Switch
                    checked={mState.heatmap}
                    onCheckedChange={checked =>
                      setState(s => ({...s, motion: {...(s.motion ?? DEFAULT_MOTION_STATE), heatmap: checked}}))
                    }
                  />
                </label>
                <label className="motion-toggle-item">
                  <span>全身骨骼参照</span>
                  <Switch
                    checked={mState.showBodyGhost}
                    onCheckedChange={checked =>
                      setState(s => ({...s, motion: {...(s.motion ?? DEFAULT_MOTION_STATE), showBodyGhost: checked}}))
                    }
                  />
                </label>
              </div>

              <div className="motion-legend">
                <span className="motion-legend-dot"><i className="contract" /> 向心收缩（缩短隆起）</span>
                <span className="motion-legend-dot"><i className="neutral" /> 静息</span>
                <span className="motion-legend-dot"><i className="stretch" /> 舒张拉伸（拉长变细）</span>
              </div>

              {contracting.length > 0 && (
                <div className="motion-muscle-section">
                  <div className="motion-sec-title">
                    <span>正在收缩 · 原动 / 协同肌 ({contracting.length})</span>
                    {mState.focusedMuscleId && (
                      <button
                        type="button"
                        className="motion-mini-btn"
                        onClick={() =>
                          setState(s => ({...s, motion: {...(s.motion ?? DEFAULT_MOTION_STATE), focusedMuscleId: null}}))
                        }
                      >
                        取消聚焦
                      </button>
                    )}
                  </div>
                  {contracting.map(renderMuscleRow)}
                </div>
              )}

              {stretching.length > 0 && (
                <div className="motion-muscle-section">
                  <div className="motion-sec-title">
                    <span>正在舒张拉伸 · 拮抗肌 ({stretching.length})</span>
                  </div>
                  {stretching.map(renderMuscleRow)}
                </div>
              )}

              {neutral.length > 0 && (
                <div className="motion-muscle-section">
                  <div className="motion-sec-title">
                    <span>静息态肌肉 ({neutral.length})</span>
                  </div>
                  {neutral.map(renderMuscleRow)}
                </div>
              )}
            </div>
          </section>
        );
      })()}

      {/* Real-time 3-Axis Clipping Panel (Target-Anchored or Global) */}
      {panel === 'clip' && (() => {
        const clip = state.clipping ?? DEFAULT_CLIPPING;
        const hasOrigin = !!clip.origin;
        const spanMm = clip.spanMm ?? 120;
        const currentTargetAnchor = chosenLandmark
          ? {origin: chosenLandmark.pos, label: chosenLandmark.zh, spanMm: 120}
          : chosenSupplement
            ? {origin: chosenSupplement.center, label: chosenSupplement.zh, spanMm: 160}
            : state.selected.length > 0
              ? (() => {
                  const a = computePartAnchor(state.selected);
                  return a ? {origin: a.origin, label: chosenDisplayZh || '当前选中结构', spanMm: a.spanMm} : null;
                })()
              : null;
        return (
          <section className="clip-panel glass" aria-label="实时三维解剖剖切">
            <div className="panel-heading">
              <span>三维实时剖切</span>
              <Button variant="ghost" className="icon-button" onClick={() => setPanel(null)} aria-label="关闭剖切面板">
                <X size={18} />
              </Button>
            </div>

            <div className={`clip-origin-bar ${hasOrigin ? 'anchored' : ''}`}>
              <div className="clip-origin-info">
                <Crosshair size={13} />
                <span>
                  {hasOrigin ? (
                    <>
                      轴心：<strong>{clip.originLabel || '当前定位点'}</strong> (0 mm)
                    </>
                  ) : (
                    <>轴心：<strong>全身坐标</strong> (0%–100%)</>
                  )}
                </span>
              </div>
              {hasOrigin ? (
                <Button
                  variant="ghost"
                  className="clip-origin-btn"
                  onClick={() => setState(s => ({...s, clipping: {...(s.clipping ?? DEFAULT_CLIPPING), origin: null, originLabel: ''}}))}
                >
                  切全身
                </Button>
              ) : (
                currentTargetAnchor && (
                  <Button
                    variant="ghost"
                    className="clip-origin-btn"
                    onClick={() =>
                      setState(s => ({
                        ...s,
                        clipping: anchorClipping(s.clipping, currentTargetAnchor.origin, currentTargetAnchor.label, currentTargetAnchor.spanMm),
                      }))
                    }
                  >
                    锁定目标
                  </Button>
                )
              )}
            </div>

            <p className="clip-hint">
              {hasOrigin
                ? '以当前观测部位定位点为 0 mm 坐标轴中心（步长 0.5 mm 精细扫面）；切开后可直接点击内部结构。'
                : '选中任意结构或地标后，剖切轴心会自动锁定至该部位定位点。'}
            </p>

            <div className="clip-axes">
              {CLIP_AXES.map(({key, label, sub}) => {
                const axis = clip[key];
                const offMm = axis.offsetMm ?? 0;
                return (
                  <div key={key} className={`clip-axis ${axis.enabled ? 'enabled' : ''}`}>
                    <div className="clip-axis-head">
                      <div>
                        <strong>{label}</strong>
                        <span>{sub}</span>
                      </div>
                      <div className="clip-axis-controls">
                        {hasOrigin && axis.enabled && Math.abs(offMm) >= 0.5 && (
                          <Button
                            variant="ghost"
                            className="clip-flip"
                            title="归零：切面直接穿过定位点中心 (0 mm)"
                            onClick={() => updateClip(key, {offsetMm: 0})}
                          >
                            0mm
                          </Button>
                        )}
                        <Button
                          variant="ghost"
                          className="clip-flip"
                          disabled={!axis.enabled}
                          title="翻转剖切保留侧"
                          onClick={() => updateClip(key, {flip: !axis.flip})}
                        >
                          <ArrowLeftRight size={13} /> 翻转
                        </Button>
                        <Switch
                          checked={axis.enabled}
                          onCheckedChange={checked => updateClip(key, {enabled: checked})}
                          aria-label={`启用${label}剖切`}
                        />
                      </div>
                    </div>
                    {axis.enabled && (
                      <div className="clip-slider-row">
                        {hasOrigin ? (
                          <>
                            <Slider
                              min={-spanMm}
                              max={spanMm}
                              step={0.5}
                              value={[Math.max(-spanMm, Math.min(spanMm, offMm))]}
                              onValueChange={v => updateClip(key, {offsetMm: Array.isArray(v) ? v[0] : v})}
                            />
                            <span className="small-number clip-readout">
                              {offMm > 0 ? `+${offMm.toFixed(1)}` : offMm.toFixed(1)}mm
                            </span>
                          </>
                        ) : (
                          <>
                            <Slider
                              min={0}
                              max={100}
                              step={0.5}
                              value={[axis.pos * 100]}
                              onValueChange={v => updateClip(key, {pos: (Array.isArray(v) ? v[0] : v) / 100})}
                            />
                            <span className="small-number clip-readout">{Math.round(axis.pos * 100)}%</span>
                          </>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="clip-slab-box">
              <div className="clip-axis-head">
                <div>
                  <strong>清晰断面（剔除空心内壁杂乱交错）</strong>
                  <span>保留 3mm 断面彩边轮廓，隐藏深处空心壳体内壁</span>
                </div>
                <Switch
                  checked={clip.cleanCut !== false}
                  onCheckedChange={checked =>
                    setState(s => ({...s, clipping: {...(s.clipping ?? DEFAULT_CLIPPING), cleanCut: checked}}))
                  }
                  aria-label="清晰断面模式"
                />
              </div>
            </div>

            <div className={`clip-slab-box ${clip.slabMode ? 'enabled' : ''}`}>
              <div className="clip-axis-head">
                <div>
                  <strong>薄层断层切片（CT / MRI 模式）</strong>
                  <span>仅保留切面后方薄层，彻底消除深层器官重叠干扰</span>
                </div>
                <Switch
                  checked={!!clip.slabMode}
                  onCheckedChange={checked =>
                    setState(s => ({...s, clipping: {...(s.clipping ?? DEFAULT_CLIPPING), slabMode: checked}}))
                  }
                  aria-label="启用薄层断层切片模式"
                />
              </div>
              {clip.slabMode && (
                <div className="clip-slider-row">
                  <Slider
                    min={6}
                    max={80}
                    step={2}
                    value={[clip.slabMm ?? 24]}
                    onValueChange={v =>
                      setState(s => ({
                        ...s,
                        clipping: {...(s.clipping ?? DEFAULT_CLIPPING), slabMm: Array.isArray(v) ? v[0] : v},
                      }))
                    }
                  />
                  <span className="small-number clip-readout">厚 {clip.slabMm ?? 24}mm</span>
                </div>
              )}
            </div>

            <div className="panel-foot">
              <span>已激活 {activeClipCount} 个剖切面</span>
              <Button
                variant="ghost"
                onClick={() =>
                  setState(s => ({
                    ...s,
                    clipping: hasOrigin
                      ? anchorClipping(DEFAULT_CLIPPING, clip.origin ?? null, clip.originLabel ?? '', spanMm)
                      : DEFAULT_CLIPPING,
                  }))
                }
              >
                关闭全部剖面
              </Button>
            </div>
          </section>
        );
      })()}

      {/* Unified 3-Layer Trilingual Search Panel */}
      {panel === 'search' && (
        <section className="search-panel glass" aria-label="三语查找解剖结构与地标">
          <div className="panel-heading">
            <span className="search-heading-wrap">
              <span>全量三语检索（实体网格 + 隐窝地标 + 补充神经/韧带）</span>
              {state.multiSelect && <span className="multi-search-badge">多选模式 · 选中自动加入列表</span>}
            </span>
            <Button variant="ghost" className="icon-button" onClick={() => setPanel(null)} aria-label="关闭搜索">
              <X size={18} />
            </Button>
          </div>
          <Combobox<UnifiedSearchItem>
            items={unifiedResults}
            value={null}
            onValueChange={value => {
              if (!value) return;
              if (value.kind === 'landmark') chooseLandmark(value.landmark);
              else if (value.kind === 'supplement') {
                if (state.multiSelect) addToSelection([value.supplement.id], true);
                else chooseSupplement(value.supplement);
              } else {
                if (state.multiSelect) addToSelection(value.concept.elements, true);
                else choose(value.concept, true);
              }
            }}
            inputValue={query}
            onInputValueChange={setQuery}
            itemToStringLabel={item =>
              item.kind === 'landmark'
                ? item.landmark.zh
                : item.kind === 'supplement'
                  ? item.supplement.zh
                  : getConceptZh(item.concept, kb)
            }
            filter={null}
            open
            onOpenChange={open => {
              if (!open) setPanel(null);
            }}
          >
            <ComboboxInput
              placeholder="搜 声带、会厌、环甲膜、方形膜、咽隐窝、梨状隐窝、海氏三角、面神经…"
              aria-label="三语搜索解剖结构与地标"
              showTrigger={false}
            />
            <ComboboxContent className="anatomy-search-results">
              <ComboboxEmpty>没有找到匹配的结构或地标。可在「地标与补充 → 3D 标点校准模式」中自行新增。</ComboboxEmpty>
              <ComboboxList>
                {(item: UnifiedSearchItem) => {
                  if (item.kind === 'landmark') {
                    const lm = item.landmark;
                    const cat = LANDMARK_CATEGORY_META[lm.category];
                    return (
                      <ComboboxItem key={item.id} value={item} className="trilingual-result-item">
                        <div className="search-result-main">
                          <span className="search-result-name">
                            <span className="lm-dot" style={{background: cat.color}} />
                            {lm.zh}
                            {lm.recommendedClip && <span className="clip-badge">自动剖切</span>}
                          </span>
                          <span className="search-result-sub">
                            {lm.en}
                            {lm.la ? ` · ${lm.la}` : ''}
                          </span>
                        </div>
                        <span className="small-number">{cat.label}</span>
                      </ComboboxItem>
                    );
                  }
                  if (item.kind === 'supplement') {
                    const sp = item.supplement;
                    return (
                      <ComboboxItem key={item.id} value={item} className="trilingual-result-item">
                        <div className="search-result-main">
                          <span className="search-result-name">
                            <span className="lm-dot" style={{background: sp.color}} />
                            {sp.zh}
                            <span className="sup-badge">补充实体</span>
                          </span>
                          <span className="search-result-sub">
                            {sp.en}
                            {sp.la ? ` · ${sp.la}` : ''}
                          </span>
                        </div>
                        <span className="small-number">{sp.ta2}</span>
                      </ComboboxItem>
                    );
                  }
                  const c = item.concept;
                  const meta = getConceptMeta(c.id, kb);
                  const zh = getConceptZh(c, kb);
                  return (
                    <ComboboxItem key={item.id} value={item} className="trilingual-result-item">
                      <div className="search-result-main">
                        <span className="search-result-name">
                          {zh}
                          {meta?.med && <span className="clinical-dot" title="含临床资料" />}
                        </span>
                        {(meta?.en || meta?.la) && (
                          <span className="search-result-sub">
                            {meta.en}
                            {meta.la ? ` · ${meta.la}` : ''}
                          </span>
                        )}
                      </div>
                      <span className="small-number">{meta?.ta2 ?? `${c.elements.length} 结构`}</span>
                    </ComboboxItem>
                  );
                }}
              </ComboboxList>
            </ComboboxContent>
          </Combobox>
          <p className="search-note">
            {query
              ? '同时检索 2,265 个实体网格（含 Z-Anatomy 补充包）与 799+ 个隐窝/孔裂/骨性标志。'
              : '可直接点击「咽隐窝」体验自动矢状剖切 + 3D 鼻咽定位，或点击正中神经、前交叉韧带查看补充实体。'}
          </p>
        </section>
      )}

      {/* Right Floating View Controls */}
      <nav className="view-controls glass" aria-label="视角控制">
        {(['three-quarter', 'front', 'side', 'back'] as View[]).map((v, i) => (
          <Button
            variant="ghost"
            key={v}
            className={state.view === v ? 'active' : ''}
            aria-pressed={state.view === v}
            disabled={state.explode > 0.8 && v !== 'front'}
            onClick={() => setState(s => ({...s, view: v, reset: s.reset + 1, rotate: false}))}
            title={['三分之四视角', '正面视角', '侧面视角', '背面视角'][i]}
            aria-label={['三分之四视角', '正面视角', '侧面视角', '背面视角'][i]}
          >
            <span>{['¾', '前', '侧', '后'][i]}</span>
          </Button>
        ))}
        <i />
        <Button
          variant="ghost"
          className={state.panMode || state.explode >= 0.8 ? 'active' : ''}
          aria-pressed={!!state.panMode || state.explode >= 0.8}
          disabled={state.explode >= 0.8}
          onClick={() => setState(s => ({...s, panMode: !s.panMode, rotate: false}))}
          title={
            state.explode >= 0.8
              ? '展开总览模式固定为平移拖动'
              : state.panMode
                ? '当前为平移拖动，点击切换回旋转 (快捷键 M)'
                : '当前为旋转视角，点击切换为平移拖动 (快捷键 M)'
          }
          aria-label={state.panMode || state.explode >= 0.8 ? '切换为旋转视角' : '切换为平移拖动'}
        >
          {state.panMode || state.explode >= 0.8 ? <Hand size={17} /> : <Rotate3d size={17} />}
        </Button>
        <i />
        <Button
          variant="ghost"
          disabled={state.explode >= 0.4}
          aria-label={state.rotate ? '暂停旋转' : '旋转人体'}
          title="自动旋转"
          className={state.rotate ? 'active' : ''}
          onClick={() => setState(s => ({...s, rotate: !s.rotate}))}
        >
          {state.rotate ? <Pause size={17} /> : <RotateCw size={18} />}
        </Button>
        <Button variant="ghost" aria-label="重置视角和图层" title="重置全部" onClick={reset}>
          <RotateCcw size={17} />
        </Button>
      </nav>

      <div className="scene-caption">
        <span className="caption-line" />
        <span>
          {chosenLandmark
            ? `📍 ${chosenLandmark.zh}`
            : chosenSupplement
              ? `✦ ${chosenSupplement.zh}`
              : state.isolate
                ? chosenDisplayZh || '选定结构'
                : activeClipCount > 0
                  ? `实时剖切视图（${activeClipCount} 切面）`
                  : state.explode > 0.95
                    ? '解剖结构总览'
                    : state.explode > 0.05
                      ? '分离显示的结构'
                      : (state.regionFocus === 'ent_aerodigestive' || state.regionFocus === 'pharynx_larynx') ? '耳鼻咽喉 · 气管食管专题 · 外中内耳 / 鼻腔鼻窦 / 咽喉声带 / 气管主支气管 / 食管全段' : state.regionFocus === 'eye_orbit' ? '眼部精细专题 · 眼球 10 层 / 眼外肌 / 视交叉视束 / 泪器 / 眶尖神经血管' : sex === 'female' ? '成年女性 · 精密三维解剖' : '成年男性 · 精密三维解剖'}
        </span>
        <span className="caption-line" />
      </div>

      {/* Bottom Dock */}
      <div className="bottom-dock glass">
        <Button variant="ghost" className="mobile-only dock-layers" onClick={() => openPanel('layers')} aria-label="打开系统图层">
          <Layers3 size={20} />
          <span>系统</span>
        </Button>
        <div className="explode-control">
          <div className="explode-label">
            <label id="explode-label">展开解剖结构</label>
            <output>
              {Math.round(state.explode * 100)}
              <span>%</span>
            </output>
          </div>
          <Slider
            aria-labelledby="explode-label"
            min={0}
            max={100}
            step={1}
            value={[state.explode * 100]}
            onValueChange={v =>
              setState(s => ({
                ...s,
                explode: (Array.isArray(v) ? v[0] : v) / 100,
                view: (Array.isArray(v) ? v[0] : v) > 80 ? 'front' : s.view,
                rotate: false,
              }))
            }
          />
          <div className="slider-endpoints">
            <span>组合状态</span>
            <span>显示全部结构</span>
          </div>
        </div>
        <Button variant="ghost" className="dock-reset" onClick={reset} aria-label="组合并重置">
          <RotateCcw size={18} />
          <span>重置</span>
        </Button>
      </div>

      <footer className="studio-footer">
        <span>
          快捷键：`/` 检索 · `L` 地标 · `C` 剖切 · `P` 剥离 · `X` 幽灵
        </span>
        <div className="footer-links">
          <a className="feedback-link" href="mailto:senki@dotmail.com" title="发送问题反馈或结构补充建议">
            <Mail size={12} /> 反馈：senki@dotmail.com
          </a>
          {ICP_BEIAN && (
            <a className="feedback-link" href="https://beian.miit.gov.cn/" target="_blank" rel="noreferrer">
              {ICP_BEIAN}
            </a>
          )}
          {MPS_BEIAN && (
            <a className="feedback-link" href={MPS_HREF} target="_blank" rel="noreferrer">
              {MPS_BEIAN}
            </a>
          )}
          <Button
            variant="ghost"
            onClick={() => {
              setDetails(false);
              setPanel(null);
              setAbout(true);
            }}
          >
            来源与致谢 <ArrowUpRight size={12} />
          </Button>
        </div>
      </footer>

      {progress < 100 && !error && (
        <div className={`loading glass ${progress > 0 ? 'loading-compact' : ''}`} role="status">
          <Activity size={18} />
          <div className="loading-body">
            <strong>{progress > 0 ? `正在补全精细结构 · ${progress}%` : '正在加载高精度解剖模型'}</strong>
            <span className="loading-sub">
              {progress > 0
                ? '已可拖动旋转查看，其余组织后台渐进加载中'
                : `${atlas ? '目录就绪，正在拉取骨骼与肌肉分片…' : '正在连接解剖目录…'} (${progress}%)`}
            </span>
            {loadStatus && <span className="loading-status">{loadStatus}</span>}
            <div className="loading-track">
              <i style={{width: `${Math.max(progress, atlas ? 6 : 2)}%`}} />
            </div>
            {loadElapsed >= 8 && (
              <div className="loading-tip">
                <span>
                  {isInAppBrowser
                    ? '检测到正在内置浏览器中打开，若加载较慢，请点右上角「…」选择系统浏览器（Safari / Chrome）打开。'
                    : '首次加载高精度三维模型受网速影响约需 10–30 秒，加载完成后将自动离线缓存秒开。'}
                </span>
                <div className="loading-retry-row">
                  <button
                    type="button"
                    className="loading-retry-btn"
                    onClick={() => setRetrySeed(s => s + 1)}
                  >
                    <RotateCw size={12} /> 重试加载
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {error && (
        <div className="loading glass error" role="alert">
          <p>{error}</p>
          {isInAppBrowser && (
            <span className="loading-sub">
              提示：抖音/微信内置浏览器偶尔限流，建议点右上角「…」选择在系统浏览器打开。
            </span>
          )}
          <div className="loading-retry-row">
            <Button variant="ghost" onClick={() => setRetrySeed(s => s + 1)}>
              重新加载模型
            </Button>
            <Button variant="ghost" onClick={() => location.reload()}>
              刷新页面
            </Button>
          </div>
        </div>
      )}

      {/* Right Medical Inspector Sheet (Supports Entity Concepts, 3D Landmarks/Recesses, AND Supplemental Meshes!) */}
      <Sheet open={details && inspectorHasContent} modal={false} disablePointerDismissal onOpenChange={setDetails}>
        <SheetContent
          initialFocus={detailTitle}
          className={`detail-sheet glass ${state.isolate ? 'is-isolated' : ''}`}
          showCloseButton={true}
        >
          {/* CASE 1: 3D LANDMARK / RECESS / FORAMEN / BONY MARKING */}
          {chosenLandmark && (
            <>
              <div className="detail-header">
                <div className="detail-accent" style={{background: LANDMARK_CATEGORY_META[chosenLandmark.category].color}} />
                <div className="eyebrow">
                  {LANDMARK_CATEGORY_META[chosenLandmark.category].label} · 3D 空间地标
                </div>
                <SheetTitle ref={detailTitle} tabIndex={-1} className="structure-title">
                  {chosenLandmark.zh}
                </SheetTitle>
                {chosenLandmark.en && chosenLandmark.en !== chosenLandmark.zh && (
                  <div className="trilingual-en">{chosenLandmark.en}</div>
                )}
                {chosenLandmark.la && <div className="trilingual-la">{chosenLandmark.la}</div>}
                <div className="id-badges">
                  {chosenLandmark.ta2 && <Badge variant="secondary">{chosenLandmark.ta2}</Badge>}
                  <Badge variant="outline">
                    ({chosenLandmark.pos[0].toFixed(3)}, {chosenLandmark.pos[1].toFixed(3)}, {chosenLandmark.pos[2].toFixed(3)})
                  </Badge>
                </div>
              </div>

              <div className="detail-scroll" key={chosenLandmark.id}>
                {autoClippedNotice && (
                  <div className="autoclip-notice">
                    <span>已自动开启剖切视图以暴露该深部隐窝/腔隙，并高亮毗邻实体结构。</span>
                    <Button
                      variant="ghost"
                      className="peel-btn"
                      onClick={() => {
                        setAutoClippedNotice(false);
                        setState(s => ({...s, clipping: {...DEFAULT_CLIPPING, origin: s.clipping?.origin ?? null, originLabel: s.clipping?.originLabel ?? '', spanMm: s.clipping?.spanMm ?? 120}}));
                      }}
                    >
                      还原剖切
                    </Button>
                  </div>
                )}

                {chosenLandmark.med ? (
                  <div className="clinical-card">
                    <div className="clinical-row">
                      <span className="clinical-label">解剖位置</span>
                      <p>{chosenLandmark.med.location}</p>
                    </div>
                    <div className="clinical-row">
                      <span className="clinical-label">边界构成</span>
                      <p>{chosenLandmark.med.boundaries}</p>
                    </div>
                    <div className="clinical-row">
                      <span className="clinical-label">重要毗邻</span>
                      <p>{chosenLandmark.med.relations}</p>
                    </div>
                    <div className="clinical-row clinical-highlight">
                      <span className="clinical-label">临床意义</span>
                      <p>{chosenLandmark.med.clinical}</p>
                    </div>
                  </div>
                ) : (
                  <SheetDescription className="structure-description">
                    源自 Z-Anatomy 解剖学 3D 标注点库（已配准至 BodyParts3D 空间坐标）。可配合剖切平面（快捷键 C）与幽灵透视（快捷键 X）观察周围骨面或软组织关系。
                  </SheetDescription>
                )}
              </div>

              <div className="detail-actions">
                <div className="detail-action-row">
                  <Button
                    className="primary-action"
                    onClick={() => setState(s => ({...s, focusRequest: (s.focusRequest ?? 0) + 1}))}
                  >
                    <Crosshair size={15} /> 重新聚焦地标
                  </Button>
                  <Button
                    variant="ghost"
                    className={`secondary-action ${state.xrayOthers ? 'active-chip' : ''}`}
                    onClick={() => setState(s => ({...s, xrayOthers: !s.xrayOthers}))}
                  >
                    <Eye size={14} /> {state.xrayOthers ? '取消幽灵' : '幽灵周围'}
                  </Button>
                </div>
                <div className="detail-action-row">
                  {chosenLandmark.category === 'custom' && (
                    <Button
                      variant="ghost"
                      className="secondary-action"
                      onClick={() => deleteCustomPin(chosenLandmark.id)}
                    >
                      <Trash2 size={14} /> 删除此自定义标点
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    className="secondary-action"
                    onClick={() => {
                      setChosenLandmark(null);
                      setAutoClippedNotice(false);
                      setDetails(false);
                      setState(s => ({...s, selectedLandmarkId: null, relatedContext: []}));
                    }}
                  >
                    关闭地标
                  </Button>
                </div>
              </div>
            </>
          )}

          {/* CASE 2: Z-ANATOMY SUPPLEMENTAL ENTITY MESH */}
          {chosenSupplement && !chosenLandmark && (
            <>
              <div className="detail-header">
                <div className="detail-accent" style={{background: chosenSupplement.color}} />
                <div className="eyebrow">
                  {SUPPLEMENT_GROUP_META[chosenSupplement.group].label} · Z-Anatomy 补充实体
                </div>
                <SheetTitle ref={detailTitle} tabIndex={-1} className="structure-title">
                  {chosenSupplement.zh}
                </SheetTitle>
                <div className="trilingual-en">{chosenSupplement.en}</div>
                {chosenSupplement.la && <div className="trilingual-la">{chosenSupplement.la}</div>}
                <div className="id-badges">
                  {chosenSupplement.ta2 && <Badge variant="secondary">{chosenSupplement.ta2}</Badge>}
                  <Badge variant="outline">Z-Anatomy 补充网格</Badge>
                </div>
              </div>

              <div className="detail-scroll" key={chosenSupplement.id}>
                {relationCard}
                <SheetDescription className="structure-description">{chosenSupplement.description}</SheetDescription>
                <span className="context-note">
                  该结构在 BodyParts3D 4.0 中缺失，已通过 Z-Anatomy / 临床解剖坐标配准并无缝补齐至当前 3D 场景。
                </span>
              </div>

              <div className="detail-actions">
                <div className="detail-action-row">
                  <Button
                    className="primary-action"
                    onClick={() => setState(s => ({...s, focusRequest: (s.focusRequest ?? 0) + 1}))}
                  >
                    <Crosshair size={15} /> 聚焦视角
                  </Button>
                  <Button
                    variant="ghost"
                    className={`secondary-action ${state.xrayOthers ? 'active-chip' : ''}`}
                    onClick={() => setState(s => ({...s, xrayOthers: !s.xrayOthers}))}
                  >
                    <Eye size={14} /> {state.xrayOthers ? '取消幽灵' : '幽灵周围'}
                  </Button>
                </div>
                <div className="detail-action-row">
                  <Button
                    variant="ghost"
                    className="secondary-action"
                    onClick={() => {
                      handlePeelPart(chosenSupplement.id);
                      setChosenSupplement(null);
                      setDetails(false);
                    }}
                  >
                    <EyeOff size={14} /> 剥离隐藏
                  </Button>
                  <Button
                    variant="ghost"
                    className="secondary-action"
                    onClick={() => {
                      setActiveRelMode('none');
                      setChosenSupplement(null);
                      setDetails(false);
                      setState(s => ({
                        ...s,
                        selectedSupplementId: null,
                        relatedContext: [],
                        relatedArteries: [],
                        relatedNerves: [],
                      }));
                    }}
                  >
                    清除选择
                  </Button>
                </div>
              </div>
            </>
          )}

          {/* CASE 3: STANDARD BODYPARTS3D ENTITY CONCEPT */}
          {chosen && !chosenLandmark && !chosenSupplement && (
            <>
              <div className="detail-header">
                <div className="detail-accent" style={{background: system?.color}} />
                <div className="eyebrow">{system?.name ?? '解剖结构'}</div>
                <SheetTitle ref={detailTitle} tabIndex={-1} className="structure-title">
                  {chosenDisplayZh}
                </SheetTitle>
                {chosenMeta?.en && <div className="trilingual-en">{chosenMeta.en}</div>}
                {chosenMeta?.la && <div className="trilingual-la">{chosenMeta.la}</div>}
                <div className="id-badges">
                  {chosenMeta?.ta2 && <Badge variant="secondary">{chosenMeta.ta2}</Badge>}
                  {chosen?.id && <Badge variant="outline">{chosen.id}</Badge>}
                </div>
              </div>

              <div className="detail-scroll" key={`${chosen?.id}-${state.isolate}`}>
                {(() => {
                  const matched = matchDetailedOrgan(detailedRegistry, state.selected, chosen?.id);
                  if (!matched) return null;
                  return (
                    <div className="detailed-entry-banner">
                      <div className="detailed-entry-info">
                        <div className="detailed-entry-title">{matched.organ.titleZh}</div>
                        <div className="detailed-entry-sub">
                          支持内部结构分层、剖切与独立点选 · 按需加载 ~{matched.organ.approxDownloadMb} MB
                        </div>
                      </div>
                      <button
                        type="button"
                        className="detailed-entry-btn"
                        onClick={() =>
                          setActiveDetailed({
                            organ: matched.organ,
                            side: matched.preferredSide,
                          })
                        }
                      >
                        进入精细解剖 <ChevronRight size={14} />
                      </button>
                    </div>
                  );
                })()}
                {(selectedEntries.length > 1 || (state.multiSelect && selectedEntries.length > 0)) && (
                  <div className="member-list selected-member-top">
                    <button
                      type="button"
                      className="selected-member-toggle"
                      aria-expanded={selectedListExpanded}
                      onClick={() => setSelectedListExpanded(v => !v)}
                    >
                      <span className="selected-member-toggle-title">
                        {selectedListExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        已选结构 ({selectedEntries.length})
                      </span>
                      <span className="selected-member-toggle-hint">
                        {selectedListExpanded ? '收起' : '点击展开'}
                      </span>
                    </button>
                    {selectedListExpanded && (
                      <>
                        {selectedEntries.slice(0, 50).map(item => (
                          <div className="selected-member-row" key={item.id}>
                            <Button
                              variant="ghost"
                              className="selected-member-pick"
                              onClick={() => {
                                if (item.isPart) {
                                  choosePart(item.id, true, false);
                                } else {
                                  const sp = supById.get(item.id);
                                  if (sp) chooseSupplement(sp, false);
                                }
                              }}
                            >
                              <span>{item.zh}</span>
                              <ChevronRight size={14} />
                            </Button>
                            <button
                              type="button"
                              className="selected-member-remove"
                              aria-label={`取消选中 ${item.zh}`}
                              title="取消选中"
                              onClick={() => removeSelectedPart(item.id)}
                            >
                              <X size={13} />
                            </button>
                          </div>
                        ))}
                        {selectedEntries.length > 50 && <p>另有 {selectedEntries.length - 50} 个三维结构。</p>}
                      </>
                    )}
                  </div>
                )}

                {relationCard}

                {chosenMeta?.med ? (
                  <div className="clinical-card">
                    <div className="clinical-row">
                      <span className="clinical-label">起点 / 位置</span>
                      <p>{chosenMeta.med.origin}</p>
                    </div>
                    <div className="clinical-row">
                      <span className="clinical-label">止点 / 结构</span>
                      <p>{chosenMeta.med.insertion}</p>
                    </div>
                    <div className="clinical-row">
                      <span className="clinical-label">主要功能</span>
                      <p>{chosenMeta.med.action}</p>
                    </div>
                    <div className="clinical-row">
                      <span className="clinical-label">骨性标志 / 毗邻</span>
                      <p>{chosenMeta.med.landmarks}</p>
                    </div>
                    <div className="clinical-row clinical-highlight">
                      <span className="clinical-label">临床要点</span>
                      <p>{chosenMeta.med.clinical}</p>
                    </div>
                  </div>
                ) : (
                  <>
                    <SheetDescription className="structure-description">
                      {chosen && selected ? explanation(chosenDisplayZh, selected.system) : ''}
                    </SheetDescription>
                    {chosen && !EXPLANATIONS[chosen.name.toLowerCase()] && (
                      <span className="context-note">系统概览 · 术语映射来自 BodyParts3D FMA 与 TA2 标准库</span>
                    )}
                  </>
                )}

                <div className="structure-meta">
                  <span>
                    图谱编号<strong>{chosen?.id}</strong>
                  </span>
                  <span>
                    选中网格数<strong>{state.selected.length.toLocaleString()}</strong>
                  </span>
                </div>

                <a className="source-link" href="https://lifesciencedb.jp/bp3d/" target="_blank" rel="noreferrer">
                  查看 BodyParts3D 原始解剖来源 <ArrowUpRight size={14} />
                </a>
              </div>

              <div className="detail-actions">
                <div className="detail-action-row">
                  <Button
                    className="secondary-solid"
                    onClick={() => setState(s => ({...s, focusRequest: (s.focusRequest ?? 0) + 1, isolate: false}))}
                  >
                    <Crosshair size={15} /> 聚焦视角
                  </Button>
                  <Button
                    className={`primary-action ${state.isolate ? 'active' : ''}`}
                    onClick={() => setState(s => ({...s, isolate: !s.isolate, explode: 0}))}
                  >
                    <Focus size={16} />
                    {state.isolate ? '显示周围' : '孤立显示'}
                  </Button>
                </div>
                <div className="detail-action-row">
                  <Button
                    variant="ghost"
                    className={`secondary-action ${state.xrayOthers ? 'active-chip' : ''}`}
                    onClick={() => setState(s => ({...s, xrayOthers: !s.xrayOthers, isolate: false}))}
                  >
                    <Eye size={14} /> {state.xrayOthers ? '取消幽灵' : '幽灵周围'}
                  </Button>
                  <Button
                    variant="ghost"
                    className="secondary-action"
                    onClick={() => {
                      const toHide = state.selected;
                      setState(s => ({
                        ...s,
                        hiddenParts: [...(s.hiddenParts ?? []), ...toHide.filter(id => !(s.hiddenParts ?? []).includes(id))],
                        selected: [],
                        relatedContext: [],
                        relatedArteries: [],
                        relatedNerves: [],
                        isolate: false,
                      }));
                      setDetails(false);
                    }}
                  >
                    <EyeOff size={14} /> 剥离隐藏
                  </Button>
                  <Button
                    variant="ghost"
                    className="secondary-action"
                    onClick={() => {
                      setActiveRelMode('none');
                      setState(s => ({
                        ...s,
                        selected: [],
                        relatedContext: [],
                        relatedArteries: [],
                        relatedNerves: [],
                        isolate: false,
                      }));
                      setDetails(false);
                    }}
                  >
                    清除选择
                  </Button>
                </div>
              </div>
            </>
          )}
        </SheetContent>
      </Sheet>

      {/* About / Attribution Sheet */}
      <Sheet open={about} onOpenChange={setAbout}>
        <SheetContent className="about-sheet glass">
          <div className="eyebrow">来源与许可归属</div>
          <SheetTitle className="structure-title">精密人体三维图谱 Pro</SheetTitle>
          <SheetDescription>BodyParts3D 4.0 + Z-Anatomy 缺失实体融合 + TA2 三语地标体系。</SheetDescription>
          <div className="about-copy">
            <p>
              <strong>多层解剖架构</strong>
              <br />• 2,234+ 主网格 + {landmarksData?.supplements.length ?? 652} 个 Z-Anatomy 全身补充实体（头面部肌血管/12对脑神经/全身淋巴结/大关节韧带/咽喉精细结构/腹股沟区）
              <br />• {allLandmarks.length} 个 3D 解剖地标与隐窝（含咽隐窝、梨状隐窝、肝肾隐窝、破裂孔等带自动剖切引导）
              <br />• 内置 3D 标点校准模式，可随时补充与导出自定义解剖结构
            </p>
            <h3>问题反馈与建议</h3>
            <p>
              如发现解剖标注偏差、缺失结构或有改进建议，欢迎发邮件联系：
              <a className="published-site-link" href="mailto:senki@dotmail.com">
                senki@dotmail.com
              </a>
            </p>
            <h3>开源数据与署名致谢</h3>
            <p>
              • <strong>BodyParts3D 4.0（男性）</strong>，© DBCLS，CC BY-SA 2.1 JP / CC BY 4.0。<br />• <strong>Human Reference Atlas (HuBMAP) Adult Female v1.10（女性）</strong> + Visible Human Female，CC BY 4.0（参考 <strong>slorksmo/Human-Atlas</strong>，MIT）。
              <br />• <strong>Z-Anatomy (Startup.blend & TA2.csv)</strong>，CC BY-SA 4.0。
              <br />• 基础 Web 框架源自 <strong>ashemag/human-atlas</strong> 与 <strong>lll888666/human-atlas-chinese</strong>（MIT）。
            </p>
          </div>
        </SheetContent>
      </Sheet>

      <Sheet open={installTip} onOpenChange={setInstallTip}>
        <SheetContent className="about-sheet glass">
          <div className="eyebrow">离线桌面 / 手机应用</div>
          <SheetTitle className="structure-title">添加到主屏幕（免下载秒开）</SheetTitle>
          <SheetDescription>支持离线缓存 3D 模型，下次打开无需重复下载、全屏无地址栏。</SheetDescription>
          <div className="about-copy">
            <p>
              <strong>iPhone / iPad（Safari 浏览器）</strong>
              <br />1. 点击底部工具栏中间的 <strong>「分享」图标（方框带向上箭头）</strong>
              <br />2. 向下滑点击 <strong>「添加到主屏幕」</strong> → 点右上角「添加」即可。
            </p>
            <p>
              <strong>安卓手机（Chrome / Edge / 夸克等）</strong>
              <br />点击浏览器菜单 <strong>「添加到主屏幕」</strong> 或 <strong>「安装应用」</strong>。
            </p>
            <p>
              <strong>Windows / Mac 电脑（Chrome / Edge）</strong>
              <br />点击地址栏最右侧的 <strong>「安装图标」</strong> 即可作为独立桌面软件启动。
            </p>
          </div>
        </SheetContent>
      </Sheet>
      {activeDetailed && (
        <Suspense fallback={null}>
          <DetailedAnatomyModal
            atlas={atlas}
            organ={activeDetailed.organ}
            initialSex={sex}
            initialSide={activeDetailed.side}
            onClose={() => setActiveDetailed(null)}
            onOpenCatalog={
              detailedRegistry && detailedRegistry.organs.length > 0
                ? () => setDetailedCatalogOpen(true)
                : undefined
            }
            catalogCount={detailedRegistry?.organs.length}
            disableEscape={detailedCatalogOpen}
          />
        </Suspense>
      )}
      {detailedCatalogOpen && detailedRegistry && (
        <Suspense fallback={null}>
          <DetailedCatalogModal
            organs={detailedRegistry.organs}
            activeOrganId={activeDetailed?.organ.id}
            onSelect={organ => {
              setActiveDetailed({organ});
              setDetailedCatalogOpen(false);
              setPanel(null);
            }}
            onClose={() => setDetailedCatalogOpen(false)}
          />
        </Suspense>
      )}
    </main>
  );
}
