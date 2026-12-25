#!/usr/bin/env python3
"""
Rebuild split-trunk neck vessels as TRUE single-piece, seamless, smooth-lofted
tubes directly inside canonical BodyParts3D chunks (and seamlessly anchored ECA
in supplemental-zanatomy.glb), merge Ophthalmic Nerve & Left Tentorium Cerebelli
into canonical BodyParts3D parts, and remove ALL confirmed duplicate/misaligned
supplemental structures (including SUP_Soft_palate, SUP_Uvula_of_palate, etc.).

Run with:
  /opt/homebrew/bin/blender --background --python pipeline/unify_and_dedup_models.py
"""
from __future__ import annotations

import gzip
import heapq
import json
import math
import re
import shutil
from pathlib import Path
import numpy as np
import bpy

WEB_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = WEB_DIR / "public" / "models"
REL_DIR = WEB_DIR / "app" / "relations"
BACKUP_DIR = WEB_DIR.parent / "work" / "backup-pre-unify"

PACK_FILES = [
    "supplemental-zanatomy.glb",
    "supplemental-extra.glb",
    "supplemental-eye.glb",
    "supplemental-fascia.glb",
    "supplemental-neurovasc.glb",
    "supplemental-organs.glb",
]

# 8 artificial split-trunk bridge/segmental supplements unified into canonical BodyParts3D trunks
# + 3 canonical upgrades (Ophthalmic nerve L/R, Left tentorium cerebelli)
SPLIT_BRIDGE_REDIRECTS = {
    "SUP_Common_carotid_bifurcation_l": "FJ3483",
    "SUP_Common_carotid_bifurcation_r": "FJ3564",
    "SUP_Internal_jugular_vein_l": "FJ3485",
    "SUP_Internal_jugular_vein_r": "FJ3585",
    "SUP_Vertebral_artery_v1_l": "FJ1725M",
    "SUP_Vertebral_artery_v1_r": "FJ1725",
    "SUP_Inferior_thyroid_glandular_l": "FJ2210",
    "SUP_Inferior_thyroid_glandular_r": "FJ2209",
    "SUP_Ophthalmic_nerve_l": "FJ1312",
    "SUP_Ophthalmic_nerve_r": "FJ1363",
    "SUP_Tentorium_cerebelli_l": "FJ1843",
}

# Confirmed redundant duplicate / misaligned supplements (BodyParts3D already has canonical mesh/concept)
DUPLICATE_REDIRECTS = {
    # Previously removed 41
    "SUP_Interosseous_membrane_of_forearm_l": "FJ1476M",
    "SUP_Interosseous_membrane_of_forearm_r": "FJ1476",
    "SUP_Interosseous_membrane_of_leg_l": "FJ1392M",
    "SUP_Interosseous_membrane_of_leg_r": "FJ1392",
    "SUP_Long_plantar_ligament_l": "FJ1424M",
    "SUP_Long_plantar_ligament_r": "FJ1424",
    "SUP_Linea_alba": "FJ1448",
    "SUP_Tendinous_arch_of_levator_ani_l": "FJ2552",
    "SUP_Tendinous_arch_of_levator_ani_r": "FJ2553",
    "SUP_Common_tendinous_ring_l": "FJ1291",
    "SUP_Common_tendinous_ring_r": "FJ1342",
    "SUP_Optic_tract_l": "FJ1773",
    "SUP_Optic_tract_r": "FJ1820",
    "SUP_Optic_chiasm_l": "FJ1771",
    "SUP_Optic_chiasm_r": "FJ1818",
    "SUP_Optic_nerve_II_l": "FJ1772",
    "SUP_Optic_nerve_II_r": "FJ1819",
    "SUP_Trochlear_nerve_IV_l": "FJ1330",
    "SUP_Trochlear_nerve_IV_r": "FJ1381",
    "SUP_Pineal_gland": "FJ1795",
    "SUP_Tongue": "FJ2761",
    "SUP_Meso_appendix": "FJ3397",
    "SUP_Tentorium_cerebelli_r": "FJ1843",
    "SUP_Superior_epigastric_veins_l": "FJ3530",
    "SUP_Superior_epigastric_veins_r": "FJ3615",
    "SUP_Superficial_epigastric_vein_l": "FJ2122",
    "SUP_Superficial_epigastric_vein_r": "FJ2178",
    "SUP_Superficial_epigastric_artery_l": "FJ3529",
    "SUP_Superficial_epigastric_artery_r": "FJ3614",
    "SUP_Superior_epigastric_artery_l": "FJ1971",
    "SUP_Superior_epigastric_artery_r": "FJ1936",
    "SUP_Left_gastro_omental_vein": "FJ3502",
    "SUP_Right_gastro_omental_vein": "FJ3597",
    "SUP_Superior_lateral_genicular_artery_l": "FJ2080",
    "SUP_Superior_lateral_genicular_artery_r": "FJ2162",
    "SUP_Superior_medial_genicular_artery_l": "FJ2083",
    "SUP_Superior_medial_genicular_artery_r": "FJ2166",
    "SUP_Lumbar_arteries_l": "FJ3632",
    "SUP_Lumbar_arteries_r": "FJ3636",
    "SUP_Common_plantar_digital_arteries_l": "FJ2092",
    "SUP_Common_plantar_digital_arteries_r": "FJ2196",
    # Newly confirmed 11 exact/concept duplicate & misaligned items
    "SUP_Soft_palate": "FJ2741",            # FMA55021 (软腭) already has 5 canonical muscles; SUP was flattened clip through palatine bone
    "SUP_Uvula_of_palate": "FJ2762",        # 100% overlap with FJ2762 (腭垂肌)
    "SUP_Flexor_retinaculum_of_wrist_l": "FJ1471M",
    "SUP_Flexor_retinaculum_of_wrist_r": "FJ1471",
    "SUP_Thoraco_acromial_artery_l": "FJ2252",
    "SUP_Thoraco_acromial_artery_r": "FJ2304",
    "SUP_Ulnar_recurrent_artery_l": "FJ2259",
    "SUP_Ulnar_recurrent_artery_r": "FJ2311",
    "SUP_Radial_collateral_artery_l": "FJ2261",
    "SUP_Radial_collateral_artery_r": "FJ2262",
    "SUP_Gastroduodenal_artery": "FJ3432",
    "SUP_Brachial_veins_l": "FJ2313",
    "SUP_Brachial_veins_r": "FJ2341",
}

