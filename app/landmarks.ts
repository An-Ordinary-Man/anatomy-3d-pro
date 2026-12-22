import type {Atlas, Concept, SystemId} from './anatomy';
import type {ClippingState, MedicalKB} from './medical-kb';
import {searchTrilingualConcepts} from './medical-kb';

export type LandmarkCategory = 'recess' | 'foramen' | 'triangle' | 'bony' | 'custom';
export type SupplementGroup = 'fascia' | 'eye_orbit' | 'pharynx' | 'head_muscle' | 'head_artery' | 'head_vein' | 'inguinal_abdomen' | 'cranial_nerve' | 'lymph_nodes' | 'joint_ligament' | 'viscera_gland' | 'fascia_bursa' | 'peripheral_nerve' | 'ligament';

export interface LandmarkMedicalInfo {
  location: string;
  boundaries: string;
  relations: string;
  clinical: string;
}

export interface LandmarkItem {
  id: string;
  zh: string;
  en: string;
  la: string;
  ta2: string;
  aliases?: string[];
  category: LandmarkCategory;
  curated: boolean;
  pos: [number, number, number];
  radius: number;
  recommendedClip?: Partial<ClippingState> | null;
  recommendedSystems?: SystemId[];
  neighbors?: string[];
  med?: LandmarkMedicalInfo;
}

export interface SupplementalItem {
  id: string;
  zh: string;
  en: string;
  la: string;
  ta2: string;
  group: SupplementGroup;
  system?: SystemId;
  color: string;
  description: string;
  bounds: [number[], number[]];
  center: [number, number, number];
}

export interface LandmarksDataset {
  version: string;
  stats: {
    curatedLandmarks: number;
    zaLandmarks: number;
    totalLandmarks: number;
    supplementalMeshes: number;
  };
  landmarks: LandmarkItem[];
  supplements: SupplementalItem[];
}

export type UnifiedSearchItem =
  | {kind: 'landmark'; id: string; landmark: LandmarkItem}
  | {kind: 'supplement'; id: string; supplement: SupplementalItem}
  | {kind: 'concept'; id: string; concept: Concept};

export const LANDMARK_CATEGORY_META: Record<LandmarkCategory, {label: string; color: string}> = {
  recess:   {label: '隐窝 / 腔隙', color: '#e11d48'},
  foramen:  {label: '孔裂 / 管道', color: '#7c3aed'},
  triangle: {label: '三角 / 标志点', color: '#0284c7'},
  bony:     {label: '骨性标志', color: '#d97706'},
  custom:   {label: '自定义标点', color: '#059669'},
};

export const SUPPLEMENT_GROUP_META: Record<SupplementGroup, {label: string; color: string}> = {
  fascia:           {label: '全身深浅筋膜、肌间隔与腱鞘', color: '#e6dfd3'},
  eye_orbit:        {label: '视交叉/视束、眼球悬韧带与泪道', color: '#8ab8c9'},
  pharynx:          {label: '耳鼻咽喉黏膜、鼻旁窦与咽喉韧带', color: '#d88a8f'},
  head_muscle:      {label: '头面部表情肌与咀嚼肌', color: '#c26c64'},
  head_artery:      {label: '头面部颅外与脑膜动脉', color: '#cf484c'},
  head_vein:        {label: '头部静脉与硬脑膜静脉窦', color: '#4a76b0'},
  inguinal_abdomen: {label: '腹股沟区与前外侧腹壁', color: '#d4ccb6'},
  cranial_nerve:    {label: '12 对脑神经与神经丛', color: '#ebd057'},
  lymph_nodes:      {label: '全身淋巴结体系', color: '#79b87a'},
  joint_ligament:   {label: '大关节与脊柱核心韧带', color: '#9dc7bd'},
  viscera_gland:    {label: '甲状腺、双肺、肝脏、脊髓与腺体/耳部', color: '#cfa678'},
  peripheral_nerve: {label: '四肢周围神经', color: '#e6c24a'},
  ligament:         {label: '膝关节交叉韧带与半月板', color: '#9dc7bd'},
  fascia_bursa:     {label: '网膜、胸膜与关节滑囊', color: '#d0cab8'},
};

const CUSTOM_STORAGE_KEY = 'anatomy-pro-custom-landmarks-v1';

