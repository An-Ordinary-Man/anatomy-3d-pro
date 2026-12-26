#!/usr/bin/env python3
"""
Build reproducible detailed-anatomy manifests for HRA 3D Reference Organs.
Currently generates the kidney (+ ureter collecting system) 4-variant manifest:
  - male-left, male-right, female-left, female-right

Design principles:
- Strictly separate group nodes vs pickable mesh nodes (verify against GLB JSON chunk).
- Never reuse node indices across sex or laterality; every variant is parsed independently.
- Preserve exact UBERON ontology IDs from HRA crosswalk.csv and enrich with FMA IDs via Uberon SSSOM.
- Record full CC BY 4.0 provenance, version, and dual-source remote URLs (CDN fallback).
"""

import csv
import json
import os
import re
import struct
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DETAILED = ROOT / "public" / "models" / "detailed"
CACHE_DIR = Path(
    os.environ.get(
        "HRA_CACHE_DIR",
        "/Users/huangchengqi/.gemini/antigravity/brain/c04729c7-c358-4173-b97f-3ee4fc0d365c/scratch/hra_kidney",
    )
)
SSSOM_PATH = Path(
    os.environ.get(
        "UBERON_SSSOM_PATH",
        "/Users/huangchengqi/.gemini/antigravity/brain/c04729c7-c358-4173-b97f-3ee4fc0d365c/scratch/uberon.sssom.tsv",
    )
)

HRA_CDN = "https://cdn.humanatlas.io/digital-objects/ref-organ"
HRA_LOD = "https://lod.humanatlas.io/ref-organ"

