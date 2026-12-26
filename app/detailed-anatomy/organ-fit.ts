import * as T from 'three';

/**
 * Cleanly clip a BufferGeometry to an axis-aligned box in its own local space.
 * Triangles with all 3 vertices inside the box are kept verbatim — NO vertex
 * positions are moved and original smooth vertex normals are preserved intact.
 * Returns null if no triangles remain.
 */
export function clipGeometryToBox(
  geom: T.BufferGeometry,
  boxMin: T.Vector3,
  boxMax: T.Vector3,
): T.BufferGeometry | null {
  const posAttr = geom.getAttribute('position');
  const normAttr = geom.getAttribute('normal');
  const idxAttr = geom.getIndex();
  if (!posAttr || !idxAttr) return geom;

  const posArr = posAttr.array as Float32Array;
  const idxArr = idxAttr.array;

  const minX = boxMin.x;
  const minY = boxMin.y;
  const minZ = boxMin.z;
  const maxX = boxMax.x;
  const maxY = boxMax.y;
  const maxZ = boxMax.z;

  const inBox = (vi: number) => {
    const o = vi * 3;
    const x = posArr[o];
    const y = posArr[o + 1];
    const z = posArr[o + 2];
    return x >= minX && x <= maxX && y >= minY && y <= maxY && z >= minZ && z <= maxZ;
  };

  const keptIndices: number[] = [];
  for (let i = 0; i < idxArr.length; i += 3) {
    const a = idxArr[i];
    const b = idxArr[i + 1];
    const c = idxArr[i + 2];
    if (inBox(a) && inBox(b) && inBox(c)) {
      keptIndices.push(a, b, c);
    }
  }

  if (keptIndices.length === 0) return null;
  if (keptIndices.length === idxArr.length) return geom;

  const out = new T.BufferGeometry();
  out.setAttribute('position', posAttr.clone());
  if (normAttr) {
    out.setAttribute('normal', normAttr.clone());
  }
  out.setIndex(keptIndices);
  out.computeBoundingBox();
  out.computeBoundingSphere();
  return out;
}

export interface OrganInsideVolume {
  res: number;
  min: T.Vector3;
  size: T.Vector3;
  /** 1 if voxel is inside the HRA organ solid envelope, 0 otherwise */
  inside: Uint8Array;
  hasInside: boolean;
}

interface TriXY {
  ax: number;
  ay: number;
  az: number;
  bx: number;
  by: number;
  bz: number;
  cx: number;
  cy: number;
  cz: number;
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
}

/**
 * Voxelize HRA organ parenchyma meshes into a 3D solid envelope occupancy grid
 * using XY-column Z-ray [minHit, maxHit] span fill. Using the outer envelope
 * span prevents false internal holes when an organ is composed of multiple
 * adjacent segment meshes (e.g. Couinaud liver segments).
 */
