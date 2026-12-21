import type {Atlas, Part} from './anatomy';

export type JointMotionId =
  | 'elbow_flex'
  | 'shoulder_abd'
  | 'shoulder_flex'
  | 'knee_flex'
  | 'hip_flex'
  | 'ankle_flex';

export type MuscleRole = 'agonist' | 'synergist' | 'antagonist';

export interface MotionMuscleSpec {
  id: string;
  name: string;
  role: MuscleRole;
  /** Strain (%) at positive maxAngleDeg: negative = shortening/contraction, positive = stretching/lengthening */
  strainAtMax: number;
  /** Optional strain (%) at minAngleDeg (for bidirectional joints like ankle plantarflexion) */
  strainAtMin?: number;
  /** How strongly the distal end of this muscle follows the moving bone (0..1) */
  distalFollow: number;
  /** Axis used to compute 0(origin)->1(insertion) parameter along mesh: 'y_down' | 'x_out' */
  fiberAxis?: 'y_down' | 'x_out';
  /** Short clinical note shown in the live list */
  note: string;
}

export interface JointMotionPreset {
  id: JointMotionId;
  title: string;
  shortTitle: string;
  subtitle: string;
  positiveLabel: string;
  negativeLabel?: string;
  minDeg: number;
  maxDeg: number;
  defaultDeg: number;
  /** Anatomical joint pivot in BodyParts3D right-side world coordinates (meters) */
  pivot: [number, number, number];
  /** Normalized rotation axis (right-hand rule) */
  axis: [number, number, number];
  /** Camera focus center & radius */
  focusCenter: [number, number, number];
  focusRadius: number;
  /** Preferred camera direction offset from focus center */
  cameraDir: [number, number, number];
  /** Proximal stationary reference bones */
  proximalBoneIds: string[];
  /** Primary moving distal bone IDs */
  distalBoneIds: string[];
  /** Optional bounding filter for extra distal small bones (hand / foot) */
  extraDistalBoneFilter?: (p: Part) => boolean;
  /** Optional patella ID that glides smoothly along femoral trochlea during knee flexion */
  patellaId?: string;
  /** Participating muscles that deform, bulge/stretch and display live strain */
  muscles: MotionMuscleSpec[];
}

export interface MotionState {
  active: boolean;
  motionId: JointMotionId;
  angleDeg: number;
  playing: boolean;
  speed: number;
  heatmap: boolean;
  showBodyGhost: boolean;
  focusedMuscleId?: string | null;
}

export const DEFAULT_MOTION_STATE: MotionState = {
  active: false,
  motionId: 'elbow_flex',
  angleDeg: 0,
  playing: true,
  speed: 1,
  heatmap: true,
  showBodyGhost: true,
  focusedMuscleId: null,
};