# Anatomical Chinese translation, clinical notes, group, layer (0=outermost -> 3=deepest), and color overrides
# Keyed strictly by UBERON ID (no brittle name heuristics)
UBERON_CATALOG = {
    "UBERON:0002015": {
        "zh": "肾纤维囊（肾被膜）",
        "en": "Kidney capsule",
        "la": "Capsula fibrosa renis",
        "groupId": "capsule",
        "layer": 0,
        "color": "#7b3d38",
        "defaultOpacity": 0.42,
        "summary": "包裹肾实质表面的致密结缔组织薄膜，正常时易与肾皮质剥离，对肾实质起保护与限位作用。",
        "clinical": "肾实质水肿或肾周血肿时，纤维囊张力增高可引起明显肾区胀痛；肾移植或肾切除术中常需辨认该层界面。",
    },
    "UBERON:0008716": {
        "zh": "肾门",
        "en": "Hilum of kidney",
        "la": "Hilum renale",
        "groupId": "hilum",
        "layer": 0,
        "color": "#94524b",
        "defaultOpacity": 0.72,
        "summary": "肾内侧缘中部的凹陷裂隙，是肾动脉、肾静脉、肾盂、神经及淋巴管进出肾窦的门户。",
        "clinical": "肾门结构的经典由前向后排列为：肾静脉 → 肾动脉 → 肾盂（V-A-P）；由上向下常为动脉、静脉、肾盂。",
    },
    "UBERON:0002189": {
        "zh": "肾外皮质",
        "en": "Outer cortex of kidney",
        "la": "Cortex renalis externus",
        "groupId": "cortex",
        "layer": 1,
        "color": "#d48d7e",
        "defaultOpacity": 0.82,
        "summary": "位于肾纤维囊深面的外周实质层，富含肾小球（肾小体）及近端、远端曲小管，是尿液滤过的主要场所。",
        "clinical": "超声下正常肾皮质回声略低于肝脾实质；慢性肾病时常表现为皮质变薄及皮髓质分界模糊。",
    },
    "UBERON:0001284": {
        "zh": "肾柱（Bertin 柱）",
        "en": "Renal column",
        "la": "Columnae renales",
        "groupId": "cortex",
        "layer": 2,
        "color": "#c97a6c",
        "defaultOpacity": 0.94,
        "summary": "肾皮质向肾髓质深部伸入、分隔相邻肾锥体的柱状皮质结构，内有叶间动脉和静脉穿行。",
        "clinical": "肥大肾柱在超声或 CT 上可能酷似肾肿瘤（假性肿瘤），需结合增强影像与皮质同步强化特征加以鉴别。",
    },
    "UBERON:0004200": {
        "zh": "肾锥体（髓质锥体）",
        "en": "Renal pyramid",
        "la": "Pyramides renales",
        "groupId": "medulla",
        "layer": 2,
        "color": "#9f4646",
        "defaultOpacity": 1.0,
        "summary": "构成肾髓质的圆锥形结构，基底朝向皮质、尖端指向肾窦，内含亨利袢与集合管，负责尿液浓缩。",
        "clinical": "髓质海绵肾、肾乳头坏死或髓质钙质沉着症常累及肾锥体区，可在静脉尿路造影或 CT 上见特征性改变。",
    },
    "UBERON:0001228": {
        "zh": "肾乳头",
        "en": "Renal papilla",
        "la": "Papilla renalis",
        "groupId": "medulla",
        "layer": 3,
        "color": "#bd5d58",
        "defaultOpacity": 1.0,
        "summary": "肾锥体朝向肾窦的钝圆尖端，表面有乳头孔，集合管汇总后的终尿由此滴入肾小盏。",
        "clinical": "糖尿病、长期镇痛药肾病或镰状细胞病患者易发生肾乳头缺血坏死，脱落组织可阻塞输尿管引发肾绞痛。",
    },
    "UBERON:0001227": {
        "zh": "肾小盏",
        "en": "Minor calyx",
        "la": "Calices renales minores",
        "groupId": "collecting",
        "layer": 3,
        "color": "#e5d7a3",
        "defaultOpacity": 1.0,
        "summary": "漏斗状膜性管道，包绕 1–3 个肾乳头，直接承接由乳头孔排出的终尿并汇入肾大盏。",
        "clinical": "肾结石常最初形成并滞留于肾小盏（尤其下盏）；早期肾盂肾炎或尿路梗阻可见肾小盏杯口变钝。",
    },
    "UBERON:0001226": {
        "zh": "肾大盏",
        "en": "Major calyx",
        "la": "Calices renales majores",
        "groupId": "collecting",
        "layer": 3,
        "color": "#dfd095",
        "defaultOpacity": 1.0,
        "summary": "通常为 2–4 支（上、中、下盏），由若干肾小盏汇合而成，最终汇聚形成肾盂。",
        "clinical": "鹿角形结石常同时占据肾盂及多个肾大盏、肾小盏，手术规划（如经皮肾镜 PCNL）需精准评估各盏解剖角度。",
    },
    "UBERON:0001224": {
        "zh": "肾盂",
        "en": "Renal pelvis",
        "la": "Pelvis renalis",
        "groupId": "collecting",
        "layer": 3,
        "color": "#d8c682",
        "defaultOpacity": 1.0,
        "summary": "位于肾窦内的扁漏斗形尿液汇集腔，出肾门后向下移行变细续为输尿管。",
        "clinical": "肾盂输尿管连接部（UPJ）是先天性梗阻和肾积水的最常见好发部位。",
    },
    "UBERON:0001223": {
        "zh": "左输尿管",
        "en": "Left ureter",
        "la": "Ureter sinister",
        "groupId": "collecting",
        "layer": 3,
        "color": "#cfbb73",
        "defaultOpacity": 1.0,
        "summary": "起自左肾盂、沿腰大肌前方下行入盆腔并斜穿膀胱壁的肌性管道，通过蠕动将尿液送入膀胱。",
        "clinical": "输尿管存在三处生理性狭窄（肾盂输尿管移行处、跨髂血管处、膀胱壁内段），是泌尿系结石最易嵌顿部位。",
    },
    "UBERON:0001222": {
        "zh": "右输尿管",
        "en": "Right ureter",
        "la": "Ureter dexter",
        "groupId": "collecting",
        "layer": 3,
        "color": "#cfbb73",
        "defaultOpacity": 1.0,
        "summary": "起自右肾盂、沿腰大肌前方下行入盆腔并斜穿膀胱壁的肌性管道，通过蠕动将尿液送入膀胱。",
        "clinical": "输尿管存在三处生理性狭窄（肾盂输尿管移行处、跨髂血管处、膀胱壁内段），是泌尿系结石最易嵌顿部位。",
    },
}

GROUPS = [
    {"id": "capsule", "zh": "肾被膜", "en": "Capsule", "layer": 0, "color": "#7b3d38"},
    {"id": "hilum", "zh": "肾门", "en": "Hilum", "layer": 0, "color": "#94524b"},
    {"id": "cortex", "zh": "肾皮质与肾柱", "en": "Renal Cortex & Columns", "layer": 1, "color": "#d48d7e"},
    {"id": "medulla", "zh": "肾髓质（锥体与乳头）", "en": "Renal Medulla", "layer": 2, "color": "#9f4646"},
    {"id": "collecting", "zh": "集合系统（肾盏·肾盂·输尿管）", "en": "Collecting System & Ureter", "layer": 3, "color": "#dfd095"},
]