export function buildOrganInsideVolume(
  meshes: T.Mesh[],
  bounds: T.Box3,
  res = 48,
): OrganInsideVolume {
  const min = bounds.min.clone();
  const size = bounds.getSize(new T.Vector3());
  const total = res * res * res;
  const inside = new Uint8Array(total);

  if (size.x < 1e-5 || size.y < 1e-5 || size.z < 1e-5 || meshes.length === 0) {
    return {res, min, size, inside, hasInside: false};
  }

  const tris: TriXY[] = [];
  const va = new T.Vector3();
  const vb = new T.Vector3();
  const vc = new T.Vector3();

  for (const mesh of meshes) {
    const geom = mesh.geometry;
    const pos = geom.getAttribute('position');
    if (!pos) continue;
    mesh.updateWorldMatrix(true, false);
    const mw = mesh.matrixWorld;
    const idx = geom.getIndex();
    const triCount = idx ? idx.count / 3 : pos.count / 3;

    for (let t = 0; t < triCount; t++) {
      const i0 = idx ? idx.getX(t * 3) : t * 3;
      const i1 = idx ? idx.getX(t * 3 + 1) : t * 3 + 1;
      const i2 = idx ? idx.getX(t * 3 + 2) : t * 3 + 2;
      va.fromBufferAttribute(pos, i0).applyMatrix4(mw);
      vb.fromBufferAttribute(pos, i1).applyMatrix4(mw);
      vc.fromBufferAttribute(pos, i2).applyMatrix4(mw);

      tris.push({
        ax: va.x,
        ay: va.y,
        az: va.z,
        bx: vb.x,
        by: vb.y,
        bz: vb.z,
        cx: vc.x,
        cy: vc.y,
        cz: vc.z,
        minX: Math.min(va.x, vb.x, vc.x),
        maxX: Math.max(va.x, vb.x, vc.x),
        minY: Math.min(va.y, vb.y, vc.y),
        maxY: Math.max(va.y, vb.y, vc.y),
      });
    }
  }

  const cellTris: TriXY[][] = Array.from({length: res * res}, () => []);
  const invSx = res / size.x;
  const invSy = res / size.y;
  for (const tr of tris) {
    const x0 = Math.max(0, Math.min(res - 1, Math.floor((tr.minX - min.x) * invSx)));
    const x1 = Math.max(0, Math.min(res - 1, Math.floor((tr.maxX - min.x) * invSx)));
    const y0 = Math.max(0, Math.min(res - 1, Math.floor((tr.minY - min.y) * invSy)));
    const y1 = Math.max(0, Math.min(res - 1, Math.floor((tr.maxY - min.y) * invSy)));
    for (let iy = y0; iy <= y1; iy++) {
      const rowOff = iy * res;
      for (let ix = x0; ix <= x1; ix++) {
        cellTris[rowOff + ix].push(tr);
      }
    }
  }

  const stepX = size.x / res;
  const stepY = size.y / res;
  const stepZ = size.z / res;
  let insideCount = 0;

  for (let iy = 0; iy < res; iy++) {
    const py = min.y + (iy + 0.5) * stepY;
    for (let ix = 0; ix < res; ix++) {
      const px = min.x + (ix + 0.5) * stepX;
      const bucket = cellTris[iy * res + ix];
      if (bucket.length === 0) continue;

      let zMin = Infinity;
      let zMax = -Infinity;
      let hitCount = 0;
      for (let k = 0; k < bucket.length; k++) {
        const tr = bucket[k];
        if (px < tr.minX || px > tr.maxX || py < tr.minY || py > tr.maxY) continue;
        const v0x = tr.cx - tr.ax;
        const v0y = tr.cy - tr.ay;
        const v1x = tr.bx - tr.ax;
        const v1y = tr.by - tr.ay;
        const v2x = px - tr.ax;
        const v2y = py - tr.ay;
        const det = v0x * v1y - v1x * v0y;
        if (Math.abs(det) < 1e-12) continue;
        const invDet = 1 / det;
        const u = (v2x * v1y - v1x * v2y) * invDet;
        if (u < -1e-6 || u > 1 + 1e-6) continue;
        const v = (v0x * v2y - v2x * v0y) * invDet;
        if (v < -1e-6 || u + v > 1 + 1e-6) continue;
        const z = tr.az + u * (tr.cz - tr.az) + v * (tr.bz - tr.az);
        if (z < zMin) zMin = z;
        if (z > zMax) zMax = z;
        hitCount++;
      }

      if (hitCount < 2 || zMax - zMin < 1e-4) continue;
      const iz0 = Math.max(0, Math.ceil((zMin - min.z) / stepZ - 0.5));
      const iz1 = Math.min(res - 1, Math.floor((zMax - min.z) / stepZ - 0.5));
      for (let iz = iz0; iz <= iz1; iz++) {
        inside[(iz * res + iy) * res + ix] = 1;
        insideCount++;
      }
    }
  }

  return {res, min, size, inside, hasInside: insideCount >= 16};
}

function isWorldPointInsideVolume(v: T.Vector3, volume: OrganInsideVolume): boolean {
  const {res, min, size, inside} = volume;
  if (
    v.x < min.x ||
    v.x > min.x + size.x ||
    v.y < min.y ||
    v.y > min.y + size.y ||
    v.z < min.z ||
    v.z > min.z + size.z
  ) {
    return false;
  }
  const ix = Math.max(0, Math.min(res - 1, Math.floor(((v.x - min.x) / size.x) * res)));
  const iy = Math.max(0, Math.min(res - 1, Math.floor(((v.y - min.y) / size.y) * res)));
  const iz = Math.max(0, Math.min(res - 1, Math.floor(((v.z - min.z) / size.z) * res)));
  return inside[(iz * res + iy) * res + ix] === 1;
}

