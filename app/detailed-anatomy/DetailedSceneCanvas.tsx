import {useEffect, useRef} from 'react';
import * as T from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {DRACOLoader} from 'three/examples/jsm/loaders/DRACOLoader.js';
import type {Atlas, Sex} from '../anatomy';
import {fetchJsonWithRetry, fetchModelChunk, resolveModelAssetUrl} from '../model-download';
import {PointerTap} from '../pointer-tap';
import {loadDetailedVariantBuffers} from './loader';
import {buildOrganInsideVolume, clipGeometryToBox, clipGeometryToVolume, guideContinuousDuctInsideVolume} from './organ-fit';
import type {DetailedClipState, DetailedNodeSpec, DetailedVariantSpec} from './types';

const atlasCache = new Map<Sex, Promise<Atlas>>();

function resolveAtlasForSex(targetSex: Sex, currentAtlas?: Atlas | null): Promise<Atlas> {
  if (currentAtlas && currentAtlas.sex === targetSex) {
    return Promise.resolve(currentAtlas);
  }
  const existing = atlasCache.get(targetSex);
  if (existing) return existing;
  const file = targetSex === 'female' ? 'models/atlas-female.json' : 'models/atlas.json';
  const p = fetchJsonWithRetry<Atlas>(resolveModelAssetUrl(file), {timeoutMs: 16000, retries: 2}).catch(err => {
    atlasCache.delete(targetSex);
    throw err;
  });
  atlasCache.set(targetSex, p);
  return p;
}

export type DetailedAppearanceMode = 'layered' | 'solid';

interface Props {
  atlas?: Atlas | null;
  variant: DetailedVariantSpec;
  selectedId: string | null;
  hiddenIds: string[];
  isolateSelected: boolean;
  appearance: DetailedAppearanceMode;
  explode: number;
  clip: DetailedClipState;
  resetToken: number;
  focusToken: number;
  retryToken: number;
  onSelect: (nodeId: string | null) => void;
  onHover?: (node: DetailedNodeSpec | null) => void;
  onLoadingChange: (info: {loading: boolean; progress: number; status: string; fromCache: boolean}) => void;
  onError: (msg: string | null) => void;
}

interface MeshRecord {
  node: DetailedNodeSpec;
  meshes: T.Mesh[];
  materials: T.MeshPhysicalMaterial[];
  basePositions: T.Vector3[];
  explodeDir: T.Vector3;
  center: T.Vector3;
}