export const JOINT_MOTIONS: JointMotionPreset[] = [
  {
    id: 'elbow_flex',
    title: '肘关节屈伸',
    shortTitle: '肘屈伸',
    subtitle: '肱尺 / 肱桡关节矢状面屈曲与伸展',
    positiveLabel: '屈肘',
    minDeg: 0,
    maxDeg: 130,
    defaultDeg: 75,
    pivot: [-0.219, 1.116, -0.025],
    axis: [-1, 0, 0],
    focusCenter: [-0.22, 1.14, -0.01],
    focusRadius: 0.24,
    cameraDir: [-0.88, 0.14, 0.45],
    proximalBoneIds: ['FJ3368', 'FJ3384', 'FJ3362'],
    distalBoneIds: ['FJ3391', 'FJ3349'],
    extraDistalBoneFilter: p =>
      p.system === 'skeletal' &&
      p.name.includes('右') &&
      p.bounds[1][1] < 0.90 &&
      p.bounds[0][0] < -0.18,
    muscles: [
      {id: 'FJ1478', name: '右肱二头肌长头', role: 'agonist', strainAtMax: -24, distalFollow: 0.85, note: '屈肘 + 前臂旋后主要原动肌'},
      {id: 'FJ1512', name: '右肱二头肌短头', role: 'agonist', strainAtMax: -22, distalFollow: 0.82, note: '起自喙突，协同屈肘隆起'},
      {id: 'FJ1486', name: '右肱肌', role: 'agonist', strainAtMax: -26, distalFollow: 0.92, note: '最纯粹的屈肘原动肌（止于尺骨粗隆）'},
      {id: 'FJ1487', name: '右肱桡肌', role: 'synergist', strainAtMax: -28, distalFollow: 0.95, note: '前臂中立位强力屈肘协同肌'},
      {id: 'FJ1479', name: '右肱三头肌长头', role: 'antagonist', strainAtMax: 21, distalFollow: 0.72, note: '跨肩肘双关节伸肘拮抗肌'},
      {id: 'FJ1477', name: '右肱三头肌外侧头', role: 'antagonist', strainAtMax: 19, distalFollow: 0.74, note: '屈肘时随尺骨鹰嘴被拉长'},
      {id: 'FJ1480', name: '右肱三头肌内侧头', role: 'antagonist', strainAtMax: 17, distalFollow: 0.78, note: '深层伸肘肌，屈肘时持续拉伸'},
      {id: 'FJ1485', name: '右肘肌', role: 'antagonist', strainAtMax: 15, distalFollow: 0.88, note: '稳定肘后关节囊，协助伸肘'},
    ],
  },
  {
    id: 'shoulder_abd',
    title: '肩关节外展',
    shortTitle: '肩外展',
    subtitle: '盂肱关节冠状面外展与内收',
    positiveLabel: '外展',
    minDeg: 0,
    maxDeg: 115,
    defaultDeg: 70,
    pivot: [-0.168, 1.388, -0.026],
    axis: [0, 0, -1],
    focusCenter: [-0.19, 1.32, -0.02],
    focusRadius: 0.30,
    cameraDir: [-0.25, 0.14, 0.96],
    proximalBoneIds: ['FJ3384', 'FJ3362', 'FJ3290', 'FJ3178'],
    distalBoneIds: ['FJ3368', 'FJ3391', 'FJ3349'],
    extraDistalBoneFilter: p =>
      p.system === 'skeletal' &&
      p.name.includes('右') &&
      p.bounds[1][1] < 0.90 &&
      p.bounds[0][0] < -0.18,
    muscles: [
      {id: 'FJ1467', name: '右三角肌肩峰部', role: 'agonist', strainAtMax: -30, distalFollow: 0.92, note: '15°–90° 外展最核心原动肌'},
      {id: 'FJ1506', name: '右冈上肌', role: 'agonist', strainAtMax: -24, distalFollow: 0.78, fiberAxis: 'x_out', note: '启动外展 0°–15° 并下压稳定肱骨头'},
      {id: 'FJ1468', name: '右三角肌锁骨部', role: 'synergist', strainAtMax: -16, distalFollow: 0.88, note: '协同外展与前屈'},
      {id: 'FJ1513', name: '右三角肌斜方体部', role: 'synergist', strainAtMax: -14, distalFollow: 0.88, note: '后束协同稳定盂肱关节'},
      {id: 'FJ1464', name: '右胸大肌胸肋部', role: 'antagonist', strainAtMax: 24, distalFollow: 0.72, fiberAxis: 'x_out', note: '强力内收拮抗肌，外展时明显拉长'},
      {id: 'FJ1446', name: '右胸大肌腹部', role: 'antagonist', strainAtMax: 28, distalFollow: 0.72, fiberAxis: 'x_out', note: '下束随上臂抬举大幅舒张伸展'},
      {id: 'FJ1507', name: '右大圆肌', role: 'antagonist', strainAtMax: 26, distalFollow: 0.76, fiberAxis: 'x_out', note: '内收后伸拮抗肌，外展时被拉紧'},
      {id: 'FJ1504', name: '右肩胛下肌', role: 'antagonist', strainAtMax: 16, distalFollow: 0.68, fiberAxis: 'x_out', note: '肩袖前壁稳定肌，随外展轻度拉伸'},
      {id: 'FJ1508', name: '右小圆肌', role: 'antagonist', strainAtMax: 14, distalFollow: 0.70, fiberAxis: 'x_out', note: '外旋稳定肱骨头'},
    ],
  },
  {
    id: 'shoulder_flex',
    title: '肩关节前屈',
    shortTitle: '肩前屈',
    subtitle: '盂肱关节矢状面前举与后伸',
    positiveLabel: '前屈',
    minDeg: 0,
    maxDeg: 120,
    defaultDeg: 75,
    pivot: [-0.168, 1.388, -0.026],
    axis: [-1, 0, 0],
    focusCenter: [-0.19, 1.32, 0.02],
    focusRadius: 0.30,
    cameraDir: [-0.88, 0.14, 0.45],
    proximalBoneIds: ['FJ3384', 'FJ3362', 'FJ3290', 'FJ3178'],
    distalBoneIds: ['FJ3368', 'FJ3391', 'FJ3349'],
    extraDistalBoneFilter: p =>
      p.system === 'skeletal' &&
      p.name.includes('右') &&
      p.bounds[1][1] < 0.90 &&
      p.bounds[0][0] < -0.18,
    muscles: [
      {id: 'FJ1468', name: '右三角肌锁骨部', role: 'agonist', strainAtMax: -28, distalFollow: 0.90, note: '肩关节前屈主原动肌'},
      {id: 'FJ1447', name: '右胸大肌锁骨部', role: 'agonist', strainAtMax: -20, distalFollow: 0.72, fiberAxis: 'x_out', note: '前屈 0°–60° 强力原动肌'},
      {id: 'FJ1488', name: '右喙肱肌', role: 'synergist', strainAtMax: -22, distalFollow: 0.85, note: '协助屈肩并内收肱骨'},
      {id: 'FJ1478', name: '右肱二头肌长头', role: 'synergist', strainAtMax: -14, distalFollow: 0.92, note: '跨肩关节协助前屈并压低肱骨头'},
      {id: 'FJ1512', name: '右肱二头肌短头', role: 'synergist', strainAtMax: -16, distalFollow: 0.90, note: '起自喙突，协同屈肩'},
      {id: 'FJ1513', name: '右三角肌斜方体部', role: 'antagonist', strainAtMax: 22, distalFollow: 0.85, note: '后束伸肩拮抗肌，前屈时拉长'},
      {id: 'FJ1507', name: '右大圆肌', role: 'antagonist', strainAtMax: 26, distalFollow: 0.74, fiberAxis: 'x_out', note: '后伸拮抗肌，前举时强烈拉伸'},
      {id: 'FJ1500', name: '右冈下肌', role: 'antagonist', strainAtMax: 16, distalFollow: 0.68, fiberAxis: 'x_out', note: '肩袖后壁随前屈舒张拉伸'},
      {id: 'FJ1479', name: '右肱三头肌长头', role: 'antagonist', strainAtMax: 19, distalFollow: 0.88, note: '起自盂下结节，屈肩时被拉长'},
    ],
  },
  {
    id: 'knee_flex',
    title: '膝关节屈伸',
    shortTitle: '膝屈伸',
    subtitle: '股胫 / 髌股关节屈曲与伸膝（含髌骨滑车联动）',
    positiveLabel: '屈膝',
    minDeg: 0,
    maxDeg: 125,
    defaultDeg: 75,
    pivot: [-0.082, 0.452, -0.022],
    axis: [1, 0, 0],
    focusCenter: [-0.08, 0.48, -0.02],
    focusRadius: 0.34,
    cameraDir: [-0.90, 0.12, 0.42],
    proximalBoneIds: ['FJ3365', 'FJ3152'],
    distalBoneIds: ['FJ3387', 'FJ3366'],
    patellaId: 'FJ3381',
    extraDistalBoneFilter: p =>
      p.system === 'skeletal' &&
      p.name.includes('右') &&
      p.bounds[1][1] < 0.10,
    muscles: [
      {id: 'FJ1395', name: '右股二头肌长头', role: 'agonist', strainAtMax: -24, distalFollow: 0.86, note: '腘绳肌外侧主屈膝原动肌'},
      {id: 'FJ1444', name: '右股二头肌短头', role: 'agonist', strainAtMax: -22, distalFollow: 0.88, note: '单关节屈膝原动肌'},
      {id: 'FJ1436', name: '右半腱肌', role: 'agonist', strainAtMax: -26, distalFollow: 0.88, note: '鹅足内侧屈膝并内旋小腿'},
      {id: 'FJ1435', name: '右半膜肌', role: 'agonist', strainAtMax: -22, distalFollow: 0.86, note: '深层内侧腘绳肌主屈膝肌'},
      {id: 'FJ1430', name: '右腘肌', role: 'synergist', strainAtMax: -18, distalFollow: 0.90, note: '“解锁”完全伸直的膝关节启动屈膝'},
      {id: 'FJ1434', name: '右缝匠肌', role: 'synergist', strainAtMax: -14, distalFollow: 0.82, note: '鹅足浅层协助屈膝'},
      {id: 'FJ1421', name: '右股薄肌', role: 'synergist', strainAtMax: -16, distalFollow: 0.84, note: '内侧协同屈膝与内旋'},
      {id: 'FJ1433', name: '右股直肌', role: 'antagonist', strainAtMax: 22, distalFollow: 0.62, note: '股四头肌前表层，绕髌骨大幅拉长'},
      {id: 'FJ1442', name: '右股外侧肌', role: 'antagonist', strainAtMax: 21, distalFollow: 0.65, note: '屈膝时经髌腱强力拉伸（伸膝原动肌）'},
      {id: 'FJ1443', name: '右股内侧肌', role: 'antagonist', strainAtMax: 20, distalFollow: 0.68, note: 'VMO 稳定髌骨轨迹，屈膝时拉长'},
      {id: 'FJ1441', name: '右股中间肌', role: 'antagonist', strainAtMax: 19, distalFollow: 0.64, note: '深层伸膝拮抗肌，随屈膝舒张拉伸'},
    ],
  },
  {
    id: 'hip_flex',
    title: '髋关节前屈',
    shortTitle: '髋屈伸',
    subtitle: '髋关节矢状面屈髋抬腿与后伸',
    positiveLabel: '屈髋',
    minDeg: 0,
    maxDeg: 95,
    defaultDeg: 60,
    pivot: [-0.085, 0.890, -0.022],
    axis: [-1, 0, 0],
    focusCenter: [-0.08, 0.78, 0.02],
    focusRadius: 0.36,
    cameraDir: [-0.88, 0.14, 0.45],
    proximalBoneIds: ['FJ3152'],
    distalBoneIds: ['FJ3365', 'FJ3381', 'FJ3387', 'FJ3366'],
    extraDistalBoneFilter: p =>
      p.system === 'skeletal' &&
      p.name.includes('右') &&
      p.bounds[1][1] < 0.10,
    muscles: [
      {id: 'FJ1431', name: '右腰大肌', role: 'agonist', strainAtMax: -24, distalFollow: 0.78, note: '最深层强力屈髋原动肌（止于小转子）'},
      {id: 'FJ1422', name: '右髂肌', role: 'agonist', strainAtMax: -26, distalFollow: 0.82, note: '与腰大肌合称髂腰肌，主导抬腿'},
      {id: 'FJ1433', name: '右股直肌', role: 'agonist', strainAtMax: -20, distalFollow: 0.90, note: '起自髂前下棘，双关节强力屈髋'},
      {id: 'FJ1434', name: '右缝匠肌', role: 'synergist', strainAtMax: -19, distalFollow: 0.90, note: '协助屈髋、外展与外旋'},
      {id: 'FJ1438', name: '右阔筋膜张肌', role: 'synergist', strainAtMax: -22, distalFollow: 0.86, note: '协助屈髋并紧张髂胫束'},
      {id: 'FJ1427', name: '右耻骨肌', role: 'synergist', strainAtMax: -20, distalFollow: 0.82, note: '前内侧屈髋兼内收协同肌'},
      {id: 'FJ1418', name: '右臀大肌', role: 'antagonist', strainAtMax: 24, distalFollow: 0.72, note: '最强伸髋拮抗肌，屈髋时显著拉伸'},
      {id: 'FJ1395', name: '右股二头肌长头', role: 'antagonist', strainAtMax: 20, distalFollow: 0.88, note: '起自坐骨结节，屈髋时大幅拉长'},
      {id: 'FJ1436', name: '右半腱肌', role: 'antagonist', strainAtMax: 18, distalFollow: 0.88, note: '后群伸髋拮抗肌，直腿抬高时绷紧'},
      {id: 'FJ1435', name: '右半膜肌', role: 'antagonist', strainAtMax: 19, distalFollow: 0.88, note: '后群伸髋拮抗肌，随屈髋舒张拉长'},
      {id: 'FJ1403', name: '右大收肌', role: 'antagonist', strainAtMax: 14, distalFollow: 0.82, note: '后部纤维协助伸髋，屈髋时拉伸'},
    ],
  },
  {
    id: 'ankle_flex',
    title: '踝关节背屈 / 跖屈',
    shortTitle: '踝屈伸',
    subtitle: '距小腿关节勾脚（背屈）与踩脚（跖屈）双向拮抗反转',
    positiveLabel: '背屈（勾脚）',
    negativeLabel: '跖屈（踩脚）',
    minDeg: -38,
    maxDeg: 25,
    defaultDeg: 0,
    pivot: [-0.072, 0.068, -0.026],
    axis: [-1, 0, 0],
    focusCenter: [-0.07, 0.21, -0.01],
    focusRadius: 0.24,
    cameraDir: [-0.90, 0.14, 0.42],
    proximalBoneIds: ['FJ3387', 'FJ3366'],
    distalBoneIds: ['FJ3385', 'FJ3360'],
    extraDistalBoneFilter: p =>
      p.system === 'skeletal' &&
      p.name.includes('右') &&
      p.bounds[1][1] < 0.085 &&
      p.id !== 'FJ3387' &&
      p.id !== 'FJ3366',
    muscles: [
      {id: 'FJ1439', name: '右胫骨前肌', role: 'agonist', strainAtMax: -18, strainAtMin: 19, distalFollow: 0.88, note: '勾脚背屈主原动肌；踩脚跖屈时被拉长'},
      {id: 'FJ1406', name: '右趾长伸肌', role: 'synergist', strainAtMax: -16, strainAtMin: 17, distalFollow: 0.90, note: '协同背屈踝关节并伸展足趾'},
      {id: 'FJ1394', name: '右腓肠肌外侧头', role: 'antagonist', strainAtMax: 20, strainAtMin: -22, distalFollow: 0.80, note: '跖屈蹬地主原动肌；勾脚背屈时强烈拉伸'},
      {id: 'FJ1397', name: '右腓肠肌内侧头', role: 'antagonist', strainAtMax: 20, strainAtMin: -22, distalFollow: 0.80, note: '与外侧头汇合跟腱，跖屈时显著隆起'},
      {id: 'FJ1437', name: '右比目鱼肌', role: 'antagonist', strainAtMax: 18, strainAtMin: -20, distalFollow: 0.84, note: '深层耐力型跖屈主肌（抗重力姿势肌）'},
      {id: 'FJ1440', name: '右胫骨后肌', role: 'antagonist', strainAtMax: 13, strainAtMin: -14, distalFollow: 0.86, note: '跖屈兼维持足弓内翻'},
      {id: 'FJ1414', name: '右趾长屈肌', role: 'antagonist', strainAtMax: 12, strainAtMin: -13, distalFollow: 0.88, note: '协同跖屈并屈足趾'},
      {id: 'FJ1410', name: '右腓骨长肌', role: 'antagonist', strainAtMax: 11, strainAtMin: -12, distalFollow: 0.88, note: '外侧群辅助跖屈与足外翻'},
    ],
  },
];

