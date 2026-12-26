#!/usr/bin/env python3
"""
Probe HRA 3D Reference Organs for Mode B multi-organ detailed anatomy pipeline.

1. Queries https://apps.humanatlas.io/api/v1/reference-organs and downloads GLB + crosswalk.csv
   for all 19 candidate organ families into scratch/hra_mode_b/.
2. Parses GLB pickable mesh nodes, world-space bounding boxes, and crosswalk ontology mappings.
3. Evaluates single-mesh filtering and composite organ coordinate alignment:
   - female-reproductive: uterus + ovary (L/R) + fallopian-tube (L/R)
   - upper-airway: larynx + trachea + main-bronchus
4. Scans male & female atlas.json / atlas-female.json for exact FMA/ID triggerPartIds & triggerConceptIds.
5. Outputs deduplicated translation TODO JSONs:
   - scratch/hra_mode_b/todo_digestive_immune.json
   - scratch/hra_mode_b/todo_urogenital_cardio_neuro.json
   - scratch/hra_mode_b/probe_report.json
"""

import csv
import json
import math
import os
import re
import struct
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRATCH_ROOT = Path(
    os.environ.get(
        "HRA_SCRATCH_ROOT",
        "/Users/huangchengqi/.gemini/antigravity/brain/c04729c7-c358-4173-b97f-3ee4fc0d365c/scratch",
    )
)
CACHE_DIR = SCRATCH_ROOT / "hra_mode_b"
SSSOM_PATH = SCRATCH_ROOT / "uberon.sssom.tsv"
API_URL = "https://apps.humanatlas.io/api/v1/reference-organs"
HRA_CDN = "https://cdn.humanatlas.io/digital-objects/ref-organ"

# 19 candidate organ families grouped by translation bucket
CANDIDATE_FAMILIES = {
    # Bucket A: digestive + immune + respiratory
    "liver": {"bucket": "digestive_immune", "system": "digestive"},
    "pancreas": {"bucket": "digestive_immune", "system": "digestive"},
    "large-intestine": {"bucket": "digestive_immune", "system": "digestive"},
    "small-intestine": {"bucket": "digestive_immune", "system": "digestive"},
    "spleen": {"bucket": "digestive_immune", "system": "immune"},
    "thymus": {"bucket": "digestive_immune", "system": "immune"},
    "lymph-node": {"bucket": "digestive_immune", "system": "immune"},
    "larynx": {"bucket": "digestive_immune", "system": "respiratory"},
    "trachea": {"bucket": "digestive_immune", "system": "respiratory"},
    "main-bronchus": {"bucket": "digestive_immune", "system": "respiratory"},
    # Bucket B: urogenital + cardio + sensory + neuro/musculoskeletal
    "urinary-bladder": {"bucket": "urogenital_cardio_neuro", "system": "urinary"},
    "prostate": {"bucket": "urogenital_cardio_neuro", "system": "reproductive"},
    "uterus": {"bucket": "urogenital_cardio_neuro", "system": "reproductive"},
    "ovary": {"bucket": "urogenital_cardio_neuro", "system": "reproductive"},
    "fallopian-tube": {"bucket": "urogenital_cardio_neuro", "system": "reproductive"},
    "heart": {"bucket": "urogenital_cardio_neuro", "system": "cardiovascular"},
    "eye": {"bucket": "urogenital_cardio_neuro", "system": "sensory"},
    "knee": {"bucket": "urogenital_cardio_neuro", "system": "musculoskeletal"},
    "spinal-cord": {"bucket": "urogenital_cardio_neuro", "system": "nervous"},
}

# Known composite organ candidates to check coordinate alignment
COMPOSITES = {
    "female-reproductive": {
        "sex": "female",
        "members": ["uterus-female", "ovary-female-left", "ovary-female-right", "fallopian-tube-female-left", "fallopian-tube-female-right"],
    },
    "airway-male": {
        "sex": "male",
        "members": ["larynx-male", "trachea-male", "main-bronchus-male"],
    },
    "airway-female": {
        "sex": "female",
        "members": ["larynx-female", "trachea-female", "main-bronchus-female"],
    },
}


def mat4_identity():
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat4_mul(a, b):
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            out[i][j] = sum(a[i][k] * b[k][j] for k in range(4))
    return out


