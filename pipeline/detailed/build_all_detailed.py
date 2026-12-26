#!/usr/bin/env python3
"""
Build reproducible Mode B detailed-anatomy manifests for all HRA 3D Reference Organs.

Combines:
- Existing kidney (+ ureter) 4-variant manifest logic
- 15 newly onboarded multi-mesh HRA organ families (including 2 seamlessly aligned
  composite organs: `airway` = larynx+trachea+main-bronchus, and
  `female-reproductive` = uterus+fallopian-tube L/R+ovary L/R)
- Medical Chinese catalogs in pipeline/detailed/catalog/*.json
- Exact FMA / HRA triggerPartIds & triggerConceptIds from male/female main atlases

Outputs:
- public/models/detailed/<organId>/manifest.json (16 organs total)
- public/models/detailed/registry.json
"""

import csv
import json
import os
import re
import struct
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from build_kidney_manifests import build_kidney_manifest

ROOT = Path(__file__).resolve().parents[2]
OUT_DETAILED = ROOT / "public" / "models" / "detailed"
CATALOG_DIR = Path(__file__).resolve().parent / "catalog"
SCRATCH_ROOT = Path(
    os.environ.get(
        "HRA_SCRATCH_ROOT",
        "/Users/huangchengqi/.gemini/antigravity/brain/c04729c7-c358-4173-b97f-3ee4fc0d365c/scratch",
    )
)
CACHE_DIR = SCRATCH_ROOT / "hra_mode_b"
SSSOM_PATH = SCRATCH_ROOT / "uberon.sssom.tsv"
HRA_CDN = "https://cdn.humanatlas.io/digital-objects/ref-organ"
HRA_LOD = "https://lod.humanatlas.io/ref-organ"

