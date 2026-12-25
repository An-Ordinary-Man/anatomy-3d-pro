#!/usr/bin/env python3
"""
Unify split-trunk supplemental vessel patches directly into canonical BodyParts3D
binary chunks (body-5.bin, body-8.bin, body-14.bin + atlas.json / atlas-female.json)
and remove all confirmed redundant duplicate supplemental entities from the 6 Draco
GLB packs, landmarks*.json, and app/relations/curated.json.

Run with:
  /opt/homebrew/bin/blender --background --python pipeline/unify_and_dedup_models.py
"""
from __future__ import annotations

import gzip
import json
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

# 8 artificial split-trunk bridge/segmental supplements merged into canonical BodyParts3D trunks
SPLIT_BRIDGE_REDIRECTS = {
    "SUP_Common_carotid_bifurcation_l": "FJ3483",
    "SUP_Common_carotid_bifurcation_r": "FJ3564",
    "SUP_Internal_jugular_vein_l": "FJ3485",
    "SUP_Internal_jugular_vein_r": "FJ3585",
    "SUP_Vertebral_artery_v1_l": "FJ1725M",
    "SUP_Vertebral_artery_v1_r": "FJ1725",
    "SUP_Inferior_thyroid_glandular_l": "FJ2210",
    "SUP_Inferior_thyroid_glandular_r": "FJ2209",
}

# 38 confirmed redundant duplicate supplements (BodyParts3D already has complete canonical mesh)
DUPLICATE_REDIRECTS = {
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
}

ALL_REMOVED_REDIRECTS = {**SPLIT_BRIDGE_REDIRECTS, **DUPLICATE_REDIRECTS}
REMOVE_SET = set(ALL_REMOVED_REDIRECTS.keys())


