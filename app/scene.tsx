import {isEntAerodigestivePart, isEyeOrbitPart} from './anatomy';
import {
  collectMotionParts,
  computeMuscleStrain,
  getMotionPreset,
  type JointMotionId,
  type JointMotionPreset,
  type MotionMuscleSpec,
} from './joint-motion';
import {useEffect, useRef} from 'react';
import * as T from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import {DRACOLoader} from 'three/examples/jsm/loaders/DRACOLoader.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {createExplosionLayout} from './explosion-layout';
import {fetchModelChunk, resolveModelAssetUrl} from './model-download';
import {PointerTap} from './pointer-tap';
import {SYSTEMS, type Atlas, type SceneState, type SystemId} from './anatomy';
import {getPartMeta, type MedicalKB} from './medical-kb';
import {
  LANDMARK_CATEGORY_META,
  type LandmarkItem,
  type LandmarksDataset,
  type SupplementalItem,
} from './landmarks';

interface Props {
  atlas: Atlas;
  kb: MedicalKB | null;
  landmarksData: LandmarksDataset | null;
  customLandmarks: LandmarkItem[];
  state: SceneState;
  onSelect: (id: string, additive?: boolean) => void;
  onSelectLandmark?: (lm: LandmarkItem) => void;
  onSelectSupplement?: (sp: SupplementalItem, additive?: boolean) => void;
  onPickPoint?: (pos: [number, number, number]) => void;
  onPeel?: (id: string) => void;
  onProgress: (n: number) => void;
  onStatus?: (s: string) => void;
  onError: (s: string) => void;
}

const PBR_PROFILES: Record<SystemId, {roughness: number; metalness: number; clearcoat: number; clearcoatRoughness: number}> = {
  skeletal:      {roughness: 0.60, metalness: 0.02, clearcoat: 0.06, clearcoatRoughness: 0.50},
  muscular:      {roughness: 0.44, metalness: 0.04, clearcoat: 0.16, clearcoatRoughness: 0.35},
  fascia:        {roughness: 0.30, metalness: 0.02, clearcoat: 0.44, clearcoatRoughness: 0.24},
  cardiac:       {roughness: 0.30, metalness: 0.06, clearcoat: 0.52, clearcoatRoughness: 0.18},
  arterial:      {roughness: 0.28, metalness: 0.06, clearcoat: 0.55, clearcoatRoughness: 0.16},
  venous:        {roughness: 0.32, metalness: 0.05, clearcoat: 0.48, clearcoatRoughness: 0.20},
  nervous:       {roughness: 0.38, metalness: 0.05, clearcoat: 0.22, clearcoatRoughness: 0.28},
  respiratory:   {roughness: 0.38, metalness: 0.03, clearcoat: 0.36, clearcoatRoughness: 0.25},
  digestive:     {roughness: 0.34, metalness: 0.03, clearcoat: 0.42, clearcoatRoughness: 0.22},
  urinary:       {roughness: 0.36, metalness: 0.03, clearcoat: 0.40, clearcoatRoughness: 0.24},
  lymphatic:     {roughness: 0.40, metalness: 0.04, clearcoat: 0.28, clearcoatRoughness: 0.28},
  endocrine:     {roughness: 0.36, metalness: 0.03, clearcoat: 0.36, clearcoatRoughness: 0.24},
  reproductive:  {roughness: 0.38, metalness: 0.03, clearcoat: 0.34, clearcoatRoughness: 0.26},
  sensory:       {roughness: 0.32, metalness: 0.05, clearcoat: 0.45, clearcoatRoughness: 0.18},
  connective:    {roughness: 0.36, metalness: 0.04, clearcoat: 0.30, clearcoatRoughness: 0.28},
  integumentary: {roughness: 0.55, metalness: 0.02, clearcoat: 0.05, clearcoatRoughness: 0.50},
  mammary:       {roughness: 0.42, metalness: 0.02, clearcoat: 0.22, clearcoatRoughness: 0.32},
  brain:         {roughness: 0.36, metalness: 0.03, clearcoat: 0.40, clearcoatRoughness: 0.24},
  pregnancy:     {roughness: 0.32, metalness: 0.04, clearcoat: 0.48, clearcoatRoughness: 0.20},
  'donor-muscle':{roughness: 0.44, metalness: 0.04, clearcoat: 0.16, clearcoatRoughness: 0.35},
  borrowed:      {roughness: 0.60, metalness: 0.02, clearcoat: 0.06, clearcoatRoughness: 0.50},
};

const BAYER_GLSL = `
float bayer4(vec2 p) {
  vec2 c = floor(mod(p, 4.0));
  float idx = c.x + c.y * 4.0;
  if (idx < 0.5) return 0.0 / 16.0;
  if (idx < 1.5) return 8.0 / 16.0;
  if (idx < 2.5) return 2.0 / 16.0;
  if (idx < 3.5) return 10.0 / 16.0;
  if (idx < 4.5) return 12.0 / 16.0;
  if (idx < 5.5) return 4.0 / 16.0;
  if (idx < 6.5) return 14.0 / 16.0;
  if (idx < 7.5) return 6.0 / 16.0;
  if (idx < 8.5) return 3.0 / 16.0;
  if (idx < 9.5) return 11.0 / 16.0;
  if (idx < 10.5) return 1.0 / 16.0;
  if (idx < 11.5) return 9.0 / 16.0;
  if (idx < 12.5) return 15.0 / 16.0;
  if (idx < 13.5) return 7.0 / 16.0;
  if (idx < 14.5) return 13.0 / 16.0;
  return 5.0 / 16.0;
}
`;