/**
 * Cleanly trim protruding triangles of an intra-organ vessel/duct mesh that fall
 * outside the HRA organ's 3D solid envelope.
 *
 * Unlike vertex-snapping, this NEVER moves any vertex or alters normals, so every
 * kept vessel/duct retains 100% of its original smooth tubular geometry.
 * Returns null if no triangles remain inside the organ.
 */
export function clipGeometryToVolume(
  geom: T.BufferGeometry,
  overlayToWorld: T.Matrix4,
  volume: OrganInsideVolume,
): T.BufferGeometry | null {
  if (!volume.hasInside) return geom;
  const posAttr = geom.getAttribute('position');
  const normAttr = geom.getAttribute('normal');
  const idxAttr = geom.getIndex();
  if (!posAttr || !idxAttr) return geom;

  const vertInside = new Uint8Array(posAttr.count);
  const v = new T.Vector3();
  for (let i = 0; i < posAttr.count; i++) {
    v.fromBufferAttribute(posAttr, i).applyMatrix4(overlayToWorld);
    if (isWorldPointInsideVolume(v, volume)) {
      vertInside[i] = 1;
    }
  }

  const idxArr = idxAttr.array;
  const keptIndices: number[] = [];
  for (let i = 0; i < idxArr.length; i += 3) {
    const a = idxArr[i];
    const b = idxArr[i + 1];
    const c = idxArr[i + 2];
    if (vertInside[a] && vertInside[b] && vertInside[c]) {
      keptIndices.push(a, b, c);
    }
  }

  if (keptIndices.length === 0) return null;
  if (keptIndices.length === idxArr.length) return geom;

  const out = new T.BufferGeometry();
  out.setAttribute('position', posAttr.clone());
  if (normAttr) {
    out.setAttribute('normal', normAttr.clone());
  }
  out.setIndex(keptIndices);
  out.computeBoundingBox();
  out.computeBoundingSphere();
  return out;
}

/**
 * Smoothly guide a continuous intra-organ duct (e.g. pancreatic duct) along the
 * organ's longest axis so every cross-section translates rigidly together into
 * the HRA organ's interior centerline — preserving 100% smooth circular tube
 * geometry and original normals without any kinks or flattening.
 */