def mat4_from_trs(t=None, r=None, s=None):
    tx, ty, tz = t if t else (0.0, 0.0, 0.0)
    qx, qy, qz, qw = r if r else (0.0, 0.0, 0.0, 1.0)
    sx, sy, sz = s if s else (1.0, 1.0, 1.0)

    x2, y2, z2 = qx + qx, qy + qy, qz + qz
    xx, xy, xz = qx * x2, qx * y2, qx * z2
    yy, yz, zz = qy * y2, qy * z2, qz * z2
    wx, wy, wz = qw * x2, qw * y2, qw * z2

    return [
        [(1.0 - (yy + zz)) * sx, (xy - wz) * sy, (xz + wy) * sz, tx],
        [(xy + wz) * sx, (1.0 - (xx + zz)) * sy, (yz - wx) * sz, ty],
        [(xz - wy) * sx, (yz + wx) * sy, (1.0 - (xx + yy)) * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat4_from_gltf_col_major(m):
    return [
        [m[0], m[4], m[8], m[12]],
        [m[1], m[5], m[9], m[13]],
        [m[2], m[6], m[10], m[14]],
        [m[3], m[7], m[11], m[15]],
    ]


def transform_point(m, p):
    x, y, z = p
    return [
        m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
        m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
        m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
    ]


def transform_aabb(m, mins, maxs):
    corners = [
        [x, y, z]
        for x in (mins[0], maxs[0])
        for y in (mins[1], maxs[1])
        for z in (mins[2], maxs[2])
    ]
    tc = [transform_point(m, c) for c in corners]
    wmin = [min(c[i] for c in tc) for i in range(3)]
    wmax = [max(c[i] for c in tc) for i in range(3)]
    return wmin, wmax


def fetch_reference_organs() -> list[dict]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    api_cache = CACHE_DIR / "reference-organs.json"
    if not api_cache.exists():
        req = urllib.request.Request(API_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
        api_cache.write_text(raw, encoding="utf-8")
    return json.loads(api_cache.read_text(encoding="utf-8"))


def match_family(slug: str) -> str | None:
    # Match longest family prefix: <family>-male, <family>-female, <family>-male-left, etc.
    for fam in sorted(CANDIDATE_FAMILIES.keys(), key=len, reverse=True):
        if slug == fam or slug.startswith(fam + "-male") or slug.startswith(fam + "-female"):
            return fam
    return None


def download_file(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def parse_glb_mesh_nodes(glb_path: Path) -> dict:
    size = glb_path.stat().st_size
    with glb_path.open("rb") as f:
        f.read(12)
        chunk_len, _ = struct.unpack("<I4s", f.read(8))
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))

    nodes = gltf.get("nodes", [])
    # Build parent -> children map and compute world matrices
    parent_of = {}
    for idx, n in enumerate(nodes):
        for ch in n.get("children", []):
            parent_of[ch] = idx

    world_mats = {}

    def get_world_mat(idx):
        if idx in world_mats:
            return world_mats[idx]
        n = nodes[idx]
        if "matrix" in n:
            local = mat4_from_gltf_col_major(n["matrix"])
        else:
            local = mat4_from_trs(n.get("translation"), n.get("rotation"), n.get("scale"))
        if idx in parent_of:
            wm = mat4_mul(get_world_mat(parent_of[idx]), local)
        else:
            wm = local
        world_mats[idx] = wm
        return wm

    mesh_nodes = []
    overall_local_min = [1e9, 1e9, 1e9]
    overall_local_max = [-1e9, -1e9, -1e9]
    overall_world_min = [1e9, 1e9, 1e9]
    overall_world_max = [-1e9, -1e9, -1e9]

    for idx, n in enumerate(nodes):
        if "mesh" not in n:
            continue
        name = n.get("name", "")
        mesh = gltf["meshes"][n["mesh"]]
        mins, maxs = [1e9, 1e9, 1e9], [-1e9, -1e9, -1e9]
        tri_count = 0
        for prim in mesh.get("primitives", []):
            pos_acc = gltf["accessors"][prim["attributes"]["POSITION"]]
            if "min" in pos_acc and "max" in pos_acc:
                for i in range(3):
                    mins[i] = min(mins[i], pos_acc["min"][i])
                    maxs[i] = max(maxs[i], pos_acc["max"][i])
            if "indices" in prim:
                tri_count += gltf["accessors"][prim["indices"]]["count"] // 3
            else:
                tri_count += pos_acc["count"] // 3
        if tri_count <= 0:
            continue

        wm = get_world_mat(idx)
        wmin, wmax = transform_aabb(wm, mins, maxs)
        for i in range(3):
            overall_local_min[i] = min(overall_local_min[i], mins[i])
            overall_local_max[i] = max(overall_local_max[i], maxs[i])
            overall_world_min[i] = min(overall_world_min[i], wmin[i])
            overall_world_max[i] = max(overall_world_max[i], wmax[i])

        mesh_nodes.append(
            {
                "nodeName": name,
                "triangles": tri_count,
                "localBounds": [[round(v, 5) for v in mins], [round(v, 5) for v in maxs]],
                "worldBounds": [[round(v, 5) for v in wmin], [round(v, 5) for v in wmax]],
            }
        )

    return {
        "bytes": size,
        "totalGltfNodes": len(nodes),
        "meshCount": len(mesh_nodes),
        "localBounds": [[round(v, 5) for v in overall_local_min], [round(v, 5) for v in overall_local_max]] if mesh_nodes else None,
        "worldBounds": [[round(v, 5) for v in overall_world_min], [round(v, 5) for v in overall_world_max]] if mesh_nodes else None,
        "meshNodes": mesh_nodes,
    }


def parse_crosswalk(cw_path: Path) -> dict[str, tuple[str, str]]:
    res: dict[str, tuple[str, str]] = {}
    with cw_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            node = (row.get("node_name") or "").strip()
            ont = (row.get("OntologyID") or "").strip()
            lbl = (row.get("label") or "").strip()
            if node:
                res[node] = (ont, lbl)
    return res


def load_uberon_fma_maps() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    u2f: dict[str, set[str]] = defaultdict(set)
    f2u: dict[str, set[str]] = defaultdict(set)
    if not SSSOM_PATH.exists():
        return u2f, f2u
    with SSSOM_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 5:
                continue
            subj, _, pred, obj = cols[0], cols[1], cols[2], cols[3]
            if subj.startswith("UBERON:") and obj.startswith("FMA:"):
                fma = obj.replace("FMA:", "FMA")
                u2f[subj].add(fma)
                f2u[fma].add(subj)
    return u2f, f2u


def normalize_rep_id(rep_url: str) -> str:
    tail = rep_url.rstrip("/").split("/")[-1]
    if tail.startswith("UBERON_"):
        return tail.replace("UBERON_", "UBERON:")
    if tail.lower().startswith("fma"):
        return "FMA" + re.sub(r"^fma", "", tail, flags=re.IGNORECASE)
    return tail


def load_atlases():
    male = json.loads((ROOT / "public" / "models" / "atlas.json").read_text(encoding="utf-8"))
    female = json.loads((ROOT / "public" / "models" / "atlas-female.json").read_text(encoding="utf-8"))
    parts_by_concept = defaultdict(set)
    part_info = {}
    concept_info = {}
    for sex, atlas in (("male", male), ("female", female)):
        for p in atlas["parts"]:
            cid = p.get("conceptId", "")
            pid = p["id"]
            if cid:
                parts_by_concept[cid].add(pid)
            part_info[pid] = {"id": pid, "name": p.get("name", ""), "conceptId": cid, "system": p.get("system", "")}
        for c in atlas["concepts"]:
            cid = c["id"]
            if cid not in concept_info:
                concept_info[cid] = {"id": cid, "name": c.get("name", ""), "elements": set()}
            for el in c.get("elements", []):
                concept_info[cid]["elements"].add(el)
    return parts_by_concept, part_info, concept_info


def bbox_gap(b1, b2):
    # Minimum Euclidean distance between two AABBs (0 if overlapping)
    d2 = 0.0
    for i in range(3):
        if b1[1][i] < b2[0][i]:
            d2 += (b2[0][i] - b1[1][i]) ** 2
        elif b2[1][i] < b1[0][i]:
            d2 += (b1[0][i] - b2[1][i]) ** 2
    return round(math.sqrt(d2), 5)


def bbox_center(b):
    return [round((b[0][i] + b[1][i]) / 2.0, 5) for i in range(3)]


def bbox_size(b):
    return [round(b[1][i] - b[0][i], 5) for i in range(3)]


def main():
    ref_organs = fetch_reference_organs()
    u2f, _ = load_uberon_fma_maps()
    parts_by_concept, part_info, concept_info = load_atlases()

    targets = []
    for item in ref_organs:
        aid = item.get("@id", "")
        m = re.search(r"/ref-organ/([^/]+)/([^/#]+)", aid)
        if not m:
            continue
        slug, ver = m.groups()
        fam = match_family(slug)
        if not fam:
            continue
        glb_url = (item.get("object") or {}).get("file", "")
        fname = glb_url.split("/")[-1]
        cw_url = f"{HRA_CDN}/{slug}/{ver}/assets/crosswalk.csv"
        targets.append(
            {
                "family": fam,
                "slug": slug,
                "version": ver,
                "sex": (item.get("sex") or "").lower(),
                "label": item.get("label", ""),
                "representationOf": normalize_rep_id(item.get("representation_of", "")),
                "glbUrl": glb_url,
                "glbFile": fname,
                "crosswalkUrl": cw_url,
                "apiDimsMm": [item.get("x_dimension"), item.get("y_dimension"), item.get("z_dimension")],
            }
        )

    targets.sort(key=lambda x: (x["family"], x["slug"]))
    print(f"Found {len(targets)} target HRA reference organ variants across {len(set(t['family'] for t in targets))} families.")

    # Parallel download
    def fetch_pair(t):
        glb_path = CACHE_DIR / t["glbFile"]
        cw_path = CACHE_DIR / f"{t['slug']}-crosswalk.csv"
        download_file(t["glbUrl"], glb_path)
        download_file(t["crosswalkUrl"], cw_path)
        return t["slug"], glb_path, cw_path

    downloaded = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(fetch_pair, t) for t in targets]
        for fut in as_completed(futs):
            slug, glb_path, cw_path = fut.result()
            downloaded[slug] = (glb_path, cw_path)
    print(f"Downloaded/cached {len(downloaded)} GLB + crosswalk pairs into {CACHE_DIR}")

    # Parse every variant
    by_slug = {}
    by_family = defaultdict(list)

    for t in targets:
        slug = t["slug"]
        glb_path, cw_path = downloaded[slug]
        glb_info = parse_glb_mesh_nodes(glb_path)
        cw = parse_crosswalk(cw_path)

        matched_nodes = []
        missing_from_cw = []
        unique_onts = {}

        for mn in glb_info["meshNodes"]:
            nn = mn["nodeName"]
            if nn in cw:
                ont, lbl = cw[nn]
                matched_nodes.append({**mn, "ontologyId": ont, "label": lbl})
                if ont and ont not in unique_onts:
                    unique_onts[ont] = lbl
            else:
                missing_from_cw.append(nn)
                matched_nodes.append({**mn, "ontologyId": "", "label": ""})

        rec = {
            **t,
            "bytes": glb_info["bytes"],
            "totalGltfNodes": glb_info["totalGltfNodes"],
            "meshCount": glb_info["meshCount"],
            "localBounds": glb_info["localBounds"],
            "worldBounds": glb_info["worldBounds"],
            "missingFromCrosswalk": missing_from_cw,
            "uniqueOntologyIds": unique_onts,
            "nodes": matched_nodes,
        }
        by_slug[slug] = rec
        by_family[t["family"]].append(rec)

    # Evaluate composite organ coordinate alignment
    composite_report = {}
    for comp_name, comp_cfg in COMPOSITES.items():
        members_info = {}
        present = [s for s in comp_cfg["members"] if s in by_slug]
        for s in present:
            wb = by_slug[s]["worldBounds"]
            lb = by_slug[s]["localBounds"]
            members_info[s] = {
                "meshCount": by_slug[s]["meshCount"],
                "worldBounds": wb,
                "worldCenter": bbox_center(wb) if wb else None,
                "worldSize": bbox_size(wb) if wb else None,
                "localBounds": lb,
            }
        # Compute pairwise world bbox gaps
        gaps = {}
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                s1, s2 = present[i], present[j]
                b1, b2 = by_slug[s1]["worldBounds"], by_slug[s2]["worldBounds"]
                if b1 and b2:
                    gaps[f"{s1} <-> {s2}"] = bbox_gap(b1, b2)
        composite_report[comp_name] = {
            "members": members_info,
            "pairwiseWorldGapsMeters": gaps,
        }

    # Determine retained vs skipped families
    # Note: a family with meshCount == 1 may still be kept if it's part of a valid composite!
    family_summary = {}
    retained_families = []
    skipped_families = []

    for fam, meta in CANDIDATE_FAMILIES.items():
        variants = by_family.get(fam, [])
        max_meshes = max((v["meshCount"] for v in variants), default=0)
        min_meshes = min((v["meshCount"] for v in variants), default=0)

        # Strict FMA & HRA-node-ID matching against male & female atlases
        candidate_fmas = set()
        candidate_hra_cids = set()
        rep_ids = sorted(set(v["representationOf"] for v in variants))
        for rid in rep_ids:
            if rid.startswith("FMA"):
                candidate_fmas.add(rid)
            elif rid.startswith("UBERON:"):
                candidate_fmas.update(u2f.get(rid, set()))

        # Also check all crosswalk rows (including group nodes like VH_M_prostate_gland -> UBERON:0002367 -> FMA9600)
        # and exact HRA:<node_without_VH_F_> concept IDs in atlas-female.json
        cw_all_fmas = set()
        for v in variants:
            cw_path = CACHE_DIR / f"{v['slug']}-crosswalk.csv"
            cw_all = parse_crosswalk(cw_path)
            for nn, (ont, _) in cw_all.items():
                if ont.startswith("FMA:"):
                    cw_all_fmas.add(ont.replace("FMA:", "FMA"))
                elif ont.startswith("UBERON:"):
                    cw_all_fmas.update(u2f.get(ont, set()))
                stripped = re.sub(r"^VH_[MF]_", "", nn)
                if f"HRA:{stripped}" in concept_info:
                    candidate_hra_cids.add(f"HRA:{stripped}")
            for n in v["nodes"]:
                stripped = re.sub(r"^VH_[MF]_", "", n["nodeName"])
                if f"HRA:{stripped}" in concept_info:
                    candidate_hra_cids.add(f"HRA:{stripped}")

        matched_concepts = {}
        matched_parts = {}
        for cid in sorted(candidate_fmas | candidate_hra_cids):
            if cid in concept_info:
                c = concept_info[cid]
                matched_concepts[cid] = c["name"]
                for el in c["elements"]:
                    if el in part_info:
                        matched_parts[el] = part_info[el]["name"]
            if cid in parts_by_concept:
                for pid in parts_by_concept[cid]:
                    matched_parts[pid] = part_info[pid]["name"]

        # Node/crosswalk-level atlas concepts (used as fallback when organ rep FMA has no direct concept in atlas, e.g. larynx, prostate)
        cw_matched_concepts = {fma: concept_info[fma]["name"] for fma in sorted(cw_all_fmas) if fma in concept_info}
        if not matched_concepts and cw_matched_concepts:
            for cid, cname in cw_matched_concepts.items():
                matched_concepts[cid] = cname
                for el in concept_info[cid]["elements"]:
                    if el in part_info:
                        matched_parts[el] = part_info[el]["name"]
                for pid in parts_by_concept.get(cid, set()):
                    matched_parts[pid] = part_info[pid]["name"]

        status = "retained" if max_meshes > 1 else "single-mesh-candidate"
        if max_meshes > 1:
            retained_families.append(fam)
        else:
            skipped_families.append({"family": fam, "reason": f"only {max_meshes} mesh node(s) in GLB", "variants": [v["slug"] for v in variants]})

        family_summary[fam] = {
            "bucket": meta["bucket"],
            "system": meta["system"],
            "status": status,
            "variantCount": len(variants),
            "minMeshCount": min_meshes,
            "maxMeshCount": max_meshes,
            "variants": [
                {
                    "slug": v["slug"],
                    "version": v["version"],
                    "sex": v["sex"],
                    "bytes": v["bytes"],
                    "meshCount": v["meshCount"],
                    "missingFromCrosswalk": v["missingFromCrosswalk"],
                    "uniqueOntologyCount": len(v["uniqueOntologyIds"]),
                    "worldBounds": v["worldBounds"],
                }
                for v in variants
            ],
            "representationOf": rep_ids,
            "repFmaCandidates": sorted(candidate_fmas),
            "triggerConceptIds": matched_concepts,
            "triggerPartIds": matched_parts,
            "nodeLevelAtlasConcepts": cw_matched_concepts,
        }

    # Build deduplicated translation TODO lists for the two buckets
    # Include all retained families AND any single-mesh family that belongs to a composite (uterus/ovary/fallopian-tube, larynx/trachea/main-bronchus)
    composite_member_fams = {"uterus", "ovary", "fallopian-tube", "larynx", "trachea", "main-bronchus"}

    # Canonical fallback for the few GLB mesh nodes omitted from HRA crosswalk.csv
    def fallback_ontology_id(node_name: str) -> tuple[str, str]:
        base = re.sub(r"^VH_[MF]_", "", node_name)
        base_no_side = re.sub(r"_[LR]$", "", base)
        base_clean = re.sub(r"\d+$", "", base_no_side)
        if base_clean == "prostate_duct":
            return "UBERON:0002485", "prostate duct"
        if base_clean == "vas_deferens":
            return "UBERON:0001000", "ductus deferens"
        return f"HRA_NODE:{base_clean}", base_clean.replace("_", " ")

    todos = {
        "digestive_immune": {},
        "urogenital_cardio_neuro": {},
    }

    for fam, fsum in family_summary.items():
        if fsum["maxMeshCount"] <= 1 and fam not in composite_member_fams:
            continue
        bucket = fsum["bucket"]
        for v in by_family[fam]:
            for n in v["nodes"]:
                ont = n["ontologyId"]
                lbl = n["label"]
                if not ont:
                    ont, lbl = fallback_ontology_id(n["nodeName"])
                entry = todos[bucket].get(ont)
                if not entry:
                    fmas = sorted(u2f.get(ont, set())) if ont.startswith("UBERON:") else ([ont.replace("FMA:", "FMA")] if ont.startswith("FMA:") else [])
                    entry = {
                        "ontologyId": ont,
                        "fmaIds": fmas,
                        "enLabel": lbl,
                        "organs": set(),
                        "sampleNodes": [],
                    }
                    todos[bucket][ont] = entry
                entry["organs"].add(fam)
                if len(entry["sampleNodes"]) < 3 and n["nodeName"] not in entry["sampleNodes"]:
                    entry["sampleNodes"].append(n["nodeName"])

    for bucket_name, items_map in todos.items():
        out_list = []
        for ont in sorted(items_map.keys()):
            e = items_map[ont]
            out_list.append(
                {
                    "ontologyId": e["ontologyId"],
                    "fmaIds": e["fmaIds"],
                    "enLabel": e["enLabel"],
                    "organs": sorted(e["organs"]),
                    "sampleNodes": e["sampleNodes"],
                }
            )
        out_path = CACHE_DIR / f"todo_{bucket_name}.json"
        out_path.write_text(json.dumps(out_list, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out_path} ({len(out_list)} unique ontology IDs)")

    report = {
        "totalVariantsProbed": len(targets),
        "retainedFamilies": retained_families,
        "skippedOrSingleMesh": skipped_families,
        "composites": composite_report,
        "families": family_summary,
    }
    report_path = CACHE_DIR / "probe_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {report_path}")

    # Print concise summary table
    print("\n=== ORGAN FAMILY SUMMARY ===")
    for fam in CANDIDATE_FAMILIES:
        fs = family_summary[fam]
        v_str = ", ".join(f"{v['slug']}({v['meshCount']}m/{len(v['missingFromCrosswalk'])}miss)" for v in fs["variants"])
        print(f"{fam:18s} | {fs['status']:21s} | max={fs['maxMeshCount']:3d} | concepts={len(fs['triggerConceptIds']):2d} parts={len(fs['triggerPartIds']):2d} | {v_str}")

    print("\n=== COMPOSITE ALIGNMENT (world bbox gaps in meters) ===")
    for cname, cdata in composite_report.items():
        print(f"[{cname}]")
        for mname, minfo in cdata["members"].items():
            print(f"  {mname:30s} meshes={minfo['meshCount']:2d} center={minfo['worldCenter']} size={minfo['worldSize']}")
        for pair, gap in cdata["pairwiseWorldGapsMeters"].items():
            print(f"  gap {pair}: {gap} m")


if __name__ == "__main__":
    main()