export default function DetailedSceneCanvas({
  atlas,
  variant,
  selectedId,
  hiddenIds,
  isolateSelected,
  appearance,
  explode,
  clip,
  resetToken,
  focusToken,
  retryToken,
  onSelect,
  onHover,
  onLoadingChange,
  onError,
}: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef({
    selectedId,
    hiddenIds,
    isolateSelected,
    appearance,
    explode,
    clip,
  });
  stateRef.current = {selectedId, hiddenIds, isolateSelected, appearance, explode, clip};

  const callbacksRef = useRef({onSelect, onHover, onLoadingChange, onError});
  callbacksRef.current = {onSelect, onHover, onLoadingChange, onError};

  const sceneApiRef = useRef<{
    applyVisualState: () => void;
    resetCamera: () => void;
    focusNode: (nodeId: string) => void;
  } | null>(null);

  // Main Three.js lifecycle per variant + retryToken
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;

    const ac = new AbortController();
    let disposed = false;

    const width = Math.max(host.clientWidth, 1);
    const height = Math.max(host.clientHeight, 1);

    const renderer = new T.WebGLRenderer({
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.outputColorSpace = T.SRGBColorSpace;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.localClippingEnabled = true;
    host.innerHTML = '';
    host.appendChild(renderer.domElement);

    const scene = new T.Scene();
    const pmrem = new T.PMREMGenerator(renderer);
    const envRT = pmrem.fromScene(new RoomEnvironment(), 0.04);
    scene.environment = envRT.texture;
    pmrem.dispose();

    // Focus center & span in raw HRA world coords (meters)
    const fMin = new T.Vector3(...variant.focusBounds[0]);
    const fMax = new T.Vector3(...variant.focusBounds[1]);
    const focusCenter = fMin.clone().add(fMax).multiplyScalar(0.5);
    const focusSize = fMax.clone().sub(fMin);
    const focusRadius = Math.max(focusSize.length() * 0.5, 0.02);

    const camera = new T.PerspectiveCamera(38, width / height, Math.max(0.004, focusRadius * 0.05), Math.max(8, focusRadius * 20));
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = Math.max(0.01, focusRadius * 0.6);
    controls.maxDistance = Math.max(1.8, focusRadius * 12);

    // Warm anatomical studio lighting
    const hemi = new T.HemisphereLight(0xf6f0ea, 0x262936, 0.95);
    scene.add(hemi);
    const keyLight = new T.DirectionalLight(0xfff6ee, 1.55);
    keyLight.position.set(1.2, 1.6, 1.8);
    scene.add(keyLight);
    const fillLight = new T.DirectionalLight(0xcfe0ff, 0.72);
    fillLight.position.set(-1.5, 0.6, 1.0);
    scene.add(fillLight);
    const rimLight = new T.DirectionalLight(0xffdfc8, 0.85);
    rimLight.position.set(0.2, 1.1, -1.6);
    scene.add(rimLight);

    const rootGroup = new T.Group();
    scene.add(rootGroup);

    // Shift rootGroup so focusCenter sits at origin (0,0,0)
    rootGroup.position.copy(focusCenter).multiplyScalar(-1);

    // Three anatomical clipping planes in shifted scene coordinates (origin = focusCenter)
    const clipPlanes = {
      sagittal: new T.Plane(new T.Vector3(-1, 0, 0), 10),
      coronal: new T.Plane(new T.Vector3(0, 0, -1), 10),
      transverse: new T.Plane(new T.Vector3(0, -1, 0), 10),
    };

    const records = new Map<string, MeshRecord>();
    const pickables: T.Mesh[] = [];
    let hoveredId: string | null = null;

    let cameraAnim: {
      startPos: T.Vector3;
      endPos: T.Vector3;
      startTarget: T.Vector3;
      endTarget: T.Vector3;
      t: number;
    } | null = null;

    const animateCameraTo = (endTarget: T.Vector3, endPos: T.Vector3) => {
      cameraAnim = {
        startPos: camera.position.clone(),
        endPos,
        startTarget: controls.target.clone(),
        endTarget,
        t: 0,
      };
    };

    const sideSign = variant.side === 'right' ? -0.32 : variant.side === 'left' ? 0.32 : 0.18;

    const resetCamera = () => {
      const dist = focusRadius * 3.1;
      animateCameraTo(
        new T.Vector3(0, -focusSize.y * 0.06, 0),
        new T.Vector3(dist * sideSign, dist * 0.14, dist * 0.96),
      );
    };

    // Set initial camera immediately without animation
    {
      const dist = focusRadius * 3.1;
      controls.target.set(0, -focusSize.y * 0.06, 0);
      camera.position.set(dist * sideSign, dist * 0.14, dist * 0.96);
      controls.update();
    }

    const focusNode = (nodeId: string) => {
      const rec = records.get(nodeId);
      if (!rec) return;
      const localCenter = rec.center.clone().sub(focusCenter);
      const box = new T.Box3(
        new T.Vector3(...rec.node.bounds[0]).sub(focusCenter),
        new T.Vector3(...rec.node.bounds[1]).sub(focusCenter),
      );
      const sz = box.getSize(new T.Vector3());
      const r = Math.max(sz.length() * 0.5, 0.01);
      const dir = camera.position.clone().sub(controls.target).normalize();
      if (dir.lengthSq() < 0.001) dir.set(0, 0, 1);
      animateCameraTo(localCenter, localCenter.clone().addScaledVector(dir, Math.max(r * 3.4, focusRadius * 0.55)));
    };

    const computeActivePlanes = (clipState: DetailedClipState): T.Plane[] => {
      const active: T.Plane[] = [];
      const pad = 0.004;
      const halfX = focusSize.x * 0.5 + pad;
      const halfY = focusSize.y * 0.5 + pad;
      const halfZ = focusSize.z * 0.5 + pad;

      if (clipState.sagittal.enabled) {
        const x = (clipState.sagittal.pos - 0.5) * 2 * halfX;
        const sign = clipState.sagittal.flip ? 1 : -1;
        clipPlanes.sagittal.normal.set(sign, 0, 0);
        clipPlanes.sagittal.constant = -sign * x;
        active.push(clipPlanes.sagittal);
      }
      if (clipState.coronal.enabled) {
        const z = (clipState.coronal.pos - 0.5) * 2 * halfZ;
        const sign = clipState.coronal.flip ? 1 : -1;
        clipPlanes.coronal.normal.set(0, 0, sign);
        clipPlanes.coronal.constant = -sign * z;
        active.push(clipPlanes.coronal);
      }
      if (clipState.transverse.enabled) {
        const y = (clipState.transverse.pos - 0.5) * 2 * halfY;
        const sign = clipState.transverse.flip ? 1 : -1;
        clipPlanes.transverse.normal.set(0, sign, 0);
        clipPlanes.transverse.constant = -sign * y;
        active.push(clipPlanes.transverse);
      }
      return active;
    };

    const applyVisualState = () => {
      const st = stateRef.current;
      const hiddenSet = new Set(st.hiddenIds);
      const activePlanes = computeActivePlanes(st.clip);
      const hasSel = !!st.selectedId;

      for (const [id, rec] of records) {
        const isSelected = st.selectedId === id;
        const isHovered = hoveredId === id;
        const isHidden = hiddenSet.has(id);
        const visible = !isHidden && (!st.isolateSelected || !hasSel || isSelected);

        let opacity = st.appearance === 'layered' ? rec.node.defaultOpacity : 1.0;
        if (isSelected) {
          opacity = 1.0;
        } else if (hasSel && !st.isolateSelected) {
          opacity = Math.min(opacity, 0.34);
        } else if (isHovered) {
          opacity = Math.min(1.0, opacity + 0.22);
        }

        const isTransparent = opacity < 0.99;

        // Explode displacement proportional to layer distance from core
        const layerWeight = Math.max(0.25, (3 - rec.node.layer) * 0.45 + 0.55);
        const offsetDist = st.explode * focusRadius * 0.95 * layerWeight;

        for (let i = 0; i < rec.meshes.length; i++) {
          const mesh = rec.meshes[i];
          const mat = rec.materials[i];
          mesh.visible = visible;
          mesh.position.copy(rec.basePositions[i]).addScaledVector(rec.explodeDir, offsetDist);

          mat.opacity = opacity;
          mat.transparent = isTransparent;
          // Keep depthWrite enabled with inner-to-outer renderOrder so translucent shells
          // never self-overlap into triangle-sorting mosaic patches while inner opaque vessels remain visible.
          mat.depthWrite = true;
          mat.clippingPlanes = activePlanes;
          mat.side = activePlanes.length > 0 ? T.DoubleSide : T.FrontSide;
          // Render opaque inner structures first (10..13), then translucent shells inner-to-outer (30..42).
          mesh.renderOrder = isTransparent ? 30 + (3 - rec.node.layer) * 4 : 10 + (3 - rec.node.layer);

          if (isSelected) {
            mat.emissive.set('#ff9b54');
            mat.emissiveIntensity = 0.42;
          } else if (isHovered) {
            mat.emissive.set('#80c8ff');
            mat.emissiveIntensity = 0.24;
          } else {
            mat.emissive.set('#000000');
            mat.emissiveIntensity = 0;
          }
          mat.needsUpdate = true;
        }
      }
    };

    sceneApiRef.current = {applyVisualState, resetCamera, focusNode};

    // Raycasting for click & hover (respects visibility & clipping planes!)
    const raycaster = new T.Raycaster();
    const ndc = new T.Vector2();
    const tap = new PointerTap();

    const pickAt = (clientX: number, clientY: number): string | null => {
      const rect = renderer.domElement.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return null;
      ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(ndc, camera);
      const hits = raycaster.intersectObjects(pickables, false);
      const activePlanes = computeActivePlanes(stateRef.current.clip);
      for (const hit of hits) {
        const obj = hit.object as T.Mesh;
        if (!obj.visible) continue;
        // Skip points clipped away by active clipping planes
        if (activePlanes.some(pl => pl.distanceToPoint(hit.point) < -1e-4)) continue;
        const nid = obj.userData.detailedNodeId as string | undefined;
        if (nid) return nid;
      }
      return null;
    };

    const onPointerDown = (e: PointerEvent) => {
      cameraAnim = null;
      tap.down(e.pointerId, e.clientX, e.clientY, 8);
    };
    const onPointerMove = (e: PointerEvent) => {
      tap.move(e.pointerId, e.clientX, e.clientY);
      if (e.buttons !== 0) return;
      const nid = pickAt(e.clientX, e.clientY);
      if (nid !== hoveredId) {
        hoveredId = nid;
        renderer.domElement.style.cursor = nid ? 'pointer' : 'grab';
        callbacksRef.current.onHover?.(nid ? records.get(nid)?.node ?? null : null);
        applyVisualState();
      }
    };
    const onPointerUp = (e: PointerEvent) => {
      if (!tap.up(e.pointerId, e.clientX, e.clientY)) return;
      const nid = pickAt(e.clientX, e.clientY);
      callbacksRef.current.onSelect(nid);
    };
    const onPointerLeave = () => {
      if (hoveredId !== null) {
        hoveredId = null;
        callbacksRef.current.onHover?.(null);
        applyVisualState();
      }
    };

    renderer.domElement.addEventListener('pointerdown', onPointerDown);
    renderer.domElement.addEventListener('pointermove', onPointerMove);
    renderer.domElement.addEventListener('pointerup', onPointerUp);
    renderer.domElement.addEventListener('pointerleave', onPointerLeave);

    const ro = new ResizeObserver(() => {
      if (disposed) return;
      const w = Math.max(host.clientWidth, 1);
      const h = Math.max(host.clientHeight, 1);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    ro.observe(host);

    let rafId = 0;
    const renderLoop = () => {
      if (disposed) return;
      rafId = requestAnimationFrame(renderLoop);
      if (cameraAnim) {
        cameraAnim.t = Math.min(1, cameraAnim.t + 0.08);
        const k = 1 - Math.pow(1 - cameraAnim.t, 3);
        camera.position.lerpVectors(cameraAnim.startPos, cameraAnim.endPos, k);
        controls.target.lerpVectors(cameraAnim.startTarget, cameraAnim.endTarget, k);
        if (cameraAnim.t >= 1) cameraAnim = null;
      }
      controls.update();
      renderer.render(scene, camera);
    };
    renderLoop();

    // Load GLB assets via Cache API + online on-demand loader
    (async () => {
      callbacksRef.current.onError(null);
      callbacksRef.current.onLoadingChange({
        loading: true,
        progress: 0.02,
        status: '正在检查本地缓存并准备精细模型…',
        fromCache: false,
      });

      try {
        let allFromCache = true;
        let meshSeq = 0;
        const hraOrganMeshes: T.Mesh[] = [];

        if (variant.assets.length === 0) {
          // Mode A (whole-body-subtree): build directly from local main-atlas binary chunks (0 MB external download)
          callbacksRef.current.onLoadingChange({
            loading: true,
            progress: 0.18,
            status: '正在从内置全身图谱提取精细子树…',
            fromCache: true,
          });
          const srcSex: Sex = variant.atlasSource ?? variant.sex;
          const targetAtlas = await resolveAtlasForSex(srcSex, atlas);
          if (disposed) return;

          const partById = new Map(targetAtlas.parts.map(p => [p.id, p]));
          const neededChunks = new Set<number>();
          for (const spec of variant.nodes) {
            const pNames = spec.nodeNames && spec.nodeNames.length > 0 ? spec.nodeNames : [spec.nodeName];
            for (const pn of pNames) {
              const p = partById.get(pn);
              if (p) neededChunks.add(p.chunk);
            }
          }

          const chunkBufs = new Map<number, ArrayBuffer>();
          const chunkArr = Array.from(neededChunks);
          let loadedChunks = 0;
          await Promise.all(
            chunkArr.map(async cIdx => {
              const chunk = targetAtlas.chunks[cIdx];
              if (!chunk) return;
              const buf = await fetchModelChunk(chunk, {signal: ac.signal});
              chunkBufs.set(cIdx, buf);
              loadedChunks += 1;
              if (!disposed) {
                callbacksRef.current.onLoadingChange({
                  loading: true,
                  progress: 0.2 + (loadedChunks / Math.max(chunkArr.length, 1)) * 0.72,
                  status: `正在载入内置高精度网格 (${loadedChunks}/${chunkArr.length})…`,
                  fromCache: true,
                });
              }
            }),
          );
          if (disposed) return;

          const subtreeGroup = new T.Group();
          for (const spec of variant.nodes) {
            if (spec.assetId === 'supplemental') continue;
            const pNames = spec.nodeNames && spec.nodeNames.length > 0 ? spec.nodeNames : [spec.nodeName];
            const nodeMeshes: T.Mesh[] = [];
            const nodeMats: T.MeshPhysicalMaterial[] = [];
            const nodeBasePos: T.Vector3[] = [];

            const layerOffset = spec.layer === 0 ? -4.0 : spec.layer === 1 ? -2.0 : spec.layer === 2 ? 0.0 : 1.5;

            for (const pn of pNames) {
              const p = partById.get(pn);
              if (!p) continue;
              const buf = chunkBufs.get(p.chunk);
              if (!buf) continue;

              const g = new T.BufferGeometry();
              g.setAttribute('position', new T.BufferAttribute(new Float32Array(buf, p.positions, p.vertexCount * 3), 3));
              g.setAttribute('normal', new T.BufferAttribute(new Int16Array(buf, p.normals, p.vertexCount * 3), 3, true));
              g.setIndex(new T.BufferAttribute(new Uint32Array(buf, p.indices, p.indexCount), 1));
              g.computeBoundingBox();
              g.computeBoundingSphere();

              const mat = new T.MeshPhysicalMaterial({
                color: new T.Color(spec.color),
                roughness: spec.layer === 3 ? 0.30 : 0.38,
                metalness: 0.04,
                clearcoat: spec.layer === 0 ? 0.5 : 0.35,
                clearcoatRoughness: 0.22,
                transparent: spec.defaultOpacity < 0.99,
                opacity: spec.defaultOpacity,
                depthWrite: true,
                polygonOffset: true,
                polygonOffsetFactor: layerOffset,
                polygonOffsetUnits: layerOffset * 2.5 + (meshSeq++ % 8) * 0.25,
              });
              const mesh = new T.Mesh(g, mat);
              mesh.userData.detailedNodeId = spec.id;
              subtreeGroup.add(mesh);
              pickables.push(mesh);
              nodeMeshes.push(mesh);
              nodeMats.push(mat);
              nodeBasePos.push(mesh.position.clone());
            }

            if (nodeMeshes.length === 0) continue;

            const bMin = new T.Vector3(...spec.bounds[0]);
            const bMax = new T.Vector3(...spec.bounds[1]);
            const center = bMin.add(bMax).multiplyScalar(0.5);
            const explodeDir = center.clone().sub(focusCenter);
            if (explodeDir.lengthSq() < 1e-6) explodeDir.set(0, 1, 0);
            else explodeDir.normalize();

            records.set(spec.id, {
              node: spec,
              meshes: nodeMeshes,
              materials: nodeMats,
              basePositions: nodeBasePos,
              explodeDir,
              center,
            });
          }

          // Optional local supplemental GLB (e.g., lung parenchyma lobes in exact main-atlas world space)
          if (variant.supplementalGlb) {
            const supSpecs = new Map<string, DetailedNodeSpec>();
            for (const spec of variant.nodes) {
              if (spec.assetId === 'supplemental') supSpecs.set(spec.nodeName, spec);
            }
            if (supSpecs.size > 0) {
              const draco = new DRACOLoader();
              draco.setDecoderPath(resolveModelAssetUrl('/draco/'));
              const supLoader = new GLTFLoader();
              supLoader.setDRACOLoader(draco);
              const gltf = await new Promise<{scene: T.Group}>((resolve, reject) => {
                supLoader.load(resolveModelAssetUrl(variant.supplementalGlb!), resolve, undefined, reject);
              });
              draco.dispose();
              if (disposed) return;

              const matchedMeshes: Array<{spec: DetailedNodeSpec; mesh: T.Mesh}> = [];
              gltf.scene.traverse(obj => {
                if (!(obj instanceof T.Mesh)) return;
                const clean = obj.name.replace(/\.00\d+$/, '');
                const spec = supSpecs.get(obj.name) ?? supSpecs.get(clean);
                if (!spec) return;
                matchedMeshes.push({spec, mesh: obj});
              });

              for (const {spec, mesh} of matchedMeshes) {
                const layerOffset = spec.layer === 0 ? -4.0 : spec.layer === 1 ? -2.0 : spec.layer === 2 ? 0.0 : 1.5;
                const mat = new T.MeshPhysicalMaterial({
                  color: new T.Color(spec.color),
                  roughness: spec.layer === 0 ? 0.34 : 0.38,
                  metalness: 0.03,
                  clearcoat: spec.layer === 0 ? 0.45 : 0.3,
                  clearcoatRoughness: 0.24,
                  transparent: spec.defaultOpacity < 0.99,
                  opacity: spec.defaultOpacity,
                  depthWrite: true,
                  polygonOffset: true,
                  polygonOffsetFactor: layerOffset,
                  polygonOffsetUnits: layerOffset * 2.5 + (meshSeq++ % 8) * 0.25,
                });
                const clonedGeom = mesh.geometry.clone();
                mesh.updateWorldMatrix(true, false);
                clonedGeom.applyMatrix4(mesh.matrixWorld);
                clonedGeom.computeBoundingBox();
                clonedGeom.computeBoundingSphere();

                const m = new T.Mesh(clonedGeom, mat);
                m.userData.detailedNodeId = spec.id;
                subtreeGroup.add(m);
                pickables.push(m);

                const bMin = new T.Vector3(...spec.bounds[0]);
                const bMax = new T.Vector3(...spec.bounds[1]);
                const center = bMin.add(bMax).multiplyScalar(0.5);
                const explodeDir = center.clone().sub(focusCenter);
                if (explodeDir.lengthSq() < 1e-6) explodeDir.set(0, 1, 0);
                else explodeDir.normalize();

                records.set(spec.id, {
                  node: spec,
                  meshes: [m],
                  materials: [mat],
                  basePositions: [m.position.clone()],
                  explodeDir,
                  center,
                });
              }
            }
          }

          rootGroup.add(subtreeGroup);
        } else {
          // Mode B (standalone HRA GLB): on-demand load + Cache API
          const loaded = await loadDetailedVariantBuffers(variant, {
            signal: ac.signal,
            onProgress: (bytesLoaded, total) => {
              if (disposed) return;
              const ratio = total > 0 ? bytesLoaded / total : 0;
              const mbLoaded = (bytesLoaded / (1024 * 1024)).toFixed(2);
              const mbTotal = (total / (1024 * 1024)).toFixed(2);
              callbacksRef.current.onLoadingChange({
                loading: true,
                progress: Math.max(0.05, Math.min(0.88, ratio * 0.88)),
                status: `正在下载精细解剖模型 (${mbLoaded} / ${mbTotal} MB)…`,
                fromCache: false,
              });
            },
            onStatus: msg => {
              if (disposed) return;
              callbacksRef.current.onLoadingChange({
                loading: true,
                progress: 0.3,
                status: msg,
                fromCache: false,
              });
            },
          });
          allFromCache = loaded.allFromCache;
          const {buffers} = loaded;

          if (disposed) return;
          callbacksRef.current.onLoadingChange({
            loading: true,
            progress: 0.92,
            status: allFromCache ? '命中本地离线缓存，正在构建三维结构…' : '正在解析三维网格并写入离线缓存…',
            fromCache: allFromCache,
          });

          const gltfLoader = new GLTFLoader();
          const nodeByAssetAndName = new Map<string, DetailedNodeSpec>();
          for (const n of variant.nodes) {
            nodeByAssetAndName.set(`${n.assetId}::${n.nodeName}`, n);
          }

          for (const {asset, buffer} of buffers) {
            if (disposed) return;
            const gltf = await gltfLoader.parseAsync(buffer, '');
            if (disposed) return;

            gltf.scene.updateMatrixWorld(true);
            gltf.scene.traverse(obj => {
              if (!(obj instanceof T.Mesh)) return;
              const spec = nodeByAssetAndName.get(`${asset.id}::${obj.name}`);
              if (!spec) {
                obj.visible = false;
                return;
              }
              const layerOffset = spec.layer === 0 ? -4.0 : spec.layer === 1 ? -2.0 : spec.layer === 2 ? 0.0 : 1.5;
              const mat = new T.MeshPhysicalMaterial({
                color: new T.Color(spec.color),
                roughness: spec.groupId === 'collecting' ? 0.34 : 0.38,
                metalness: 0.03,
                clearcoat: spec.groupId === 'capsule' ? 0.55 : 0.35,
                clearcoatRoughness: 0.22,
                transparent: spec.defaultOpacity < 0.99,
                opacity: spec.defaultOpacity,
                depthWrite: true,
                polygonOffset: true,
                polygonOffsetFactor: layerOffset,
                polygonOffsetUnits: layerOffset * 2.5 + (meshSeq++ % 8) * 0.25,
              });
              obj.material = mat;
              obj.userData.detailedNodeId = spec.id;
              pickables.push(obj);
              if (spec.layer <= 2) {
                hraOrganMeshes.push(obj);
              }

              let rec = records.get(spec.id);
              if (!rec) {
                const bMin = new T.Vector3(...spec.bounds[0]);
                const bMax = new T.Vector3(...spec.bounds[1]);
                const center = bMin.add(bMax).multiplyScalar(0.5);
                const explodeDir = center.clone().sub(focusCenter);
                if (explodeDir.lengthSq() < 1e-6) explodeDir.set(0, 1, 0);
                else explodeDir.normalize();

                rec = {
                  node: spec,
                  meshes: [],
                  materials: [],
                  basePositions: [],
                  explodeDir,
                  center,
                };
                records.set(spec.id, rec);
              }
              rec.meshes.push(obj);
              rec.materials.push(mat);
              rec.basePositions.push(obj.position.clone());
            });

            rootGroup.add(gltf.scene);
          }
        }

        // Load main-atlas internal vessels & exocrine/endocrine ducts overlay if configured
        if (variant.atlasOverlay && atlas && variant.atlasOverlay.parts.length > 0 && !disposed) {
          const ov = variant.atlasOverlay;
          const partById = new Map(atlas.parts.map(p => [p.id, p]));
          const neededChunks = new Set<number>();
          for (const op of ov.parts) {
            const pIds = op.partIds && op.partIds.length > 0 ? op.partIds : [op.partId];
            for (const pid of pIds) {
              const p = partById.get(pid);
              if (p) neededChunks.add(p.chunk);
            }
          }

          if (neededChunks.size > 0) {
            const chunkBufs = new Map<number, ArrayBuffer>();
            await Promise.all(
              Array.from(neededChunks).map(async cIdx => {
                const chunk = atlas.chunks[cIdx];
                if (!chunk) return;
                try {
                  const buf = await fetchModelChunk(chunk, {signal: ac.signal});
                  chunkBufs.set(cIdx, buf);
                } catch {
                  // Non-blocking: skip overlay chunk on error
                }
              }),
            );

            if (!disposed) {
              const sMin = new T.Vector3(...ov.sourceBounds[0]);
              const sMax = new T.Vector3(...ov.sourceBounds[1]);
              const sCenter = sMin.clone().add(sMax).multiplyScalar(0.5);
              const sSize = sMax.clone().sub(sMin);

              const tBounds = ov.targetBounds ?? variant.focusBounds;
              const tMin = new T.Vector3(...tBounds[0]);
              const tMax = new T.Vector3(...tBounds[1]);
              const tCenter = tMin.clone().add(tMax).multiplyScalar(0.5);
              const tSize = tMax.clone().sub(tMin);

              const sx = sSize.x > 1e-4 ? tSize.x / sSize.x : 1;
              const sy = sSize.y > 1e-4 ? tSize.y / sSize.y : 1;
              const sz = sSize.z > 1e-4 ? tSize.z / sSize.z : 1;
              const uScale = Math.min(sx, sy, sz) * 0.90;

              const scaleVec = ov.anisotropicFit
                ? new T.Vector3(
                    Math.min(sx * 0.88, uScale * 1.25),
                    Math.min(sy * 0.88, uScale * 1.25),
                    Math.min(sz * 0.88, uScale * 1.25),
                  )
                : new T.Vector3(uScale, uScale, uScale);

              const overlayGroup = new T.Group();
              // Transform: p_hra = (p_atlas - sCenter) * scaleVec + tCenter
              overlayGroup.position.set(
                tCenter.x - sCenter.x * scaleVec.x,
                tCenter.y - sCenter.y * scaleVec.y,
                tCenter.z - sCenter.z * scaleVec.z,
              );
              overlayGroup.scale.copy(scaleVec);

              // Precompute organ inside-volume mask if constraining intra-organ vessels/ducts inside HRA surface
              rootGroup.updateMatrixWorld(true);
              overlayGroup.updateMatrix();
              const overlayToWorld = new T.Matrix4().multiplyMatrices(rootGroup.matrixWorld, overlayGroup.matrix);

              let organVolume = null;
              if (ov.constrainMode === 'inside' && hraOrganMeshes.length > 0) {
                const organWorldBox = new T.Box3();
                for (const hm of hraOrganMeshes) {
                  organWorldBox.expandByObject(hm);
                }
                if (!organWorldBox.isEmpty()) {
                  organVolume = buildOrganInsideVolume(hraOrganMeshes, organWorldBox, 48);
                }
              }

              // Continuous single-duct organs (e.g. pancreas) use smooth centerline guidance
              // instead of triangle-only clipping so the duct stays uninterrupted & smooth.
              const isContinuousDuctOverlay =
                ov.constrainMode === 'inside' && !ov.clipBounds && ov.parts.length <= 4;

              const clipMin = ov.clipBounds ? new T.Vector3(...ov.clipBounds[0]) : null;
              const clipMax = ov.clipBounds ? new T.Vector3(...ov.clipBounds[1]) : null;

              for (const op of ov.parts) {
                const pIds = op.partIds && op.partIds.length > 0 ? op.partIds : [op.partId];
                const opMeshes: T.Mesh[] = [];
                const opMats: T.MeshPhysicalMaterial[] = [];
                const opBasePos: T.Vector3[] = [];
                let totalTris = 0;
                const unionMin = new T.Vector3(Infinity, Infinity, Infinity);
                const unionMax = new T.Vector3(-Infinity, -Infinity, -Infinity);

                for (const pid of pIds) {
                  const p = partById.get(pid);
                  if (!p) continue;
                  const buf = chunkBufs.get(p.chunk);
                  if (!buf) continue;

                  let g: T.BufferGeometry | null = new T.BufferGeometry();
                  g.setAttribute('position', new T.BufferAttribute(new Float32Array(buf, p.positions, p.vertexCount * 3), 3));
                  g.setAttribute('normal', new T.BufferAttribute(new Int16Array(buf, p.normals, p.vertexCount * 3), 3, true));
                  g.setIndex(new T.BufferAttribute(new Uint32Array(buf, p.indices, p.indexCount), 1));

                  if (clipMin && clipMax && !op.extraParenchymal) {
                    const clipped = clipGeometryToBox(g, clipMin, clipMax);
                    if (clipped !== g) g.dispose();
                    g = clipped;
                    if (!g) continue;
                  }

                  if (organVolume && !op.extraParenchymal) {
                    if (isContinuousDuctOverlay) {
                      guideContinuousDuctInsideVolume(g, overlayToWorld, organVolume);
                    }
                    const trimmed = clipGeometryToVolume(g, overlayToWorld, organVolume);
                    if (trimmed !== g) g.dispose();
                    g = trimmed;
                    if (!g) continue;
                  }

                  g.computeBoundingBox();
                  g.computeBoundingSphere();

                  const mat = new T.MeshPhysicalMaterial({
                    color: new T.Color(op.color),
                    roughness: 0.30,
                    metalness: 0.05,
                    clearcoat: 0.48,
                    clearcoatRoughness: 0.18,
                    polygonOffset: true,
                    polygonOffsetFactor: 0.8,
                    polygonOffsetUnits: 1.0,
                  });
                  const mesh = new T.Mesh(g, mat);
                  mesh.userData.detailedNodeId = op.id;
                  overlayGroup.add(mesh);
                  pickables.push(mesh);
                  opMeshes.push(mesh);
                  opMats.push(mat);
                  opBasePos.push(mesh.position.clone());

                  const idx = g.getIndex();
                  totalTris += idx ? Math.floor(idx.count / 3) : Math.floor((g.getAttribute('position')?.count ?? 0) / 3);
                  if (g.boundingBox) {
                    const b0 = g.boundingBox.min.clone().sub(sCenter).multiply(scaleVec).add(tCenter);
                    const b1 = g.boundingBox.max.clone().sub(sCenter).multiply(scaleVec).add(tCenter);
                    unionMin.min(b0);
                    unionMax.max(b1);
                  }
                }

                if (opMeshes.length === 0) continue;

                const center = unionMin.clone().add(unionMax).multiplyScalar(0.5);
                const explodeDir = center.clone().sub(focusCenter);
                if (explodeDir.lengthSq() < 1e-6) explodeDir.set(0, 1, 0);
                else explodeDir.normalize();

                const nodeSpec: DetailedNodeSpec = {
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
                  triangles: totalTris,
                  bounds: [
                    [unionMin.x, unionMin.y, unionMin.z],
                    [unionMax.x, unionMax.y, unionMax.z],
                  ],
                  summary: op.summary,
                  clinical: op.clinical,
                };

                records.set(op.id, {
                  node: nodeSpec,
                  meshes: opMeshes,
                  materials: opMats,
                  basePositions: opBasePos,
                  explodeDir,
                  center,
                });
              }

              rootGroup.add(overlayGroup);
            }
          }
        }

        applyVisualState();
        callbacksRef.current.onLoadingChange({
          loading: false,
          progress: 1,
          status: allFromCache ? '已从离线缓存加载' : '加载完成（已缓存供离线查看）',
          fromCache: allFromCache,
        });
      } catch (err) {
        if (disposed || (err instanceof DOMException && err.name === 'AbortError')) return;
        callbacksRef.current.onLoadingChange({
          loading: false,
          progress: 0,
          status: '',
          fromCache: false,
        });
        callbacksRef.current.onError(
          err instanceof Error ? err.message : '精细解剖模型加载失败，请检查网络连接后重试。',
        );
      }
    })();

    return () => {
      disposed = true;
      ac.abort();
      cancelAnimationFrame(rafId);
      ro.disconnect();
      renderer.domElement.removeEventListener('pointerdown', onPointerDown);
      renderer.domElement.removeEventListener('pointermove', onPointerMove);
      renderer.domElement.removeEventListener('pointerup', onPointerUp);
      renderer.domElement.removeEventListener('pointerleave', onPointerLeave);
      controls.dispose();
      for (const rec of records.values()) {
        for (const m of rec.meshes) m.geometry?.dispose();
        for (const mat of rec.materials) mat.dispose();
      }
      envRT.dispose();
      renderer.dispose();
      sceneApiRef.current = null;
    };
  }, [variant, atlas, retryToken]);

  // Sync visual props without reloading GLBs
  useEffect(() => {
    sceneApiRef.current?.applyVisualState();
  }, [selectedId, hiddenIds, isolateSelected, appearance, explode, clip]);

  useEffect(() => {
    if (resetToken > 0) sceneApiRef.current?.resetCamera();
  }, [resetToken]);

  useEffect(() => {
    if (focusToken > 0 && selectedId) sceneApiRef.current?.focusNode(selectedId);
  }, [focusToken, selectedId]);

  return <div ref={hostRef} className="detailed-canvas-host" />;
}
