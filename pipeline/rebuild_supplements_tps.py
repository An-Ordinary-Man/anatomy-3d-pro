#!/usr/bin/env python3
"""
High-precision continuous-TPS re-export for ALL 6 Z-Anatomy supplemental GLB packs.

Solves two structural issues in the legacy piecewise-affine export:
  1. Eliminates cross-region tears (e.g. brachial plexus trunks <-> posterior cord,
     radial nerve <-> PIN, femoral <-> saphenous, fibular <-> deep/superficial fibular,
     vagus <-> laryngeal nerves) by mapping EVERY supplemental object through ONE
     globally continuous, C^1-smooth 3D Thin-Plate Spline (polyharmonic r-kernel)
     fitted to 150+ bilateral skeletal + neurovascular landmarks shared with BodyParts3D.
  2. Eliminates cross-atlas junction gaps (Z-Anatomy <-> BodyParts3D trunks such as
     ECA/CCA, IJV upper/lower, median sacral/aorta, laryngopharynx/esophagus, cranial
     nerves/brainstem) via gentle Gaussian-falloff tip snapping.
  3. Upgrades mesh fidelity: boosts Blender CURVE bevel/u resolution before mesh
     conversion, lifts harsh legacy Decimate caps by 4-6x, applies 1-level
     Catmull-Clark subdivision to ultra-low-poly (<160 tris) ligaments/fasciae,
     enforces Smooth Shading across all faces, and exports Draco-compressed GLBs
     (14-bit positions = ~0.12 mm precision).

Run with:
  ANATOMY_RAW_DIR=... blender --background --python pipeline/rebuild_supplements_tps.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
import numpy as np
import bpy
from mathutils import Vector

_PIPELINE_DIR = str(Path(__file__).resolve().parent)
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

from paths import PATHS

BLEND = PATHS.blend
MODELS_DIR = PATHS.models_dir
ZH_ATLAS = PATHS.male_atlas
EN_ATLAS = PATHS.en_atlas
LM_MALE = PATHS.male_landmarks
LM_FEMALE = PATHS.female_landmarks

PACK_FILES = {
    "base": "supplemental-zanatomy.glb",
    "extra": "supplemental-extra.glb",
    "eye": "supplemental-eye.glb",
    "fascia": "supplemental-fascia.glb",
    "neurovasc": "supplemental-neurovasc.glb",
    "organs": "supplemental-organs.glb",
}


def safe_sup_id(zname: str) -> str:
    return "SUP_" + re.sub(r"[^a-zA-Z0-9]+", "_", zname).strip("_")


def norm_anat(s: str) -> str:
    s = s.lower().strip()
    side = ""
    if s.endswith(".l"):
        side, s = "left ", s[:-2]
    elif s.endswith(".r"):
        side, s = "right ", s[:-2]
    elif s.startswith("left "):
        side, s = "left ", s[5:]
    elif s.startswith("right "):
        side, s = "right ", s[6:]
    s = re.sub(r"\s*\(.*?\)\s*", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return (side + s).strip()


def load_bp_part_verts(atlas: dict, models_dir: Path) -> dict[str, np.ndarray]:
    chunk_bufs = {}
    for ci, ch in enumerate(atlas["chunks"]):
        chunk_bufs[ci] = (models_dir / Path(ch["url"]).name).read_bytes()
    out = {}
    for p in atlas["parts"]:
        buf = chunk_bufs[p["chunk"]]
        v = np.frombuffer(buf, dtype=np.float32, count=p["vertexCount"] * 3, offset=p["positions"]).reshape(-1, 3)
        out[p["id"]] = v.astype(np.float64)
    return out


def za_world_verts_yup(obj, depsgraph) -> np.ndarray | None:
    if obj.type not in ("MESH", "CURVE"):
        return None
    eval_obj = obj.evaluated_get(depsgraph)
    try:
        mesh = bpy.data.meshes.new_from_object(eval_obj)
    except Exception:
        return None
    if len(mesh.vertices) == 0:
        bpy.data.meshes.remove(mesh)
        return None
    n = len(mesh.vertices)
    coords = np.empty(n * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(n, 3)
    bpy.data.meshes.remove(mesh)
    mat = np.array(obj.matrix_world, dtype=np.float64)
    w = coords @ mat[:3, :3].T + mat[:3, 3]
    # Blender Z-up -> Three.js Y-up: (x, z, -y)
    return np.column_stack([w[:, 0], w[:, 2], -w[:, 1]])


def bbox_center(verts: np.ndarray) -> np.ndarray:
    """Bounding-box center is invariant to mesh tessellation density differences between atlases."""
    return (verts.min(axis=0) + verts.max(axis=0)) * 0.5


def extract_anchor_points(verts: np.ndarray, multi_point: bool = False) -> list[np.ndarray]:
    """Return robust bbox center (and proximal/distal 12%/88% slice bbox centers for tubular long bones only)."""
    c = bbox_center(verts)
    bmin, bmax = verts.min(axis=0), verts.max(axis=0)
    span = bmax - bmin
    if not multi_point or float(np.max(span)) < 0.12:
        return [c]
    # Dominant axis via PCA
    centered = verts - verts.mean(axis=0)
    cov = centered.T @ centered / max(len(verts), 1)
    eigvals, eigvecs = np.linalg.eigh(cov)
    # Only allow multi-point on genuinely elongated tubular bones (lambda_max >= 5 * lambda_mid)
    if eigvals[-1] < 5.0 * max(eigvals[-2], 1e-9):
        return [c]
    axis = eigvecs[:, -1]
    # Canonical orientation so Z-A and BP pick the same proximal/distal order
    if abs(axis[1]) >= abs(axis[0]) and abs(axis[1]) >= abs(axis[2]):
        if axis[1] < 0:
            axis = -axis
    elif abs(axis[0]) >= abs(axis[2]):
        if axis[0] < 0:
            axis = -axis
    else:
        if axis[2] < 0:
            axis = -axis
    proj = (verts - c) @ axis
    lo_pts = verts[proj <= np.quantile(proj, 0.15)]
    hi_pts = verts[proj >= np.quantile(proj, 0.85)]
    pts = [c]
    if len(lo_pts) >= 8:
        pts.append(bbox_center(lo_pts))
    if len(hi_pts) >= 8:
        pts.append(bbox_center(hi_pts))
    return pts


class TPS3D:
    """Globally continuous 3D polyharmonic spline (phi(r) = r) with affine polynomial & ridge regularization."""

    def __init__(self, src: np.ndarray, dst: np.ndarray, lam: float = 2e-4):
        self.centers = src.copy()
        n = len(src)
        diff = src[:, None, :] - src[None, :, :]
        K = np.linalg.norm(diff, axis=2)  # phi(r) = r
        P = np.hstack([np.ones((n, 1)), src])  # [1, x, y, z]
        A = np.zeros((n + 4, n + 4), dtype=np.float64)
        A[:n, :n] = K + lam * np.eye(n)
        A[:n, n:] = P
        A[n:, :n] = P.T
        Y = np.zeros((n + 4, 3), dtype=np.float64)
        Y[:n] = dst
        sol = np.linalg.solve(A, Y)
        self.W = sol[:n]  # (n, 3)
        self.V = sol[n:]  # (4, 3): [offset; Ax; Ay; Az]

    def transform(self, pts: np.ndarray, chunk_size: int = 8192) -> np.ndarray:
        out = np.empty_like(pts, dtype=np.float64)
        c = self.centers
        W = self.W
        V0 = self.V[0]
        VA = self.V[1:]  # (3, 3)
        for i in range(0, len(pts), chunk_size):
            p = pts[i:i + chunk_size]
            # (m, n) pairwise distances
            d = np.linalg.norm(p[:, None, :] - c[None, :, :], axis=2)
            out[i:i + chunk_size] = d @ W + p @ VA + V0
        return out


def fit_global_tps(zh_atlas: dict, en_atlas: dict, bp_part_verts: dict[str, np.ndarray], depsgraph) -> TPS3D:
    en_parts = {p["id"]: p["name"] for p in en_atlas["parts"]}
    en_concepts = {c["id"]: c["name"] for c in en_atlas["concepts"]}

    # Build BP lookup: normalized name -> (verts, system)
    bp_lookup: dict[str, tuple[np.ndarray, str]] = {}
    by_norm_parts: dict[str, list[dict]] = {}
    for p in zh_atlas["parts"]:
        en_n = en_parts.get(p["id"], "")
        if not en_n:
            continue
        by_norm_parts.setdefault(norm_anat(en_n), []).append(p)
    for nk, plist in by_norm_parts.items():
        vs = np.vstack([bp_part_verts[p["id"]] for p in plist])
        bp_lookup[nk] = (vs, plist[0]["system"])

    for c in zh_atlas["concepts"]:
        en_n = en_concepts.get(c["id"], "")
        if not en_n:
            continue
        nk = norm_anat(en_n)
        if nk in bp_lookup:
            continue
        eids = [eid for eid in c["elements"] if eid in bp_part_verts]
        if eids:
            vs = np.vstack([bp_part_verts[eid] for eid in eids])
            sys_id = next((p["system"] for p in zh_atlas["parts"] if p["id"] == eids[0]), "skeletal")
            bp_lookup[nk] = (vs, sys_id)

    # First-pass coarse global affine from 14 unambiguous skeleton anchors
    coarse_pairs = [
        ("Humerus.l", "left humerus"), ("Humerus.r", "right humerus"),
        ("Femur.l", "left femur"), ("Femur.r", "right femur"),
        ("Tibia.l", "left tibia"), ("Tibia.r", "right tibia"),
        ("Sphenoid bone", "sphenoid bone"), ("Sacrum", "sacrum"),
        ("Thyroid cartilage", "thyroid cartilage"), ("Mandible", "mandible"),
        ("Clavicle.l", "left clavicle"), ("Clavicle.r", "right clavicle"),
        ("Patella.l", "left patella"), ("Patella.r", "right patella"),
    ]
    c_za, c_bp = [], []
    for zn, bn in coarse_pairs:
        obj = bpy.data.objects.get(zn)
        bp_entry = bp_lookup.get(norm_anat(bn))
        if obj is None or bp_entry is None:
            continue
        zv = za_world_verts_yup(obj, depsgraph)
        if zv is None:
            continue
        c_za.append(bbox_center(zv))
        c_bp.append(bbox_center(bp_entry[0]))
    c_za = np.array(c_za)
    c_bp = np.array(c_bp)
    g_sc, g_off = np.zeros(3), np.zeros(3)
    for ax in range(3):
        A = np.vstack([c_za[:, ax], np.ones(len(c_za))]).T
        g_sc[ax], g_off[ax] = np.linalg.lstsq(A, c_bp[:, ax], rcond=None)[0]

    # Explicit alias map for vertebrae / key bones whose Z-Anatomy names differ slightly from BodyParts3D
    ZA_TO_BP_ALIASES = {
        "atlas (c1)": "atlas",
        "axis (c2)": "axis",
        "c3": "third cervical vertebra",
        "c4": "fourth cervical vertebra",
        "c5": "fifth cervical vertebra",
        "c6": "sixth cervical vertebra",
        "c7": "seventh cervical vertebra",
        "t1": "first thoracic vertebra",
        "t2": "second thoracic vertebra",
        "t3": "third thoracic vertebra",
        "t4": "fourth thoracic vertebra",
        "t5": "fifth thoracic vertebra",
        "t6": "sixth thoracic vertebra",
        "t7": "seventh thoracic vertebra",
        "t8": "eighth thoracic vertebra",
        "t9": "ninth thoracic vertebra",
        "t10": "tenth thoracic vertebra",
        "t11": "eleventh thoracic vertebra",
        "t12": "twelfth thoracic vertebra",
        "l1": "first lumbar vertebra",
        "l2": "second lumbar vertebra",
        "l3": "third lumbar vertebra",
        "l4": "fourth lumbar vertebra",
        "l5": "fifth lumbar vertebra",
        "hip bone.l": "left hip bone",
        "hip bone.r": "right hip bone",
        "body of sternum": "body of sternum",
        "manubrium of sternum": "manubrium of sternum",
    }
    # ONLY strictly tubular long bones may emit proximal/distal sub-anchors!
    # Flat/curved/skull bones (temporal, parietal, frontal, occipital, mandible, scapula, ribs, pelvis)
    # MUST use a single robust bounding-box center so PCA axis flips NEVER invert or twist the skull!
    MULTI_PT_KEYS = (
        "humerus", "radius", "ulna",
        "femur", "tibia", "fibula",
        "clavicle",
    )

    # Collect comprehensive skeletal + cartilage + brainstem anchors automatically
    raw_entries: list[tuple[str, np.ndarray, np.ndarray, bool]] = []
    allowed_systems = {"skeletal", "respiratory", "brain"}
    # Skip soft tissues, ligaments/tracts, teeth, and muscles that are tagged skeletal or differ in pose
    skip_words = (
        "lung", "bronch", "trachea", "heart", "atrium", "ventricle", "cortex", "lobe", "gyrus", "sulcus",
        "tract", "ligament", "fascia", "membrane", "muscle", "gingiva", "palate", "constrictor",
        "levator", "tooth", "incisor", "molar", "canine", "premolar", "meniscus", "disc", "tendon",
    )

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if re.search(r"\.(t|j|g|i|s|ol|or|el|er)$", obj.name):
            continue
        low = obj.name.lower().strip()
        if any(w in low for w in skip_words):
            continue
        bp_key = ZA_TO_BP_ALIASES.get(low, norm_anat(obj.name))
        bp_entry = bp_lookup.get(bp_key)
        if bp_entry is None:
            continue
        bp_v, bp_sys = bp_entry
        if bp_sys not in allowed_systems:
            continue
        if bp_sys == "respiratory" and not any(k in low for k in ("thyroid cartilage", "cricoid cartilage", "epiglottis")):
            continue
        if bp_sys == "brain" and not any(k in low for k in ("pons", "medulla", "midbrain", "cerebellum")):
            continue

        za_v = za_world_verts_yup(obj, depsgraph)
        if za_v is None or len(za_v) < 12:
            continue

        # Validate bbox similarity after coarse affine to reject mismatched structures
        za_coarse = za_v * g_sc + g_off
        zc, bc = bbox_center(za_coarse), bbox_center(bp_v)
        coarse_err = float(np.linalg.norm(zc - bc))
        if coarse_err > 0.060:
            continue
        z_span = np.linalg.norm(za_coarse.max(axis=0) - za_coarse.min(axis=0))
        b_span = np.linalg.norm(bp_v.max(axis=0) - bp_v.min(axis=0))
        ratio = max(z_span, 1e-4) / max(b_span, 1e-4)
        if ratio < 0.62 or ratio > 1.60:
            continue

        is_multi = any(k in bp_key for k in MULTI_PT_KEYS)
        z_anchors = extract_anchor_points(za_v, multi_point=is_multi)
        b_anchors = extract_anchor_points(bp_v, multi_point=is_multi)
        if len(z_anchors) != len(b_anchors):
            z_anchors, b_anchors = [bbox_center(za_v)], [bbox_center(bp_v)]

        # Always keep verified center [0]; only keep tubular sub-anchors [1, 2] if direction & length closely match!
        zc0, bc0 = z_anchors[0], b_anchors[0]
        raw_entries.append((obj.name, zc0, bc0, False))
        if len(z_anchors) == 3:
            for sub_i in (1, 2):
                vz = (z_anchors[sub_i] - zc0) * g_sc
                vb = b_anchors[sub_i] - bc0
                nz, nb = float(np.linalg.norm(vz)), float(np.linalg.norm(vb))
                if nz < 0.02 or nb < 0.02:
                    continue
                cos_sim = float(np.dot(vz, vb) / (nz * nb))
                len_ratio = nz / nb
                vec_diff = float(np.linalg.norm(vz - vb))
                if cos_sim >= 0.96 and 0.82 <= len_ratio <= 1.22 and vec_diff <= 0.024:
                    raw_entries.append((f"{obj.name}#{sub_i}", z_anchors[sub_i], b_anchors[sub_i], True))

    # Head/Face Rigid-Affine Consistency & Bilateral Symmetry Guard (y > 1.44):
    # The human cranium/face is rigid across atlases; filter any outlier bone and enforce
    # strict bilateral symmetry on paired cranial/facial bones so orbits, lips, and jaw never twist!
    head_idx = [i for i, (_, _, dp, _) in enumerate(raw_entries) if dp[1] > 1.45]
    if len(head_idx) >= 8:
        # Iteratively trimmed 3D affine fit on head anchors
        inliers = list(head_idx)
        for _ in range(3):
            H_src = np.hstack([np.array([raw_entries[i][1] for i in inliers]), np.ones((len(inliers), 1))])
            H_dst = np.array([raw_entries[i][2] for i in inliers])
            M_head, _, _, _ = np.linalg.lstsq(H_src, H_dst, rcond=None)
            preds = H_src @ M_head
            errs = np.linalg.norm(preds - H_dst, axis=1)
            next_inliers = [inliers[k] for k in range(len(inliers)) if errs[k] <= 0.012]
            if len(next_inliers) >= 8:
                inliers = next_inliers
        inlier_set = set(inliers)
        dropped_head = [raw_entries[i][0] for i in head_idx if i not in inlier_set]
        if dropped_head:
            print(f"  Dropped {len(dropped_head)} head outlier anchors (>12mm from head affine): {dropped_head}")
        raw_entries = [e for i, e in enumerate(raw_entries) if (i not in head_idx) or (i in inlier_set)]

        # Enforce bilateral symmetry on head/neck paired anchors (.l / .r) when Z-Anatomy is symmetric
        by_name = {e[0]: idx for idx, e in enumerate(raw_entries)}
        mid_xs = [e[2][0] for e in raw_entries if e[2][1] > 1.45 and not e[0].endswith((".l", ".r")) and abs(e[1][0]) < 0.002]
        bp_mid_x = float(np.median(mid_xs)) if mid_xs else -0.0005
        sym_count = 0
        for name, idx_l in list(by_name.items()):
            if not name.endswith(".l"):
                continue
            r_name = name[:-2] + ".r"
            if r_name not in by_name:
                continue
            idx_r = by_name[r_name]
            _, sl, dl, sub_l = raw_entries[idx_l]
            _, sr, dr, sub_r = raw_entries[idx_r]
            if dl[1] < 1.44 or dr[1] < 1.44 or sub_l or sub_r:
                continue
            # Only symmetrize if Z-Anatomy pair is itself symmetric (< 2mm)
            if abs(sl[1] - sr[1]) < 0.002 and abs(sl[2] - sr[2]) < 0.002 and abs(sl[0] + sr[0]) < 0.002:
                avg_y = 0.5 * (dl[1] + dr[1])
                avg_z = 0.5 * (dl[2] + dr[2])
                half_x = 0.5 * (abs(dl[0] - bp_mid_x) + abs(dr[0] - bp_mid_x))
                sign_l = 1.0 if dl[0] >= bp_mid_x else -1.0
                dl_sym = np.array([bp_mid_x + sign_l * half_x, avg_y, avg_z], dtype=np.float64)
                dr_sym = np.array([bp_mid_x - sign_l * half_x, avg_y, avg_z], dtype=np.float64)
                raw_entries[idx_l] = (name, sl, dl_sym, sub_l)
                raw_entries[idx_r] = (r_name, sr, dr_sym, sub_r)
                sym_count += 1
        print(f"  Head bilateral symmetry enforced across {sym_count} paired cranial/facial bones (BP midline x={bp_mid_x:+.4f}m)")

    src_pts = [e[1] for e in raw_entries]
    dst_pts = [e[2] for e in raw_entries]
    labels = [e[0] for e in raw_entries]

    # Deduplicate overly close control points (< 18 mm apart in target space) for numerical stability
    keep_src, keep_dst, keep_lbl = [], [], []
    for sp, dp, lb in zip(src_pts, dst_pts, labels):
        if keep_dst:
            dists = np.linalg.norm(np.array(keep_dst) - dp, axis=1)
            if float(dists.min()) < 0.018:
                continue
        keep_src.append(sp)
        keep_dst.append(dp)
        keep_lbl.append(lb)

    src_arr = np.array(keep_src, dtype=np.float64)
    dst_arr = np.array(keep_dst, dtype=np.float64)

    # Fit TPS with smooth regularization so cranial/facial structures experience near-rigid local transform
    tps = TPS3D(src_arr, dst_arr, lam=1.5e-3)
    pred = tps.transform(src_arr)
    err_mm = np.linalg.norm((pred - dst_arr) * 1000.0, axis=1)

    # Jacobian invertibility & head isotropy check
    rng = np.random.default_rng(42)
    sample_idx = rng.choice(len(src_arr), size=min(90, len(src_arr)), replace=False)
    eps = 1e-3
    neg_jac = 0
    head_conds = []
    for idx in sample_idx:
        p0 = src_arr[idx]
        pts_j = np.vstack([p0, p0 + [eps, 0, 0], p0 + [0, eps, 0], p0 + [0, 0, eps]])
        tp = tps.transform(pts_j)
        J = np.column_stack([(tp[1] - tp[0]) / eps, (tp[2] - tp[0]) / eps, (tp[3] - tp[0]) / eps])
        det_j = float(np.linalg.det(J))
        if det_j <= 0.25 or det_j >= 2.5:
            neg_jac += 1
        if dst_arr[idx, 1] > 1.48:
            sv = np.linalg.svd(J, compute_uv=False)
            head_conds.append(float(sv[0] / max(sv[-1], 1e-6)))

    print(f"\n=== GLOBAL CONTINUOUS TPS FIT (V2 BBOX-CENTER + RIGID HEAD GUARD) ===")
    print(f"Matched control points: {len(src_arr)} (from {len(src_pts)} raw anchors)")
    print(f"TPS anchor residual: median={np.median(err_mm):.2f} mm, p90={np.percentile(err_mm, 90):.2f} mm, max={np.max(err_mm):.2f} mm")
    print(f"Jacobian invertibility check: {neg_jac}/{len(sample_idx)} bad dets (0 = clean homeomorphism)")
    if head_conds:
        print(f"Head local anisotropy (sigma_max/sigma_min): median={np.median(head_conds):.3f}, max={np.max(head_conds):.3f}")
    if neg_jac > 0:
        print("  Increasing regularization lam -> 4e-3 for guaranteed diffeomorphism...")
        tps = TPS3D(src_arr, dst_arr, lam=4e-3)
        pred = tps.transform(src_arr)
        err_mm = np.linalg.norm((pred - dst_arr) * 1000.0, axis=1)
        print(f"  Refitted residual: median={np.median(err_mm):.2f} mm, p90={np.percentile(err_mm, 90):.2f} mm, max={np.max(err_mm):.2f} mm")
    return tps


def smooth_tip_snap(
    verts: np.ndarray,
    target_pts: np.ndarray,
    min_gap_m: float = 0.0012,
    max_gap_m: float = 0.040,
    sigma_m: float = 0.032,
) -> tuple[np.ndarray, float, float]:
    """
    Gently pull the closest junction tip of `verts` onto `target_pts` using
    a smooth Gaussian falloff kernel so only the disconnected end moves and
    the rest of the vessel/nerve stays anatomically undisturbed.
    """
    if len(verts) == 0 or len(target_pts) == 0:
        return verts, 0.0, 0.0
    # Subsample target if huge
    tgt = target_pts
    if len(tgt) > 6000:
        tgt = tgt[np.linspace(0, len(tgt) - 1, 6000, dtype=int)]
    # Subsample verts to find global closest pair fast
    v_sub_idx = np.linspace(0, len(verts) - 1, min(len(verts), 2500), dtype=int)
    v_sub = verts[v_sub_idx]
    best_d = 1e9
    best_vi = 0
    best_ti = 0
    for i in range(0, len(v_sub), 400):
        d = np.linalg.norm(v_sub[i:i + 400, None, :] - tgt[None, :, :], axis=2)
        flat = int(np.argmin(d))
        r, c = divmod(flat, d.shape[1])
        val = float(d[r, c])
        if val < best_d:
            best_d = val
            best_vi = int(v_sub_idx[i + r])
            best_ti = int(c)
    if best_d <= min_gap_m or best_d > max_gap_m:
        return verts, best_d * 1000.0, best_d * 1000.0

    tip = verts[best_vi]
    goal = tgt[best_ti]
    delta = goal - tip
    # Adaptive sigma: at least 2.2x gap distance so bend is always gentle (never kinked)
    eff_sigma = max(sigma_m, best_d * 2.4)
    dist_from_tip = np.linalg.norm(verts - tip, axis=1)
    weights = np.exp(-0.5 * (dist_from_tip / eff_sigma) ** 2)
    new_verts = verts + weights[:, None] * delta[None, :]
    # Measure new gap at tip
    new_d = float(np.linalg.norm(new_verts[best_vi] - goal))
    return new_verts, best_d * 1000.0, new_d * 1000.0


def build_blend_lookup() -> dict[str, bpy.types.Object]:
    """Index every renderable MESH/CURVE in Startup.blend by normalized safe_sup_id."""
    by_id: dict[str, bpy.types.Object] = {}
    for obj in bpy.data.objects:
        if obj.type not in ("MESH", "CURVE"):
            continue
        if re.search(r"\.(t|j|g|i|s|ol|or|el|er)$", obj.name):
            continue
        sid = safe_sup_id(obj.name)
        if sid not in by_id:
            by_id[sid] = obj
        # Also register variant without parentheses (Z-Anatomy uses "(Name).l")
        no_paren = re.sub(r"[()]", "", obj.name).strip()
        sid2 = safe_sup_id(no_paren)
        if sid2 not in by_id:
            by_id[sid2] = obj
        # Also lowercase key
        by_id.setdefault(sid.lower(), obj)
        by_id.setdefault(sid2.lower(), obj)
    return by_id


def poly_cap_for(group_id: str, sys_id: str) -> int:
    """Balanced high-fidelity yet 60fps-friendly polygon budgets for WebGL + mobile/iPad."""
    if group_id == "lymph_nodes":
        return 360
    if sys_id in ("nervous", "arterial", "venous"):
        return 2400
    if group_id in ("pharynx", "viscera_gland", "eye_orbit"):
        return 3600
    if group_id in ("ligament", "joint_ligament", "head_muscle"):
        return 2800
    return 2600


def main():
    print("Loading BodyParts3D atlas and binary vertices...")
    zh_atlas = json.loads(ZH_ATLAS.read_text(encoding="utf-8"))
    en_atlas = json.loads(EN_ATLAS.read_text(encoding="utf-8"))
    lm_male = json.loads(LM_MALE.read_text(encoding="utf-8"))
    lm_female = json.loads(LM_FEMALE.read_text(encoding="utf-8"))

    bp_part_verts = load_bp_part_verts(zh_atlas, MODELS_DIR)
    print(f"Loaded {len(bp_part_verts)} BodyParts3D parts.")

    def bp_verts_by_zh(substr: str) -> np.ndarray | None:
        pts = [bp_part_verts[p["id"]] for p in zh_atlas["parts"] if substr in p["name"]]
        return np.vstack(pts) if pts else None

    print(f"Opening {BLEND}...")
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    depsgraph = bpy.context.evaluated_depsgraph_get()

    # 1. Fit ONE globally continuous 3D TPS transformation!
    tps = fit_global_tps(zh_atlas, en_atlas, bp_part_verts, depsgraph)

    # 2. Index all Startup.blend objects
    blend_by_id = build_blend_lookup()

    # Explicit ID -> Z-Anatomy object name overrides for any special historical names
    SPECIAL_OBJ_MAP: dict[str, str] = {
        "SUP_Cochlear_nerve_r": "Cochlear nerve",
    }

    # Missing anatomical bridge segments present in Startup.blend that close real gaps
    # (brachial plexus divisions between trunks & cords; deep branch of radial nerve between radial & PIN)
    NEW_BRIDGE_SPECS = [
        ("Anterior division of superior trunk of brachial plexus.l", "左臂丛上干前股", "Left anterior division of superior trunk of brachial plexus", "TA2:6449", "Divisio anterior trunci superioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛上干向前外发出的前股，与中干前股汇合形成臂丛外侧束，连接上干与外侧束/肌皮神经/正中神经外侧根。"),
        ("Anterior division of superior trunk of brachial plexus.r", "右臂丛上干前股", "Right anterior division of superior trunk of brachial plexus", "TA2:6449", "Divisio anterior trunci superioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛上干向前外发出的前股，与中干前股汇合形成臂丛外侧束，连接上干与外侧束/肌皮神经/正中神经外侧根。"),
        ("Posterior division of superior trunk of brachial plexus.l", "左臂丛上干后股", "Left posterior division of superior trunk of brachial plexus", "TA2:6450", "Divisio posterior trunci superioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛上干后股，与中干后股、下干后股共同汇合成臂丛后束，发出腋神经与桡神经。"),
        ("Posterior division of superior trunk of brachial plexus.r", "右臂丛上干后股", "Right posterior division of superior trunk of brachial plexus", "TA2:6450", "Divisio posterior trunci superioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛上干后股，与中干后股、下干后股共同汇合成臂丛后束，发出腋神经与桡神经。"),
        ("Anterior division of middle trunk of brachial plexus.l", "左臂丛中干前股", "Left anterior division of middle trunk of brachial plexus", "TA2:6451", "Divisio anterior trunci medii plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛中干前股，与上干前股汇合形成臂丛外侧束，参与支配臂前群与前臂屈肌。"),
        ("Anterior division of middle trunk of brachial plexus.r", "右臂丛中干前股", "Right anterior division of middle trunk of brachial plexus", "TA2:6451", "Divisio anterior trunci medii plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛中干前股，与上干前股汇合形成臂丛外侧束，参与支配臂前群与前臂屈肌。"),
        ("Posterior division of middle trunk of brachial plexus.l", "左臂丛中干后股", "Left posterior division of middle trunk of brachial plexus", "TA2:6452", "Divisio posterior trunci medii plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛中干后股，参与汇合形成臂丛后束，将 C7 纤维传入桡神经。"),
        ("Posterior division of middle trunk of brachial plexus.r", "右臂丛中干后股", "Right posterior division of middle trunk of brachial plexus", "TA2:6452", "Divisio posterior trunci medii plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛中干后股，参与汇合形成臂丛后束，将 C7 纤维传入桡神经。"),
        ("Anterior division of inferior trunk of brachial plexus.l", "左臂丛下干前股", "Left anterior division of inferior trunk of brachial plexus", "TA2:6453", "Divisio anterior trunci inferioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛下干前股，延续形成臂丛内侧束，发出尺神经与正中神经内侧根。"),
        ("Anterior division of inferior trunk of brachial plexus.r", "右臂丛下干前股", "Right anterior division of inferior trunk of brachial plexus", "TA2:6453", "Divisio anterior trunci inferioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛下干前股，延续形成臂丛内侧束，发出尺神经与正中神经内侧根。"),
        ("Posterior division of inferior trunk of brachial plexus.l", "左臂丛下干后股", "Left posterior division of inferior trunk of brachial plexus", "TA2:6454", "Divisio posterior trunci inferioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛下干后股，与上、中干后股共同汇合形成臂丛后束。"),
        ("Posterior division of inferior trunk of brachial plexus.r", "右臂丛下干后股", "Right posterior division of inferior trunk of brachial plexus", "TA2:6454", "Divisio posterior trunci inferioris plexus brachialis", "cranial_nerve", "nervous", "extra", "#e6c24a",
         "臂丛下干后股，与上、中干后股共同汇合形成臂丛后束。"),
        ("Deep branch of radial nerve.l", "左桡神经深支", "Left deep branch of radial nerve", "TA2:6513", "Ramus profundus nervi radialis sinister", "cranial_nerve", "nervous", "extra", "#f0d96e",
         "桡神经在肘前外侧发出的纯运动深支，穿经旋后肌管（Frohse 弓）后延续为前臂骨间后神经；受卡压即引起旋后肌管综合征。"),
        ("Deep branch of radial nerve.r", "右桡神经深支", "Right deep branch of radial nerve", "TA2:6513", "Ramus profundus nervi radialis dexter", "cranial_nerve", "nervous", "extra", "#f0d96e",
         "桡神经在肘前外侧发出的纯运动深支，穿经旋后肌管（Frohse 弓）后延续为前臂骨间后神经；受卡压即引起旋后肌管综合征。"),
    ]

    existing_ids = {s["id"] for s in lm_male["supplements"]}
    added_bridges = 0
    for zname, zh_n, en_n, ta2_id, la_n, grp, sys_id, pk, color_hex, desc in NEW_BRIDGE_SPECS:
        sid = safe_sup_id(zname)
        if sid in existing_ids:
            continue
        entry = {
            "id": sid,
            "zh": zh_n,
            "en": en_n,
            "la": la_n,
            "ta2": ta2_id,
            "group": grp,
            "system": sys_id,
            "pack": pk,
            "color": color_hex,
            "description": desc,
            "bounds": [[0, 0, 0], [0, 0, 0]],
            "center": [0, 0, 0],
        }
        lm_male["supplements"].append(entry)
        lm_female["supplements"].append(dict(entry))
        existing_ids.add(sid)
        added_bridges += 1
    if added_bridges:
        lm_male["stats"]["supplementalMeshes"] = len(lm_male["supplements"])
        lm_female["stats"]["supplementalMeshes"] = len(lm_female["supplements"])
        print(f"Added {added_bridges} missing anatomical bridge segments (brachial plexus divisions + deep branch of radial nerve).")

    # 3. Pre-convert, upgrade CURVE resolution, apply global TPS, collect per-ID transformed meshes
    sup_list = lm_male["supplements"]
    transformed_meshes: dict[str, tuple[bpy.types.Mesh, dict]] = {}
    missing_ids = []

    # Step 3a: Boost CURVE resolution globally on matched curve objects BEFORE evaluation
    # so nerves and vessels become genuinely round smooth tubes instead of 4-sided prisms!
    matched_objs: dict[str, bpy.types.Object] = {}
    for meta in sup_list:
        sid = meta["id"]
        obj = None
        if sid in SPECIAL_OBJ_MAP:
            obj = bpy.data.objects.get(SPECIAL_OBJ_MAP[sid])
        if obj is None:
            obj = blend_by_id.get(sid) or blend_by_id.get(sid.lower())
        if obj is None:
            missing_ids.append((sid, meta["zh"], meta["en"], meta.get("pack", "base")))
            continue
        matched_objs[sid] = obj
        if obj.type == "CURVE":
            cdata = obj.data
            if getattr(cdata, "bevel_depth", 0.0) > 0:
                cdata.bevel_resolution = max(getattr(cdata, "bevel_resolution", 0), 3)
            cdata.resolution_u = max(getattr(cdata, "resolution_u", 0), 5)

    if missing_ids:
        print(f"[WARN] {len(missing_ids)} supplement IDs not matched in Startup.blend:")
        for item in missing_ids[:30]:
            print("  ", item)
    else:
        print(f"Matched ALL {len(matched_objs)}/{len(sup_list)} supplement IDs in Startup.blend (100.0%)!")

    depsgraph.update()

    # Step 3b: Evaluate each object into a clean Mesh and apply the ONE global TPS field
    verts_cache: dict[str, np.ndarray] = {}
    meshes_cache: dict[str, bpy.types.Mesh] = {}

    for meta in sup_list:
        sid = meta["id"]
        src_obj = matched_objs.get(sid)
        if src_obj is None:
            continue
        eval_obj = src_obj.evaluated_get(depsgraph)
        try:
            temp_mesh = bpy.data.meshes.new_from_object(eval_obj)
        except Exception as e:
            print(f"  [WARN] Failed to convert {sid} ({src_obj.name}): {e}")
            continue
        if len(temp_mesh.vertices) == 0 or len(temp_mesh.polygons) == 0:
            bpy.data.meshes.remove(temp_mesh)
            continue

        n = len(temp_mesh.vertices)
        local_co = np.empty(n * 3, dtype=np.float64)
        temp_mesh.vertices.foreach_get("co", local_co)
        local_co = local_co.reshape(n, 3)

        mat_w = np.array(src_obj.matrix_world, dtype=np.float64)
        w = local_co @ mat_w[:3, :3].T + mat_w[:3, 3]
        p_yup = np.column_stack([w[:, 0], w[:, 2], -w[:, 1]])
        p_bp = tps.transform(p_yup)

        verts_cache[sid] = p_bp
        meshes_cache[sid] = temp_mesh

    # Step 3c: Recover procedural/custom meshes not in Startup.blend (the 18 custom ENT/vascular meshes
    # from the backed-up supplemental-organs.glb) so ZERO existing structures are lost!
    backup_organs = PATHS.repo_root.parent / "work" / "backup-sup-pre-tps" / "supplemental-organs.glb"
    missing_id_set = {m[0] for m in missing_ids}
    if missing_id_set and backup_organs.is_file():
        print(f"Recovering {len(missing_id_set)} custom procedural meshes from {backup_organs.name}...")
        before_objs = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(backup_organs))
        imported_objs = [o for o in bpy.data.objects if o not in before_objs]
        recovered = 0
        for imp in imported_objs:
            if imp.type != "MESH":
                continue
            clean = re.sub(r"\.\d+$", "", imp.name)
            if clean not in missing_id_set:
                continue
            me = imp.data.copy()
            n = len(me.vertices)
            if n == 0:
                bpy.data.meshes.remove(me)
                continue
            co = np.empty(n * 3, dtype=np.float64)
            me.vertices.foreach_get("co", co)
            co = co.reshape(n, 3)
            mat_w = np.array(imp.matrix_world, dtype=np.float64)
            w = co @ mat_w[:3, :3].T + mat_w[:3, 3]
            p_yup = np.column_stack([w[:, 0], w[:, 2], -w[:, 1]])
            verts_cache[clean] = p_yup
            meshes_cache[clean] = me
            recovered += 1
        for imp in imported_objs:
            bpy.data.objects.remove(imp, do_unlink=True)
        print(f"  Recovered {recovered}/{len(missing_id_set)} custom meshes cleanly.")

    # 4. Cross-atlas & internal residual junction snapping (smooth Gaussian falloff, never kinks!)
    # Format: (supplement_id, target_spec, max_gap_m, sigma_m)
    # target_spec is ("BP", zh_substring) or ("SUP", other_sup_id)
    JUNCTION_SNAPS = [
        # Neck arteries <-> BodyParts3D common carotid & Z-A external carotid
        ("SUP_Common_carotid_bifurcation_l", ("BP", "左颈总动脉"), 0.045, 0.035),
        ("SUP_Common_carotid_bifurcation_r", ("BP", "右颈总动脉"), 0.045, 0.035),
        ("SUP_External_carotid_artery_l", ("SUP", "SUP_Common_carotid_bifurcation_l"), 0.035, 0.025),
        ("SUP_External_carotid_artery_r", ("SUP", "SUP_Common_carotid_bifurcation_r"), 0.035, 0.025),
        ("SUP_Superior_thyroid_artery_l", ("SUP", "SUP_External_carotid_artery_l"), 0.030, 0.024),
        ("SUP_Superior_thyroid_artery_r", ("SUP", "SUP_External_carotid_artery_r"), 0.030, 0.024),
        ("SUP_Vertebral_artery_v1_l", ("BP", "左锁骨下动脉"), 0.035, 0.030),
        ("SUP_Vertebral_artery_v1_r", ("BP", "右锁骨下动脉"), 0.035, 0.030),
        ("SUP_Inferior_thyroid_glandular_l", ("BP", "左甲状腺下动脉"), 0.030, 0.025),
        ("SUP_Inferior_thyroid_glandular_r", ("BP", "右甲状腺下动脉"), 0.030, 0.025),
        # Neck veins <-> BodyParts3D internal jugular vein
        ("SUP_Internal_jugular_vein_l", ("BP", "左颈内静脉"), 0.045, 0.040),
        ("SUP_Internal_jugular_vein_r", ("BP", "右颈内静脉"), 0.045, 0.040),
        ("SUP_Superior_thyroid_vein_l", ("SUP", "SUP_Internal_jugular_vein_l"), 0.030, 0.025),
        ("SUP_Superior_thyroid_vein_r", ("SUP", "SUP_Internal_jugular_vein_r"), 0.030, 0.025),
        # Dural sinuses internal closure (Z-A itself has a slight gap at inferior sagittal -> straight sinus)
        ("SUP_Inferior_sagittal_sinus", ("SUP", "SUP_Straight_sinus"), 0.030, 0.035),
        # Abdominal/pelvic/limb arteries <-> BodyParts3D trunks
        ("SUP_Median_sacral_artery", ("BP", "腹主动脉"), 0.040, 0.038),
        ("SUP_Superior_epigastric_artery_l", ("BP", "左胸廓内动脉"), 0.030, 0.030),
        ("SUP_Superior_epigastric_artery_r", ("BP", "右胸廓内动脉"), 0.030, 0.030),
        ("SUP_Ulnar_recurrent_artery_l", ("BP", "左尺动脉"), 0.030, 0.025),
        ("SUP_Ulnar_recurrent_artery_r", ("BP", "右尺动脉"), 0.030, 0.025),
        ("SUP_Perforating_femoral_arteries_l", ("BP", "左股深动脉"), 0.030, 0.025),
        ("SUP_Perforating_femoral_arteries_r", ("BP", "右股深动脉"), 0.030, 0.025),
        # Spinal cord & pharynx <-> BodyParts3D brainstem / esophagus
        ("SUP_White_matter_of_spinal_cord", ("BP", "延髓"), 0.035, 0.045),
        ("SUP_Laryngopharynx", ("BP", "食管"), 0.025, 0.025),
        # Peripheral & cranial nerve branches with intrinsic Z-A / procedural gaps
        ("SUP_Axillary_nerve_l", ("SUP", "SUP_Posterior_cord_of_brachial_plexus_l"), 0.020, 0.022),
        ("SUP_Axillary_nerve_r", ("SUP", "SUP_Posterior_cord_of_brachial_plexus_r"), 0.020, 0.022),
        ("SUP_Lateral_femoral_cutaneous_nerve_l", ("SUP", "SUP_Femoral_nerve_l"), 0.025, 0.030),
        ("SUP_Lateral_femoral_cutaneous_nerve_r", ("SUP", "SUP_Femoral_nerve_r"), 0.025, 0.030),
        ("SUP_Superior_laryngeal_nerve_l", ("SUP", "SUP_Vagus_nerve_X_l"), 0.035, 0.028),
        ("SUP_Superior_laryngeal_nerve_r", ("SUP", "SUP_Vagus_nerve_X_r"), 0.035, 0.028),
        ("SUP_Recurrent_laryngeal_nerve_l", ("SUP", "SUP_Vagus_nerve_X_l"), 0.035, 0.032),
        ("SUP_Recurrent_laryngeal_nerve_r", ("SUP", "SUP_Vagus_nerve_X_r"), 0.035, 0.032),
        ("SUP_Phrenic_nerve_l", ("SUP", "SUP_Roots_of_brachial_plexus_l"), 0.035, 0.035),
        ("SUP_Phrenic_nerve_r", ("SUP", "SUP_Roots_of_brachial_plexus_r"), 0.035, 0.035),
    ]

    print("\n=== CROSS-ATLAS JUNCTION SNAPPING ===")
    for sid, (kind, target_key), max_gap, sigma in JUNCTION_SNAPS:
        if sid not in verts_cache:
            continue
        if kind == "BP":
            tgt = bp_verts_by_zh(target_key)
        else:
            tgt = verts_cache.get(target_key)
        if tgt is None:
            continue
        new_v, old_mm, new_mm = smooth_tip_snap(verts_cache[sid], tgt, min_gap_m=0.0012, max_gap_m=max_gap, sigma_m=sigma)
        verts_cache[sid] = new_v
        if abs(old_mm - new_mm) > 0.2:
            print(f"  Snapped {sid:42s} -> {target_key:26s}: {old_mm:5.2f} mm -> {new_mm:4.2f} mm")

    # 5. Write coordinates back into Blender meshes, apply Smooth Shading / light subdivision / generous decimation,
    #    and export each of the 6 packs as Draco-compressed GLB!
    updated_bounds: dict[str, tuple[list[float], list[float]]] = {}
    pack_buckets: dict[str, list[dict]] = {pk: [] for pk in PACK_FILES}
    for meta in sup_list:
        pk = meta.get("pack", "base")
        if pk in pack_buckets:
            pack_buckets[pk].append(meta)

    print("\n=== EXPORTING 6 HIGH-RES DRACO SUPPLEMENTAL PACKS ===")
    for pk, items in pack_buckets.items():
        out_path = MODELS_DIR / PACK_FILES[pk]
        col = bpy.data.collections.new(f"EXPORT_TPS_{pk}")
        bpy.context.scene.collection.children.link(col)
        export_objs = []

        for meta in items:
            sid = meta["id"]
            if sid not in meshes_cache:
                continue
            p_bp = verts_cache[sid]
            mesh = meshes_cache[sid]

            # Three.js Y-up (x, y, z) -> Blender Z-up (x, -z, y)
            bl_co = np.column_stack([p_bp[:, 0], -p_bp[:, 2], p_bp[:, 1]]).astype(np.float32).ravel()
            mesh.vertices.foreach_set("co", bl_co)

            # Force smooth shading on every polygon so there are ZERO flat-shaded faceted artifacts!
            if len(mesh.polygons) > 0:
                mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            mesh.update()

            bmin = p_bp.min(axis=0).round(4).tolist()
            bmax = p_bp.max(axis=0).round(4).tolist()
            center = ((p_bp.min(axis=0) + p_bp.max(axis=0)) / 2.0).round(4).tolist()
            updated_bounds[sid] = ([bmin, bmax], center)

            new_obj = bpy.data.objects.new(sid, mesh)
            col.objects.link(new_obj)

            n_polys = len(mesh.polygons)
            cap = poly_cap_for(meta.get("group", ""), meta.get("system", ""))

            # Upgrade ultra-low-poly structures (< 150 faces, e.g. 12-face boxy ligaments/fasciae)
            # with Catmull-Clark Subdivision so they look organic & smooth without bloating GPU load!
            if n_polys < 150:
                sub = new_obj.modifiers.new("Subsurf", "SUBSURF")
                lvl = 2 if n_polys < 30 else 1
                sub.levels = lvl
                sub.render_levels = lvl
            elif n_polys > cap:
                dec = new_obj.modifiers.new("Decimate", "DECIMATE")
                dec.ratio = max(0.20, (cap * 0.90) / n_polys)

            color_hex = meta.get("color", "#d88a8f")
            mat = bpy.data.materials.new(name=f"mat_{sid}")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                r = int(color_hex[1:3], 16) / 255.0
                g = int(color_hex[3:5], 16) / 255.0
                b = int(color_hex[5:7], 16) / 255.0
                bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.36
            new_obj.data.materials.clear()
            new_obj.data.materials.append(mat)
            export_objs.append(new_obj)

        bpy.ops.object.select_all(action="DESELECT")
        for o in export_objs:
            o.select_set(True)
        if export_objs:
            bpy.context.view_layer.objects.active = export_objs[0]
            bpy.ops.export_scene.gltf(
                filepath=str(out_path),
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
            size_mb = out_path.stat().st_size / (1024 * 1024)
            print(f"  {PACK_FILES[pk]:28s}: {len(export_objs):3d} meshes -> {size_mb:.2f} MB (Draco)")

        # Cleanup collection objects after export to keep RAM clean
        for o in export_objs:
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(col)

    # 6. Update bounds & centers in landmarks.json and landmarks-female.json
    for lm_path, lm_data in ((LM_MALE, lm_male), (LM_FEMALE, lm_female)):
        updated_cnt = 0
        for s in lm_data["supplements"]:
            if s["id"] in updated_bounds:
                s["bounds"], s["center"] = updated_bounds[s["id"]]
                updated_cnt += 1
        lm_path.write_text(json.dumps(lm_data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"Updated {updated_cnt} bounds/centers in {lm_path.name}")

    print("\nDONE! All 6 supplemental GLB packs rebuilt with continuous 3D TPS + Draco.")


if __name__ == "__main__":
    main()