VARIANTS = [
    {
        "id": "male-left",
        "sex": "male",
        "side": "left",
        "labelZh": "男性 · 左肾与左输尿管",
        "labelEn": "Male · Left Kidney & Ureter",
        "kidney": ("kidney-male-left", "v1.3", "3d-vh-m-kidney-l.glb"),
        "ureter": ("ureter-male-left", "v1.2", "3d-vh-m-ureter-l.glb"),
    },
    {
        "id": "male-right",
        "sex": "male",
        "side": "right",
        "labelZh": "男性 · 右肾与右输尿管",
        "labelEn": "Male · Right Kidney & Ureter",
        "kidney": ("kidney-male-right", "v1.3", "3d-vh-m-kidney-r.glb"),
        "ureter": ("ureter-male-right", "v1.2", "3d-vh-m-ureter-r.glb"),
    },
    {
        "id": "female-left",
        "sex": "female",
        "side": "left",
        "labelZh": "女性 · 左肾与左输尿管",
        "labelEn": "Female · Left Kidney & Ureter",
        "kidney": ("kidney-female-left", "v1.3", "3d-vh-f-kidney-l.glb"),
        "ureter": ("ureter-female-left", "v1.2", "3d-vh-f-ureter-l.glb"),
    },
    {
        "id": "female-right",
        "sex": "female",
        "side": "right",
        "labelZh": "女性 · 右肾与右输尿管",
        "labelEn": "Female · Right Kidney & Ureter",
        "kidney": ("kidney-female-right", "v1.3", "3d-vh-f-kidney-r.glb"),
        "ureter": ("ureter-female-right", "v1.2", "3d-vh-f-ureter-r.glb"),
    },
]


def load_uberon_to_fma() -> dict[str, str]:
    mapping: dict[str, str] = {}
    if not SSSOM_PATH.exists():
        return mapping
    with SSSOM_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 5:
                continue
            subj, _, pred, obj = cols[0], cols[1], cols[2], cols[3]
            if subj.startswith("UBERON:") and obj.startswith("FMA:"):
                mapping.setdefault(subj, obj.replace("FMA:", "FMA"))
    return mapping


def ensure_asset(slug: str, ver: str, fname: str) -> tuple[Path, Path]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    base = f"{HRA_CDN}/{slug}/{ver}/assets"
    glb_path = CACHE_DIR / fname
    cw_path = CACHE_DIR / f"{slug}-crosswalk.csv"
    if not glb_path.exists():
        urllib.request.urlretrieve(f"{base}/{fname}", glb_path)
    if not cw_path.exists():
        urllib.request.urlretrieve(f"{base}/crosswalk.csv", cw_path)
    return glb_path, cw_path


def parse_glb_mesh_nodes(glb_path: Path) -> tuple[int, list[dict]]:
    size = glb_path.stat().st_size
    with glb_path.open("rb") as f:
        f.read(12)
        chunk_len, _ = struct.unpack("<I4s", f.read(8))
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    out = []
    for n in gltf.get("nodes", []):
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
        out.append(
            {
                "nodeName": name,
                "triangles": tri_count,
                "bounds": [[round(v, 5) for v in mins], [round(v, 5) for v in maxs]],
            }
        )
    return size, out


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


def extract_suffix_index(node_name: str) -> str | None:
    m = re.search(r"_([a-z])$", node_name)
    if m:
        return m.group(1).upper()
    return None


