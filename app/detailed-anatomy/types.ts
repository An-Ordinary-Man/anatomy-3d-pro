import type {Sex, SystemId} from '../anatomy';

export type DetailedMode = 'standalone-glb' | 'whole-body-subtree' | 'micro-plugin';
export type Laterality = 'left' | 'right' | 'midline';

export interface DetailedRegistryOrgan {
  id: string;
  mode: DetailedMode;
  titleZh: string;
  titleEn: string;
  subtitleZh: string;
  system: SystemId;
  manifestUrl: string;
  triggerPartIds: string[];
  triggerConceptIds: string[];
  defaultVariantByTrigger?: Record<string, Laterality>;
  variantCount: number;
  approxDownloadMb: number;
  license: string;
}

export interface DetailedRegistry {
  schemaVersion: string;
  organs: DetailedRegistryOrgan[];
}

export interface DetailedAssetSpec {
  id: string;
  role: string;
  slug: string;
  version: string;
  file: string;
  bytes: number;
  urls: string[];
  sourcePage: string;
  license: string;
  licenseUrl: string;
  attribution: string;
}

export interface DetailedGroupSpec {
  id: string;
  zh: string;
  en: string;
  layer: number;
  color: string;
}

export interface DetailedNodeSpec {
  id: string;
  assetId: string;
  nodeName: string;
  /** Optional list of merged main-atlas part IDs when multiple sub-branch meshes share one structure */
  nodeNames?: string[];
  zh: string;
  en: string;
  la?: string;
  groupId: string;
  layer: number;
  uberonId: string;
  fmaId?: string;
  color: string;
  defaultOpacity: number;
  triangles: number;
  bounds: [[number, number, number], [number, number, number]];
  summary: string;
  clinical?: string;
}

export interface DetailedAtlasOverlayPart {
  id: string;
  partId: string;
  /** Optional list of merged main-atlas part IDs when multiple sub-branch meshes share one vessel/duct */
  partIds?: string[];
  /** True for structures intentionally outside organ parenchyma (e.g. gallbladder, cystic duct) */
  extraParenchymal?: boolean;
  zh: string;
  en: string;
  la?: string;
  fmaId?: string;
  groupId: string;
  layer: number;
  color: string;
  defaultOpacity: number;
  summary: string;
  clinical?: string;
}

export interface DetailedAtlasOverlaySpec {
  /** Reference bounding box of the organ in main atlas coordinates (meters) */
  sourceBounds: [[number, number, number], [number, number, number]];
  /** Target bounding box in HRA variant coordinates (defaults to variant.focusBounds) */
  targetBounds?: [[number, number, number], [number, number, number]];
  /** Optional source-space box to clip extraparenchymal trunk vessels (e.g. renal/splenic hilum) */
  clipBounds?: [[number, number, number], [number, number, number]];
  /** How to keep internal vessels/ducts within the HRA organ boundary */
  constrainMode?: 'inside' | 'hilum-clip' | 'none';
  /** Allow mild per-axis scaling to match curved organs (e.g. pancreas, kidney, liver) */
  anisotropicFit?: boolean;
  parts: DetailedAtlasOverlayPart[];
}

export interface DetailedVariantSpec {
  id: string;
  sex: Sex;
  side: Laterality;
  labelZh: string;
  labelEn: string;
  totalBytes: number;
  meshCount: number;
  focusBounds: [[number, number, number], [number, number, number]];
  /** For Mode A (whole-body-subtree): which main atlas JSON provides the binary chunks */
  atlasSource?: Sex;
  /** Optional local supplemental GLB (already in main-atlas world space) for outer parenchyma shells */
  supplementalGlb?: string;
  assets: DetailedAssetSpec[];
  nodes: DetailedNodeSpec[];
  atlasOverlay?: DetailedAtlasOverlaySpec;
}

export interface DetailedMicroLink {
  id: string;
  titleZh: string;
  titleEn: string;
  status: 'planned' | 'ready';
}

export interface DetailedOrganManifest {
  schemaVersion: string;
  id: string;
  mode: DetailedMode;
  titleZh: string;
  titleEn: string;
  subtitleZh: string;
  system: SystemId;
  license: string;
  licenseUrl: string;
  attribution: string;
  triggerPartIds: string[];
  triggerConceptIds: string[];
  defaultVariantByTrigger?: Record<string, Laterality>;
  deepPresetLabelZh?: string;
  groups: DetailedGroupSpec[];
  variants: DetailedVariantSpec[];
  microLinks?: DetailedMicroLink[];
}

export interface DetailedClipAxis {
  enabled: boolean;
  /** Normalized 0..1 along the focusBounds axis */
  pos: number;
  flip: boolean;
}

export interface DetailedClipState {
  sagittal: DetailedClipAxis;
  coronal: DetailedClipAxis;
  transverse: DetailedClipAxis;
}

export const DEFAULT_DETAILED_CLIP: DetailedClipState = {
  sagittal: {enabled: false, pos: 0.5, flip: false},
  coronal: {enabled: false, pos: 0.52, flip: false},
  transverse: {enabled: false, pos: 0.5, flip: false},
};

export interface DetailedLaunchRequest {
  organId: string;
  sex: Sex;
  side?: Laterality;
}