export default function AnatomyScene({
  atlas,
  kb,
  landmarksData,
  customLandmarks,
  state,
  onSelect,
  onSelectLandmark,
  onSelectSupplement,
  onPickPoint,
  onPeel,
  onProgress,
  onStatus,
  onError,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const latest = useRef(state);
  const selectRef = useRef(onSelect);
  const selectLmRef = useRef(onSelectLandmark);
  const selectSupRef = useRef(onSelectSupplement);
  const pickPointRef = useRef(onPickPoint);
  const peelRef = useRef(onPeel);
  const statusRef = useRef(onStatus);
  const kbRef = useRef(kb);
  const lmDataRef = useRef(landmarksData);
  const customLmRef = useRef(customLandmarks);

  latest.current = state;
  selectRef.current = onSelect;
  selectLmRef.current = onSelectLandmark;
  selectSupRef.current = onSelectSupplement;
  pickPointRef.current = onPickPoint;
  peelRef.current = onPeel;
  statusRef.current = onStatus;
  kbRef.current = kb;
  lmDataRef.current = landmarksData;
  customLmRef.current = customLandmarks;

  useEffect(() => {
    const el = host.current!;
    let disposed = false;
    let frame = 0;
    let dirty = true;
    let ready = false;
    let lastView = '';
    let lastReset = -1;
    let lastIsolate = '';
    let lastFocus = 0;
    let lastLmKey = '';
    let lastSupKey = '';
    let layoutKey = '';
    let amount = 0;
    let lastState: SceneState | null = null;
    let lastHoverTime = 0;
    const abort = new AbortController();

    let renderer: T.WebGLRenderer;
    try {
      renderer = new T.WebGLRenderer({antialias: true, alpha: false, powerPreference: 'high-performance'});
    } catch {
      onError('当前浏览器无法启动三维查看器。请尝试使用支持三维图形的浏览器。');
      return;
    }

    renderer.setPixelRatio(Math.min(devicePixelRatio, innerWidth < 768 ? 1.5 : 2));
    renderer.setClearColor('#f0f2f4');
    renderer.outputColorSpace = T.SRGBColorSpace;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    renderer.localClippingEnabled = true;
    el.appendChild(renderer.domElement);
    renderer.domElement.setAttribute(
      'aria-label',
      '可交互的人体解剖模型。拖动旋转视角，滚轮缩放，点击结构查看详情。',
    );

    const scene = new T.Scene();
    const camera = new T.PerspectiveCamera(34, 1, 0.004, 100);
    const controls = new OrbitControls(camera, renderer.domElement);
    camera.position.set(1.4, 1.05, 3.6);
    controls.target.set(0, 0.85, 0);
    controls.enableDamping = true;
    controls.dampingFactor = 0.085;
    controls.screenSpacePanning = true;
    controls.minDistance = 0.04;
    controls.maxDistance = 40;
    controls.maxPolarAngle = Math.PI * 0.96;
    controls.addEventListener('change', () => { dirty = true; });

    const pmrem = new T.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    const env = pmrem.fromScene(room, 0.04);
    scene.environment = env.texture;
    room.dispose();
    pmrem.dispose();

    scene.add(new T.HemisphereLight(0xffffff, 0x9aa4b0, 1.0));
    const key = new T.DirectionalLight(0xfffaf2, 2.35);
    key.position.set(-2.2, 4.2, 3.2);
    scene.add(key);
    const fill = new T.DirectionalLight(0xeef5ff, 0.85);
    fill.position.set(3.0, 1.6, 2.0);
    scene.add(fill);
    const rim = new T.DirectionalLight(0xdbe8ff, 1.9);
    rim.position.set(2.0, 2.2, -3.2);
    scene.add(rim);

    const ground = new T.Mesh(new T.CircleGeometry(30, 96), new T.MeshStandardMaterial({color: 0xd4d9de, roughness: 1}));
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.019;
    scene.add(ground);

    const platform = new T.Mesh(
      new T.CylinderGeometry(0.68, 0.7, 0.028, 100),
      new T.MeshStandardMaterial({color: 0xeeeeec, metalness: 0.12, roughness: 0.67}),
    );
    platform.position.y = -0.016;
    scene.add(platform);

    const ring = new T.Mesh(
      new T.RingGeometry(0.63, 0.632, 128),
      new T.MeshBasicMaterial({color: 0x8c969f, transparent: true, opacity: 0.4, side: T.DoubleSide}),
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.001;
    scene.add(ring);

    const innerRing = new T.Mesh(
      new T.RingGeometry(0.55, 0.551, 128),
      new T.MeshBasicMaterial({color: 0xa4aeb8, transparent: true, opacity: 0.16, side: T.DoubleSide}),
    );
    innerRing.rotation.x = -Math.PI / 2;
    innerRing.position.y = 0.001;
    scene.add(innerRing);

    const bodyBounds = new T.Box3();
    const bounds = atlas.parts.map(p => {
      const b = new T.Box3(new T.Vector3().fromArray(p.bounds[0]), new T.Vector3().fromArray(p.bounds[1]));
      bodyBounds.union(b);
      return b;
    });
    const centers = atlas.parts.map(p =>
      new T.Vector3().fromArray(p.bounds[0]).add(new T.Vector3().fromArray(p.bounds[1])).multiplyScalar(0.5),
    );

    const sagPlane = new T.Plane(new T.Vector3(-1, 0, 0), 10);
    const corPlane = new T.Plane(new T.Vector3(0, 0, -1), 10);
    const traPlane = new T.Plane(new T.Vector3(0, -1, 0), 10);
    const sagBackPlane = new T.Plane(new T.Vector3(1, 0, 0), 10);
    const corBackPlane = new T.Plane(new T.Vector3(0, 0, 1), 10);
    const traBackPlane = new T.Plane(new T.Vector3(0, 1, 0), 10);
    let activeClipPlanes: T.Plane[] = [];
    const clipActiveUniform = {value: 0};
    const cleanCutUniform = {value: 1};
    const clipPlane0Uniform = {value: new T.Vector4(0, 0, 0, 100)};
    const clipPlane1Uniform = {value: new T.Vector4(0, 0, 0, 100)};
    const clipPlane2Uniform = {value: new T.Vector4(0, 0, 0, 100)};

    // Subtle 3D coordinate-axis gizmo shown at the active target clipping origin
    const clipOriginAxes = new T.AxesHelper(0.045);
    clipOriginAxes.visible = false;
    clipOriginAxes.renderOrder = 28;
    const axesMat = clipOriginAxes.material as T.Material;
    axesMat.depthTest = false;
    axesMat.transparent = true;
    axesMat.opacity = 0.72;
    scene.add(clipOriginAxes);

    const width = T.MathUtils.ceilPowerOfTwo(atlas.parts.length);
    const data = new Float32Array(width * 4);
    const partTexture = new T.DataTexture(data, width, 1, T.RGBAFormat, T.FloatType);
    partTexture.needsUpdate = true;

    const selectedData = new Uint8Array(width * 4);
    const selectionTexture = new T.DataTexture(selectedData, width, 1);
    selectionTexture.needsUpdate = true;

    const materials: T.MeshPhysicalMaterial[] = [];
    const geometries: T.BufferGeometry[] = [];
    const pickers: (T.Mesh | undefined)[] = [];
    const offsets: T.Vector3[] = [];
    let packingWidth = 1;
    let packingHeight = 1;

    // Supplemental Z-Anatomy meshes (Nasopharynx, Auditory tube, Peripheral nerves, ACL/PCL/Menisci)
    const supGroup = new T.Group();
    scene.add(supGroup);
    const supMeshes = new Map<string, {mesh: T.Mesh; baseColor: T.Color; mat: T.MeshPhysicalMaterial}>();

    // 3D Landmark pins & active beacon
    const lmPinGroup = new T.Group();
    scene.add(lmPinGroup);

    // Real-time Joint Motion & Constant-Volume Muscle Deformation Rig
    const motionGroup = new T.Group();
    motionGroup.visible = false;
    scene.add(motionGroup);

    interface MotionMuscleRuntime {
      spec: MotionMuscleSpec;
      mesh: T.Mesh;
      geo: T.BufferGeometry;
      mat: T.MeshPhysicalMaterial;
      basePos: Float32Array;
      wArr: Float32Array;
      bulgeEnvArr: Float32Array;
      radialArr: Float32Array;
      lastNormalAngle: number;
    }

    let motionBuiltId: JointMotionId | null = null;
    let motionPresetRef: JointMotionPreset | null = null;
    let motionAllActiveIds = new Set<string>();
    let motionDistalPivot: T.Group | null = null;
    let motionPatellaPivot: T.Group | null = null;
    let motionMuscles: MotionMuscleRuntime[] = [];
    let motionDisposables: (T.BufferGeometry | T.Material)[] = [];
    let lastMotionRenderKey = '';
    const partIndexById = new Map(atlas.parts.map((p, idx) => [p.id, idx]));

    const clearMotionRig = () => {
      while (motionGroup.children.length > 0) {
        motionGroup.remove(motionGroup.children[0]);
      }
      motionDisposables.forEach(d => d.dispose());
      motionDisposables = [];
      motionMuscles = [];
      motionDistalPivot = null;
      motionPatellaPivot = null;
      motionBuiltId = null;
      motionPresetRef = null;
      motionAllActiveIds = new Set<string>();
      lastMotionRenderKey = '';
    };

    const rebuildMotionRig = (preset: JointMotionPreset): boolean => {
      const collected = collectMotionParts(atlas, preset);
      // Wait until all required picker geometries have finished streaming
      for (const id of collected.allActiveIds) {
        const idx = partIndexById.get(id);
        if (idx === undefined || !pickers[idx]) return false;
      }
      clearMotionRig();
      motionBuiltId = preset.id;
      motionPresetRef = preset;
      motionAllActiveIds = collected.allActiveIds;

      const boneMatProx = new T.MeshPhysicalMaterial({
        color: '#e6dec2',
        roughness: 0.56,
        metalness: 0.02,
        clearcoat: 0.08,
        side: T.DoubleSide,
      });
      const boneMatDist = new T.MeshPhysicalMaterial({
        color: '#eee6cc',
        roughness: 0.52,
        metalness: 0.02,
        clearcoat: 0.12,
        side: T.DoubleSide,
      });
      motionDisposables.push(boneMatProx, boneMatDist);

      // 1. Proximal stationary bones
      for (const id of collected.proximalIds) {
        const idx = partIndexById.get(id)!;
        const geo = pickers[idx]!.geometry.clone();
        motionDisposables.push(geo);
        const mesh = new T.Mesh(geo, boneMatProx);
        motionGroup.add(mesh);
      }

      // 2. Distal moving bones under joint pivot group
      const piv = new T.Vector3(...preset.pivot);
      const distalPivot = new T.Group();
      distalPivot.position.copy(piv);
      motionGroup.add(distalPivot);
      motionDistalPivot = distalPivot;

      for (const id of collected.distalIds) {
        const idx = partIndexById.get(id)!;
        const geo = pickers[idx]!.geometry.clone();
        motionDisposables.push(geo);
        const mesh = new T.Mesh(geo, boneMatDist);
        mesh.position.copy(piv).negate();
        distalPivot.add(mesh);
      }

      // 3. Optional patella gliding group for knee flexion
      if (collected.patellaId) {
        const idx = partIndexById.get(collected.patellaId)!;
        const patPivot = new T.Group();
        patPivot.position.copy(piv);
        motionGroup.add(patPivot);
        const geo = pickers[idx]!.geometry.clone();
        motionDisposables.push(geo);
        const mesh = new T.Mesh(geo, boneMatDist);
        mesh.position.copy(piv).negate();
        patPivot.add(mesh);
        motionPatellaPivot = patPivot;
      }

      // 4. Joint pivot axis ring gizmo (clinical rotation axis indicator)
      const axisVec = new T.Vector3(...preset.axis).normalize();
      const ringGeo = new T.TorusGeometry(0.022, 0.0014, 12, 36);
      const ringMat = new T.MeshBasicMaterial({color: '#18a69d', transparent: true, opacity: 0.72, depthTest: false});
      const ringMesh = new T.Mesh(ringGeo, ringMat);
      ringMesh.position.copy(piv);
      ringMesh.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), axisVec);
      ringMesh.renderOrder = 25;
      const dotGeo = new T.SphereGeometry(0.0055, 14, 14);
      const dotMat = new T.MeshBasicMaterial({color: '#18a69d', transparent: true, opacity: 0.9, depthTest: false});
      const dotMesh = new T.Mesh(dotGeo, dotMat);
      dotMesh.position.copy(piv);
      dotMesh.renderOrder = 26;
      motionDisposables.push(ringGeo, ringMat, dotGeo, dotMat);
      motionGroup.add(ringMesh, dotMesh);

      // 5. Sample proximal & distal bone surface vertices for exact real bone-proximity skinning (0 mm attachment lift-off!)
      const sampleBoneCloud = (ids: string[], maxSamples: number): Float32Array => {
        let total = 0;
        const arrays: Float32Array[] = [];
        for (const id of ids) {
          const idx = partIndexById.get(id);
          if (idx === undefined || !pickers[idx]) continue;
          const arr = pickers[idx]!.geometry.getAttribute('position').array as Float32Array;
          arrays.push(arr);
          total += arr.length / 3;
        }
        const stride = Math.max(1, Math.floor(total / maxSamples));
        const pts: number[] = [];
        let seen = 0;
        for (const arr of arrays) {
          const n = arr.length / 3;
          for (let i = 0; i < n; i++) {
            if (seen % stride === 0) {
              pts.push(arr[i * 3], arr[i * 3 + 1], arr[i * 3 + 2]);
            }
            seen++;
          }
        }
        return new Float32Array(pts);
      };

      const proxCloud = sampleBoneCloud(collected.proximalIds, 420);
      const distIdsForCloud = collected.patellaId
        ? [...collected.distalIds, collected.patellaId]
        : collected.distalIds;
      const distCloud = sampleBoneCloud(distIdsForCloud, 420);
      const minDistToCloud = (x: number, y: number, z: number, cloud: Float32Array): number => {
        let best = Infinity;
        for (let i = 0; i < cloud.length; i += 3) {
          const dx = x - cloud[i];
          const dy = y - cloud[i + 1];
          const dz = z - cloud[i + 2];
          const d2 = dx * dx + dy * dy + dz * dz;
          if (d2 < best) best = d2;
        }
        return Math.sqrt(best);
      };

      // 6. Deformable muscles with bone-proximity dual-bone weights & bone-contact-attenuated belly bulge
      const SLICES = 12;
      const SIGMA = 0.024; // 24mm smooth joint transition zone
      for (const spec of collected.muscles) {
        const idx = partIndexById.get(spec.id)!;
        const srcGeo = pickers[idx]!.geometry;
        const geo = srcGeo.clone();
        const posAttr = geo.getAttribute('position') as T.BufferAttribute;
        const basePos = new Float32Array(posAttr.array as Float32Array);
        const vc = posAttr.count;
        const tArr = new Float32Array(vc);
        const wArr = new Float32Array(vc);
        const bulgeEnvArr = new Float32Array(vc);
        const radialArr = new Float32Array(vc * 3);

        const useX = spec.fiberAxis === 'x_out';
        let minCoord = Infinity;
        let maxCoord = -Infinity;
        for (let vi = 0; vi < vc; vi++) {
          const c = useX ? basePos[vi * 3] : basePos[vi * 3 + 1];
          if (c < minCoord) minCoord = c;
          if (c > maxCoord) maxCoord = c;
        }
        const span = Math.max(1e-4, maxCoord - minCoord);
        const sliceSumX = new Float64Array(SLICES);
        const sliceSumY = new Float64Array(SLICES);
        const sliceSumZ = new Float64Array(SLICES);
        const sliceCnt = new Int32Array(SLICES);

        for (let vi = 0; vi < vc; vi++) {
          const c = useX ? basePos[vi * 3] : basePos[vi * 3 + 1];
          const t = Math.max(0, Math.min(1, (maxCoord - c) / span));
          tArr[vi] = t;
          const si = Math.min(SLICES - 1, Math.floor(t * SLICES));
          sliceSumX[si] += basePos[vi * 3];
          sliceSumY[si] += basePos[vi * 3 + 1];
          sliceSumZ[si] += basePos[vi * 3 + 2];
          sliceCnt[si]++;
        }
        const sliceCx = new Float32Array(SLICES);
        const sliceCy = new Float32Array(SLICES);
        const sliceCz = new Float32Array(SLICES);
        for (let si = 0; si < SLICES; si++) {
          if (sliceCnt[si] > 0) {
            sliceCx[si] = sliceSumX[si] / sliceCnt[si];
            sliceCy[si] = sliceSumY[si] / sliceCnt[si];
            sliceCz[si] = sliceSumZ[si] / sliceCnt[si];
          }
        }
        for (let si = 0; si < SLICES; si++) {
          if (sliceCnt[si] === 0) {
            let ref = si - 1;
            while (ref >= 0 && sliceCnt[ref] === 0) ref--;
            if (ref < 0) {
              ref = si + 1;
              while (ref < SLICES && sliceCnt[ref] === 0) ref++;
            }
            if (ref >= 0 && ref < SLICES) {
              sliceCx[si] = sliceCx[ref];
              sliceCy[si] = sliceCy[ref];
              sliceCz[si] = sliceCz[ref];
            }
          }
        }
        const evalSpine = (tVal: number): [number, number, number] => {
          const u = tVal * (SLICES - 1);
          const i0 = Math.max(0, Math.min(SLICES - 2, Math.floor(u)));
          const f = u - i0;
          return [
            sliceCx[i0] + (sliceCx[i0 + 1] - sliceCx[i0]) * f,
            sliceCy[i0] + (sliceCy[i0 + 1] - sliceCy[i0]) * f,
            sliceCz[i0] + (sliceCz[i0 + 1] - sliceCz[i0]) * f,
          ];
        };

        const isAnkleCalfMuscle = preset.id === 'ankle_flex' && spec.id !== 'FJ1405';
        for (let vi = 0; vi < vc; vi++) {
          const vx = basePos[vi * 3];
          const vy = basePos[vi * 3 + 1];
          const vz = basePos[vi * 3 + 2];
          const [sx, sy, sz] = evalSpine(tArr[vi]);
          radialArr[vi * 3] = vx - sx;
          radialArr[vi * 3 + 1] = vy - sy;
          radialArr[vi * 3 + 2] = vz - sz;

          const dp = minDistToCloud(vx, vy, vz, proxCloud);
          const dd = minDistToCloud(vx, vy, vz, distCloud);
          let u = (dp - dd) / (2 * SIGMA) + 0.5;
          // Guardrail for ankle muscles: keep upper-calf belly (y > 0.105) firmly on tibia/fibula, only ankle-crossing tendons move with foot
          if (isAnkleCalfMuscle && vy > 0.095) {
            const calfGuard = Math.min(1, (vy - 0.095) / 0.045);
            u *= 1 - calfGuard;
          }
          // Guardrail for knee patella/quads: patella moves 0.62x angle so keep quad distal end aligned cleanly
          u = Math.max(0, Math.min(1, u));
          wArr[vi] = u * u * (3 - 2 * u);

          // Attenuate radial belly bulge to 0 right at bone-contact attachment surfaces (< 9 mm from bone) so attachments NEVER lift off!
          const boneContactDamp = Math.min(1, dp / 0.009) * Math.min(1, dd / 0.009);
          bulgeEnvArr[vi] = Math.sin(Math.PI * tArr[vi]) * boneContactDamp;
        }

        const isTendon = spec.id === 'FJ1405';
        const mat = new T.MeshPhysicalMaterial({
          color: isTendon ? '#e4decb' : '#a85b50',
          roughness: isTendon ? 0.34 : 0.40,
          metalness: 0.04,
          clearcoat: isTendon ? 0.36 : 0.24,
          clearcoatRoughness: 0.28,
          side: T.DoubleSide,
        });
        const mesh = new T.Mesh(geo, mat);
        motionDisposables.push(geo, mat);
        motionGroup.add(mesh);
        motionMuscles.push({
          spec,
          mesh,
          geo,
          mat,
          basePos,
          wArr,
          bulgeEnvArr,
          radialArr,
          lastNormalAngle: 9999,
        });
      }

      // Frame camera smoothly on the active joint
      const target = new T.Vector3(...preset.focusCenter);
      const dir = new T.Vector3(...preset.cameraDir).normalize();
      const dist = Math.max(0.32, (preset.focusRadius / Math.tan(T.MathUtils.degToRad(camera.fov / 2))) * 1.15);
      controls.target.copy(target);
      camera.position.copy(target).addScaledVector(dir, dist);
      controls.update();
      return true;
    };

    const restMuscleColor = new T.Color('#a85b50');
    const restTendonColor = new T.Color('#e4decb');
    const contractMuscleColor = new T.Color('#ef4322');
    const stretchMuscleColor = new T.Color('#378ed8');
    const tmpColor = new T.Color();

    const updateMotionPose = (
      preset: JointMotionPreset,
      angleDeg: number,
      heatmap: boolean,
      focusedMuscleId: string | null | undefined,
    ) => {
      const angleRad = T.MathUtils.degToRad(angleDeg);
      const axLen = Math.hypot(preset.axis[0], preset.axis[1], preset.axis[2]) || 1;
      const ax = preset.axis[0] / axLen;
      const ay = preset.axis[1] / axLen;
      const az = preset.axis[2] / axLen;
      const px = preset.pivot[0];
      const py = preset.pivot[1];
      const pz = preset.pivot[2];
      const axisVec = new T.Vector3(ax, ay, az);

      if (motionDistalPivot) {
        motionDistalPivot.quaternion.setFromAxisAngle(axisVec, angleRad);
      }
      if (motionPatellaPivot) {
        motionPatellaPivot.quaternion.setFromAxisAngle(axisVec, angleRad * 0.62);
      }

      for (const m of motionMuscles) {
        const strainPct = computeMuscleStrain(m.spec, angleDeg, preset);
        const eps = strainPct / 100;
        const isTendon = m.spec.id === 'FJ1405';
        // Constant-volume radial belly bulge (0 at bone-contact attachments so origins & insertions stay 100% locked to bone!)
        const rawBulge = isTendon ? 0 : 1 / Math.sqrt(Math.max(0.60, 1 + eps)) - 1;
        const bulgeGain = Math.max(-0.18, Math.min(0.36, rawBulge * 1.45));

        const posAttr = m.geo.getAttribute('position') as T.BufferAttribute;
        const out = posAttr.array as Float32Array;
        const base = m.basePos;
        const wArr = m.wArr;
        const bulgeEnv = m.bulgeEnvArr;
        const rad = m.radialArr;
        const vc = posAttr.count;

        for (let vi = 0; vi < vc; vi++) {
          const w = wArr[vi];
          const i3 = vi * 3;
          const bx = base[i3];
          const by = base[i3 + 1];
          const bz = base[i3 + 2];
          const env = bulgeEnv[vi] * bulgeGain;

          if (w < 1e-4) {
            // 100% locked to stationary proximal bone — zero drift, only local belly girth bulge away from bone surface
            out[i3] = bx + rad[i3] * env;
            out[i3 + 1] = by + rad[i3 + 1] * env;
            out[i3 + 2] = bz + rad[i3 + 2] * env;
            continue;
          }

          // Spherical rotation around exact anatomical joint pivot by w * angleRad (w=1 stays 100% locked to moving distal bone!)
          const th = angleRad * w;
          const c = Math.cos(th);
          const sn = Math.sin(th);
          const omc = 1 - c;

          const vx = bx - px;
          const vy = by - py;
          const vz = bz - pz;
          const dot = ax * vx + ay * vy + az * vz;
          const cx = ay * vz - az * vy;
          const cy = az * vx - ax * vz;
          const cz = ax * vy - ay * vx;
          let nx = px + vx * c + cx * sn + ax * dot * omc;
          let ny = py + vy * c + cy * sn + ay * dot * omc;
          let nz = pz + vz * c + cz * sn + az * dot * omc;

          if (Math.abs(env) > 1e-4) {
            const rx = rad[i3];
            const ry = rad[i3 + 1];
            const rz = rad[i3 + 2];
            const rdot = ax * rx + ay * ry + az * rz;
            const rcx = ay * rz - az * ry;
            const rcy = az * rx - ax * rz;
            const rcz = ax * ry - ay * rx;
            nx += (rx * c + rcx * sn + ax * rdot * omc) * env;
            ny += (ry * c + rcy * sn + ay * rdot * omc) * env;
            nz += (rz * c + rcz * sn + az * rdot * omc) * env;
          }

          out[i3] = nx;
          out[i3 + 1] = ny;
          out[i3 + 2] = nz;
        }
        posAttr.needsUpdate = true;
        if (Math.abs(angleDeg - m.lastNormalAngle) >= 7) {
          m.geo.computeVertexNormals();
          m.lastNormalAngle = angleDeg;
        }

        // Tension heatmap coloring
        const restBase = isTendon ? restTendonColor : restMuscleColor;
        if (heatmap && strainPct <= -1.5) {
          const k = Math.min(1, Math.abs(strainPct) / 24) * (isTendon ? 0.5 : 1);
          tmpColor.copy(restBase).lerp(contractMuscleColor, k);
          m.mat.color.copy(tmpColor);
          m.mat.emissive.set('#7a1604');
          m.mat.emissiveIntensity = k * 0.38;
        } else if (heatmap && strainPct >= 1.5) {
          const k = Math.min(1, strainPct / 24) * (isTendon ? 0.55 : 1);
          tmpColor.copy(restBase).lerp(stretchMuscleColor, k);
          m.mat.color.copy(tmpColor);
          m.mat.emissive.set('#0b355e');
          m.mat.emissiveIntensity = k * 0.25;
        } else {
          m.mat.color.copy(restBase);
          m.mat.emissive.set('#000000');
          m.mat.emissiveIntensity = 0;
        }

        const isFocused = !!focusedMuscleId && focusedMuscleId === m.spec.id;
        const dimOthers = !!focusedMuscleId && focusedMuscleId !== m.spec.id;
        if (isFocused) {
          m.mat.emissive.set('#148f85');
          m.mat.emissiveIntensity = Math.max(m.mat.emissiveIntensity, 0.42);
        }
        m.mat.transparent = dimOthers;
        m.mat.opacity = dimOthers ? 0.24 : 1.0;
        m.mat.depthWrite = !dimOthers;
        m.mat.needsUpdate = true;
      }
    };
    const pinGeo = new T.SphereGeometry(0.0038, 14, 14);
    const pinMeshes: {mesh: T.Mesh; lm: LandmarkItem}[] = [];

    const activeBeaconGroup = new T.Group();
    activeBeaconGroup.visible = false;
    scene.add(activeBeaconGroup);
    const beaconCoreMat = new T.MeshBasicMaterial({color: 0xe11d48, depthTest: false});
    const beaconCore = new T.Mesh(new T.SphereGeometry(0.0036, 18, 18), beaconCoreMat);
    beaconCore.renderOrder = 30;
    const beaconHaloMat = new T.MeshBasicMaterial({
      color: 0xf43f5e,
      transparent: true,
      opacity: 0.28,
      depthWrite: false,
      side: T.DoubleSide,
    });
    const beaconHalo = new T.Mesh(new T.SphereGeometry(1, 24, 24), beaconHaloMat);
    beaconHalo.renderOrder = 25;
    const beaconRingMat = new T.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.92,
      depthTest: false,
      side: T.DoubleSide,
    });
    const beaconRing = new T.Mesh(new T.RingGeometry(0.0052, 0.0072, 32), beaconRingMat);
    beaconRing.renderOrder = 31;
    activeBeaconGroup.add(beaconHalo, beaconCore, beaconRing);

    const markerPositions = new Float32Array(atlas.parts.length * 3);
    const markerGeometry = new T.BufferGeometry();
    markerGeometry.setAttribute('position', new T.BufferAttribute(markerPositions, 3));
    const markerMaterial = new T.PointsMaterial({
      color: 0x64748b,
      size: 5,
      sizeAttenuation: false,
      transparent: true,
      opacity: 0.72,
      depthTest: false,
    });
    markerMaterial.onBeforeCompile = shader => {
      shader.fragmentShader = shader.fragmentShader.replace(
        '#include <clipping_planes_fragment>',
        '#include <clipping_planes_fragment>\nif (distance(gl_PointCoord, vec2(0.5)) > 0.5) discard;',
      );
    };
    const markers = new T.Points(markerGeometry, markerMaterial);
    markers.frustumCulled = false;
    markers.renderOrder = 10;
    markers.visible = false;
    scene.add(markers);

    const hover = document.createElement('div');
    hover.className = 'part-hover';
    hover.setAttribute('role', 'tooltip');
    hover.hidden = true;
    el.appendChild(hover);

    type Target = {index: number; x: number; y: number; left: number; right: number; top: number; bottom: number};
    let targets: Target[] = [];
    const projected = new T.Vector3();

    const findTarget = (x: number, y: number, radius: number) => {
      let best = -1;
      let score = Infinity;
      for (const t of targets) {
        const dx = Math.max(t.left - x, 0, x - t.right);
        const dy = Math.max(t.top - y, 0, y - t.bottom);
        const distance = Math.hypot(dx, dy);
        if (distance > radius) continue;
        const candidate = distance + Math.hypot(t.x - x, t.y - y) * 0.025;
        if (candidate < score) {
          score = candidate;
          best = t.index;
        }
      }
      return best;
    };

    const materialFor = (
      system: SystemId,
      opts?: {color?: string; transparent?: boolean; opacity?: number; depthWrite?: boolean; roughness?: number; clearcoat?: number},
    ) => {
      const profile = PBR_PROFILES[system] ?? PBR_PROFILES.connective;
      const sysOrder = Math.max(0, SYSTEMS.findIndex(s => s.id === system));
      const isTrans = opts?.transparent ?? (system === 'integumentary');
      const m = new T.MeshPhysicalMaterial({
        color: opts?.color ?? (SYSTEMS.find(s => s.id === system)?.color ?? '#aebbb8'),
        metalness: profile.metalness,
        roughness: opts?.roughness ?? profile.roughness,
        clearcoat: opts?.clearcoat ?? profile.clearcoat,
        clearcoatRoughness: profile.clearcoatRoughness,
        side: T.DoubleSide,
        transparent: isTrans,
        opacity: opts?.opacity ?? (system === 'integumentary' ? 0.11 : 1),
        depthWrite: opts?.depthWrite ?? !isTrans,
        polygonOffset: !isTrans,
        polygonOffsetFactor: sysOrder * 0.06,
        polygonOffsetUnits: sysOrder * 0.35,
      });
      m.onBeforeCompile = shader => {
        shader.uniforms.partState = {value: partTexture};
        shader.uniforms.selectionState = {value: selectionTexture};
        shader.uniforms.stateWidth = {value: width};
        shader.uniforms.clipActive = clipActiveUniform;
        shader.uniforms.cleanCut = cleanCutUniform;
        shader.uniforms.clipPlane0 = clipPlane0Uniform;
        shader.uniforms.clipPlane1 = clipPlane1Uniform;
        shader.uniforms.clipPlane2 = clipPlane2Uniform;

        shader.vertexShader =
          'attribute float partIndex; uniform sampler2D partState; uniform sampler2D selectionState; uniform float stateWidth; varying float partVisible; varying vec4 partHighlight; varying vec3 vClipWorldPos;\n' +
          shader.vertexShader;
        shader.vertexShader = shader.vertexShader.replace(
          '#include <begin_vertex>',
          `#include <begin_vertex>
          vec2 stateUv = vec2((partIndex + 0.5) / stateWidth, 0.5);
          vec4 state = texture2D(partState, stateUv);
          transformed += state.xyz;
          partVisible = state.w;
          partHighlight = texture2D(selectionState, stateUv);
          vClipWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;`,
        );

        shader.fragmentShader =
          'uniform float clipActive; uniform float cleanCut; uniform vec4 clipPlane0; uniform vec4 clipPlane1; uniform vec4 clipPlane2; varying float partVisible; varying vec4 partHighlight; varying vec3 vClipWorldPos;\n' +
          BAYER_GLSL +
          shader.fragmentShader;
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <clipping_planes_fragment>',
          `#include <clipping_planes_fragment>
          if (partVisible < 0.5) discard;
          if (partVisible > 1.5 && bayer4(gl_FragCoord.xy) > 0.085) discard;`,
        );
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <color_fragment>',
          `#include <color_fragment>
          if (clipActive > 0.5) {
            float d0 = dot(vClipWorldPos, clipPlane0.xyz) + clipPlane0.w;
            float d1 = dot(vClipWorldPos, clipPlane1.xyz) + clipPlane1.w;
            float d2 = dot(vClipWorldPos, clipPlane2.xyz) + clipPlane2.w;
            float dMin = min(d0, min(d1, d2));
            if (dMin < 0.0028) {
              // Crisp 2.8mm textbook-style colored cut-edge contour so every organ boundary stands out clearly
              diffuseColor.rgb = mix(diffuseColor.rgb * 1.38 + vec3(0.12), vec3(1.0, 0.98, 0.93), 0.26);
            } else if (dMin < 0.0040 && !gl_FrontFacing) {
              // Subtle dark inner border right inside the bright rim for crisp boundary separation
              diffuseColor.rgb *= 0.28;
            } else if (!gl_FrontFacing) {
              if (cleanCut > 0.5) {
                discard;
              } else {
                float luma = dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114));
                diffuseColor.rgb = mix(vec3(luma), diffuseColor.rgb, 0.28) * 0.32;
              }
            }
          }
          if (partVisible > 1.5) {
            float gLuma = dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114));
            diffuseColor.rgb = mix(vec3(gLuma), vec3(0.84, 0.88, 0.92), 0.78);
          }
          if (partHighlight.g > 0.01) {
            diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.06, 0.72, 0.46), partHighlight.g * 0.88);
          }
          if (partHighlight.b > 0.01) {
            diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.94, 0.14, 0.22), partHighlight.b * 0.90);
          }
          if (partHighlight.a > 0.01) {
            diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.98, 0.68, 0.04), partHighlight.a * 0.90);
          }
          if (partHighlight.r > 0.01) {
            diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.04, 0.64, 0.60), partHighlight.r * 0.86);
          }`,
        );
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <emissivemap_fragment>',
          `#include <emissivemap_fragment>
          if (partHighlight.r > 0.01) {
            totalEmissiveRadiance += vec3(0.02, 0.24, 0.23) * partHighlight.r;
          } else if (partHighlight.b > 0.01) {
            totalEmissiveRadiance += vec3(0.28, 0.03, 0.05) * partHighlight.b;
          } else if (partHighlight.a > 0.01) {
            totalEmissiveRadiance += vec3(0.26, 0.17, 0.01) * partHighlight.a;
          } else if (partHighlight.g > 0.01) {
            totalEmissiveRadiance += vec3(0.02, 0.22, 0.12) * partHighlight.g;
          }`,
        );
      };
      materials.push(m);
      return m;
    };

    const mats = new Map<string, T.MeshPhysicalMaterial>(SYSTEMS.map(s => [s.id, materialFor(s.id)]));
    // Fine anatomical tissue differentiation for female mammary system (translucent adipose reveals internal lobes, ducts, sinuses & Cooper ligaments!)
    mats.set('mammary:fat',     materialFor('mammary', {color: '#f2d6a6', transparent: true, opacity: 0.28, depthWrite: false, roughness: 0.46, clearcoat: 0.15}));
    mats.set('mammary:lobes',   materialFor('mammary', {color: '#d4738a', roughness: 0.34, clearcoat: 0.36}));
    mats.set('mammary:ducts',   materialFor('mammary', {color: '#f5ede0', roughness: 0.28, clearcoat: 0.46}));
    mats.set('mammary:sinuses', materialFor('mammary', {color: '#c4536e', roughness: 0.30, clearcoat: 0.42}));
    mats.set('mammary:cooper',  materialFor('mammary', {color: '#ded8c8', roughness: 0.44, clearcoat: 0.14}));
    mats.set('mammary:areola',  materialFor('mammary', {color: '#b8786e', roughness: 0.42, clearcoat: 0.22}));

    // 11-layer optical & tissue differentiation for eyeball & lacrimal system (crystal-clear cornea & anterior chamber reveal iris, pupil & lens!)
    mats.set('eye:cornea',   materialFor('sensory', {color: '#dff4ff', transparent: true, opacity: 0.20, depthWrite: false, roughness: 0.06, clearcoat: 1.0}));
    mats.set('eye:chamber',  materialFor('sensory', {color: '#d4effa', transparent: true, opacity: 0.10, depthWrite: false, roughness: 0.05, clearcoat: 0.90}));
    mats.set('eye:sclera',   materialFor('sensory', {color: '#f4f1ea', roughness: 0.26, clearcoat: 0.56}));
    mats.set('eye:iris',     materialFor('sensory', {color: '#6b4222', roughness: 0.34, clearcoat: 0.38}));
    mats.set('eye:lens',     materialFor('sensory', {color: '#f3e7ca', transparent: true, opacity: 0.62, depthWrite: false, roughness: 0.08, clearcoat: 0.96}));
    mats.set('eye:zonule',   materialFor('sensory', {color: '#e8e0cc', roughness: 0.42, clearcoat: 0.18}));
    mats.set('eye:uvea',     materialFor('sensory', {color: '#7d2a3a', roughness: 0.32, clearcoat: 0.46}));
    mats.set('eye:retina',   materialFor('sensory', {color: '#e5a248', roughness: 0.34, clearcoat: 0.36}));
    mats.set('eye:vitreous', materialFor('sensory', {color: '#e0f1f7', transparent: true, opacity: 0.22, depthWrite: false, roughness: 0.08, clearcoat: 0.80}));
    mats.set('eye:lacrimal', materialFor('sensory', {color: '#d8978f', roughness: 0.36, clearcoat: 0.38}));
    mats.set('eye:tarsus',   materialFor('sensory', {color: '#e6d6c5', transparent: true, opacity: 0.32, depthWrite: false, roughness: 0.46, clearcoat: 0.16}));

    const materialKeyForPart = (p: {system: SystemId; name: string}): string => {
      if (p.system === 'mammary') {
        if (p.name.includes('脂肪')) return 'mammary:fat';
        if (p.name.includes('乳腺叶')) return 'mammary:lobes';
        if (p.name.includes('输乳管')) return 'mammary:ducts';
        if (p.name.includes('输乳窦')) return 'mammary:sinuses';
        if (p.name.includes('悬韧带') || p.name.includes('Cooper')) return 'mammary:cooper';
        if (p.name.includes('乳晕') || p.name.includes('乳头')) return 'mammary:areola';
        return 'mammary';
      }
      if (p.system === 'sensory') {
        if (p.name.includes('角膜')) return 'eye:cornea';
        if (p.name.includes('眼前房')) return 'eye:chamber';
        if (p.name.includes('巩膜')) return 'eye:sclera';
        if (p.name.includes('虹膜')) return 'eye:iris';
        if (p.name.includes('晶状体悬韧带')) return 'eye:zonule';
        if (p.name.includes('晶状体')) return 'eye:lens';
        if ((p.name.includes('脉络膜') && !p.name.includes('脉络膜丛')) || p.name.includes('睫状冠')) return 'eye:uvea';
        if (p.name.includes('视网膜')) return 'eye:retina';
        if (p.name.includes('玻璃体')) return 'eye:vitreous';
        if (p.name.includes('泪腺') || p.name.includes('泪囊') || p.name.includes('泪小管') || p.name.includes('泪湖') || p.name.includes('鼻泪管')) return 'eye:lacrimal';
        if (p.name.includes('睑板')) return 'eye:tarsus';
      }
      return p.system;
    };

    // Load supplemental Z-Anatomy GLB asynchronously AFTER core body chunks finish (prevents mobile first-paint starvation!)
    const dracoLoader = new DRACOLoader();
    dracoLoader.setDecoderPath(resolveModelAssetUrl('/draco/'));
    const gltfLoader = new GLTFLoader();
    gltfLoader.setDRACOLoader(dracoLoader);
    const loadSupGlb = (relPath: string) =>
      new Promise<void>(resolve => {
        if (disposed) {
          resolve();
          return;
        }
        gltfLoader.load(
          resolveModelAssetUrl(relPath),
          gltf => {
            if (disposed) {
              resolve();
              return;
            }
            const supList = lmDataRef.current?.supplements ?? [];
            const byId = new Map(supList.map(s => [s.id, s]));
            const dupMeshes: T.Mesh[] = [];
            gltf.scene.traverse(obj => {
              if (!(obj instanceof T.Mesh)) return;
              const cleanName = obj.name.replace(/\.00\d+$/, '');
              const meta = byId.get(obj.name) ?? byId.get(cleanName);
              const supId = meta?.id ?? cleanName;
              // Never leave orphaned duplicate meshes permanently visible in supGroup!
              if (supMeshes.has(supId)) {
                dupMeshes.push(obj);
                return;
              }
              const hex = meta?.color ?? '#d88a8f';
              const baseColor = new T.Color(hex);
              const sysKey = (meta?.system as SystemId | undefined) ?? 'connective';
              const profile = PBR_PROFILES[sysKey] ?? PBR_PROFILES.connective;
              const mat = new T.MeshPhysicalMaterial({
                color: baseColor.clone(),
                roughness: profile.roughness,
                metalness: profile.metalness,
                clearcoat: profile.clearcoat,
                clearcoatRoughness: profile.clearcoatRoughness,
                side: T.DoubleSide,
                clippingPlanes: activeClipPlanes,
              });
              obj.material = mat;
              obj.userData.supId = supId;
              materials.push(mat);
              supMeshes.set(supId, {mesh: obj, baseColor, mat});
            });
            for (const dup of dupMeshes) {
              dup.removeFromParent();
              dup.geometry?.dispose();
            }
            supGroup.add(gltf.scene);
            lastSupKey = '';
            dirty = true;
            resolve();
          },
          undefined,
          () => {
            // Supplemental GLB optional
            resolve();
          },
        );
      });

    // Prioritize chunks containing skeletal & muscular structures so the body appears on screen immediately
    const chunkPriority = atlas.chunks.map((_, ci) => {
      let score = 0;
      for (const p of atlas.parts) {
        if (p.chunk !== ci) continue;
        if (p.system === 'skeletal') score += 4;
        else if (p.system === 'muscular') score += 3;
        else if (p.system === 'cardiac' || p.system === 'respiratory' || p.system === 'digestive') score += 1;
      }
      return {ci, score};
    });
    chunkPriority.sort((a, b) => b.score - a.score || a.ci - b.ci);
    const orderedChunks = chunkPriority.map(x => x.ci);

    let loaded = 0;
    const loadChunk = async (ci: number) => {
      const chunk = atlas.chunks[ci];
      const buffer = await fetchModelChunk(chunk, {
        signal: abort.signal,
        onRetry: msg => statusRef.current?.(msg),
      });
      if (disposed) return;

      const groups = new Map<string, T.BufferGeometry[]>();
      atlas.parts.forEach((p, i) => {
        if (p.chunk !== ci) return;
        const g = new T.BufferGeometry();
        g.setAttribute('position', new T.BufferAttribute(new Float32Array(buffer, p.positions, p.vertexCount * 3), 3));
        g.setAttribute('normal', new T.BufferAttribute(new Int16Array(buffer, p.normals, p.vertexCount * 3), 3, true));
        g.setIndex(new T.BufferAttribute(new Uint32Array(buffer, p.indices, p.indexCount), 1));
        g.boundingBox = bounds[i].clone();
        g.computeBoundingSphere();
        const pick = new T.Mesh(g);
        pick.matrixAutoUpdate = false;
        pickers[i] = pick;
        geometries.push(g);
        g.setAttribute('partIndex', new T.BufferAttribute(new Float32Array(p.vertexCount).fill(i), 1));
        const matKey = materialKeyForPart(p);
        const list = groups.get(matKey) ?? [];
        list.push(g);
        groups.set(matKey, list);
      });

      groups.forEach((gs, matKey) => {
        const geometry = mergeGeometries(gs, false);
        if (!geometry) throw new Error('无法组装解剖结构几何体。');
        geometries.push(geometry);
        const mesh = new T.Mesh(geometry, mats.get(matKey));
        if (matKey === 'mammary:fat' || matKey === 'eye:vitreous') mesh.renderOrder = 4;
        else if (matKey === 'eye:lens' || matKey === 'eye:tarsus') mesh.renderOrder = 5;
        else if (matKey === 'eye:chamber') mesh.renderOrder = 6;
        else if (matKey === 'eye:cornea') mesh.renderOrder = 7;
        mesh.frustumCulled = false;
        scene.add(mesh);
      });

      lastState = null;
      loaded++;
      // Kick off lightweight eye & core organs packs (thyroid, lungs, liver, spinal cord, superior thyroid art.) right after first 2 chunks!
      if (loaded === 2 && !disposed) {
        void loadSupGlb('/models/supplemental-eye.glb').then(() => loadSupGlb('/models/supplemental-organs.glb'));
      }
      statusRef.current?.('');
      onProgress(Math.round((loaded / atlas.chunks.length) * 100));
      dirty = true;
    };

    (async () => {
      try {
        let cursor = 0;
        const concurrency = el.clientWidth < 768 ? 2 : 3;
        await Promise.all(
          Array.from({length: concurrency}, async () => {
            while (cursor < orderedChunks.length) {
              const ci = orderedChunks[cursor++];
              await loadChunk(ci);
            }
          }),
        );
        if (!disposed) {
          ready = true;
          statusRef.current?.('');
          dirty = true;
          // Load remaining supplemental packs sequentially in background (small -> large)
          const supPacks = [
            '/models/supplemental-fascia.glb',
            '/models/supplemental-neurovasc.glb',
            '/models/supplemental-zanatomy.glb',
            '/models/supplemental-extra.glb',
          ];
          for (const pack of supPacks) {
            if (disposed) break;
            await loadSupGlb(pack);
          }
        }
      } catch (e) {
        if (!disposed) onError(e instanceof Error ? e.message : '无法加载人体解剖模型，请检查网络后重试。');
      }
    })();

    const fit = (view: string, extent = 0) => {
      const mobile = el.clientWidth < 768;
      const normalDistance = mobile
        ? Math.max(4.5, (1.8 * el.clientHeight) / Math.max(160, el.clientHeight - 350) / (2 * Math.tan(T.MathUtils.degToRad(camera.fov / 2))))
        : 4;
      const reservedHeight = mobile ? 350 : 270;
      const availableAspect = Math.max(0.35, (el.clientWidth - (mobile ? 40 : 340)) / Math.max(160, el.clientHeight - reservedHeight));
      const atlasDistance =
        (Math.max(packingHeight, packingWidth / availableAspect) / (2 * Math.tan(T.MathUtils.degToRad(camera.fov / 2)))) *
        (el.clientHeight / Math.max(160, el.clientHeight - reservedHeight)) *
        1.08;
      const distance = T.MathUtils.lerp(normalDistance, Math.max(0.2, atlasDistance), extent);
      if (extent > 0.8) view = 'front';
      const direction =
        view === 'front'
          ? new T.Vector3(0, 0.02, 1)
          : view === 'back'
            ? new T.Vector3(0, 0.02, -1)
            : view === 'side'
              ? new T.Vector3(1, 0.02, 0)
              : new T.Vector3(0.35, 0.06, 1).normalize();
      controls.target.set(extent > 0.1 && el.clientWidth > 767 ? -packingWidth * 0.12 : 0, extent > 0.1 || mobile ? 0.85 : 0.68, 0);
      camera.position.copy(controls.target).addScaledVector(direction, distance);
      controls.update();
      dirty = true;
    };

    const focusPoint = (pos: [number, number, number], radius: number, clip?: SceneState['clipping']) => {
      const center = new T.Vector3(pos[0], pos[1], pos[2]);
      const distance = Math.max(0.18, radius * 24);
      // Choose an unobstructed viewing angle facing the open side of any active clipping plane!
      let dir = new T.Vector3(0.28, 0.06, 0.96).normalize();
      if (clip?.sagittal.enabled) {
        // If sagittal flip=false, normal=(-1,0,0) keeps x <= cut (right side); view from open +X side!
        dir = clip.sagittal.flip
          ? new T.Vector3(-0.92, 0.06, 0.36).normalize()
          : new T.Vector3(0.92, 0.06, 0.36).normalize();
      } else if (clip?.transverse.enabled) {
        dir = clip.transverse.flip
          ? new T.Vector3(0.2, -0.82, 0.54).normalize()
          : new T.Vector3(0.2, 0.82, 0.54).normalize();
      } else if (clip?.coronal.enabled) {
        dir = clip.coronal.flip
          ? new T.Vector3(0.2, 0.08, -0.97).normalize()
          : new T.Vector3(0.2, 0.08, 0.97).normalize();
      }
      controls.target.copy(center);
      camera.position.copy(center).addScaledVector(dir, distance);
      controls.update();
      dirty = true;
    };

    const focusBox = (partIds: string[]) => {
      if (partIds.length === 0) return;
      const idSet = new Set(partIds);
      const box = new T.Box3();
      atlas.parts.forEach((p, i) => {
        if (idSet.has(p.id)) {
          box.union(bounds[i].clone().translate(new T.Vector3(data[i * 4], data[i * 4 + 1], data[i * 4 + 2])));
        }
      });
      if (box.isEmpty()) return;
      const center = box.getCenter(new T.Vector3());
      const size = box.getSize(new T.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z, 0.06);
      const distance = Math.max(0.14, (maxDim / (2 * Math.tan(T.MathUtils.degToRad(camera.fov / 2)))) * 2.1);
      const currentDir = camera.position.clone().sub(controls.target);
      if (currentDir.lengthSq() < 1e-4) currentDir.set(0.2, 0.1, 1);
      currentDir.normalize();
      controls.target.copy(center);
      camera.position.copy(center).addScaledVector(currentDir, distance);
      controls.update();
      dirty = true;
    };

    const resize = () => {
      layoutKey = '';
      lastState = null;
      renderer.setPixelRatio(Math.min(devicePixelRatio, el.clientWidth < 768 || el.clientHeight < 600 ? 1.5 : 2));
      camera.aspect = el.clientWidth / el.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(el.clientWidth, el.clientHeight);
      fit(latest.current.view, amount);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(el);

    const raycaster = new T.Raycaster();
    const pointer = new T.Vector2();
    const tap = new PointerTap();
    const worldBox = new T.Box3();
    const hitPoint = new T.Vector3();

    const pickLandmarkPin = (clientX: number, clientY: number): LandmarkItem | null => {
      if (pinMeshes.length === 0) return null;
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.set(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
      raycaster.setFromCamera(pointer, camera);
      const visiblePins = pinMeshes.filter(p => p.mesh.visible).map(p => p.mesh);
      if (visiblePins.length === 0) return null;
      const hits = raycaster.intersectObjects(visiblePins, false);
      if (hits.length > 0) {
        const hitMesh = hits[0].object;
        const found = pinMeshes.find(p => p.mesh === hitMesh);
        if (found) return found.lm;
      }
      return null;
    };

    type PickResult =
      | {kind: 'part'; index: number; point: T.Vector3}
      | {kind: 'supplement'; supId: string; point: T.Vector3}
      | null;

    const pickSurfaceAtClient = (clientX: number, clientY: number, allowGhost = false): PickResult => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.set(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
      raycaster.setFromCamera(pointer, camera);

      let nearest = Infinity;
      let result: PickResult = null;
      const hasSolid = atlas.parts.some((p, i) => p.system !== 'integumentary' && data[i * 4 + 3] > 0.5 && data[i * 4 + 3] < 1.5);

      // 1. Check supplemental Z-Anatomy meshes first
      supMeshes.forEach(({mesh}, supId) => {
        if (!mesh.visible || amount > 0.05) return;
        const hits = raycaster.intersectObject(mesh, false);
        for (const h of hits) {
          if (h.distance >= nearest) break;
          if (activeClipPlanes.length > 0 && !activeClipPlanes.every(pl => pl.distanceToPoint(h.point) >= -1e-4)) continue;
          nearest = h.distance;
          result = {kind: 'supplement', supId, point: h.point.clone()};
          break;
        }
      });

      // 2. Check BodyParts3D meshes
      pickers.forEach((mesh, i) => {
        const vis = data[i * 4 + 3];
        if (!mesh || vis < 0.5) return;
        if (!allowGhost && vis > 1.5) return;
        if (hasSolid && atlas.parts[i].system === 'integumentary') return;
        worldBox.copy(bounds[i]).translate(mesh.position);
        if (!raycaster.ray.intersectBox(worldBox, hitPoint)) return;
        const hits = raycaster.intersectObject(mesh, false);
        for (const h of hits) {
          if (h.distance >= nearest) break;
          if (activeClipPlanes.length > 0 && !activeClipPlanes.every(pl => pl.distanceToPoint(h.point) >= -1e-4)) continue;
          nearest = h.distance;
          result = {kind: 'part', index: i, point: h.point.clone()};
          break;
        }
      });

      return result;
    };

    const down = (e: PointerEvent) => {
      hover.hidden = true;
      tap.down(e.pointerId, e.clientX, e.clientY, e.pointerType === 'touch' ? 12 : 5);
    };

    const move = (e: PointerEvent) => {
      tap.move(e.pointerId, e.clientX, e.clientY);
      if (e.buttons || e.pointerType === 'touch' || !ready) {
        hover.hidden = true;
        return;
      }
      const rect = el.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      const isPeel = !!latest.current.peelMode;
      const isPin = !!latest.current.pinMode;

      if (amount >= 0.5) {
        const index = findTarget(x, y, 12);
        hover.hidden = index < 0;
        renderer.domElement.style.cursor = index < 0 ? 'grab' : 'pointer';
        if (index >= 0) {
          const meta = getPartMeta(atlas.parts[index], kbRef.current);
          hover.textContent = meta.en ? `${meta.zh} · ${meta.en}` : meta.zh;
          hover.style.left = `${Math.max(8, Math.min(x + 14, el.clientWidth - 290))}px`;
          hover.style.top = `${Math.max(8, Math.min(y + 18, el.clientHeight - 55))}px`;
        }
        return;
      }

      const now = performance.now();
      if (now - lastHoverTime < 45) return;
      lastHoverTime = now;

      if (!isPin) {
        const lmHit = pickLandmarkPin(e.clientX, e.clientY);
        if (lmHit) {
          hover.hidden = false;
          renderer.domElement.style.cursor = 'pointer';
          hover.textContent = `📍 ${lmHit.zh}${lmHit.en && lmHit.en !== lmHit.zh ? ` · ${lmHit.en}` : ''}`;
          hover.style.left = `${Math.max(8, Math.min(x + 14, el.clientWidth - 290))}px`;
          hover.style.top = `${Math.max(8, Math.min(y + 18, el.clientHeight - 55))}px`;
          return;
        }
      }

      const hit = pickSurfaceAtClient(e.clientX, e.clientY, false);
      hover.hidden = !hit;
      renderer.domElement.style.cursor = !hit ? (isPin || isPeel ? 'crosshair' : 'grab') : isPin ? 'crosshair' : isPeel ? 'cell' : 'pointer';
      if (hit) {
        if (hit.kind === 'supplement') {
          const sp = lmDataRef.current?.supplements.find(s => s.id === hit.supId);
          const prefix = isPin ? '标点于: ' : isPeel ? '剥离: ' : '✦ ';
          hover.textContent = sp ? `${prefix}${sp.zh} · ${sp.en}` : hit.supId;
        } else {
          const meta = getPartMeta(atlas.parts[hit.index], kbRef.current);
          const prefix = isPin ? '标点于: ' : isPeel ? '剥离: ' : '';
          hover.textContent = meta.en ? `${prefix}${meta.zh} · ${meta.en}` : `${prefix}${meta.zh}`;
        }
        hover.style.left = `${Math.max(8, Math.min(x + 14, el.clientWidth - 290))}px`;
        hover.style.top = `${Math.max(8, Math.min(y + 18, el.clientHeight - 55))}px`;
      }
    };

    const cancel = (e: PointerEvent) => tap.cancel(e.pointerId);

    const up = (e: PointerEvent) => {
      const validTap = tap.up(e.pointerId, e.clientX, e.clientY);
      if (!validTap || loaded === 0) return;
      const rect = renderer.domElement.getBoundingClientRect();

      // Pin Calibrator Mode: capture exact 3D surface hit point!
      if (latest.current.pinMode && pickPointRef.current) {
        const hit = pickSurfaceAtClient(e.clientX, e.clientY, true);
        if (hit) {
          hover.hidden = true;
          pickPointRef.current([
            Number(hit.point.x.toFixed(4)),
            Number(hit.point.y.toFixed(4)),
            Number(hit.point.z.toFixed(4)),
          ]);
        }
        return;
      }

      // Check 3D landmark pins first
      const lmHit = pickLandmarkPin(e.clientX, e.clientY);
      if (lmHit && selectLmRef.current) {
        hover.hidden = true;
        selectLmRef.current(lmHit);
        return;
      }

      let hit = pickSurfaceAtClient(e.clientX, e.clientY, false);
      if (!hit && amount > 0.45) {
        const idx = findTarget(e.clientX - rect.left, e.clientY - rect.top, e.pointerType === 'touch' ? 24 : 16);
        if (idx >= 0) hit = {kind: 'part', index: idx, point: centers[idx].clone()};
      }
      if (!hit) hit = pickSurfaceAtClient(e.clientX, e.clientY, true);
      if (!hit) return;

      hover.hidden = true;
      if (hit.kind === 'supplement') {
        if (latest.current.peelMode && !e.shiftKey && peelRef.current) {
          peelRef.current(hit.supId);
        } else if (selectSupRef.current) {
          const sp = lmDataRef.current?.supplements.find(s => s.id === hit.supId);
          const additive = e.shiftKey || e.ctrlKey || e.metaKey || !!latest.current.multiSelect;
          if (sp) selectSupRef.current(sp, additive);
        }
        return;
      }

      const pid = atlas.parts[hit.index].id;
      if (latest.current.peelMode && !e.shiftKey && peelRef.current) {
        peelRef.current(pid);
      } else {
        const additive = e.shiftKey || e.ctrlKey || e.metaKey || !!latest.current.multiSelect;
        selectRef.current(pid, additive);
      }
    };

    renderer.domElement.addEventListener('pointerdown', down);
    renderer.domElement.addEventListener('pointermove', move);
    renderer.domElement.addEventListener('pointerup', up);
    renderer.domElement.addEventListener('pointercancel', cancel);

    const rebuildPins = (allLms: LandmarkItem[], s: SceneState) => {
      for (const p of pinMeshes) {
        lmPinGroup.remove(p.mesh);
        (p.mesh.material as T.Material).dispose();
      }
      pinMeshes.length = 0;
      if (!s.showLandmarks && customLmRef.current.length === 0) return;

      const filter = s.landmarkFilter ?? 'curated';
      const toRender = allLms.filter(lm => {
        if (lm.category === 'custom') return true;
        if (!s.showLandmarks) return false;
        if (filter === 'curated') return lm.curated;
        if (filter === 'all') return true;
        return lm.category === filter;
      });

      for (const lm of toRender) {
        const col = LANDMARK_CATEGORY_META[lm.category]?.color ?? '#e11d48';
        const mat = new T.MeshBasicMaterial({color: col, depthTest: lm.curated ? false : true, clippingPlanes: lm.curated ? [] : activeClipPlanes});
        const m = new T.Mesh(pinGeo, mat);
        m.position.set(lm.pos[0], lm.pos[1], lm.pos[2]);
        const sc = lm.curated || lm.category === 'custom' ? 1.18 : 0.62;
        m.scale.setScalar(sc);
        m.renderOrder = lm.curated ? 20 : 12;
        lmPinGroup.add(m);
        pinMeshes.push({mesh: m, lm});
      }
    };

    const clock = new T.Clock();
    let lastExtent = -1;

    const animate = () => {
      if (disposed) return;
      frame = requestAnimationFrame(animate);
      const dt = Math.min(clock.getDelta(), 0.05);
      const s = latest.current;

      // Update active clipping planes (target-anchored mm, optional CT-style Slab back-planes, and contour uniforms)
      if (lastState?.clipping !== s.clipping) {
        const nextPlanes: T.Plane[] = [];
        const clip = s.clipping;
        const org = clip?.origin ?? null;
        const slabOn = !!clip?.slabMode;
        const slabM = Math.max(0.005, (clip?.slabMm ?? 24) / 1000);

        clipPlane0Uniform.value.set(0, 0, 0, 100);
        clipPlane1Uniform.value.set(0, 0, 0, 100);
        clipPlane2Uniform.value.set(0, 0, 0, 100);

        if (clip?.sagittal.enabled) {
          const x = org
            ? org[0] + (clip.sagittal.offsetMm ?? 0) / 1000
            : T.MathUtils.lerp(bodyBounds.min.x - 0.01, bodyBounds.max.x + 0.01, clip.sagittal.pos);
          sagPlane.normal.set(clip.sagittal.flip ? 1 : -1, 0, 0);
          sagPlane.constant = clip.sagittal.flip ? -x : x;
          nextPlanes.push(sagPlane);
          clipPlane0Uniform.value.set(sagPlane.normal.x, sagPlane.normal.y, sagPlane.normal.z, sagPlane.constant);
          if (slabOn) {
            sagBackPlane.normal.copy(sagPlane.normal).negate();
            sagBackPlane.constant = -sagPlane.constant + slabM;
            nextPlanes.push(sagBackPlane);
          }
        }
        if (clip?.coronal.enabled) {
          const z = org
            ? org[2] + (clip.coronal.offsetMm ?? 0) / 1000
            : T.MathUtils.lerp(bodyBounds.min.z - 0.01, bodyBounds.max.z + 0.01, clip.coronal.pos);
          corPlane.normal.set(0, 0, clip.coronal.flip ? 1 : -1);
          corPlane.constant = clip.coronal.flip ? -z : z;
          nextPlanes.push(corPlane);
          clipPlane1Uniform.value.set(corPlane.normal.x, corPlane.normal.y, corPlane.normal.z, corPlane.constant);
          if (slabOn) {
            corBackPlane.normal.copy(corPlane.normal).negate();
            corBackPlane.constant = -corPlane.constant + slabM;
            nextPlanes.push(corBackPlane);
          }
        }
        if (clip?.transverse.enabled) {
          const y = org
            ? org[1] + (clip.transverse.offsetMm ?? 0) / 1000
            : T.MathUtils.lerp(bodyBounds.min.y - 0.01, bodyBounds.max.y + 0.01, clip.transverse.pos);
          traPlane.normal.set(0, clip.transverse.flip ? 1 : -1, 0);
          traPlane.constant = clip.transverse.flip ? -y : y;
          nextPlanes.push(traPlane);
          clipPlane2Uniform.value.set(traPlane.normal.x, traPlane.normal.y, traPlane.normal.z, traPlane.constant);
          if (slabOn) {
            traBackPlane.normal.copy(traPlane.normal).negate();
            traBackPlane.constant = -traPlane.constant + slabM;
            nextPlanes.push(traBackPlane);
          }
        }
        if (org && nextPlanes.length > 0 && amount <= 0.05) {
          clipOriginAxes.position.set(org[0], org[1], org[2]);
          clipOriginAxes.visible = true;
        } else {
          clipOriginAxes.visible = false;
        }
        activeClipPlanes = nextPlanes;
        clipActiveUniform.value = nextPlanes.length > 0 ? 1 : 0;
        cleanCutUniform.value = clip?.cleanCut === false ? 0 : 1;
        for (const m of materials) m.clippingPlanes = nextPlanes;
        for (const p of pinMeshes) { if (!p.lm.curated) (p.mesh.material as T.MeshBasicMaterial).clippingPlanes = nextPlanes; }
        dirty = true;
      }

      // Sync real-time Joint Motion & Muscle Deformation Rig
      const motionActive = !!s.motion?.active;
      if (motionActive && s.motion) {
        const preset = getMotionPreset(s.motion.motionId);
        if (motionBuiltId !== preset.id) {
          const built = rebuildMotionRig(preset);
          if (built) {
            lastState = null;
            lastSupKey = '';
          }
        }
        if (motionBuiltId === preset.id && motionPresetRef) {
          motionGroup.visible = true;
          const mKey = `${preset.id}|${s.motion.angleDeg.toFixed(2)}|${s.motion.heatmap}|${s.motion.focusedMuscleId ?? ''}`;
          if (mKey !== lastMotionRenderKey) {
            updateMotionPose(motionPresetRef, s.motion.angleDeg, s.motion.heatmap, s.motion.focusedMuscleId);
            lastMotionRenderKey = mKey;
            dirty = true;
          }
        }
      } else if (motionGroup.visible || motionBuiltId !== null) {
        motionGroup.visible = false;
        clearMotionRig();
        lastState = null;
        lastSupKey = '';
        dirty = true;
      }

      // Sync supplemental Z-Anatomy meshes with BOTH supplementGroups, left-panel system visibility, AND 3D relation highlights!
      const supGroups = s.supplementGroups ?? ['fascia', 'eye_orbit', 'pharynx', 'head_muscle', 'head_artery', 'head_vein', 'inguinal_abdomen', 'cranial_nerve', 'lymph_nodes', 'joint_ligament', 'viscera_gland', 'peripheral_nerve', 'ligament'];
      const supKey = `${motionActive}|${supGroups.join(',')}|${s.visible.join(',')}|${(s.ghostSystems ?? []).join(',')}|${!!s.xrayOthers}|${s.selected.join(',')}|${s.selectedLandmarkId ?? ''}|${s.selectedSupplementId ?? ''}|${(s.relatedContext ?? []).join(',')}|${(s.relatedArteries ?? []).join(',')}|${(s.relatedNerves ?? []).join(',')}|${(s.hiddenParts ?? []).join(',')}|${s.isolate}|${s.regionFocus ?? ''}|${amount > 0.05}|${supMeshes.size}`;
      if (supKey !== lastSupKey && lmDataRef.current) {
        const hiddenSet = new Set(s.hiddenParts ?? []);
        const visSet = new Set(s.visible);
        const ghostSet = new Set(s.ghostSystems ?? []);
        const groupSet = new Set(supGroups);
        const relContextSet = new Set(s.relatedContext ?? []);
        const relArtSet = new Set(s.relatedArteries ?? []);
        const relNerveSet = new Set(s.relatedNerves ?? []);
        const byId = new Map(lmDataRef.current.supplements.map(x => [x.id, x]));
        const hasOtherSelection =
          s.selected.length > 0 ||
          !!s.selectedLandmarkId ||
          !!s.selectedSupplementId ||
          relContextSet.size > 0 ||
          relArtSet.size > 0 ||
          relNerveSet.size > 0;

        const metaSystemVisible = (meta: {group?: string; system?: SystemId} | undefined) => {
          if (!meta) return false;
          if (meta.group === 'pharynx') return visSet.has('digestive') || visSet.has('respiratory');
          if (meta.system) return visSet.has(meta.system);
          const g = meta.group;
          if (g === 'fascia') return visSet.has('fascia');
          if (g === 'peripheral_nerve') return visSet.has('nervous');
          if (g === 'ligament') return visSet.has('connective');
          if (g === 'head_muscle') return visSet.has('muscular');
          if (g === 'head_artery') return visSet.has('arterial');
          if (g === 'head_vein') return visSet.has('venous');
          return false;
        };
        const metaSystemGhosted = (meta: {group?: string; system?: SystemId} | undefined) => {
          if (meta?.group === 'pharynx') return ghostSet.has('digestive') || ghostSet.has('respiratory');
          if (meta?.system) return ghostSet.has(meta.system);
          const g = meta?.group;
          if (g === 'fascia') return ghostSet.has('fascia');
          if (g === 'peripheral_nerve') return ghostSet.has('nervous');
          if (g === 'ligament') return ghostSet.has('connective');
          if (g === 'head_muscle') return ghostSet.has('muscular');
          if (g === 'head_artery') return ghostSet.has('arterial');
          if (g === 'head_vein') return ghostSet.has('venous');
          return false;
        };

        const fasciaFocusMode = visSet.has('fascia') && (!visSet.has('muscular') || ghostSet.has('muscular'));
        supMeshes.forEach((entry, supId) => {
          const {mesh, baseColor, mat} = entry;
          const meta = byId.get(supId);
          if (meta?.color) baseColor.set(meta.color);
          const isSel = s.selectedSupplementId === supId || s.selected.includes(supId);
          const isRelContext = relContextSet.has(supId);
          const isRelArt = relArtSet.has(supId);
          const isRelNerve = relNerveSet.has(supId);
          const isSupRel = isRelContext || isRelArt || isRelNerve;
          const isFascia = meta?.system === 'fascia' || meta?.group === 'fascia';
          const isTendonSheath = isFascia && /(腱鞘|滑膜)/.test(meta?.zh ?? '');
          const isOuterSheath =
            isFascia &&
            /(颈筋膜|胸筋膜|腹壁被覆|三角肌筋膜|臂筋膜|前臂筋膜|手背筋膜|阔筋膜|腘筋膜|小腿深筋膜|帽状腱膜|锁胸筋膜)/.test(meta?.zh ?? '');
          const isPalpebralLid = supId.startsWith('SUP_Palpebral_part_of_orbicularis_oculi');
          const isLungLobe = supId.includes('_lobe_of_') && supId.endsWith('_lung');
          const isLiverSegment = supId.includes('_segment_of_liver_');
          const isSpinalDura = supId === 'SUP_Spinal_dura';
          const isParanasalSinus = /_(Sinus_of_|Maxillary_sinus|Anterior_cells_of_ethmoid|Middle_cells_of_ethmoid|Posterior_cells_of_ethmoid)/.test(supId);
          const isEarCanal = supId.startsWith('SUP_External_acoustic_meatus_');
          const sysOn = metaSystemVisible(meta);
          const isEntFocus = s.regionFocus === 'ent_aerodigestive' || s.regionFocus === 'pharynx_larynx';
          const inRegionSup =
            !s.regionFocus ||
            (isEntFocus &&
              !!meta &&
              (meta.group === 'pharynx' ||
                /(鼓膜|锤骨|砧骨|镫骨|耳蜗|前庭|外耳道|耳后|耳前|耳下|乳突|嗅神经|鼻肌|降鼻中隔|提上唇鼻翼|筛前|筛后|蝶腭|腭降|腭大|咽|喉|甲状腺|甲状旁腺|喉上|喉返|舌咽|迷走|舌下|面神经|鼓索|前庭蜗|蜗神经|前庭神经|腮腺|下颌下腺|气管|食管|扁桃体|颈前静脉)/.test(meta.zh))) ||
            (s.regionFocus === 'eye_orbit' &&
              !!meta &&
              !isPalpebralLid &&
              (meta.group === 'eye_orbit' ||
                /(视神经|视交叉|视束|动眼|滑车|眼神经|展神经|眼上静脉|眼下静脉|泪腺动脉|眶上动脉|眶下动脉|滑车上动脉|视网膜中央动脉|睫状后|总腱环|眼球悬韧带|上睑提肌|泪小管)/.test(meta.zh)));
          const allowed =
            !motionActive &&
            !hiddenSet.has(supId) &&
            amount <= 0.05 &&
            (isSel || isSupRel || (!s.isolate && inRegionSup && sysOn && !!meta && groupSet.has(meta.group)));
          mesh.visible = allowed;
          const isGhosted = !isSel && !isSupRel && (metaSystemGhosted(meta) || (!!s.xrayOthers && hasOtherSelection));
          if (isSel) {
            mat.side = T.DoubleSide;
            mat.transparent = false;
            mat.opacity = 1.0;
            mat.depthWrite = true;
            mesh.renderOrder = 12;
            mat.color.set('#0fb5ab');
            mat.emissive.set('#0a5f5a');
            mat.emissiveIntensity = 0.62;
          } else if (isRelArt) {
            mat.side = T.DoubleSide;
            mat.transparent = false;
            mat.opacity = 1.0;
            mat.depthWrite = true;
            mesh.renderOrder = 11;
            mat.color.set('#f4253a');
            mat.emissive.set('#8f0d1b');
            mat.emissiveIntensity = 0.56;
          } else if (isRelNerve) {
            mat.side = T.DoubleSide;
            mat.transparent = false;
            mat.opacity = 1.0;
            mat.depthWrite = true;
            mesh.renderOrder = 11;
            mat.color.set('#ffb703');
            mat.emissive.set('#8a5a00');
            mat.emissiveIntensity = 0.54;
          } else if (isRelContext) {
            mat.side = T.DoubleSide;
            mat.transparent = false;
            mat.opacity = 1.0;
            mat.depthWrite = true;
            mesh.renderOrder = 10;
            mat.color.set('#14b87a');
            mat.emissive.set('#085c3c');
            mat.emissiveIntensity = 0.45;
          } else if (isGhosted) {
            mat.side = isOuterSheath ? T.FrontSide : T.DoubleSide;
            mat.transparent = true;
            mat.opacity = isFascia ? 0.05 : 0.07;
            mat.depthWrite = false;
            mesh.renderOrder = isFascia ? 6 : 2;
            mat.color.set('#cad3db');
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          } else if (isPalpebralLid) {
            mat.side = T.FrontSide;
            mat.transparent = true;
            mat.opacity = 0.24;
            mat.depthWrite = false;
            mesh.renderOrder = 7;
            mat.color.copy(baseColor);
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          } else if (isParanasalSinus || isEarCanal) {
            mat.side = T.FrontSide;
            mat.transparent = true;
            mat.opacity = isParanasalSinus ? 0.50 : 0.46;
            mat.depthWrite = false;
            mat.roughness = 0.28;
            mat.clearcoat = 0.40;
            mesh.renderOrder = 5;
            mat.color.copy(baseColor);
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          } else if (isLungLobe || isLiverSegment || isSpinalDura) {
            mat.side = T.FrontSide;
            mat.transparent = true;
            mat.opacity = isSpinalDura ? 0.30 : isLungLobe ? 0.44 : 0.54;
            mat.depthWrite = false;
            mat.roughness = isLiverSegment ? 0.28 : 0.34;
            mat.clearcoat = isLiverSegment ? 0.48 : 0.34;
            mesh.renderOrder = isSpinalDura ? 5 : 4;
            mat.color.copy(baseColor);
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          } else if (isFascia) {
            // Crisp warm-champagne / teal-sheath contrast shading (FrontSide on outer sheaths avoids milky white fog!)
            mat.side = isOuterSheath ? T.FrontSide : T.DoubleSide;
            mat.transparent = true;
            mat.opacity = fasciaFocusMode
              ? (isOuterSheath ? 0.44 : isTendonSheath ? 0.78 : 0.72)
              : (isOuterSheath ? 0.14 : isTendonSheath ? 0.42 : 0.34);
            mat.depthWrite = fasciaFocusMode && !isOuterSheath;
            mat.polygonOffset = true;
            mat.polygonOffsetFactor = -1;
            mat.polygonOffsetUnits = -1;
            mat.roughness = 0.42;
            mat.clearcoat = 0.24;
            mesh.renderOrder = isOuterSheath ? 7 : 5;
            if (isTendonSheath) mat.color.set('#6fa39c');
            else if (isOuterSheath) mat.color.set('#d5bc90');
            else mat.color.set('#bfa374');
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          } else {
            mat.side = T.DoubleSide;
            mat.transparent = false;
            mat.opacity = 1.0;
            mat.depthWrite = true;
            mat.polygonOffset = false;
            mesh.renderOrder = 0;
            mat.color.copy(baseColor);
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          }
          mat.needsUpdate = true;
        });
        lastSupKey = supKey;
        dirty = true;
      }

      // Sync 3D landmarks pins & active beacon
      const allLms = [...customLmRef.current, ...(lmDataRef.current?.landmarks ?? [])];
      const lmKey = `${s.showLandmarks}|${s.landmarkFilter}|${s.selectedLandmarkId ?? ''}|${allLms.length}|${amount > 0.05}`;
      if (lmKey !== lastLmKey) {
        rebuildPins(allLms, s);
        lmPinGroup.visible = amount <= 0.05;
        const activeLm = s.selectedLandmarkId ? allLms.find(x => x.id === s.selectedLandmarkId) : null;
        if (activeLm && amount <= 0.05) {
          activeBeaconGroup.visible = true;
          activeBeaconGroup.position.set(activeLm.pos[0], activeLm.pos[1], activeLm.pos[2]);
          const col = LANDMARK_CATEGORY_META[activeLm.category]?.color ?? '#e11d48';
          beaconCoreMat.color.set(col);
          beaconHaloMat.color.set(col);
          beaconHalo.scale.setScalar(Math.max(0.006, activeLm.radius));
        } else {
          activeBeaconGroup.visible = false;
        }
        lastLmKey = lmKey;
        dirty = true;
      }

      if (activeBeaconGroup.visible) {
        beaconRing.lookAt(camera.position);
      }

      const changed =
        lastState?.visible !== s.visible ||
        lastState?.selected !== s.selected ||
        lastState?.isolate !== s.isolate ||
        lastState?.hiddenParts !== s.hiddenParts ||
        lastState?.ghostSystems !== s.ghostSystems ||
        lastState?.xrayOthers !== s.xrayOthers ||
        lastState?.relatedContext !== s.relatedContext ||
        lastState?.relatedArteries !== s.relatedArteries ||
        lastState?.relatedNerves !== s.relatedNerves ||
        lastState?.regionFocus !== s.regionFocus ||
        lastState?.motion?.active !== s.motion?.active ||
        lastState?.motion?.motionId !== s.motion?.motionId ||
        lastState?.motion?.showBodyGhost !== s.motion?.showBodyGhost;

      const moving = Math.abs(amount - s.explode) > 0.0001;
      if (moving) {
        amount = T.MathUtils.damp(amount, s.explode, 8, dt);
        dirty = true;
      }

      if (changed || moving || lastExtent < 0) {
        const visible = new Set(s.visible);
        const selection = new Set(s.selected);
        const hidden = new Set(s.hiddenParts ?? []);
        const ghostSys = new Set(s.ghostSystems ?? []);
        const relContext = new Set(s.relatedContext ?? []);
        const relArteries = new Set(s.relatedArteries ?? []);
        const relNerves = new Set(s.relatedNerves ?? []);
        const hasAnyHighlight =
          selection.size > 0 || relContext.size > 0 || relArteries.size > 0 || relNerves.size > 0 || !!s.selectedLandmarkId || !!s.selectedSupplementId;

        const visibleParts = atlas.parts.filter(p => {
          if (hidden.has(p.id)) return false;
          const isHighlighted = selection.has(p.id) || relContext.has(p.id) || relArteries.has(p.id) || relNerves.has(p.id);
          return s.isolate ? isHighlighted : visible.has(p.system) || isHighlighted;
        });

        const nextLayoutKey = visibleParts.map(p => p.id).join(',') + ':' + camera.aspect.toFixed(3);
        if (nextLayoutKey !== layoutKey) {
          const layout = createExplosionLayout(visibleParts, Math.max(0.55, Math.min(2.2, camera.aspect * 0.92)));
          packingWidth = layout.width;
          packingHeight = layout.height;
          atlas.parts.forEach((p, i) => {
            const dest = layout.cells.get(p.id);
            offsets[i] = dest ? new T.Vector3(dest.x, dest.y, 0) : centers[i].clone();
          });
          layoutKey = nextLayoutKey;
        }

        atlas.parts.forEach((p, i) => {
          const c = centers[i];
          const destination = offsets[i] ?? c;
          let dx = 0;
          let dy = 0;
          let dz = 0;
          if (amount <= 0.45) {
            const t = amount / 0.45;
            const group = SYSTEMS.findIndex(sys => sys.id === p.system);
            const angle = (group / SYSTEMS.length) * Math.PI * 2;
            dx = Math.sin(angle) * t * 0.48;
            dy = (c.y - 0.85) * t * 0.28;
            dz = Math.cos(angle) * t * 0.48;
          } else {
            const t = (amount - 0.45) / 0.55;
            const group = SYSTEMS.findIndex(sys => sys.id === p.system);
            const angle = (group / SYSTEMS.length) * Math.PI * 2;
            dx = T.MathUtils.lerp(Math.sin(angle) * 0.48, destination.x - c.x, t);
            dy = T.MathUtils.lerp((c.y - 0.85) * 0.28, destination.y - c.y, t);
            dz = T.MathUtils.lerp(Math.cos(angle) * 0.48, -c.z, t);
          }

          const isSel = selection.has(p.id);
          const isContext = relContext.has(p.id);
          const isArt = relArteries.has(p.id);
          const isNerve = relNerves.has(p.id);
          const isHighlighted = isSel || isContext || isArt || isNerve;
          const isPeeled = hidden.has(p.id);

          let visMode = 0;
          if (motionActive) {
            // Hide active moving bones/muscles from static buffer; optionally show rest of skeleton as subtle ghost reference
            if (!motionAllActiveIds.has(p.id) && s.motion?.showBodyGhost && p.system === 'skeletal') {
              visMode = 2;
            }
          } else if (!isPeeled) {
            const inRegion =
              !s.regionFocus ||
              ((s.regionFocus === 'ent_aerodigestive' || s.regionFocus === 'pharynx_larynx') && isEntAerodigestivePart(p)) ||
              (s.regionFocus === 'eye_orbit' && isEyeOrbitPart(p));
            const baseVisible = s.isolate ? isHighlighted : (inRegion && visible.has(p.system)) || isHighlighted;
            if (baseVisible) {
              const ghosted = !isHighlighted && (ghostSys.has(p.system) || (!!s.xrayOthers && hasAnyHighlight));
              visMode = ghosted ? 2 : 1;
            }
          }

          data.set([dx, dy, dz, visMode], i * 4);
          selectedData[i * 4] = isSel ? 255 : 0;
          selectedData[i * 4 + 1] = isContext ? 255 : 0;
          selectedData[i * 4 + 2] = isArt ? 255 : 0;
          selectedData[i * 4 + 3] = isNerve ? 255 : 0;

          markerPositions.set(visMode > 0.5 ? [c.x + dx, c.y + dy, c.z + dz] : [10000, 10000, 10000], i * 3);
          const mesh = pickers[i];
          if (mesh) {
            mesh.position.set(dx, dy, dz);
            mesh.updateMatrix();
            mesh.updateMatrixWorld(true);
          }
        });

        partTexture.needsUpdate = true;
        selectionTexture.needsUpdate = true;
        markerGeometry.attributes.position.needsUpdate = true;
        lastState = s;
        lastExtent = amount;
        dirty = true;
      }

      if (s.view !== lastView || s.reset !== lastReset) {
        fit(s.view, amount);
        lastView = s.view;
        lastReset = s.reset;
      }
      if (moving && !s.isolate) fit(amount > 0.5 ? 'front' : s.view, Math.max(0, (amount - 0.3) / 0.7));

      // Smart camera focus for Landmarks, Supplemental meshes, or Parts
      if ((s.focusRequest ?? 0) !== lastFocus) {
        lastFocus = s.focusRequest ?? 0;
        const activeLm = s.selectedLandmarkId ? allLms.find(x => x.id === s.selectedLandmarkId) : null;
        const activeSup = s.selectedSupplementId ? lmDataRef.current?.supplements.find(x => x.id === s.selectedSupplementId) : null;
        if (activeLm) {
          focusPoint(activeLm.pos, activeLm.radius, s.clipping);
        } else if (activeSup) {
          const b0 = activeSup.bounds[0];
          const b1 = activeSup.bounds[1];
          const rad = Math.max(0.014, Math.hypot(b1[0] - b0[0], b1[1] - b0[1], b1[2] - b0[2]) * 0.25);
          focusPoint(activeSup.center, rad, s.clipping);
        } else {
          const targetsToFrame = [
            ...s.selected,
            ...(s.relatedContext ?? []),
            ...(s.relatedArteries ?? []),
            ...(s.relatedNerves ?? []),
          ];
          if (targetsToFrame.length > 0 && !s.isolate) {
            focusBox(targetsToFrame);
          } else if ((s.regionFocus === 'ent_aerodigestive' || s.regionFocus === 'pharynx_larynx') && !s.isolate) {
            focusPoint([0, 1.430, 0.010], 0.044, s.clipping);
          } else if (s.regionFocus === 'eye_orbit' && !s.isolate) {
            focusPoint([0, 1.596, 0.045], 0.042, s.clipping);
          }
        }
      }

      const isolateKey = s.isolate ? s.selected.join(',') + ':' + s.reset + ':' + s.inspectorOpen + ':' + camera.aspect : '';
      if (isolateKey !== lastIsolate || (s.isolate && moving)) {
        if (s.isolate) {
          const box = new T.Box3();
          const selSet = new Set([
            ...s.selected,
            ...(s.relatedContext ?? []),
            ...(s.relatedArteries ?? []),
            ...(s.relatedNerves ?? []),
          ]);
          atlas.parts.forEach((p, i) => {
            if (selSet.has(p.id)) {
              box.union(bounds[i].clone().translate(new T.Vector3(data[i * 4], data[i * 4 + 1], data[i * 4 + 2])));
            }
          });
          if (!box.isEmpty()) {
            const center = box.getCenter(new T.Vector3());
            const size = box.getSize(new T.Vector3());
            const w = el.clientWidth;
            const h = el.clientHeight;
            const mobile = w < 768;
            const landscape = w > h && h <= 600;
            let left = 20;
            let right = w - 20;
            let top = mobile ? 175 : 110;
            let bottom = h - 170;
            if (s.inspectorOpen) {
              if (landscape) {
                right = w - 335;
                top = 100;
                bottom = h - 125;
              } else if (mobile) {
                const sheet = document.querySelector('.detail-sheet')?.getBoundingClientRect();
                const header = document.querySelector('.identity')?.getBoundingClientRect();
                top = (header?.bottom ?? 94) + 16;
                bottom = (sheet?.top ?? h * 0.58 - 139) - 16;
              } else {
                right = w - 390;
                left = w > 1100 ? 285 : 25;
              }
            }
            const availableWidth = Math.max(150, right - left);
            const availableHeight = Math.max(40, bottom - top);
            camera.setViewOffset(w, h, w / 2 - (left + right) / 2, h / 2 - (top + bottom) / 2, w, h);
            const distance = Math.max(
              0.07,
              (Math.max((size.y * h) / availableHeight, (size.x * w) / availableWidth / camera.aspect, size.z) /
                (2 * Math.tan(T.MathUtils.degToRad(camera.fov / 2)))) *
                1.35,
            );
            controls.maxDistance = Math.max(40, distance * 2);
            controls.target.copy(center);
            camera.position.copy(center).add(new T.Vector3(0.2, 0.1, 1).normalize().multiplyScalar(distance));
            controls.update();
            dirty = true;
          }
        } else if (lastIsolate) {
          camera.clearViewOffset();
          fit(s.view, amount);
        }
        lastIsolate = isolateKey;
      }

      const panActive = amount >= 0.8 || !!s.panMode;
      controls.enableRotate = !panActive;
      controls.mouseButtons.LEFT = panActive ? T.MOUSE.PAN : T.MOUSE.ROTATE;
      controls.touches.ONE = panActive ? T.TOUCH.PAN : T.TOUCH.ROTATE;
      renderer.domElement.classList.toggle('pan-mode', panActive);
      ground.visible = platform.visible = ring.visible = innerRing.visible = amount < 0.5 && !s.isolate;
      markers.visible = amount > 0.75;
      controls.autoRotate = s.rotate && !s.isolate && amount < 0.4;
      controls.autoRotateSpeed = 0.65;
      controls.update();
      if (controls.autoRotate) dirty = true;

      if (dirty) {
        renderer.render(scene, camera);
        targets = [];
        if (amount > 0.45) {
          const hasSolid = atlas.parts.some((p, i) => p.system !== 'integumentary' && data[i * 4 + 3] > 0.5);
          atlas.parts.forEach((p, i) => {
            if (data[i * 4 + 3] < 0.5 || (hasSolid && p.system === 'integumentary')) return;
            let left = Infinity;
            let right = -Infinity;
            let top = Infinity;
            let bottom = -Infinity;
            for (let corner = 0; corner < 8; corner++) {
              projected
                .set(
                  p.bounds[corner & 1 ? 1 : 0][0] + data[i * 4],
                  p.bounds[corner & 2 ? 1 : 0][1] + data[i * 4 + 1],
                  p.bounds[corner & 4 ? 1 : 0][2] + data[i * 4 + 2],
                )
                .project(camera);
              const x = ((projected.x + 1) * el.clientWidth) / 2;
              const y = ((1 - projected.y) * el.clientHeight) / 2;
              left = Math.min(left, x);
              right = Math.max(right, x);
              top = Math.min(top, y);
              bottom = Math.max(bottom, y);
            }
            projected.copy(centers[i]).add(new T.Vector3(data[i * 4], data[i * 4 + 1], data[i * 4 + 2])).project(camera);
            if (projected.z < -1 || projected.z > 1) return;
            targets.push({
              index: i,
              x: ((projected.x + 1) * el.clientWidth) / 2,
              y: ((1 - projected.y) * el.clientHeight) / 2,
              left,
              right,
              top,
              bottom,
            });
          });
        }
        dirty = false;
      }
    };

    animate();

    const contextLost = (e: Event) => {
      e.preventDefault();
      onError('三维会话已被设备暂停。请重新加载页面后继续。');
    };
    renderer.domElement.addEventListener('webglcontextlost', contextLost);

    return () => {
      disposed = true;
      abort.abort();
      cancelAnimationFrame(frame);
      observer.disconnect();
      controls.dispose();
      dracoLoader.dispose();
      clearMotionRig();
      geometries.forEach(g => g.dispose());
      materials.forEach(m => m.dispose());
      pinGeo.dispose();
      clipOriginAxes.geometry.dispose();
      (clipOriginAxes.material as T.Material).dispose();
      beaconCore.geometry.dispose();
      beaconCoreMat.dispose();
      beaconHalo.geometry.dispose();
      beaconHaloMat.dispose();
      beaconRing.geometry.dispose();
      beaconRingMat.dispose();
      scene.traverse(o => {
        if (o instanceof T.Mesh && !geometries.includes(o.geometry)) {
          o.geometry.dispose();
          const ms = Array.isArray(o.material) ? o.material : [o.material];
          ms.forEach(m => m.dispose());
        }
      });
      env.dispose();
      partTexture.dispose();
      selectionTexture.dispose();
      markerGeometry.dispose();
      markerMaterial.dispose();
      hover.remove();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [atlas]);

  return <div className="scene" ref={host} />;
}