# Organ definitions for the 15 new Mode B organs (kidney is built via build_kidney_manifest and merged)
ORGAN_SPECS = [
    {
        "id": "heart",
        "titleZh": "心脏与瓣膜精细解剖",
        "titleEn": "Detailed Heart & Valve Anatomy",
        "subtitleZh": "心房 · 心室 · 室间隔 · 二尖瓣 · 三尖瓣 · 主动脉瓣 · 肺动脉瓣 · 乳头肌",
        "system": "cardiac",
        "deepPresetLabelZh": "心腔与瓣膜",
        "sourceFamilies": ["heart"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 心脏", "labelEn": "Male · Heart", "slugs": ["heart-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 心脏", "labelEn": "Female · Heart", "slugs": ["heart-female"]},
        ],
    },
    {
        "id": "liver",
        "titleZh": "肝脏与 Couinaud 肝段精细解剖",
        "titleEn": "Detailed Liver & Couinaud Segment Anatomy",
        "subtitleZh": "肝被膜 · 肝门 · 脏面压迹 · 肝叶 · Couinaud I–VIII 肝段",
        "system": "digestive",
        "deepPresetLabelZh": "肝段与肝门",
        "sourceFamilies": ["liver"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 肝脏", "labelEn": "Male · Liver", "slugs": ["liver-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 肝脏", "labelEn": "Female · Liver", "slugs": ["liver-female"]},
        ],
    },
    {
        "id": "pancreas",
        "titleZh": "胰腺与胰管精细解剖",
        "titleEn": "Detailed Pancreas & Duct Anatomy",
        "subtitleZh": "胰头 · 胰颈 · 胰体 · 胰尾 · 主胰管",
        "system": "digestive",
        "deepPresetLabelZh": "胰管与深部",
        "sourceFamilies": ["pancreas"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 胰腺", "labelEn": "Male · Pancreas", "slugs": ["pancreas-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 胰腺", "labelEn": "Female · Pancreas", "slugs": ["pancreas-female"]},
        ],
    },
    {
        "id": "small-intestine",
        "titleZh": "小肠分段精细解剖",
        "titleEn": "Detailed Small Intestine Anatomy",
        "subtitleZh": "十二指肠各部 · 十二指肠悬肌 · 肝胰壶腹括约肌 · 空肠 · 回肠 · 回盲瓣",
        "system": "digestive",
        "deepPresetLabelZh": "深部与括约肌",
        "sourceFamilies": ["small-intestine"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 小肠", "labelEn": "Male · Small Intestine", "slugs": ["small-intestine-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 小肠", "labelEn": "Female · Small Intestine", "slugs": ["small-intestine-female"]},
        ],
    },
    {
        "id": "large-intestine",
        "titleZh": "大肠与结肠分段精细解剖",
        "titleEn": "Detailed Large Intestine Anatomy",
        "subtitleZh": "盲肠 · 阑尾 · 升结肠 · 肝曲 · 横结肠 · 脾曲 · 降结肠 · 乙状结肠 · 直肠",
        "system": "digestive",
        "deepPresetLabelZh": "远端结直肠",
        "sourceFamilies": ["large-intestine"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 大肠", "labelEn": "Male · Large Intestine", "slugs": ["large-intestine-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 大肠", "labelEn": "Female · Large Intestine", "slugs": ["large-intestine-female"]},
        ],
    },
    {
        "id": "airway",
        "titleZh": "喉、气管与主支气管精细解剖",
        "titleEn": "Detailed Larynx, Trachea & Main Bronchi Anatomy",
        "subtitleZh": "甲状软骨 · 环状软骨 · 杓状软骨 · 气管软骨环 · 气管隆嵴 · 左右主支气管",
        "system": "respiratory",
        "deepPresetLabelZh": "气管与隆嵴",
        "sourceFamilies": ["larynx", "trachea", "main-bronchus"],
        "variants": [
            {
                "id": "male-midline",
                "sex": "male",
                "side": "midline",
                "labelZh": "男性 · 喉·气管·主支气管",
                "labelEn": "Male · Larynx, Trachea & Main Bronchi",
                "slugs": ["larynx-male", "trachea-male", "main-bronchus-male"],
            },
            {
                "id": "female-midline",
                "sex": "female",
                "side": "midline",
                "labelZh": "女性 · 喉·气管·主支气管",
                "labelEn": "Female · Larynx, Trachea & Main Bronchi",
                "slugs": ["larynx-female", "trachea-female", "main-bronchus-female"],
            },
        ],
    },
    {
        "id": "urinary-bladder",
        "titleZh": "膀胱与膀胱三角精细解剖",
        "titleEn": "Detailed Urinary Bladder Anatomy",
        "subtitleZh": "膀胱顶 · 膀胱底 · 膀胱颈平滑肌 · 膀胱三角 · 左右输尿管口",
        "system": "urinary",
        "deepPresetLabelZh": "膀胱三角与开口",
        "sourceFamilies": ["urinary-bladder"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 膀胱", "labelEn": "Male · Urinary Bladder", "slugs": ["urinary-bladder-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 膀胱", "labelEn": "Female · Urinary Bladder", "slugs": ["urinary-bladder-female"]},
        ],
    },
    {
        "id": "prostate",
        "titleZh": "前列腺分区与精道精细解剖",
        "titleEn": "Detailed Prostate Zones & Ejaculatory Ducts",
        "subtitleZh": "外周带 · 移行带 · 中央带 · 前纤维肌质 · 精囊 · 射精管 · 精阜 · 输精管",
        "system": "reproductive",
        "deepPresetLabelZh": "射精管与尿道嵴",
        "sourceFamilies": ["prostate"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 前列腺与精囊", "labelEn": "Male · Prostate & Seminal Vesicles", "slugs": ["prostate-male"]},
        ],
    },
    {
        "id": "female-reproductive",
        "titleZh": "子宫、输卵管与卵巢精细解剖",
        "titleEn": "Detailed Uterus, Fallopian Tubes & Ovaries",
        "subtitleZh": "子宫底 · 子宫体 · 子宫角 · 子宫颈 · 宫颈内外口 · 输卵管各段与伞 · 双侧卵巢",
        "system": "reproductive",
        "deepPresetLabelZh": "宫颈与附件核心",
        "sourceFamilies": ["uterus", "fallopian-tube", "ovary"],
        "variants": [
            {
                "id": "female-midline",
                "sex": "female",
                "side": "midline",
                "labelZh": "女性 · 子宫·输卵管·卵巢",
                "labelEn": "Female · Uterus, Fallopian Tubes & Ovaries",
                "slugs": [
                    "uterus-female",
                    "fallopian-tube-female-left",
                    "fallopian-tube-female-right",
                    "ovary-female-left",
                    "ovary-female-right",
                ],
            },
        ],
    },
    {
        "id": "spleen",
        "titleZh": "脾脏与脾门精细解剖",
        "titleEn": "Detailed Spleen Anatomy",
        "subtitleZh": "脾被膜 · 脾门 · 脾胃面 · 脾肾面 · 脾结肠面",
        "system": "lymphatic",
        "deepPresetLabelZh": "脾门与脏面",
        "sourceFamilies": ["spleen"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 脾脏", "labelEn": "Male · Spleen", "slugs": ["spleen-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 脾脏", "labelEn": "Female · Spleen", "slugs": ["spleen-female"]},
        ],
    },
    {
        "id": "thymus",
        "titleZh": "胸腺左右叶精细解剖",
        "titleEn": "Detailed Thymus Anatomy",
        "subtitleZh": "胸腺左叶 · 胸腺右叶",
        "system": "lymphatic",
        "sourceFamilies": ["thymus"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 胸腺", "labelEn": "Male · Thymus", "slugs": ["thymus-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 胸腺", "labelEn": "Female · Thymus", "slugs": ["thymus-female"]},
        ],
    },
    {
        "id": "lymph-node",
        "titleZh": "淋巴结内部结构精细解剖",
        "titleEn": "Detailed Lymph Node Anatomy",
        "subtitleZh": "被膜 · 被膜下窦 · 皮质 · 副皮质区 · 髓质 · 淋巴滤泡 · 淋巴门",
        "system": "lymphatic",
        "deepPresetLabelZh": "髓质与淋巴门",
        "sourceFamilies": ["lymph-node"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 淋巴结", "labelEn": "Male · Lymph Node", "slugs": ["lymph-node-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 淋巴结", "labelEn": "Female · Lymph Node", "slugs": ["lymph-node-female"]},
        ],
    },
    {
        "id": "eye",
        "titleZh": "眼球壁、屈光系统与眼睑精细解剖",
        "titleEn": "Detailed Eye & Orbit Anatomy",
        "subtitleZh": "角膜 · 巩膜 · 虹膜 · 睫状体 · 脉络膜 · 视网膜 · 晶状体 · 玻璃体 · 视神经",
        "system": "sensory",
        "deepPresetLabelZh": "视网膜与屈光介质",
        "sourceFamilies": ["eye"],
        "variants": [
            {"id": "male-left", "sex": "male", "side": "left", "labelZh": "男性 · 左眼", "labelEn": "Male · Left Eye", "slugs": ["eye-male-left"]},
            {"id": "male-right", "sex": "male", "side": "right", "labelZh": "男性 · 右眼", "labelEn": "Male · Right Eye", "slugs": ["eye-male-right"]},
            {"id": "female-left", "sex": "female", "side": "left", "labelZh": "女性 · 左眼", "labelEn": "Female · Left Eye", "slugs": ["eye-female-left"]},
            {"id": "female-right", "sex": "female", "side": "right", "labelZh": "女性 · 右眼", "labelEn": "Female · Right Eye", "slugs": ["eye-female-right"]},
        ],
    },
    {
        "id": "knee",
        "titleZh": "膝关节骨性结构、半月板与韧带精细解剖",
        "titleEn": "Detailed Knee Joint Anatomy",
        "subtitleZh": "股骨远端髁面 · 髌骨 · 胫骨平台 · 关节软骨 · 半月板 · 前后交叉韧带止点",
        "system": "skeletal",
        "deepPresetLabelZh": "半月板与韧带止点",
        "sourceFamilies": ["knee"],
        "variants": [
            {"id": "male-left", "sex": "male", "side": "left", "labelZh": "男性 · 左膝关节", "labelEn": "Male · Left Knee", "slugs": ["knee-male-left"]},
            {"id": "male-right", "sex": "male", "side": "right", "labelZh": "男性 · 右膝关节", "labelEn": "Male · Right Knee", "slugs": ["knee-male-right"]},
            {"id": "female-left", "sex": "female", "side": "left", "labelZh": "女性 · 左膝关节", "labelEn": "Female · Left Knee", "slugs": ["knee-female-left"]},
            {"id": "female-right", "sex": "female", "side": "right", "labelZh": "女性 · 右膝关节", "labelEn": "Female · Right Knee", "slugs": ["knee-female-right"]},
        ],
    },
    {
        "id": "spinal-cord",
        "titleZh": "脊髓全节段（C1–Co1）精细解剖",
        "titleEn": "Detailed Spinal Cord Segments (C1–Co1)",
        "subtitleZh": "颈髓 C1–C8 · 胸髓 T1–T12 · 腰髓 L1–L5 · 骶髓 S1–S5 · 尾髓 Co1",
        "system": "nervous",
        "deepPresetLabelZh": "腰骶与尾髓",
        "sourceFamilies": ["spinal-cord"],
        "variants": [
            {"id": "male-midline", "sex": "male", "side": "midline", "labelZh": "男性 · 脊髓节段", "labelEn": "Male · Spinal Cord", "slugs": ["spinal-cord-male"]},
            {"id": "female-midline", "sex": "female", "side": "midline", "labelZh": "女性 · 脊髓节段", "labelEn": "Female · Spinal Cord", "slugs": ["spinal-cord-female"]},
        ],
    },
]


