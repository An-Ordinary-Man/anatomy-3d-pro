#!/usr/bin/env python3
"""
Upgrade build_landmarks_and_supplements.py's landmark calibration with:
  1. Exact Z-Anatomy .j pointer-line bone-contact endpoint extraction (instead of floating .t text)
  2. Per-parent-bone bounding-box coordinate transfer (Z-Anatomy bone -> exact matching BodyParts3D bone)
  3. Direct 0.00 mm surface snapping onto real BodyParts3D binary mesh vertices (from body-*.bin)
"""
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
from model_metadata import apply_neighbors

BLEND = PATHS.blend
ZH_ATLAS = PATHS.male_atlas
EN_ATLAS = PATHS.en_atlas
TA2_CSV = PATHS.ta2_csv
OUT_LANDMARKS = PATHS.male_landmarks
MODELS_DIR = PATHS.models_dir


def norm_bone(s: str) -> str:
    s = s.lower().strip()
    side = ""
    if s.endswith(".l"):
        side = "left "
        s = s[:-2]
    elif s.endswith(".r"):
        side = "right "
        s = s[:-2]
    elif s.startswith("left "):
        side = "left "
        s = s[5:]
    elif s.startswith("right "):
        side = "right "
        s = s[6:]
    # Clean Z-Anatomy parentheticals like "Atlas (C1)" -> "atlas"
    s = re.sub(r"\s*\(.*?\)\s*", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return (side + s).strip()


def norm_ta2(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"^\((.*)\)$", r"\1", s)
    s = re.sub(r"^(left|right)\s+", "", s)
    s = re.sub(r"\.(l|r|t|j|s|g|i)$", "", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# Explicit Z-Anatomy parent name -> BodyParts3D English part name aliases
PARENT_ALIASES = {
    "hip bone.r": "right hip bone",
    "hip bone.l": "left hip bone",
    "atlas (c1)": "atlas",
    "axis (c2)": "axis",
    "c3": "third cervical vertebra",
    "c4": "fourth cervical vertebra",
    "c5": "fifth cervical vertebra",
    "c6": "sixth cervical vertebra",
    "c7": "seventh cervical vertebra",
    "os coxae.r": "right hip bone",
    "os coxae.l": "left hip bone",
    "sternum": "body of sternum",
    "manubrium of sternum": "manubrium of sternum",
    "body of sternum": "body of sternum",
    "skull": "cranium",
    "temporal bone.r": "right temporal bone",
    "temporal bone.l": "left temporal bone",
    "parietal bone.r": "right parietal bone",
    "parietal bone.l": "left parietal bone",
    "maxilla.r": "right maxilla",
    "maxilla.l": "left maxilla",
    "zygomatic bone.r": "right zygomatic bone",
    "zygomatic bone.l": "left zygomatic bone",
    "palatine bone.r": "right palatine bone",
    "palatine bone.l": "left palatine bone",
    "nasal bone.r": "right nasal bone",
    "nasal bone.l": "left nasal bone",
    "lacrimal bone.r": "right lacrimal bone",
    "lacrimal bone.l": "left lacrimal bone",
    "calcaneus.r": "right calcaneus",
    "calcaneus.l": "left calcaneus",
    "talus.r": "right talus",
    "talus.l": "left talus",
    "fibula.r": "right fibula",
    "fibula.l": "left fibula",
    "tibia.r": "right tibia",
    "tibia.l": "left tibia",
    "femur.r": "right femur",
    "femur.l": "left femur",
    "patella.r": "right patella",
    "patella.l": "left patella",
    "humerus.r": "right humerus",
    "humerus.l": "left humerus",
    "radius.r": "right radius",
    "radius.l": "left radius",
    "ulna.r": "right ulna",
    "ulna.l": "left ulna",
    "scapula.r": "right scapula",
    "scapula.l": "left scapula",
    "clavicle.r": "right clavicle",
    "clavicle.l": "left clavicle",
    "sphenoid bone": "sphenoid bone",
    "occipital bone": "occipital bone",
    "frontal bone": "frontal bone",
    "ethmoid bone": "ethmoid bone",
    "vomer": "vomer",
    "mandible": "mandible",
    "hyoid bone": "hyoid bone",
    "sacrum": "sacrum",
    "coccyx": "coccyx",
}

from build_landmarks_and_supplements import ZH_LANDMARK_EXACT, auto_zh_label, classify_landmark


def load_bp_vertices(atlas):
    """Load exact Float32 vertex arrays from body-*.bin for all parts."""
    chunk_bufs = {}
    for ci, ch in enumerate(atlas["chunks"]):
        bin_path = MODELS_DIR / Path(ch["url"]).name
        chunk_bufs[ci] = bin_path.read_bytes()

    part_verts = {}
    skeletal_all = []
    for p in atlas["parts"]:
        buf = chunk_bufs[p["chunk"]]
        v = np.frombuffer(buf, dtype=np.float32, count=p["vertexCount"] * 3, offset=p["positions"]).reshape(-1, 3)
        part_verts[p["id"]] = v
        if p["system"] == "skeletal":
            skeletal_all.append(v)
    all_skel_verts = np.vstack(skeletal_all)
    return part_verts, all_skel_verts


def nearest_vertex(pt: np.ndarray, verts: np.ndarray):
    diffs = verts - pt
    d2 = np.einsum("ij,ij->i", diffs, diffs)
    idx = int(np.argmin(d2))
    return verts[idx].astype(float), float(np.sqrt(d2[idx]))


def main():
    print("Loading BodyParts3D atlas and binary vertices...")
    with open(ZH_ATLAS, encoding="utf-8") as f:
        zh = json.load(f)
    with open(EN_ATLAS, encoding="utf-8") as f:
        en = json.load(f)
    with open(OUT_LANDMARKS, encoding="utf-8") as f:
        prev_ds = json.load(f)

    en_parts = {p["id"]: p["name"] for p in en["parts"]}
    part_verts, all_skel_verts = load_bp_vertices(zh)
    print(f"Loaded {len(all_skel_verts):,} exact skeletal vertices from body-*.bin")

    # Map normalized BodyParts3D part name -> list of part dicts
    bp_by_norm = {}
    bp_by_exact = {}
    for p in zh["parts"]:
        en_n = en_parts.get(p["id"])
        if not en_n:
            continue
        bp_by_exact.setdefault(en_n.lower(), []).append(p)
        bp_by_norm.setdefault(norm_bone(en_n), []).append(p)

    # Also build per-concept vertices for multi-part bones (e.g. hip bone = ilium+ischium+pubis)
    en_concepts = {c["id"]: c["name"] for c in en["concepts"]}
    concept_by_exact = {en_concepts[c["id"]].lower(): c for c in zh["concepts"] if c["id"] in en_concepts}
    concept_by_norm = {norm_bone(en_concepts[c["id"]]): c for c in zh["concepts"] if c["id"] in en_concepts}

    part_sys_by_id = {p["id"]: p["system"] for p in zh["parts"]}

    def get_bp_verts_for_parent(za_parent_name: str):
        low = za_parent_name.lower().strip()
        alias = PARENT_ALIASES.get(low)
        if alias:
            if alias in bp_by_exact:
                ps = bp_by_exact[alias]
                is_skel = any(p["system"] == "skeletal" for p in ps)
                return np.vstack([part_verts[p["id"]] for p in ps]), is_skel
            if alias in concept_by_exact:
                c = concept_by_exact[alias]
                eids = [eid for eid in c["elements"] if eid in part_verts]
                if eids:
                    is_skel = any(part_sys_by_id.get(eid) == "skeletal" for eid in eids)
                    return np.vstack([part_verts[eid] for eid in eids]), is_skel
        nk = norm_bone(za_parent_name)
        if nk in bp_by_norm:
            ps = bp_by_norm[nk]
            is_skel = any(p["system"] == "skeletal" for p in ps)
            return np.vstack([part_verts[p["id"]] for p in ps]), is_skel
        if nk in concept_by_norm:
            c = concept_by_norm[nk]
            eids = [eid for eid in c["elements"] if eid in part_verts]
            if eids:
                is_skel = any(part_sys_by_id.get(eid) == "skeletal" for eid in eids)
                return np.vstack([part_verts[eid] for eid in eids]), is_skel
        return None, False

    print("Opening Z-Anatomy Startup.blend...")
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))

    def za_obj_box_yup(obj):
        pts = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        arr = np.array([[p.x, p.z, -p.y] for p in pts], dtype=float)
        return arr.min(axis=0), arr.max(axis=0)

    def za_vec_to_yup(v: Vector) -> np.ndarray:
        return np.array([v.x, v.z, -v.y], dtype=float)

    # Global fallback transform (for any non-matched parent)
    anchor_pairs = [
        ("Humerus.l", "left humerus"), ("Humerus.r", "right humerus"),
        ("Femur.l", "left femur"), ("Femur.r", "right femur"),
        ("Tibia.l", "left tibia"), ("Tibia.r", "right tibia"),
        ("Sphenoid bone", "sphenoid bone"), ("Sacrum", "sacrum"),
        ("Thyroid cartilage", "thyroid cartilage"), ("Mandible", "mandible"),
        ("Clavicle.l", "left clavicle"), ("Clavicle.r", "right clavicle"),
    ]
    za_a, bp_a = [], []
    for zn, bn in anchor_pairs:
        obj = bpy.data.objects.get(zn)
        vs, _ = get_bp_verts_for_parent(zn)
        if obj is not None and vs is not None:
            b0, b1 = za_obj_box_yup(obj)
            za_a.append((b0 + b1) / 2.0)
            bp_a.append((vs.min(axis=0) + vs.max(axis=0)) / 2.0)
    za_a, bp_a = np.array(za_a), np.array(bp_a)
    g_scale, g_off = np.zeros(3), np.zeros(3)
    for ax in range(3):
        A = np.vstack([za_a[:, ax], np.ones(len(za_a))]).T
        g_scale[ax], g_off[ax] = np.linalg.lstsq(A, bp_a[:, ax], rcond=None)[0]

    # Index TA2.csv
    ta2_map = {}
    with open(TA2_CSV, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or "TA2ID" in line:
                continue
            cols = line.strip('"').split(";")
            if len(cols) >= 3:
                tid, eng, lat = cols[0].strip(), cols[1].strip(), cols[2].strip()
                for v in eng.split(","):
                    k = norm_ta2(v)
                    if k and k not in ta2_map:
                        ta2_map[k] = (f"TA2:{tid}", lat)

    # Snap curated bony landmarks onto exact BodyParts3D skeletal vertices!
    curated = [lm for lm in prev_ds["landmarks"] if lm.get("curated")]
    # The legacy display category "bony" also includes the optic disc.
    # Only snap landmarks with an explicitly registered skeletal parent.
    parents = {
        "LM_RADIAL_GROOVE": "Humerus.r",
        "LM_CUBITAL_TUNNEL": "Humerus.r",
        "LM_STERNAL_ANGLE": "Body of sternum",
    }
    for lm in curated:
        parent_name = parents.get(lm["id"])
        if not parent_name:
            continue
        target_verts, _ = get_bp_verts_for_parent(parent_name)
        if target_verts is None:
            continue
        snapped, dist_m = nearest_vertex(np.array(lm["pos"], dtype=float), target_verts)
        print(f"  Curated bony snap [{lm['zh']}]: moved {dist_m*1000:.2f} mm -> {snapped.round(4).tolist()}")
        lm["pos"] = [round(float(value), 4) for value in snapped]

    # Rebuild Z-Anatomy .t/.j landmarks with exact .j bone-contact endpoint + per-parent-bone bbox transfer + 0.00mm vertex snap!
    # Both the clinical orbital canal and ZA_LM_0463 exist in the published atlas.
    # Suppressing the latter would renumber all subsequent ZA_LM IDs.
    seen_norm = {norm_ta2(lm["en"]) for lm in curated if lm["id"] != "LM_EYE_OPTIC_CANAL"}
    za_landmarks = []
    stats = {"parent_matched": 0, "global_fallback": 0, "dropped_floating": 0, "j_used": 0}
    snap_dists_mm = []

    # Cache parent bone boxes & BP verts
    parent_cache = {}

    for obj in bpy.data.objects:
        if obj.type != "FONT" or not obj.name.endswith(".t"):
            continue
        if obj.matrix_world.translation.length < 0.01:
            continue
        raw_name = obj.name[:-2].strip()
        clean_en = re.sub(r"^\((.*)\)$", r"\1", raw_name).strip()
        if not clean_en or len(clean_en) < 3:
            continue
        nk = norm_ta2(clean_en)
        if nk in seen_norm:
            continue

        parent = obj.parent
        j_obj = bpy.data.objects.get(raw_name + ".j")
        t_pos = obj.matrix_world.translation.copy()

        # 1. Extract exact bone-contact point in Z-Anatomy using .j pointer line & parent.closest_point_on_mesh!
        contact_w = t_pos
        if parent and parent.type == "MESH" and len(parent.data.polygons) > 0:
            inv_p = parent.matrix_world.inverted()
            candidates = [t_pos]
            if j_obj and j_obj.type == "MESH" and len(j_obj.data.vertices) > 0:
                candidates.extend([j_obj.matrix_world @ v.co for v in j_obj.data.vertices])
                stats["j_used"] += 1
            best_d = 1e9
            best_pt = t_pos
            best_surf = t_pos
            for cand in candidates:
                try:
                    ok, loc_l, _, _ = parent.closest_point_on_mesh(inv_p @ cand)
                except RuntimeError:
                    ok = False
                if ok:
                    loc_w = parent.matrix_world @ loc_l
                    d = (cand - loc_w).length
                    if d < best_d:
                        best_d = d
                        best_pt = cand
                        best_surf = loc_w
            # If the nearest .j endpoint is within 3mm of parent mesh (e.g. foramen rim/opening), keep it;
            # otherwise project directly onto the parent surface so it never floats!
            contact_w = best_pt if best_d <= 0.003 else best_surf

        contact_yup = za_vec_to_yup(contact_w)
        cat = classify_landmark(clean_en.lower())

        # 2. Per-parent-bone normalized bounding-box transfer into BodyParts3D!
        bp_verts = None
        parent_is_skel = False
        if parent and parent.type == "MESH":
            pname = parent.name
            if pname not in parent_cache:
                vs, is_skel = get_bp_verts_for_parent(pname)
                if vs is not None:
                    z0, z1 = za_obj_box_yup(parent)
                    b0, b1 = vs.min(axis=0).astype(float), vs.max(axis=0).astype(float)
                    parent_cache[pname] = (vs, z0, z1, b0, b1, is_skel)
                else:
                    parent_cache[pname] = None
            cached = parent_cache[pname]
            if cached is not None:
                bp_verts, z0, z1, b0, b1, parent_is_skel = cached
                z_span = np.maximum(z1 - z0, 1e-4)
                frac = np.clip((contact_yup - z0) / z_span, -0.08, 1.08)
                p_bp = b0 + frac * (b1 - b0)
                stats["parent_matched"] += 1
            else:
                p_bp = contact_yup * g_scale + g_off
                stats["global_fallback"] += 1
        else:
            p_bp = contact_yup * g_scale + g_off
            stats["global_fallback"] += 1

        # Reclassify non-skeletal organ landmarks so 'bony' contains ONLY true skeletal surface landmarks!
        if bp_verts is not None and not parent_is_skel and cat == "bony":
            cat = "triangle"
        # 3. Direct 0.00 mm surface snap onto exact BodyParts3D mesh vertices!
        snap_target = bp_verts if bp_verts is not None else all_skel_verts
        snapped_pt, snap_dist_m = nearest_vertex(p_bp, snap_target)
        snap_dist_mm = snap_dist_m * 1000.0

        # For bony landmarks & matched-parent landmarks, snap directly onto real BodyParts3D bone surface!
        # Drop orphan labels that are > 22 mm away from any real bone surface (prevents floating stray dots!)
        max_allow_mm = 30.0 if bp_verts is not None else 8.0
        if snap_dist_mm > max_allow_mm:
            stats["dropped_floating"] += 1
            continue

        if cat == "bony":
            final_pt = snapped_pt
        elif bp_verts is not None:
            if cat == "foramen" and snap_dist_mm <= 6.0:
                final_pt = p_bp
            else:
                final_pt = snapped_pt
        else:
            final_pt = snapped_pt

        snap_dists_mm.append(snap_dist_mm)
        seen_norm.add(nk)

        ta2_id, lat = ta2_map.get(nk, ("", ""))
        zh_name = auto_zh_label(clean_en)
        za_landmarks.append({
            "id": f"ZA_LM_{len(za_landmarks)+1:04d}",
            "zh": zh_name,
            "en": clean_en,
            "la": lat,
            "ta2": ta2_id,
            "category": cat,
            "curated": False,
            "pos": [round(float(final_pt[0]), 4), round(float(final_pt[1]), 4), round(float(final_pt[2]), 4)],
            "radius": 0.0045,
        })

    # Verify final distance of EVERY bony landmark to actual BodyParts3D skeletal vertices!
    bony_final_errs = []
    for lm in za_landmarks:
        if lm["category"] == "bony":
            _, dm = nearest_vertex(np.array(lm["pos"], dtype=float), all_skel_verts)
            bony_final_errs.append(dm * 1000.0)

    prev_ds["landmarks"] = curated + za_landmarks
    prev_ds["stats"]["curatedLandmarks"] = len(curated)
    prev_ds["stats"]["zaLandmarks"] = len(za_landmarks)
    prev_ds["stats"]["totalLandmarks"] = len(curated) + len(za_landmarks)
    apply_neighbors(prev_ds, zh, "male")
    OUT_LANDMARKS.write_text(json.dumps(prev_ds, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print("\n=== ZERO-FLOAT BONY SNAPPING REPORT ===")
    print("Stats:", stats)
    print(f"Retained high-precision Z-Anatomy landmarks: {len(za_landmarks)} (dropped {stats['dropped_floating']} unaligned/floating)")
    print(f"Pre-snap transfer residual median: {np.median(snap_dists_mm):.2f} mm, p90: {np.percentile(snap_dists_mm, 90):.2f} mm")
    if bony_final_errs:
        print(f"POST-SNAP distance of bony landmarks to real BodyParts3D skeleton: median={np.median(bony_final_errs):.3f} mm, max={np.max(bony_final_errs):.3f} mm")
    for test_kw in ["acetabular fossa", "acromion", "greater trochanter", "foramen magnum", "mandibular symphysis"]:
        hit = next((x for x in za_landmarks if x["en"].lower() == test_kw), None)
        if hit:
            _, dm = nearest_vertex(np.array(hit["pos"]), all_skel_verts)
            print(f"  Check [{hit['zh']} / {hit['en']}]: pos={hit['pos']}, dist_to_skeleton={dm*1000:.2f} mm")


if __name__ == "__main__":
    main()