export function getMotionPreset(id: JointMotionId): JointMotionPreset {
  return JOINT_MOTIONS.find(m => m.id === id) ?? JOINT_MOTIONS[0];
}

/**
 * Compute real-time muscle strain (%) at angleDeg:
 *   negative -> concentric shortening (contraction / bulge)
 *   positive -> eccentric lengthening (relaxation / stretch)
 */
export function computeMuscleStrain(spec: MotionMuscleSpec, angleDeg: number, preset: JointMotionPreset): number {
  if (angleDeg >= 0) {
    const t = preset.maxDeg > 0 ? Math.min(1, angleDeg / preset.maxDeg) : 0;
    return spec.strainAtMax * t;
  }
  const tNeg = preset.minDeg < 0 ? Math.min(1, angleDeg / preset.minDeg) : 0;
  const targetMin = spec.strainAtMin ?? -spec.strainAtMax * 0.7;
  return targetMin * tNeg;
}

export function classifyMuscleState(strainPct: number): {
  kind: 'contract' | 'stretch' | 'neutral';
  label: string;
} {
  if (strainPct <= -1.5) return {kind: 'contract', label: '向心收缩'};
  if (strainPct >= 1.5) return {kind: 'stretch', label: '舒张拉伸'};
  return {kind: 'neutral', label: '静息状态'};
}

export function collectMotionParts(atlas: Atlas, preset: JointMotionPreset) {
  const byId = new Map(atlas.parts.map(p => [p.id, p]));
  const proximal = preset.proximalBoneIds.filter(id => byId.has(id));
  const distalSet = new Set(preset.distalBoneIds.filter(id => byId.has(id)));
  if (preset.extraDistalBoneFilter) {
    for (const p of atlas.parts) {
      if (preset.extraDistalBoneFilter(p)) distalSet.add(p.id);
    }
  }
  const muscles = preset.muscles.filter(m => byId.has(m.id));
  const patellaId = preset.patellaId && byId.has(preset.patellaId) ? preset.patellaId : null;
  const allActiveIds = new Set<string>([
    ...proximal,
    ...distalSet,
    ...muscles.map(m => m.id),
    ...(patellaId ? [patellaId] : []),
  ]);
  return {
    proximalIds: proximal,
    distalIds: [...distalSet],
    patellaId,
    muscles,
    allActiveIds,
  };
}