def mat4_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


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
    corners = [[x, y, z] for x in (mins[0], maxs[0]) for y in (mins[1], maxs[1]) for z in (mins[2], maxs[2])]
    tc = [transform_point(m, c) for c in corners]
    return [min(c[i] for c in tc) for i in range(3)], [max(c[i] for c in tc) for i in range(3)]


def load_sssom_maps() -> tuple[dict[str, str], dict[str, str]]:
    u2f: dict[str, str] = {}
    f2u: dict[str, str] = {}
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
                fma_compact = obj.replace("FMA:", "FMA")
                u2f.setdefault(subj, fma_compact)
                f2u.setdefault(obj, subj)
    return u2f, f2u


def load_catalogs() -> dict[str, dict]:
    merged: dict[str, dict] = {}
    if not CATALOG_DIR.exists():
        raise FileNotFoundError(f"Catalog directory not found: {CATALOG_DIR}")
    for path in sorted(CATALOG_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for k, v in data.items():
            merged[k] = v
    return merged


def parse_glb_mesh_nodes(glb_path: Path) -> tuple[int, list[dict]]:
    size = glb_path.stat().st_size
    with glb_path.open("rb") as f:
        f.read(12)
        chunk_len, _ = struct.unpack("<I4s", f.read(8))
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))

    nodes = gltf.get("nodes", [])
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
        wm = mat4_mul(get_world_mat(parent_of[idx]), local) if idx in parent_of else local
        world_mats[idx] = wm
        return wm

    out = []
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
        wmin, wmax = transform_aabb(get_world_mat(idx), mins, maxs)
        out.append(
            {
                "nodeName": name,
                "triangles": tri_count,
                "bounds": [[round(v, 5) for v in wmin], [round(v, 5) for v in wmax]],
            }
        )
    return size, out