def ensure_backups():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    to_backup = [
        "atlas.json", "atlas-female.json",
        "landmarks.json", "landmarks-female.json",
        "body-5.bin", "body-8.bin", "body-14.bin",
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


def subset_tris(pos: np.ndarray, nrm: np.ndarray, idx: np.ndarray, tri_mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    kept_tris = idx[tri_mask]
    if len(kept_tris) == 0:
        return np.zeros((0, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.uint32)
    used_verts, inv = np.unique(kept_tris.ravel(), return_inverse=True)
    return pos[used_verts].copy(), nrm[used_verts].copy(), inv.reshape(-1, 3).astype(np.uint32)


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


def append_part_to_chunk(buf: bytearray, pos: np.ndarray, nrm: np.ndarray, idx: np.ndarray) -> dict:
    # Align to 4 bytes
    while len(buf) % 4 != 0:
        buf.append(0)
    pos_off = len(buf)
    buf.extend(pos.astype("<f4").tobytes())

    while len(buf) % 4 != 0:
        buf.append(0)
    nrm_off = len(buf)
    # Normalize normals before int16 quantization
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

    # Always read from clean pre-unify backups so repeated runs are 100% idempotent
    atlas_m = json.loads((BACKUP_DIR / "atlas.json").read_text(encoding="utf-8"))
    atlas_f = json.loads((BACKUP_DIR / "atlas-female.json").read_text(encoding="utf-8"))
    chunk_bufs = {
        5: bytearray((BACKUP_DIR / "body-5.bin").read_bytes()),
        8: bytearray((BACKUP_DIR / "body-8.bin").read_bytes()),
        14: bytearray((BACKUP_DIR / "body-14.bin").read_bytes()),
    }

    # 1. Import the 8 bridge meshes + 2 ECA meshes from backed-up Draco GLBs
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for gname in ("supplemental-organs.glb", "supplemental-zanatomy.glb"):
        bpy.ops.import_scene.gltf(filepath=str(BACKUP_DIR / gname))

    def get_sup_mesh(sid: str):
        obj = bpy.data.objects.get(sid)
        if obj is None:
            raise RuntimeError(f"Missing {sid} in backup GLBs!")
        return extract_blender_mesh_yup(obj)

    print("\n=== STEP 1: UNIFYING 4 SPLIT-TRUNK VESSEL GROUPS INTO CANONICAL BODYPARTS3D MESHES ===")
    updated_parts: dict[str, tuple[int, dict]] = {}

    # 1A. Carotid Arteries (Left & Right):
    # Split SUP_Common_carotid_bifurcation_{l/r} at y_split = ECA min_y:
    #   - lower trunk (y <= y_split + 2mm) -> merge into CCA (FJ3483 / FJ3564)
    #   - upper ICA arm (y > y_split, closer to ICA than ECA) -> merge into ICA (FJ1682M / FJ1682)
    #   - redundant upper ECA stub -> dropped (SUP_External_carotid_artery_{l/r} already starts cleanly at y_split!)
    for side, cca_id, ica_id in [("l", "FJ3483", "FJ1682M"), ("r", "FJ3564", "FJ1682")]:
        bif_pos, bif_nrm, bif_idx = get_sup_mesh(f"SUP_Common_carotid_bifurcation_{side}")
        eca_pos, _, _ = get_sup_mesh(f"SUP_External_carotid_artery_{side}")
        cca_mesh = read_bp_part(atlas_m, cca_id, chunk_bufs)
        ica_mesh = read_bp_part(atlas_m, ica_id, chunk_bufs)

        eca_min_y = float(eca_pos[:, 1].min())
        tri_centers = bif_pos[bif_idx].mean(axis=1)  # (T, 3)

        # Lower trunk belongs to Common Carotid Artery
        cca_mask = tri_centers[:, 1] <= (eca_min_y + 0.002)

        # Above bifurcation: separate ICA cervical arm from any overlapping ECA stub
        # ICA runs from bifurcation up to bottom of BP ICA (ica_mesh[0] min-y vertices)
        ica_bot_pts = ica_mesh[0][ica_mesh[0][:, 1] <= float(ica_mesh[0][:, 1].min()) + 0.015]
        ica_target = ica_bot_pts.mean(axis=0)
        eca_low_pts = eca_pos[eca_pos[:, 1] <= eca_min_y + 0.025]

        upper_mask = tri_centers[:, 1] > (eca_min_y + 0.001)
        ica_arm_mask = np.zeros(len(tri_centers), dtype=bool)
        for ti in np.where(upper_mask)[0]:
            pt = tri_centers[ti]
            # Distance to ECA lower segment vs distance to ICA vertical corridor
            d_eca = float(np.linalg.norm(eca_low_pts - pt, axis=1).min())
            # ICA corridor: line from bifurcation center at y=eca_min_y to ica_target
            d_ica = float(np.hypot(pt[0] - ica_target[0], pt[2] - ica_target[2]))
            # Keep as ICA arm if not overlapping right inside ECA (d_eca > 2.5mm or closer to ICA)
            if d_eca > 0.004 or d_ica < d_eca:
                ica_arm_mask[ti] = True

        bif_cca_part = subset_tris(bif_pos, bif_nrm, bif_idx, cca_mask)
        bif_ica_part = subset_tris(bif_pos, bif_nrm, bif_idx, ica_arm_mask)

        new_cca = merge_meshes(cca_mesh, bif_cca_part)
        new_ica = merge_meshes(ica_mesh, bif_ica_part)

        cca_meta = append_part_to_chunk(chunk_bufs[14], *new_cca)
        ica_meta = append_part_to_chunk(chunk_bufs[5], *new_ica)
        updated_parts[cca_id] = (14, cca_meta)
        updated_parts[ica_id] = (5, ica_meta)
        print(f"  Carotid ({side.upper()}): {cca_id} merged (+{len(bif_cca_part[0])}v -> y=[{cca_meta['bounds'][0][1]:.4f},{cca_meta['bounds'][1][1]:.4f}]), "
              f"{ica_id} merged (+{len(bif_ica_part[0])}v -> y=[{ica_meta['bounds'][0][1]:.4f},{ica_meta['bounds'][1][1]:.4f}])")

    # 1B. Internal Jugular Vein (Left & Right):
    # SUP_Internal_jugular_vein_{l/r} already spans the full continuous length (1.411 -> 1.580),
    # extending lower than BP stub (1.415 -> 1.459), so replace directly to avoid a parallel double-tube stub!
    for side, ijv_id in [("l", "FJ3485"), ("r", "FJ3585")]:
        sup_ijv = get_sup_mesh(f"SUP_Internal_jugular_vein_{side}")
        ijv_meta = append_part_to_chunk(chunk_bufs[14], *sup_ijv)
        updated_parts[ijv_id] = (14, ijv_meta)
        print(f"  IJV ({side.upper()}): {ijv_id} unified -> y=[{ijv_meta['bounds'][0][1]:.4f},{ijv_meta['bounds'][1][1]:.4f}] ({ijv_meta['vertexCount']}v)")

    # 1C. Vertebral Artery (Left & Right): merge V1 segment into BP FJ1725M / FJ1725
    for side, va_id in [("l", "FJ1725M"), ("r", "FJ1725")]:
        sup_va = get_sup_mesh(f"SUP_Vertebral_artery_v1_{side}")
        bp_va = read_bp_part(atlas_m, va_id, chunk_bufs)
        new_va = merge_meshes(bp_va, sup_va)
        va_meta = append_part_to_chunk(chunk_bufs[5], *new_va)
        updated_parts[va_id] = (5, va_meta)
        print(f"  Vertebral ({side.upper()}): {va_id} unified -> y=[{va_meta['bounds'][0][1]:.4f},{va_meta['bounds'][1][1]:.4f}] ({va_meta['vertexCount']}v)")

    # 1D. Inferior Thyroid Artery (Left & Right): merge glandular terminal branches into BP FJ2210 / FJ2209
    for side, ita_id in [("l", "FJ2210"), ("r", "FJ2209")]:
        sup_ita = get_sup_mesh(f"SUP_Inferior_thyroid_glandular_{side}")
        bp_ita = read_bp_part(atlas_m, ita_id, chunk_bufs)
        new_ita = merge_meshes(bp_ita, sup_ita)
        ita_meta = append_part_to_chunk(chunk_bufs[8], *new_ita)
        updated_parts[ita_id] = (8, ita_meta)
        print(f"  Inf Thyroid ({side.upper()}): {ita_id} unified -> y=[{ita_meta['bounds'][0][1]:.4f},{ita_meta['bounds'][1][1]:.4f}] ({ita_meta['vertexCount']}v)")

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

    # 2. Prune ALL 46 removed supplemental meshes from the 6 Draco GLB packs!
    print(f"\n=== STEP 2: PRUNING {len(REMOVE_SET)} MERGED/DUPLICATE MESHES FROM 6 DRACO GLB PACKS ===")
    for gname in PACK_FILES:
        src_glb = BACKUP_DIR / gname
        dst_glb = MODELS_DIR / gname
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(src_glb))
        removed_here = 0
        kept_objs = []
        for obj in list(bpy.data.objects):
            if obj.type != "MESH":
                continue
            clean_name = re.sub(r"\.\d+$", "", obj.name)
            if clean_name in REMOVE_SET:
                bpy.data.objects.remove(obj, do_unlink=True)
                removed_here += 1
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
        print(f"  {gname:28s}: removed {removed_here:2d}, kept {len(kept_objs):3d} -> {size_mb:.2f} MB")

    # 3. Update landmarks.json & landmarks-female.json (remove supplements + redirect landmark neighbors)
    print("\n=== STEP 3: UPDATING LANDMARKS & CURATED RELATIONS ===")
    for lm_name in ("landmarks.json", "landmarks-female.json"):
        lm_data = json.loads((BACKUP_DIR / lm_name).read_text(encoding="utf-8"))
        before_cnt = len(lm_data["supplements"])
        lm_data["supplements"] = [s for s in lm_data["supplements"] if s["id"] not in REMOVE_SET]
        lm_data["stats"]["supplementalMeshes"] = len(lm_data["supplements"])
        for l in lm_data["landmarks"]:
            if "neighbors" in l and l["neighbors"]:
                new_nb = []
                for t in l["neighbors"]:
                    nt = ALL_REMOVED_REDIRECTS.get(t, t)
                    if nt not in new_nb:
                        new_nb.append(nt)
                l["neighbors"] = new_nb
        (MODELS_DIR / lm_name).write_text(json.dumps(lm_data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"  {lm_name}: supplements {before_cnt} -> {len(lm_data['supplements'])}")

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
            # Clean textbook carotid artery relations (3 clean trunks: CCA -> ICA + ECA!)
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
            cleaned["SUP_External_carotid_artery_l"]["parent"] = {"to": ["FJ3483"], "note": "平甲状软骨上缘起自左颈总动脉分叉，向上穿经腮腺深面", "ref": "V"}
            cleaned["SUP_External_carotid_artery_r"]["parent"] = {"to": ["FJ3564"], "note": "平甲状软骨上缘起自右颈总动脉分叉，向上穿经腮腺深面", "ref": "V"}

        rpath.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  {rel_name}: {len(rdata)} -> {len(cleaned)} entries")

    print("\nALL UNIFICATION & DEDUPLICATION DONE!")


if __name__ == "__main__":
    main()
