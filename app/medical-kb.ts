import type {Atlas, Concept, Part} from './anatomy';
import {SEARCH_ALIASES} from './anatomy';

export interface ClinicalInfo {
  origin: string;
  insertion: string;
  innervation: string;
  bloodSupply: string;
  action: string;
  landmarks: string;
  clinical: string;
}

export interface RelationLinks {
  bones?: string[];
  arteries?: string[];
  nerves?: string[];
  muscles?: string[];
  organs?: string[];
}

export interface ConceptKB {
  en: string;
  zh?: string;
  ta2?: string;
  la?: string;
  med?: ClinicalInfo;
  links?: RelationLinks;
}

export interface PartKB {
  en: string;
  zh?: string;
}

export interface MedicalKB {
  version: string;
  stats: {
    parts: number;
    concepts: number;
    ta2Matched: number;
    zhFixed: number;
    clinicalConcepts: number;
  };
  concepts: Record<string, ConceptKB>;
  parts: Record<string, PartKB>;
}

export interface ClipAxisState {
  enabled: boolean;
  /** Normalized 0..1 position across whole-body bounds (global mode) */
  pos: number;
  /** Millimeter offset relative to target origin (target-anchored mode; 0 = passes through target center) */
  offsetMm?: number;
  /** Flip clipped half-space */
  flip: boolean;
}

export interface ClippingState {
  /** Target anchor [x,y,z] used as 0mm coordinate axis origin when observing a structure/landmark */
  origin?: [number, number, number] | null;
  originLabel?: string;
  /** Fine slider half-span in mm around origin (default 120mm) */
  spanMm?: number;
  /** CT/MRI thin cross-section slab mode */
  slabMode?: boolean;
  /** Slab thickness in mm (default 24mm) */
  slabMm?: number;
  /** Suppress messy hollow interior back-faces behind cut edge (default true) */
  cleanCut?: boolean;
  sagittal: ClipAxisState;
  coronal: ClipAxisState;
  transverse: ClipAxisState;
}

export const DEFAULT_CLIPPING: ClippingState = {
  origin: null,
  originLabel: '',
  spanMm: 120,
  slabMode: false,
  slabMm: 24,
  cleanCut: true,
  sagittal: {enabled: false, pos: 0.5, offsetMm: 0, flip: false},
  coronal: {enabled: false, pos: 0.5, offsetMm: 0, flip: false},
  transverse: {enabled: false, pos: 0.5, offsetMm: 0, flip: false},
};

export function getConceptZh(c: Concept, kb: MedicalKB | null): string {
  return kb?.concepts[c.id]?.zh ?? c.name;
}

export function getPartZh(p: Part, kb: MedicalKB | null): string {
  return kb?.parts[p.id]?.zh ?? kb?.concepts[p.conceptId]?.zh ?? p.name;
}

export function getConceptMeta(conceptId: string | undefined, kb: MedicalKB | null): ConceptKB | null {
  if (!conceptId || !kb) return null;
  return kb.concepts[conceptId] ?? null;
}

export function getPartMeta(part: Part | undefined, kb: MedicalKB | null) {
  if (!part) return {zh: '', en: '', la: '', ta2: ''};
  const pk = kb?.parts[part.id];
  const ck = kb?.concepts[part.conceptId];
  return {
    zh: pk?.zh ?? ck?.zh ?? part.name,
    en: pk?.en ?? ck?.en ?? '',
    la: ck?.la ?? '',
    ta2: ck?.ta2 ?? '',
  };
}

export const FEATURED_CONCEPTS = [
  'FMA7088',  // 心脏 Heart
  'FMA37683', // 肱二头肌长头
  'FMA13303', // 肱骨 Humerus
  'FMA22689', // 肱动脉 Brachial artery
  'FMA13295', // 膈肌 Diaphragm
  'FMA22430', // 股直肌 Rectus femoris
  'FMA9611',  // 股骨 Femur
  'FMA7148',  // 胃 Stomach
  'FMA7203',  // 肾 Kidney
  'FMA50863', // 视神经 Optic nerve
];

export function searchTrilingualConcepts(atlas: Atlas, kb: MedicalKB | null, query: string): Concept[] {
  const raw = query.toLowerCase().trim();
  if (!raw) {
    return FEATURED_CONCEPTS
      .map(id => atlas.concepts.find(c => c.id === id))
      .filter((x): x is Concept => !!x);
  }
  const alias = SEARCH_ALIASES[raw]?.toLowerCase() ?? '';
  const scored: {concept: Concept; score: number}[] = [];

  for (const c of atlas.concepts) {
    const ck = kb?.concepts[c.id];
    const zh = (ck?.zh ?? c.name).toLowerCase();
    const origZh = c.name.toLowerCase();
    const en = (ck?.en ?? '').toLowerCase();
    const la = (ck?.la ?? '').toLowerCase();
    const ta2 = (ck?.ta2 ?? '').toLowerCase();
    const id = c.id.toLowerCase();

    let score = 9999;
    if (zh === raw || en === raw || la === raw || id === raw || ta2 === raw) score = 0;
    else if (zh.startsWith(raw) || en.startsWith(raw) || la.startsWith(raw)) score = 10 + zh.length;
    else if (zh.includes(raw) || origZh.includes(raw)) score = 30 + zh.length;
    else if (en.includes(raw) || la.includes(raw)) score = 45 + en.length;
    else if (id.includes(raw) || ta2.includes(raw)) score = 60;
    else if (alias && (zh.includes(alias) || origZh.includes(alias))) score = 70 + zh.length;
    else continue;

    // Slight boost for structures with curated clinical cards
    if (ck?.med) score -= 8;
    scored.push({concept: c, score});
  }

  scored.sort((a, b) => a.score - b.score || a.concept.name.length - b.concept.name.length);
  return scored.slice(0, 80).map(s => s.concept);
}

export function resolveConceptElements(atlas: Atlas, conceptIds: string[] | undefined): string[] {
  if (!conceptIds || conceptIds.length === 0) return [];
  const map = new Map(atlas.concepts.map(c => [c.id, c.elements]));
  const out = new Set<string>();
  for (const cid of conceptIds) {
    const els = map.get(cid);
    if (els) for (const el of els) out.add(el);
  }
  return Array.from(out);
}