def parse_crosswalk(cw_path: Path) -> dict[str, tuple[str, str]]:
    res: dict[str, tuple[str, str]] = {}
    with cw_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            node = (row.get("node_name") or "").strip()
            ont = (row.get("OntologyID") or "").strip()
            lbl = (row.get("label") or "").strip()
            if node:
                res[node] = (ont, lbl)
    return res


def fallback_ontology_id(node_name: str) -> tuple[str, str]:
    base = re.sub(r"^VH_[MF]_", "", node_name)
    base_no_side = re.sub(r"_[LR]$", "", base)
    base_clean = re.sub(r"\d+$", "", base_no_side)
    if base_clean == "prostate_duct":
        return "UBERON:0002485", "prostate duct"
    if base_clean == "vas_deferens":
        return "UBERON:0001000", "ductus deferens"
    return f"HRA_NODE:{base_clean}", base_clean.replace("_", " ")


def build_default_variant_by_trigger(organ_id: str, trigger_concepts: dict[str, str], trigger_parts: dict[str, str]) -> dict[str, str] | None:
    if organ_id not in ("eye", "knee"):
        return None
    mapping: dict[str, str] = {}
    for cid, cname in trigger_concepts.items():
        if "左" in cname:
            mapping[cid] = "left"
        elif "右" in cname:
            mapping[cid] = "right"
    for pid, pname in trigger_parts.items():
        if "左" in pname:
            mapping[pid] = "left"
        elif "右" in pname:
            mapping[pid] = "right"
    return mapping or None