export function guideContinuousDuctInsideVolume(
  geom: T.BufferGeometry,
  overlayToWorld: T.Matrix4,
  volume: OrganInsideVolume,
): void {
  if (!volume.hasInside) return;
  const posAttr = geom.getAttribute('position');
  if (!posAttr || posAttr.count === 0) return;

  const {res, min, size, inside} = volume;
  // Choose longest axis of the organ (X for pancreas)
  const axis: 0 | 1 | 2 =
    size.x >= size.y && size.x >= size.z ? 0 : size.y >= size.z ? 1 : 2;
  const otherA: 0 | 1 | 2 = axis === 0 ? 1 : 0;
  const otherB: 0 | 1 | 2 = axis === 2 ? 1 : 2;

  const step = [size.x / res, size.y / res, size.z / res];
  const minArr = [min.x, min.y, min.z];
  const sizeArr = [size.x, size.y, size.z];

  // For each slice along `axis`, compute organ cross-section center (cA, cB)
  const orgCenterA = new Float64Array(res);
  const orgCenterB = new Float64Array(res);
  const orgHasSlice = new Uint8Array(res);

  for (let s = 0; s < res; s++) {
    let sumA = 0;
    let sumB = 0;
    let cnt = 0;
    for (let ia = 0; ia < res; ia++) {
      for (let ib = 0; ib < res; ib++) {
        const coords = [0, 0, 0];
        coords[axis] = s;
        coords[otherA] = ia;
        coords[otherB] = ib;
        const id = (coords[2] * res + coords[1]) * res + coords[0];
        if (inside[id]) {
          sumA += minArr[otherA] + (ia + 0.5) * step[otherA];
          sumB += minArr[otherB] + (ib + 0.5) * step[otherB];
          cnt++;
        }
      }
    }
    if (cnt > 0) {
      orgCenterA[s] = sumA / cnt;
      orgCenterB[s] = sumB / cnt;
      orgHasSlice[s] = 1;
    }
  }

  // Fill any empty end slices from nearest valid slice
  for (let s = 0; s < res; s++) {
    if (orgHasSlice[s]) continue;
    let best = -1;
    let bestD = Infinity;
    for (let k = 0; k < res; k++) {
      if (orgHasSlice[k] && Math.abs(k - s) < bestD) {
        bestD = Math.abs(k - s);
        best = k;
      }
    }
    if (best >= 0) {
      orgCenterA[s] = orgCenterA[best];
      orgCenterB[s] = orgCenterB[best];
      orgHasSlice[s] = 1;
    }
  }

  // Transform duct vertices to world space and measure per-slice protrusion
  const worldPts = new Float32Array(posAttr.count * 3);
  const v = new T.Vector3();
  const sliceShiftA = new Float64Array(res);
  const sliceShiftB = new Float64Array(res);
  const sliceOutCount = new Int32Array(res);
  const sliceSumA = new Float64Array(res);
  const sliceSumB = new Float64Array(res);
  const sliceCount = new Int32Array(res);

  for (let i = 0; i < posAttr.count; i++) {
    v.fromBufferAttribute(posAttr, i).applyMatrix4(overlayToWorld);
    worldPts[i * 3] = v.x;
    worldPts[i * 3 + 1] = v.y;
    worldPts[i * 3 + 2] = v.z;

    const pArr = [v.x, v.y, v.z];
    const s = Math.max(0, Math.min(res - 1, Math.floor(((pArr[axis] - minArr[axis]) / sizeArr[axis]) * res)));
    sliceSumA[s] += pArr[otherA];
    sliceSumB[s] += pArr[otherB];
    sliceCount[s]++;
    if (!isWorldPointInsideVolume(v, volume)) {
      sliceOutCount[s]++;
    }
  }

  let anyOut = false;
  for (let s = 0; s < res; s++) {
    if (sliceCount[s] > 0 && sliceOutCount[s] > 0 && orgHasSlice[s]) {
      anyOut = true;
      const ductA = sliceSumA[s] / sliceCount[s];
      const ductB = sliceSumB[s] / sliceCount[s];
      sliceShiftA[s] = orgCenterA[s] - ductA;
      sliceShiftB[s] = orgCenterB[s] - ductB;
    }
  }
  if (!anyOut) return;

  // Smooth the per-slice shift with 4 passes of 1D Gaussian [0.25, 0.5, 0.25]
  // so the duct bends smoothly with zero kinks and preserves circular cross-sections
  for (let pass = 0; pass < 4; pass++) {
    const nextA = new Float64Array(res);
    const nextB = new Float64Array(res);
    for (let s = 0; s < res; s++) {
      const l = Math.max(0, s - 1);
      const r = Math.min(res - 1, s + 1);
      nextA[s] = 0.25 * sliceShiftA[l] + 0.5 * sliceShiftA[s] + 0.25 * sliceShiftA[r];
      nextB[s] = 0.25 * sliceShiftB[l] + 0.5 * sliceShiftB[s] + 0.25 * sliceShiftB[r];
    }
    sliceShiftA.set(nextA);
    sliceShiftB.set(nextB);
  }

  const worldToOverlay = overlayToWorld.clone().invert();
  for (let i = 0; i < posAttr.count; i++) {
    const pArr = [worldPts[i * 3], worldPts[i * 3 + 1], worldPts[i * 3 + 2]];
    const t = Math.max(0, Math.min(res - 1.0001, ((pArr[axis] - minArr[axis]) / sizeArr[axis]) * res - 0.5));
    const s0 = Math.max(0, Math.floor(t));
    const s1 = Math.min(res - 1, s0 + 1);
    const frac = Math.max(0, Math.min(1, t - s0));

    pArr[otherA] += sliceShiftA[s0] * (1 - frac) + sliceShiftA[s1] * frac;
    pArr[otherB] += sliceShiftB[s0] * (1 - frac) + sliceShiftB[s1] * frac;

    v.set(pArr[0], pArr[1], pArr[2]).applyMatrix4(worldToOverlay);
    posAttr.setXYZ(i, v.x, v.y, v.z);
  }

  posAttr.needsUpdate = true;
  geom.computeBoundingBox();
  geom.computeBoundingSphere();
}