export function loadCustomLandmarks(): LandmarkItem[] {
  try {
    const raw = localStorage.getItem(CUSTOM_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveCustomLandmarks(items: LandmarkItem[]) {
  try {
    localStorage.setItem(CUSTOM_STORAGE_KEY, JSON.stringify(items));
  } catch {
    // ignore quota errors
  }
}

export function searchUnified(
  atlas: Atlas,
  kb: MedicalKB | null,
  ds: LandmarksDataset | null,
  customLandmarks: LandmarkItem[],
  query: string,
): UnifiedSearchItem[] {
  const raw = query.toLowerCase().trim();
  const allLandmarks = [...customLandmarks, ...(ds?.landmarks ?? [])];
  const allSupplements = ds?.supplements ?? [];

  if (!raw) {
    const featured: UnifiedSearchItem[] = [];
    if (atlas.sex === 'female') {
      for (const lid of ['LM_PHARYNGEAL_RECESS_R', 'LM_INGUINAL_CANAL', 'LM_HESSELBACH_TRIANGLE', 'FLM_DOUGLAS_POUCH', 'LM_HEPATORENAL_RECESS']) {
        const lm = allLandmarks.find(x => x.id === lid);
        if (lm) featured.push({kind: 'landmark', id: lm.id, landmark: lm});
      }
      for (const cid of ['HRA:body_of_uterus', 'HRA:cervix', 'HRA:left_ovary', 'HRA:ampulla_of_uterine_tube_R', 'HRA:cardinal_ligament_of_uterus', 'HRA:mammary_lobes_L', 'HRA:umbilical_cord']) {
        const c = atlas.concepts.find(x => x.id === cid || x.id.includes(cid.replace('HRA:', '')));
        if (c && !featured.some(f => f.id === c.id)) featured.push({kind: 'concept', id: c.id, concept: c});
      }
      return featured;
    }
    for (const lid of ['LM_PHARYNGEAL_RECESS_R', 'LM_INGUINAL_CANAL', 'LM_HESSELBACH_TRIANGLE', 'LM_PIRIFORM_RECESS_R', 'LM_HEPATORENAL_RECESS']) {
      const lm = allLandmarks.find(x => x.id === lid);
      if (lm) featured.push({kind: 'landmark', id: lm.id, landmark: lm});
    }
    for (const sid of ['SUP_Inguinal_ligament_r', 'SUP_Temporalis_muscle_r', 'SUP_Superior_sagittal_sinus', 'SUP_Nasopharynx']) {
      const sp = allSupplements.find(x => x.id === sid);
      if (sp) featured.push({kind: 'supplement', id: sp.id, supplement: sp});
    }
    for (const c of searchTrilingualConcepts(atlas, kb, '').slice(0, 6)) {
      featured.push({kind: 'concept', id: c.id, concept: c});
    }
    return featured;
  }

  const scored: {item: UnifiedSearchItem; score: number}[] = [];

  for (const lm of allLandmarks) {
    const zh = lm.zh.toLowerCase();
    const en = lm.en.toLowerCase();
    const la = lm.la.toLowerCase();
    const ta2 = lm.ta2.toLowerCase();
    const aliases = (lm.aliases ?? []).map(a => a.toLowerCase());

    let score = 9999;
    if (zh === raw || en === raw || la === raw || ta2 === raw || aliases.includes(raw)) score = 0;
    else if (zh.startsWith(raw) || en.startsWith(raw) || aliases.some(a => a.startsWith(raw))) score = 8;
    else if (zh.includes(raw) || aliases.some(a => a.includes(raw))) score = 20;
    else if (en.includes(raw) || la.includes(raw) || ta2.includes(raw)) score = 35;
    else continue;

    if (lm.curated || lm.category === 'custom') score -= 12;
    scored.push({item: {kind: 'landmark', id: lm.id, landmark: lm}, score});
  }

  for (const sp of allSupplements) {
    const zh = sp.zh.toLowerCase();
    const en = sp.en.toLowerCase();
    const la = sp.la.toLowerCase();
    const ta2 = sp.ta2.toLowerCase();

    let score = 9999;
    if (zh === raw || en === raw || la === raw || ta2 === raw) score = 2;
    else if (zh.startsWith(raw) || en.startsWith(raw)) score = 12;
    else if (zh.includes(raw)) score = 24;
    else if (en.includes(raw) || la.includes(raw) || ta2.includes(raw)) score = 38;
    else continue;

    scored.push({item: {kind: 'supplement', id: sp.id, supplement: sp}, score});
  }

  const conceptHits = searchTrilingualConcepts(atlas, kb, raw).slice(0, 50);
  conceptHits.forEach((c, idx) => {
    const meta = kb?.concepts[c.id];
    const exact = [c.id, c.name, meta?.zh, meta?.en, meta?.la].some(value => value?.toLowerCase() === raw);
    scored.push({item: {kind: 'concept', id: c.id, concept: c}, score: exact ? -15 : 30 + idx});
  });

  scored.sort((a, b) => a.score - b.score);
  return scored.slice(0, 80).map(s => s.item);
}