def disambiguate_label(zh: str, en: str, node_name: str, dup_count: int, seen_index: int) -> tuple[str, str]:
    if dup_count <= 1:
        return zh, en
    if re.search(r"_L$", node_name) and not ("左" in zh):
        return f"{zh}（左）", f"{en} (L)"
    if re.search(r"_R$", node_name) and not ("右" in zh):
        return f"{zh}（右）", f"{en} (R)"
    m = re.search(r"_([a-z])$", node_name)
    if m:
        suf = m.group(1).upper()
        return f"{zh} {suf}", f"{en} {suf}"
    return f"{zh} #{seen_index}", f"{en} #{seen_index}"


def main():
    # 1. Ensure kidney manifest is fresh and read it back
    build_kidney_manifest()
    kidney_manifest = json.loads((OUT_DETAILED / "kidney" / "manifest.json").read_text(encoding="utf-8"))
    if not kidney_manifest.get("deepPresetLabelZh"):
        kidney_manifest["deepPresetLabelZh"] = "集合系统"
        (OUT_DETAILED / "kidney" / "manifest.json").write_text(
            json.dumps(kidney_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    # 2. Load reference-organs metadata, probe_report, SSSOM, and translation catalogs
    ref_organs_raw = json.loads((CACHE_DIR / "reference-organs.json").read_text(encoding="utf-8"))
    ref_by_slug = {}
    for item in ref_organs_raw:
        m = re.search(r"/ref-organ/([^/]+)/([^/#]+)", item.get("@id", ""))
        if not m:
            continue
        slug, ver = m.groups()
        glb_url = (item.get("object") or {}).get("file", "")
        ref_by_slug[slug] = {
            "slug": slug,
            "version": ver,
            "glbUrl": glb_url,
            "glbFile": glb_url.split("/")[-1],
        }

    probe_report = json.loads((CACHE_DIR / "probe_report.json").read_text(encoding="utf-8"))
    u2f, f2u = load_sssom_maps()
    catalog = load_catalogs()
    print(f"Loaded {len(catalog)} catalog entries from {CATALOG_DIR}")

    registry_organs = [
        {
            "id": kidney_manifest["id"],
            "mode": kidney_manifest["mode"],
            "titleZh": kidney_manifest["titleZh"],
            "titleEn": kidney_manifest["titleEn"],
            "subtitleZh": kidney_manifest["subtitleZh"],
            "system": kidney_manifest["system"],
            "manifestUrl": "models/detailed/kidney/manifest.json",
            "triggerPartIds": kidney_manifest["triggerPartIds"],
            "triggerConceptIds": kidney_manifest["triggerConceptIds"],
            "defaultVariantByTrigger": kidney_manifest.get("defaultVariantByTrigger"),
            "variantCount": len(kidney_manifest["variants"]),
            "approxDownloadMb": round(kidney_manifest["variants"][0]["totalBytes"] / (1024 * 1024), 2),
            "license": kidney_manifest["license"],
        }
    ]

    # 3. Build each of the 15 new organs
    for spec in ORGAN_SPECS:
        organ_id = spec["id"]
        groups_map: dict[str, dict] = {}
        variant_entries = []

        # Merge exact triggerConceptIds & triggerPartIds from probe_report across sourceFamilies
        merged_trigger_concepts: dict[str, str] = {}
        merged_trigger_parts: dict[str, str] = {}
        for fam in spec["sourceFamilies"]:
            fs = probe_report["families"][fam]
            merged_trigger_concepts.update(fs["triggerConceptIds"])
            merged_trigger_parts.update(fs["triggerPartIds"])

        default_variant_by_trigger = build_default_variant_by_trigger(
            organ_id, merged_trigger_concepts, merged_trigger_parts
        )

        for v in spec["variants"]:
            assets_meta = []
            raw_nodes = []
            seen_ids = set()

            for slug in v["slugs"]:
                rmeta = ref_by_slug[slug]
                ver = rmeta["version"]
                fname = rmeta["glbFile"]
                glb_path = CACHE_DIR / fname
                cw_path = CACHE_DIR / f"{slug}-crosswalk.csv"
                if not glb_path.exists():
                    urllib.request.urlretrieve(rmeta["glbUrl"], glb_path)
                if not cw_path.exists():
                    urllib.request.urlretrieve(f"{HRA_CDN}/{slug}/{ver}/assets/crosswalk.csv", cw_path)

                size_bytes, mesh_nodes = parse_glb_mesh_nodes(glb_path)
                cw = parse_crosswalk(cw_path)
                asset_id = f"{slug}@{ver}"
                role = slug.split("-male")[0].split("-female")[0]

                assets_meta.append(
                    {
                        "id": asset_id,
                        "role": role,
                        "slug": slug,
                        "version": ver,
                        "file": fname,
                        "bytes": size_bytes,
                        "urls": [rmeta["glbUrl"]],
                        "sourcePage": f"{HRA_LOD}/{slug}/{ver}/",
                        "license": "CC-BY-4.0",
                        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
                        "attribution": f"Human Reference Atlas (HRA) 3D Reference Organ: {slug} {ver}, HuBMAP / CNS Indiana University",
                    }
                )

                for mn in mesh_nodes:
                    node_name = mn["nodeName"]
                    if node_name in cw and cw[node_name][0]:
                        ont_id, _ = cw[node_name]
                    else:
                        ont_id, _ = fallback_ontology_id(node_name)

                    meta = catalog.get(ont_id)
                    if not meta:
                        raise KeyError(f"Missing catalog entry for {ont_id} (organ={organ_id}, slug={slug}, node={node_name})")

                    inst_id = f"{slug}:{node_name}"
                    if inst_id in seen_ids:
                        raise ValueError(f"Duplicate node id {inst_id}")
                    seen_ids.add(inst_id)

                    raw_nodes.append((inst_id, asset_id, node_name, ont_id, meta, mn))

            # Disambiguate duplicate (zh) labels within the same variant
            zh_counts = Counter(meta["zh"] for _, _, _, _, meta, _ in raw_nodes)
            zh_seen = defaultdict(int)
            nodes = []

            for inst_id, asset_id, node_name, ont_id, meta, mn in raw_nodes:
                zh_seen[meta["zh"]] += 1
                zh_name, en_name = disambiguate_label(
                    meta["zh"], meta["en"], node_name, zh_counts[meta["zh"]], zh_seen[meta["zh"]]
                )

                # Resolve uberonId (always non-empty for UI badge) & fmaId (non-duplicate)
                if ont_id.startswith("UBERON:"):
                    uberon_id = ont_id
                    fma_id = u2f.get(ont_id, "")
                elif ont_id.startswith("FMA:"):
                    mapped_u = f2u.get(ont_id, "")
                    if mapped_u:
                        uberon_id = mapped_u
                        fma_id = ont_id.replace("FMA:", "FMA")
                    else:
                        uberon_id = ont_id
                        fma_id = ""
                else:
                    uberon_id = ont_id.replace("HRA_NODE:", "HRA:")
                    fma_id = ""

                gk = meta["groupKey"]
                if gk not in groups_map:
                    groups_map[gk] = {
                        "id": gk,
                        "zh": meta["groupZh"],
                        "en": gk.replace("_", " ").title(),
                        "layer": int(meta["layer"]),
                        "color": meta["color"],
                    }
                else:
                    groups_map[gk]["layer"] = min(groups_map[gk]["layer"], int(meta["layer"]))

                nodes.append(
                    {
                        "id": inst_id,
                        "assetId": asset_id,
                        "nodeName": node_name,
                        "zh": zh_name,
                        "en": en_name,
                        "la": meta.get("la", ""),
                        "groupId": gk,
                        "layer": int(meta["layer"]),
                        "uberonId": uberon_id,
                        "fmaId": fma_id,
                        "color": meta["color"],
                        "defaultOpacity": float(meta["defaultOpacity"]),
                        "triangles": mn["triangles"],
                        "bounds": mn["bounds"],
                        "summary": meta["summary"],
                        "clinical": meta.get("clinical", ""),
                    }
                )

            f_min = [round(min(n["bounds"][0][i] for n in nodes), 5) for i in range(3)]
            f_max = [round(max(n["bounds"][1][i] for n in nodes), 5) for i in range(3)]

            variant_entries.append(
                {
                    "id": v["id"],
                    "sex": v["sex"],
                    "side": v["side"],
                    "labelZh": v["labelZh"],
                    "labelEn": v["labelEn"],
                    "totalBytes": sum(a["bytes"] for a in assets_meta),
                    "meshCount": len(nodes),
                    "focusBounds": [f_min, f_max],
                    "assets": assets_meta,
                    "nodes": nodes,
                }
            )

        groups = sorted(groups_map.values(), key=lambda g: (g["layer"], g["id"]))

        manifest = {
            "schemaVersion": "1.0.0",
            "id": organ_id,
            "mode": "standalone-glb",
            "titleZh": spec["titleZh"],
            "titleEn": spec["titleEn"],
            "subtitleZh": spec["subtitleZh"],
            "system": spec["system"],
            "license": "CC-BY-4.0",
            "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
            "attribution": "三维参考模型源自 Human Reference Atlas (HRA, HuBMAP / CNS Indiana University), CC BY 4.0。本体映射依据 HRA crosswalk 与 Uberon SSSOM。",
            "triggerPartIds": sorted(merged_trigger_parts.keys()),
            "triggerConceptIds": sorted(merged_trigger_concepts.keys()),
            "groups": groups,
            "variants": variant_entries,
        }
        if default_variant_by_trigger:
            manifest["defaultVariantByTrigger"] = default_variant_by_trigger
        if spec.get("deepPresetLabelZh"):
            manifest["deepPresetLabelZh"] = spec["deepPresetLabelZh"]

        out_dir = OUT_DETAILED / organ_id
        out_dir.mkdir(parents=True, exist_ok=True)
        m_path = out_dir / "manifest.json"
        m_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        reg_entry = {
            "id": organ_id,
            "mode": "standalone-glb",
            "titleZh": manifest["titleZh"],
            "titleEn": manifest["titleEn"],
            "subtitleZh": manifest["subtitleZh"],
            "system": manifest["system"],
            "manifestUrl": f"models/detailed/{organ_id}/manifest.json",
            "triggerPartIds": manifest["triggerPartIds"],
            "triggerConceptIds": manifest["triggerConceptIds"],
            "variantCount": len(variant_entries),
            "approxDownloadMb": round(variant_entries[0]["totalBytes"] / (1024 * 1024), 2),
            "license": "CC-BY-4.0",
        }
        if default_variant_by_trigger:
            reg_entry["defaultVariantByTrigger"] = default_variant_by_trigger
        registry_organs.append(reg_entry)

        total_meshes = sum(ve["meshCount"] for ve in variant_entries)
        print(
            f"Built {organ_id:20s} | variants={len(variant_entries)} | nodes={total_meshes:3d} | "
            f"groups={len(groups):2d} | triggers={len(manifest['triggerPartIds'])}p/{len(manifest['triggerConceptIds'])}c | "
            f"{reg_entry['approxDownloadMb']:.2f} MB"
        )

    registry = {
        "schemaVersion": "1.0.0",
        "organs": registry_organs,
    }
    reg_path = OUT_DETAILED / "registry.json"
    reg_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {reg_path} with {len(registry_organs)} organs.")


if __name__ == "__main__":
    main()