ALL_REMOVED_REDIRECTS = {**SPLIT_BRIDGE_REDIRECTS, **DUPLICATE_REDIRECTS}
REMOVE_SET = set(ALL_REMOVED_REDIRECTS.keys())


def ensure_backups():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    to_backup = [
        "atlas.json", "atlas-female.json",
        "landmarks.json", "landmarks-female.json",
        "body-0.bin", "body-5.bin", "body-7.bin", "body-8.bin", "body-14.bin",
    ] + PACK_FILES
    for name in to_backup:
        dst = BACKUP_DIR / name
        src = MODELS_DIR / name
        if not dst.exists() and src.exists():
            shutil.copy2(src, dst)
    print(f"Backups verified in {BACKUP_DIR}")


def read_bp_part(atlas: dict, part_id: str, chunk_bufs: dict[int, bytearray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    p = next(x for x in atlas["parts"] if x["id"] == part_id)
    buf = chunk_bufs[p["chunk"]]
    pos = np.frombuffer(buf, dtype=np.float32, count=p["vertexCount"] * 3, offset=p["positions"]).reshape(-1, 3).copy()
    nrm_i16 = np.frombuffer(buf, dtype=np.int16, count=p["vertexCount"] * 3, offset=p["normals"]).reshape(-1, 3).copy()
    nrm = (nrm_i16.astype(np.float32) / 32767.0)
    idx = np.frombuffer(buf, dtype=np.uint32, count=p["indexCount"], offset=p["indices"]).reshape(-1, 3).copy()
    return pos, nrm, idx


def extract_blender_mesh_yup(obj) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Extract triangulated (pos, normals, indices) in Three.js Y-up coordinates."""
    me = obj.data.copy()
    me.calc_loop_triangles()
    n = len(me.vertices)
    mat = np.array(obj.matrix_world, dtype=np.float64)
    rot = mat[:3, :3]

    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    w = co @ rot.T + mat[:3, 3]
    pos = np.column_stack([w[:, 0], w[:, 2], -w[:, 1]]).astype(np.float32)

    no = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("normal", no)
    no = no.reshape(n, 3)
    wn = no @ rot.T
    wn_norm = np.linalg.norm(wn, axis=1, keepdims=True)
    wn = wn / np.maximum(wn_norm, 1e-8)
    nrm = np.column_stack([wn[:, 0], wn[:, 2], -wn[:, 1]]).astype(np.float32)

    tris = np.empty(len(me.loop_triangles) * 3, dtype=np.uint32)
    me.loop_triangles.foreach_get("vertices", tris)
    idx = tris.reshape(-1, 3)

    bpy.data.meshes.remove(me)
    return pos, nrm, idx


def merge_meshes(a: tuple[np.ndarray, np.ndarray, np.ndarray], b: tuple[np.ndarray, np.ndarray, np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    pa, na, ia = a
    pb, nb, ib = b
    if len(pa) == 0:
        return pb, nb, ib
    if len(pb) == 0:
        return pa, na, ia
    offset = np.uint32(len(pa))
    return (
        np.vstack([pa, pb]).astype(np.float32),
        np.vstack([na, nb]).astype(np.float32),
        np.vstack([ia, ib + offset]).astype(np.uint32),
    )


# ---------------------------------------------------------------------------
# Geodesic Centerline Extraction & Seamless Smooth Tube Lofting
# ---------------------------------------------------------------------------

def largest_component_indices(pos: np.ndarray, idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (sub_pos, sub_idx) of the largest connected component."""
    n = len(pos)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for a, b, c in idx:
        union(int(a), int(b))
        union(int(b), int(c))

    comps: dict[int, list[int]] = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(i)
    best = set(max(comps.values(), key=len))
    mask = np.array([int(t[0]) in best for t in idx], dtype=bool)
    kept = idx[mask]
    used, inv = np.unique(kept.ravel(), return_inverse=True)
    return pos[used].astype(np.float64), inv.reshape(-1, 3)


def extract_geodesic_centerline(
    pos: np.ndarray,
    idx: np.ndarray,
    start_point: np.ndarray | None = None,
    step_mm: float = 3.0,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Extract an ordered 3D centerline and local radius along a tubular mesh using
    surface Dijkstra geodesic distance from the starting end.
    Handles 3D curves & loops (e.g. ICA siphon, VA V3 loop) cleanly without folding.
    """
    pts, tris = largest_component_indices(pos, idx)
    n = len(pts)
    adj: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    edges = set()
    for a, b, c in tris:
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            if u > v:
                u, v = v, u
            if (u, v) not in edges:
                edges.add((u, v))
                w = float(np.linalg.norm(pts[u] - pts[v]))
                adj[u].append((v, w))
                adj[v].append((u, w))

    if start_point is None:
        seed = int(np.argmin(pts[:, 1]))
    else:
        seed = int(np.argmin(np.linalg.norm(pts - start_point, axis=1)))

    dist = np.full(n, np.inf, dtype=np.float64)
    dist[seed] = 0.0
    pq = [(0.0, seed)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(pq, (nd, v))

    finite = np.isfinite(dist)
    max_d = float(dist[finite].max())
    n_bins = max(6, int(round(max_d / (step_mm / 1000.0))))
    edges_d = np.linspace(0.0, max_d, n_bins + 1)

    centers = []
    radii = []
    for i in range(n_bins):
        if i == n_bins - 1:
            m = finite & (dist >= edges_d[i]) & (dist <= edges_d[i + 1] + 1e-9)
        else:
            m = finite & (dist >= edges_d[i]) & (dist < edges_d[i + 1])
        if m.sum() < 3:
            continue
        sub = pts[m]
        c = sub.mean(axis=0)
        r = float(np.median(np.linalg.norm(sub - c, axis=1)))
        centers.append(c)
        radii.append(r)

    return np.array(centers, dtype=np.float64), np.array(radii, dtype=np.float64)


def catmull_rom_resample(pts: np.ndarray, rads: np.ndarray, spacing_m: float = 0.0018, smooth_iters: int = 2) -> tuple[np.ndarray, np.ndarray]:
    """Smooth polyline (pinning endpoints) and resample uniformly by arc length via centripetal Catmull-Rom."""
    p = pts.copy().astype(np.float64)
    r = rads.copy().astype(np.float64)

    # Remove near-duplicate consecutive points
    keep = [0]
    for i in range(1, len(p)):
        if np.linalg.norm(p[i] - p[keep[-1]]) > 1e-4:
            keep.append(i)
    p = p[keep]
    r = r[keep]

    # Gentle Laplacian smoothing on interior points (endpoints pinned)
    for _ in range(smooth_iters):
        if len(p) <= 2:
            break
        p_new = p.copy()
        r_new = r.copy()
        p_new[1:-1] = 0.25 * p[:-2] + 0.50 * p[1:-1] + 0.25 * p[2:]
        r_new[1:-1] = 0.25 * r[:-2] + 0.50 * r[1:-1] + 0.25 * r[2:]
        p, r = p_new, r_new

    # Catmull-Rom oversampling
    def cr_eval(p0, p1, p2, p3, t):
        t2 = t * t
        t3 = t2 * t
        return 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * t
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        )

    dense_p = []
    dense_r = []
    m = len(p)
    sub_steps = 8
    for i in range(m - 1):
        p0 = p[max(0, i - 1)]
        p1 = p[i]
        p2 = p[i + 1]
        p3 = p[min(m - 1, i + 2)]
        r1, r2 = r[i], r[i + 1]
        for s in range(sub_steps):
            t = s / sub_steps
            dense_p.append(cr_eval(p0, p1, p2, p3, t))
            dense_r.append(r1 * (1.0 - t) + r2 * t)
    dense_p.append(p[-1])
    dense_r.append(r[-1])
    dense_p = np.array(dense_p, dtype=np.float64)
    dense_r = np.array(dense_r, dtype=np.float64)

    # Arc-length uniform resampling
    seg_lens = np.linalg.norm(np.diff(dense_p, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg_lens)])
    total = float(cum[-1])
    n_out = max(12, int(round(total / spacing_m)) + 1)
    s_targets = np.linspace(0.0, total, n_out)

    out_p = np.column_stack([np.interp(s_targets, cum, dense_p[:, k]) for k in range(3)])
    out_r = np.interp(s_targets, cum, dense_r)
    return out_p, out_r


def loft_smooth_tube(
    pts: np.ndarray,
    rads: np.ndarray,
    radial_segs: int = 20,
    cap_rings: int = 3,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Build a single connected, watertight, smooth-shaded tubular mesh along (pts, rads)
    using Parallel Transport (Bishop) frames + smooth hemispherical endcaps.
    Returns (pos float32, nrm float32, idx uint32) in Three.js Y-up space.
    """
    n = len(pts)
    # Compute unit tangents
    tangents = np.zeros_like(pts)
    tangents[0] = pts[1] - pts[0]
    tangents[-1] = pts[-1] - pts[-2]
    tangents[1:-1] = pts[2:] - pts[:-2]
    tangents /= np.maximum(np.linalg.norm(tangents, axis=1, keepdims=True), 1e-10)

    # Initial normal perpendicular to tangents[0]
    t0 = tangents[0]
    ref = np.array([1.0, 0.0, 0.0]) if abs(t0[0]) < 0.8 else np.array([0.0, 0.0, 1.0])
    n0 = np.cross(t0, ref)
    n0 /= np.linalg.norm(n0)
    b0 = np.cross(t0, n0)

    normals = np.zeros_like(pts)
    binormals = np.zeros_like(pts)
    normals[0] = n0
    binormals[0] = b0

    # Parallel transport frame propagation (no Frenet twist!)
    for i in range(1, n):
        v = np.cross(tangents[i - 1], tangents[i])
        s = float(np.linalg.norm(v))
        c = float(np.clip(np.dot(tangents[i - 1], tangents[i]), -1.0, 1.0))
        if s < 1e-8:
            normals[i] = normals[i - 1]
        else:
            axis = v / s
            angle = math.atan2(s, c)
            # Rodrigues rotation
            ni = normals[i - 1]
            normals[i] = (
                ni * math.cos(angle)
                + np.cross(axis, ni) * math.sin(angle)
                + axis * np.dot(axis, ni) * (1.0 - math.cos(angle))
            )
        # Re-orthogonalize
        normals[i] -= np.dot(normals[i], tangents[i]) * tangents[i]
        normals[i] /= np.maximum(np.linalg.norm(normals[i]), 1e-10)
        binormals[i] = np.cross(tangents[i], normals[i])

    angles = np.linspace(0.0, 2.0 * math.pi, radial_segs, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    # Assemble rings: start hemispherical cap -> main tube rings -> end hemispherical cap
    ring_verts = []
    ring_nrms = []

    # Start cap pole
    start_pole_pos = pts[0] - tangents[0] * rads[0]
    start_pole_nrm = -tangents[0]

    # Start cap intermediate rings (from near-pole to ring 0)
    for k in range(cap_rings - 1, 0, -1):
        phi = (math.pi * 0.5) * (k / cap_rings)  # 0 at ring 0, pi/2 at pole
        c_phi = math.cos(phi)
        s_phi = math.sin(phi)
        radial_dir = cos_a[:, None] * normals[0][None, :] + sin_a[:, None] * binormals[0][None, :]
        nrm_ring = c_phi * radial_dir - s_phi * tangents[0][None, :]
        pos_ring = pts[0][None, :] + rads[0] * nrm_ring
        ring_verts.append(pos_ring)
        ring_nrms.append(nrm_ring)

    # Main tube rings
    for i in range(n):
        radial_dir = cos_a[:, None] * normals[i][None, :] + sin_a[:, None] * binormals[i][None, :]
        ring_verts.append(pts[i][None, :] + rads[i] * radial_dir)
        ring_nrms.append(radial_dir)

    # End cap intermediate rings
    for k in range(1, cap_rings):
        phi = (math.pi * 0.5) * (k / cap_rings)
        c_phi = math.cos(phi)
        s_phi = math.sin(phi)
        radial_dir = cos_a[:, None] * normals[-1][None, :] + sin_a[:, None] * binormals[-1][None, :]
        nrm_ring = c_phi * radial_dir + s_phi * tangents[-1][None, :]
        pos_ring = pts[-1][None, :] + rads[-1] * nrm_ring
        ring_verts.append(pos_ring)
        ring_nrms.append(nrm_ring)

    # End cap pole
    end_pole_pos = pts[-1] + tangents[-1] * rads[-1]
    end_pole_nrm = tangents[-1]

    all_pos = [start_pole_pos[None, :]] + ring_verts + [end_pole_pos[None, :]]
    all_nrm = [start_pole_nrm[None, :]] + ring_nrms + [end_pole_nrm[None, :]]
    pos_arr = np.vstack(all_pos).astype(np.float32)
    nrm_arr = np.vstack(all_nrm).astype(np.float32)
    nrm_arr /= np.maximum(np.linalg.norm(nrm_arr, axis=1, keepdims=True), 1e-8)

    n_rings = len(ring_verts)
    faces = []

    # Start pole fan (pole idx = 0, first ring starts at 1)
    # Outward winding: tangent points from ring i -> ring i+1, (N x B = T)
    for j in range(radial_segs):
        j_next = (j + 1) % radial_segs
        faces.append((0, 1 + j_next, 1 + j))

    # Ring-to-ring quads
    for ri in range(n_rings - 1):
        base0 = 1 + ri * radial_segs
        base1 = 1 + (ri + 1) * radial_segs
        for j in range(radial_segs):
            j_next = (j + 1) % radial_segs
            a0, b0 = base0 + j, base0 + j_next
            a1, b1 = base1 + j, base1 + j_next
            faces.append((a0, b0, b1))
            faces.append((a0, b1, a1))

    # End pole fan
    end_pole_idx = len(pos_arr) - 1
    last_base = 1 + (n_rings - 1) * radial_segs
    for j in range(radial_segs):
        j_next = (j + 1) % radial_segs
        faces.append((end_pole_idx, last_base + j, last_base + j_next))

    idx_arr = np.array(faces, dtype=np.uint32)
    return pos_arr, nrm_arr, idx_arr


def build_blender_mesh_from_yup(name: str, pos: np.ndarray, idx: np.ndarray, material=None):
    """Create a Blender mesh object from Three.js Y-up (pos, idx) -> Blender Z-up (x, -z, y)."""
    b_verts = [(float(p[0]), float(-p[2]), float(p[1])) for p in pos]
    b_faces = [(int(f[0]), int(f[1]), int(f[2])) for f in idx]
    me = bpy.data.meshes.new(name)
    me.from_pydata(b_verts, [], b_faces)
    # Smooth shading
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if material is not None:
        ob.data.materials.append(material)
    return ob


def append_part_to_chunk(buf: bytearray, pos: np.ndarray, nrm: np.ndarray, idx: np.ndarray) -> dict:
    while len(buf) % 4 != 0:
        buf.append(0)
    pos_off = len(buf)
    buf.extend(pos.astype("<f4").tobytes())

    while len(buf) % 4 != 0:
        buf.append(0)
    nrm_off = len(buf)
    norms = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm_unit = nrm / np.maximum(norms, 1e-8)
    nrm_i16 = np.clip(np.round(nrm_unit * 32767.0), -32767, 32767).astype("<i2")
    buf.extend(nrm_i16.tobytes())

    while len(buf) % 4 != 0:
        buf.append(0)
    idx_off = len(buf)
    buf.extend(idx.astype("<u4").tobytes())

    while len(buf) % 4 != 0:
        buf.append(0)

    bmin = pos.min(axis=0).tolist()
    bmax = pos.max(axis=0).tolist()
    return {
        "positions": pos_off,
        "normals": nrm_off,
        "indices": idx_off,
        "vertexCount": int(len(pos)),
        "indexCount": int(idx.size),
        "bounds": [bmin, bmax],
    }


def main():
    ensure_backups()

    atlas_m = json.loads((BACKUP_DIR / "atlas.json").read_text(encoding="utf-8"))
    atlas_f = json.loads((BACKUP_DIR / "atlas-female.json").read_text(encoding="utf-8"))
    chunk_bufs = {
        0: bytearray((BACKUP_DIR / "body-0.bin").read_bytes()),
        5: bytearray((BACKUP_DIR / "body-5.bin").read_bytes()),
        7: bytearray((BACKUP_DIR / "body-7.bin").read_bytes()),
        8: bytearray((BACKUP_DIR / "body-8.bin").read_bytes()),
        14: bytearray((BACKUP_DIR / "body-14.bin").read_bytes()),
    }

    # Import needed backup GLBs to read original supplemental meshes
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for gname in ("supplemental-organs.glb", "supplemental-zanatomy.glb", "supplemental-neurovasc.glb", "supplemental-extra.glb"):
        bpy.ops.import_scene.gltf(filepath=str(BACKUP_DIR / gname))

    def get_sup_mesh(sid: str):
        obj = bpy.data.objects.get(sid)
        if obj is None:
            raise RuntimeError(f"Missing {sid} in backup GLBs!")
        return extract_blender_mesh_yup(obj)

    print("\n=== STEP 1: REBUILDING SEAMLESS CONTINUOUS NECK VESSELS (SINGLE-PIECE LOFTED TUBES) ===")
    updated_parts: dict[str, tuple[int, dict]] = {}
    rebuilt_sup_meshes: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    # 1A. Carotid Triad (CCA + ICA + ECA) — all 3 share ONE exact bifurcation point B!
    for side, cca_id, ica_id in [("l", "FJ3483", "FJ1682M"), ("r", "FJ3564", "FJ1682")]:
        cca_bp_pos, _, cca_bp_idx = read_bp_part(atlas_m, cca_id, chunk_bufs)
        ica_bp_pos, _, ica_bp_idx = read_bp_part(atlas_m, ica_id, chunk_bufs)
        eca_sup_pos, _, eca_sup_idx = get_sup_mesh(f"SUP_External_carotid_artery_{side}")
        bif_pos, _, _ = get_sup_mesh(f"SUP_Common_carotid_bifurcation_{side}")

        # Extract faithful geodesic centerlines from each original mesh
        c_cca_bp, r_cca_bp = extract_geodesic_centerline(cca_bp_pos, cca_bp_idx, step_mm=4.0)
        c_ica_bp, r_ica_bp = extract_geodesic_centerline(ica_bp_pos, ica_bp_idx, step_mm=3.5)
        c_eca_sup, r_eca_sup = extract_geodesic_centerline(eca_sup_pos, eca_sup_idx, step_mm=3.5)

        # Shared bifurcation point B: natural anatomical junction between CCA top, ECA bottom, and ICA bottom
        # Compute bifurcation center from lower ECA + lower ICA + upper bifurcation trunk
        eca_start = c_eca_sup[0]
        ica_start = c_ica_bp[0]
        # Place B just below ECA start, horizontally centered between ECA & ICA roots
        bif_y = float(eca_start[1]) - 0.004
        bif_slice = bif_pos[(bif_pos[:, 1] >= bif_y - 0.005) & (bif_pos[:, 1] <= bif_y + 0.005)]
        if len(bif_slice) >= 6:
            bif_center = bif_slice.mean(axis=0).astype(np.float64)
            bif_center[1] = bif_y
        else:
            bif_center = 0.5 * (eca_start + ica_start)
            bif_center[1] = bif_y

        # Mid-neck CCA guide point from bifurcation patch around y=1.468
        mid_y = 0.5 * (float(c_cca_bp[-1, 1]) + bif_y)
        mid_slice = bif_pos[(bif_pos[:, 1] >= mid_y - 0.005) & (bif_pos[:, 1] <= mid_y + 0.005)]
        if len(mid_slice) >= 6:
            mid_pt = mid_slice.mean(axis=0).astype(np.float64)
        else:
            mid_pt = 0.5 * (c_cca_bp[-1] + bif_center)

        # --- Build CCA (FJ3483 / FJ3564): seamless single tube from aortic arch/brachiocephalic to B ---
        # Trim the last noisy endcap bin of BP CCA so transition to mid_pt is silky smooth
        cca_ctrl = np.vstack([c_cca_bp[:-1], mid_pt[None, :], bif_center[None, :]])
        cca_rads = np.linspace(0.0038, 0.0032, len(cca_ctrl))
        cca_pts, cca_r = catmull_rom_resample(cca_ctrl, cca_rads, spacing_m=0.0018, smooth_iters=3)
        cca_mesh = loft_smooth_tube(cca_pts, cca_r, radial_segs=20, cap_rings=3)

        # --- Build ICA (FJ1682M / FJ1682): seamless single tube starting EXACTLY at B -> full cranial siphon ---
        # Guide point halfway from B to BP ICA bottom, curving slightly posterior-lateral like real carotid bulb
        ica_mid = 0.5 * (bif_center + c_ica_bp[1])
        ica_ctrl = np.vstack([bif_center[None, :], ica_mid[None, :], c_ica_bp[1:]])
        # Smooth anatomical radius profile: 2.75mm carotid bulb -> 2.15mm cervical -> 1.85mm petrous/cavernous -> 1.60mm terminal
        t_ica = np.linspace(0.0, 1.0, len(ica_ctrl))
        ica_rads = np.interp(t_ica, [0.0, 0.08, 0.25, 0.70, 1.0], [0.00275, 0.00285, 0.00205, 0.00185, 0.00155])
        ica_pts, ica_r = catmull_rom_resample(ica_ctrl, ica_rads, spacing_m=0.0016, smooth_iters=2)
        ica_mesh = loft_smooth_tube(ica_pts, ica_r, radial_segs=20, cap_rings=3)

        # --- Build ECA (SUP_External_carotid_artery_{l/r}): starting EXACTLY at B -> full ECA trunk ---
        eca_ctrl = np.vstack([bif_center[None, :], c_eca_sup[1:]])
        t_eca = np.linspace(0.0, 1.0, len(eca_ctrl))
        eca_rads = np.interp(t_eca, [0.0, 0.15, 0.60, 1.0], [0.00265, 0.00245, 0.00215, 0.00175])
        eca_pts, eca_r = catmull_rom_resample(eca_ctrl, eca_rads, spacing_m=0.0016, smooth_iters=2)
        eca_mesh = loft_smooth_tube(eca_pts, eca_r, radial_segs=20, cap_rings=3)

        cca_meta = append_part_to_chunk(chunk_bufs[14], *cca_mesh)
        ica_meta = append_part_to_chunk(chunk_bufs[5], *ica_mesh)
        updated_parts[cca_id] = (14, cca_meta)
        updated_parts[ica_id] = (5, ica_meta)
        rebuilt_sup_meshes[f"SUP_External_carotid_artery_{side}"] = eca_mesh
        print(
            f"  Carotid ({side.upper()}) seamless triad @ B=({bif_center[0]:+.4f},{bif_center[1]:.4f},{bif_center[2]:+.4f}): "
            f"CCA={cca_meta['vertexCount']}v, ICA={ica_meta['vertexCount']}v, ECA={len(eca_mesh[0])}v"
        )

    # 1B. Internal Jugular Vein (Left & Right): already a single smooth continuous tube from SUP
    for side, ijv_id in [("l", "FJ3485"), ("r", "FJ3585")]:
        sup_ijv = get_sup_mesh(f"SUP_Internal_jugular_vein_{side}")
        ijv_meta = append_part_to_chunk(chunk_bufs[14], *sup_ijv)
        updated_parts[ijv_id] = (14, ijv_meta)
        print(f"  IJV ({side.upper()}): {ijv_id} single tube ({ijv_meta['vertexCount']}v)")

    # 1C. Vertebral Artery (Left & Right): seamless single tube from subclavian V1 through V2-V3-V4
    for side, va_id in [("l", "FJ1725M"), ("r", "FJ1725")]:
        va_bp_pos, _, va_bp_idx = read_bp_part(atlas_m, va_id, chunk_bufs)
        va_sup_pos, _, va_sup_idx = get_sup_mesh(f"SUP_Vertebral_artery_v1_{side}")
        c_v1, _ = extract_geodesic_centerline(va_sup_pos, va_sup_idx, step_mm=3.5)
        c_v24, _ = extract_geodesic_centerline(va_bp_pos, va_bp_idx, step_mm=3.5)
        # Join V1 (trim top 1 noisy bin) -> V2-V4 (trim bottom 1 noisy bin)
        va_ctrl = np.vstack([c_v1[:-1], c_v24[1:]])
        t_va = np.linspace(0.0, 1.0, len(va_ctrl))
        va_rads = np.interp(t_va, [0.0, 0.35, 0.85, 1.0], [0.00180, 0.00160, 0.00150, 0.00135])
        va_pts, va_r = catmull_rom_resample(va_ctrl, va_rads, spacing_m=0.0016, smooth_iters=2)
        va_mesh = loft_smooth_tube(va_pts, va_r, radial_segs=18, cap_rings=3)
        va_meta = append_part_to_chunk(chunk_bufs[5], *va_mesh)
        updated_parts[va_id] = (5, va_meta)
        print(f"  Vertebral ({side.upper()}): {va_id} seamless single tube ({va_meta['vertexCount']}v)")

    # 1D. Inferior Thyroid Artery (Left & Right): seamless main trunk + seamlessly branched glandular arm
    for side, ita_id in [("l", "FJ2210"), ("r", "FJ2209")]:
        ita_bp_pos, _, ita_bp_idx = read_bp_part(atlas_m, ita_id, chunk_bufs)
        ita_sup_pos, _, ita_sup_idx = get_sup_mesh(f"SUP_Inferior_thyroid_glandular_{side}")
        c_bp, _ = extract_geodesic_centerline(ita_bp_pos, ita_bp_idx, step_mm=3.0)
        # Extract the two glandular branches from sup mesh by splitting connected components
        # Find the endpoint of BP trunk nearest to sup
        bp_tip = c_bp[-1]
        # Build main continuous stem from BP start -> BP tip -> medial glandular end
        # Find medial-most and superior-most points of sup
        if side == "l":
            med_pt = ita_sup_pos[np.argmin(ita_sup_pos[:, 0])].astype(np.float64)
        else:
            med_pt = ita_sup_pos[np.argmax(ita_sup_pos[:, 0])].astype(np.float64)
        sup_top = ita_sup_pos[np.argmax(ita_sup_pos[:, 1])].astype(np.float64)

        main_ctrl = np.vstack([c_bp, (0.5 * (bp_tip + med_pt))[None, :], med_pt[None, :]])
        main_rads = np.linspace(0.00110, 0.00075, len(main_ctrl))
        m_pts, m_r = catmull_rom_resample(main_ctrl, main_rads, spacing_m=0.0014, smooth_iters=2)
        m_mesh = loft_smooth_tube(m_pts, m_r, radial_segs=14, cap_rings=2)

        # Ascending glandular branch anchored cleanly at bp_tip
        asc_ctrl = np.vstack([bp_tip[None, :], (0.5 * (bp_tip + sup_top))[None, :], sup_top[None, :]])
        asc_rads = np.linspace(0.00090, 0.00065, len(asc_ctrl))
        a_pts, a_r = catmull_rom_resample(asc_ctrl, asc_rads, spacing_m=0.0014, smooth_iters=2)
        a_mesh = loft_smooth_tube(a_pts, a_r, radial_segs=14, cap_rings=2)

        ita_mesh = merge_meshes(m_mesh, a_mesh)
        ita_meta = append_part_to_chunk(chunk_bufs[8], *ita_mesh)
        updated_parts[ita_id] = (8, ita_meta)
        print(f"  Inf Thyroid ({side.upper()}): {ita_id} seamless lofted ({ita_meta['vertexCount']}v)")

    # 1E. Ophthalmic Nerve (CN V1, L/R): replace short BP stub FJ1312/FJ1363 with complete SUP_Ophthalmic_nerve_l/r
    for side, on_id in [("l", "FJ1312"), ("r", "FJ1363")]:
        sup_on = get_sup_mesh(f"SUP_Ophthalmic_nerve_{side}")
        on_meta = append_part_to_chunk(chunk_bufs[0], *sup_on)
        updated_parts[on_id] = (0, on_meta)
        print(f"  Ophthalmic Nerve ({side.upper()}): {on_id} upgraded ({on_meta['vertexCount']}v)")

    # 1F. Tentorium Cerebelli: merge SUP_Tentorium_cerebelli_l into right-only BP FJ1843 -> full bilateral tentorium
    bp_tent = read_bp_part(atlas_m, "FJ1843", chunk_bufs)
    sup_tent_l = get_sup_mesh("SUP_Tentorium_cerebelli_l")
    full_tent = merge_meshes(bp_tent, sup_tent_l)
    tent_meta = append_part_to_chunk(chunk_bufs[7], *full_tent)
    updated_parts["FJ1843"] = (7, tent_meta)
    print(f"  Tentorium Cerebelli: FJ1843 bilateral unified ({tent_meta['vertexCount']}v)")

    # Write updated binary chunks + gzipped chunks
    for ci, buf in chunk_bufs.items():
        bin_path = MODELS_DIR / f"body-{ci}.bin"
        gz_path = MODELS_DIR / f"body-{ci}.bin.gz"
        bin_bytes = bytes(buf)
        bin_path.write_bytes(bin_bytes)
        gz_path.write_bytes(gzip.compress(bin_bytes, compresslevel=9))
        print(f"  Wrote body-{ci}.bin ({len(bin_bytes)/1024/1024:.2f} MB) & .gz ({gz_path.stat().st_size/1024/1024:.2f} MB)")

    # Update part metadata & chunk byte sizes in BOTH atlas.json and atlas-female.json
    for apath, adata in ((MODELS_DIR / "atlas.json", atlas_m), (MODELS_DIR / "atlas-female.json", atlas_f)):
        for ci, buf in chunk_bufs.items():
            adata["chunks"][ci]["bytes"] = len(buf)
        for p in adata["parts"]:
            if p["id"] in updated_parts:
                _, meta = updated_parts[p["id"]]
                p.update(meta)
        apath.write_text(json.dumps(adata, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"  Updated {apath.name}")

    # 2. Prune ALL removed supplemental meshes AND replace rebuilt ECA meshes in the 6 Draco GLB packs
    print(f"\n=== STEP 2: PRUNING {len(REMOVE_SET)} DUPLICATES & UPDATING REBUILT ECA IN 6 DRACO GLB PACKS ===")
    for gname in PACK_FILES:
        src_glb = BACKUP_DIR / gname
        dst_glb = MODELS_DIR / gname
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(src_glb))
        removed_here = 0
        replaced_here = 0
        kept_objs = []
        for obj in list(bpy.data.objects):
            if obj.type != "MESH":
                continue
            clean_name = re.sub(r"\.\d+$", "", obj.name)
            if clean_name in REMOVE_SET:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed_here += 1
            elif clean_name in rebuilt_sup_meshes:
                mat = obj.data.materials[0] if obj.data.materials else None
                bpy.data.objects.remove(obj, do_unlink=True)
                pos, _, idx = rebuilt_sup_meshes[clean_name]
                new_ob = build_blender_mesh_from_yup(clean_name, pos, idx, material=mat)
                kept_objs.append(new_ob)
                replaced_here += 1
            else:
                kept_objs.append(obj)
        bpy.ops.object.select_all(action="DESELECT")
        for o in kept_objs:
            o.select_set(True)
        if kept_objs:
            bpy.context.view_layer.objects.active = kept_objs[0]
            bpy.ops.export_scene.gltf(
                filepath=str(dst_glb),
                export_format="GLB",
                use_selection=True,
                export_apply=True,
                export_normals=True,
                export_materials="EXPORT",
                export_draco_mesh_compression_enable=True,
                export_draco_mesh_compression_level=6,
                export_draco_position_quantization=14,
                export_draco_normal_quantization=10,
            )
        size_mb = dst_glb.stat().st_size / (1024 * 1024)
        print(f"  {gname:28s}: removed {removed_here:2d}, replaced {replaced_here:1d}, kept {len(kept_objs):3d} -> {size_mb:.2f} MB")

    # 3. Update landmarks.json & landmarks-female.json
    print("\n=== STEP 3: UPDATING LANDMARKS & CURATED RELATIONS ===")
    for lm_name in ("landmarks.json", "landmarks-female.json"):
        lm_data = json.loads((BACKUP_DIR / lm_name).read_text(encoding="utf-8"))
        before_cnt = len(lm_data["supplements"])
        new_sups = []
        for s in lm_data["supplements"]:
            if s["id"] in REMOVE_SET:
                continue
            if s["id"] in rebuilt_sup_meshes:
                pos = rebuilt_sup_meshes[s["id"]][0]
                bmin = [round(float(x), 4) for x in pos.min(axis=0)]
                bmax = [round(float(x), 4) for x in pos.max(axis=0)]
                ctr = [round(float(x), 4) for x in (0.5 * (pos.min(axis=0) + pos.max(axis=0)))]
                s["bounds"] = [bmin, bmax]
                s["center"] = ctr
            new_sups.append(s)
        lm_data["supplements"] = new_sups
        lm_data["stats"]["supplementalMeshes"] = len(new_sups)
        for l in lm_data["landmarks"]:
            if "neighbors" in l and l["neighbors"]:
                new_nb = []
                for t in l["neighbors"]:
                    nt = ALL_REMOVED_REDIRECTS.get(t, t)
                    if nt not in new_nb:
                        new_nb.append(nt)
                l["neighbors"] = new_nb
        (MODELS_DIR / lm_name).write_text(json.dumps(lm_data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"  {lm_name}: supplements {before_cnt} -> {len(new_sups)}")

    # 4. Update app/relations/curated.json & app/relations/female.json
    for rel_name in ("curated.json", "female.json"):
        rpath = REL_DIR / rel_name
        rdata = json.loads(rpath.read_text(encoding="utf-8"))
        cleaned = {}
        for k, v in rdata.items():
            if k in REMOVE_SET:
                continue
            new_v = {}
            for kind, edge in v.items():
                if not isinstance(edge, dict):
                    new_v[kind] = edge
                    continue
                new_to = []
                for t in edge.get("to", []):
                    nt = ALL_REMOVED_REDIRECTS.get(t, t)
                    if nt != k and nt not in new_to:
                        new_to.append(nt)
                if new_to or edge.get("note"):
                    new_v[kind] = {"to": new_to, "note": edge.get("note", ""), "ref": edge.get("ref", "V")}
            if new_v:
                cleaned[k] = new_v

        if rel_name == "curated.json":
            cleaned["FJ3483"] = {
                "parent": {"to": ["FJ3411"], "note": "直接起自主动脉弓（第二分支）", "ref": "V"},
                "branch": {"to": ["FJ1682M", "SUP_External_carotid_artery_l"], "note": "平甲状软骨上缘（约 C4 水平）分为左颈内动脉与左颈外动脉", "ref": "V"},
                "neighbor": {"to": ["FJ3485", "SUP_Vagus_nerve_X_l"], "note": "颈动脉鞘内与左颈内静脉、左迷走神经伴行", "ref": "V"},
                "contains": {"to": [], "note": "左颈总动脉主干（在颈动脉分叉处分为左颈内动脉与左颈外动脉）", "ref": "V"},
                "counterpart": {"to": ["FJ3564"], "note": "", "ref": "V"},
            }
            cleaned["FJ3564"] = {
                "parent": {"to": ["FJ3417"], "note": "起自头臂干（无名动脉）", "ref": "V"},
                "branch": {"to": ["FJ1682", "SUP_External_carotid_artery_r"], "note": "平甲状软骨上缘（约 C4 水平）分为右颈内动脉与右颈外动脉", "ref": "V"},
                "neighbor": {"to": ["FJ3585", "SUP_Vagus_nerve_X_r"], "note": "颈动脉鞘内与右颈内静脉、右迷走神经伴行", "ref": "V"},
                "contains": {"to": [], "note": "右颈总动脉主干（在颈动脉分叉处分为右颈内动脉与右颈外动脉）", "ref": "V"},
                "counterpart": {"to": ["FJ3483"], "note": "", "ref": "V"},
            }
            cleaned["FJ1682M"] = {
                "parent": {"to": ["FJ3483"], "note": "起自左颈总动脉（颈动脉分叉），颈部无分支，经颈动脉管入颅", "ref": "V"},
                "branch": {"to": ["FJ1695M", "FJ1713M", "FJ1658M", "FJ1654M", "FJ1692M"], "note": "颅内发出眼动脉、后交通动脉、脉络膜前动脉，终分为大脑前动脉与大脑中动脉", "ref": "V"},
                "container": {"to": [], "note": "颈动脉系统（颅内供血主干，参与构成脑底动脉环 Willis 环）", "ref": "V"},
                "counterpart": {"to": ["FJ1682"], "note": "", "ref": "V"},
            }
            cleaned["FJ1682"] = {
                "parent": {"to": ["FJ3564"], "note": "起自右颈总动脉（颈动脉分叉），颈部无分支，经颈动脉管入颅", "ref": "V"},
                "branch": {"to": ["FJ1695", "FJ1713", "FJ1658", "FJ1654", "FJ1692"], "note": "颅内发出眼动脉、后交通动脉、脉络膜前动脉，终分为大脑前动脉与大脑中动脉", "ref": "V"},
                "container": {"to": [], "note": "颈动脉系统（颅内供血主干，参与构成脑底动脉环 Willis 环）", "ref": "V"},
                "counterpart": {"to": ["FJ1682M"], "note": "", "ref": "V"},
            }
            if "SUP_External_carotid_artery_l" in cleaned:
                cleaned["SUP_External_carotid_artery_l"]["parent"] = {"to": ["FJ3483"], "note": "平甲状软骨上缘起自左颈总动脉分叉，向上穿经腮腺深面", "ref": "V"}
            if "SUP_External_carotid_artery_r" in cleaned:
                cleaned["SUP_External_carotid_artery_r"]["parent"] = {"to": ["FJ3564"], "note": "平甲状软骨上缘起自右颈总动脉分叉，向上穿经腮腺深面", "ref": "V"}

        rpath.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  {rel_name}: {len(rdata)} -> {len(cleaned)} entries")

    print("\nALL SEAMLESS VESSEL REBUILDS & DEDUPLICATION DONE!")


if __name__ == "__main__":
    main()