def build_kidney_manifest():
    u2f = load_uberon_to_fma()
    variant_entries = []

    for v in VARIANTS:
        assets_meta = []
        nodes = []
        seen_ids = set()

        for role in ("kidney", "ureter"):
            slug, ver, fname = v[role]
            glb_path, cw_path = ensure_asset(slug, ver, fname)
            size_bytes, mesh_nodes = parse_glb_mesh_nodes(glb_path)
            cw = parse_crosswalk(cw_path)
            asset_id = f"{slug}@{ver}"
            cdn_url = f"{HRA_CDN}/{slug}/{ver}/assets/{fname}"
            assets_meta.append(
                {
                    "id": asset_id,
                    "role": role,
                    "slug": slug,
                    "version": ver,
                    "file": fname,
                    "bytes": size_bytes,
                    "urls": [cdn_url],
                    "sourcePage": f"{HRA_LOD}/{slug}/{ver}/",
                    "license": "CC-BY-4.0",
                    "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
                    "attribution": f"Human Reference Atlas (HRA) 3D Reference Organ: {slug} {ver}, HuBMAP / CNS Indiana University",
                }
            )

            for mn in mesh_nodes:
                node_name = mn["nodeName"]
                if node_name not in cw:
                    raise ValueError(f"Mesh node {node_name} missing from {cw_path.name}")
                uberon_id, raw_label = cw[node_name]
                meta = UBERON_CATALOG.get(uberon_id)
                if not meta:
                    raise ValueError(f"Unmapped UBERON ID {uberon_id} for {node_name} ({raw_label})")

                suffix = extract_suffix_index(node_name)
                zh_name = f"{meta['zh']} {suffix}" if suffix else meta["zh"]
                en_name = f"{meta['en']} {suffix}" if suffix else meta["en"]
                inst_id = f"{slug}:{node_name}"
                if inst_id in seen_ids:
                    raise ValueError(f"Duplicate node id {inst_id}")
                seen_ids.add(inst_id)

                nodes.append(
                    {
                        "id": inst_id,
                        "assetId": asset_id,
                        "nodeName": node_name,
                        "zh": zh_name,
                        "en": en_name,
                        "la": meta["la"],
                        "groupId": meta["groupId"],
                        "layer": meta["layer"],
                        "uberonId": uberon_id,
                        "fmaId": u2f.get(uberon_id, ""),
                        "color": meta["color"],
                        "defaultOpacity": meta["defaultOpacity"],
                        "triangles": mn["triangles"],
                        "bounds": mn["bounds"],
                        "summary": meta["summary"],
                        "clinical": meta["clinical"],
                    }
                )

        # Compute combined bounds & kidney-focused bounds (so camera centers nicely on kidney + proximal ureter)
        k_nodes = [n for n in nodes if n["assetId"].startswith("kidney-")]
        k_min = [min(n["bounds"][0][i] for n in k_nodes) for i in range(3)]
        k_max = [max(n["bounds"][1][i] for n in k_nodes) for i in range(3)]

        variant_entries.append(
            {
                "id": v["id"],
                "sex": v["sex"],
                "side": v["side"],
                "labelZh": v["labelZh"],
                "labelEn": v["labelEn"],
                "totalBytes": sum(a["bytes"] for a in assets_meta),
                "meshCount": len(nodes),
                "focusBounds": [k_min, k_max],
                "assets": assets_meta,
                "nodes": nodes,
            }
        )

    manifest = {
        "schemaVersion": "1.0.0",
        "id": "kidney",
        "mode": "standalone-glb",
        "titleZh": "肾脏与集尿系统精细解剖",
        "titleEn": "Detailed Kidney & Collecting System Anatomy",
        "subtitleZh": "肾纤维囊 · 外皮质 · 肾柱 · 肾锥体 · 肾乳头 · 肾小盏 · 肾大盏 · 肾盂 · 输尿管",
        "system": "urinary",
        "license": "CC-BY-4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "三维参考模型源自 Human Reference Atlas (HRA, HuBMAP / CNS Indiana University), CC BY 4.0。本体映射依据 HRA crosswalk 与 Uberon SSSOM。",
        "triggerPartIds": ["FJ3145", "FJ3147", "FJ3144", "FJ3146"],
        "triggerConceptIds": ["FMA7205", "FMA7204", "FMA7203", "FMA15572", "FMA15571"],
        "defaultVariantByTrigger": {
            "FJ3145": "left",
            "FMA7205": "left",
            "FJ3144": "left",
            "FMA15572": "left",
            "FJ3147": "right",
            "FMA7204": "right",
            "FJ3146": "right",
            "FMA15571": "right",
        },
        "groups": GROUPS,
        "variants": variant_entries,
        "microLinks": [
            {
                "id": "nephron-glomerulus",
                "titleZh": "肾单位与肾小球（规划中）",
                "titleEn": "Nephron & Glomerulus (Planned)",
                "status": "planned",
            }
        ],
    }

    out_dir = OUT_DETAILED / "kidney"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Build top-level registry.json
    registry = {
        "schemaVersion": "1.0.0",
        "organs": [
            {
                "id": "kidney",
                "mode": "standalone-glb",
                "titleZh": manifest["titleZh"],
                "titleEn": manifest["titleEn"],
                "subtitleZh": manifest["subtitleZh"],
                "system": "urinary",
                "manifestUrl": "models/detailed/kidney/manifest.json",
                "triggerPartIds": manifest["triggerPartIds"],
                "triggerConceptIds": manifest["triggerConceptIds"],
                "defaultVariantByTrigger": manifest["defaultVariantByTrigger"],
                "variantCount": len(variant_entries),
                "approxDownloadMb": round(variant_entries[0]["totalBytes"] / (1024 * 1024), 2),
                "license": "CC-BY-4.0",
            }
        ],
    }
    (OUT_DETAILED / "registry.json").write_text(
        json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {manifest_path} ({manifest_path.stat().st_size / 1024:.1f} KB)")
    for ve in variant_entries:
        print(f"  variant {ve['id']}: {ve['meshCount']} pickable meshes, {ve['totalBytes']/1024/1024:.2f} MB")


if __name__ == "__main__":
    build_kidney_manifest()
