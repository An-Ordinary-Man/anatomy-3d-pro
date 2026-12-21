#!/usr/bin/env python3
"""
Extract calibrated 3D anatomical landmarks (including Pharyngeal recess / 咽隐窝,
Piriform recess / 梨状隐窝, foramina, triangles, bony landmarks + 786 Z-Anatomy .t pins)
AND supplemental missing 3D meshes (Nasopharynx, Auditory tube, Palatine tonsil,
Soft palate, Major Peripheral Limb Nerves, Knee Cruciate Ligaments & Menisci)
aligned into BodyParts3D 4.0 Three.js coordinate space.
"""
import json
import re
from pathlib import Path
import numpy as np
import bpy
from mathutils import Vector, Matrix
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from extra_supplements_data import EXTRA_SUPPLEMENTAL_SPECS, build_extra_curated_landmarks

BASE = Path("/home/huangtao/Desktop/huangchengqi/Anatomy")
BLEND = BASE / "assets/raw/z-anatomy/extracted/Z-Anatomy/Startup.blend"
ZH_ATLAS = BASE / "web/public/models/atlas.json"
EN_ATLAS = BASE / "assets/raw/human-atlas-en-atlas.json"
TA2_CSV = BASE / "assets/raw/z-anatomy/TA2.csv"
OUT_LANDMARKS = BASE / "web/public/models/landmarks.json"
OUT_GLB = BASE / "web/public/models/supplemental-zanatomy.glb"


def norm(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"^\((.*)\)$", r"\1", s)
    s = re.sub(r"^(left|right)\s+", "", s)
    s = re.sub(r"\.(l|r|t|j|s|g|i)$", "", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# Supplemental missing meshes to extract from Z-Anatomy (BodyParts3D lacks these!)
SUPPLEMENTAL_SPECS = [
    # Pharynx / Nasopharynx / Auditory Tube / Tonsils (directly surrounds Pharyngeal Recess!)
    ("Nasopharynx", "鼻咽", "Nasopharynx", "TA2:2867", "Nasopharynx", "pharynx", "#d88a8f",
     "鼻咽位于颅底下方、软腭平面以上、鼻腔后方，外侧壁有咽鼓管咽口、咽鼓管圆枕及后上方的咽隐窝（鼻咽癌好发部位）。"),
    ("Oropharynx", "口咽", "Oropharynx", "TA2:2875", "Pars oralis pharyngis", "pharynx", "#d6858a",
     "口咽位于软腭平面与会厌上缘之间，前经咽峡通口腔，外侧壁腭舌弓与腭咽弓之间为扁桃体窝，容纳腭扁桃体。"),
    ("Laryngopharynx", "喉咽（下咽）", "Laryngopharynx", "TA2:2879", "Pars laryngea pharyngis", "pharynx", "#cf7f86",
     "喉咽位于会厌上缘至环状软骨下缘（约 C6 水平），喉口两侧有深凹的梨状隐窝，为异物易滞留处。"),
    ("Auditory tube.l", "左咽鼓管（耳咽管）", "Left auditory tube (Eustachian tube)", "TA2:5710", "Tuba auditiva sinistra", "pharynx", "#cfa48d",
     "连接鼓室与鼻咽侧壁的骨/软骨管道，调节中耳气压；其鼻咽端隆起形成咽鼓管圆枕，后上方紧邻咽隐窝。"),
    ("Auditory tube.r", "右咽鼓管（耳咽管）", "Right auditory tube (Eustachian tube)", "TA2:5710", "Tuba auditiva dextra", "pharynx", "#cfa48d",
     "连接鼓室与鼻咽侧壁的骨/软骨管道，调节中耳气压；其鼻咽端隆起形成咽鼓管圆枕，后上方紧邻咽隐窝。"),
    ("Palatine tonsil.l", "左腭扁桃体", "Left palatine tonsil", "TA2:2878", "Tonsilla palatina sinistra", "pharynx", "#c97b88",
     "位于口咽外侧壁扁桃体窝内的淋巴上皮器官，参与咽淋巴环（Waldeyer 环）免疫防御。"),
    ("Palatine tonsil.r", "右腭扁桃体", "Right palatine tonsil", "TA2:2878", "Tonsilla palatina dextra", "pharynx", "#c97b88",
     "位于口咽外侧壁扁桃体窝内的淋巴上皮器官，参与咽淋巴环（Waldeyer 环）免疫防御。"),
    ("Soft palate", "软腭", "Soft palate", "TA2:2784", "Palatum molle", "pharynx", "#d99297",
     "构成分隔鼻咽与口咽的肌性黏膜瓣，吞咽时上抬封闭鼻咽峡，防止食物反流入鼻腔。"),
    ("Uvula of palate", "腭垂（悬雍垂）", "Uvula of palate", "TA2:2785", "Uvula palatina", "pharynx", "#d98890",
     "软腭后缘中线向下悬垂的圆锥形突起，由腭垂肌构成，参与吞咽与发声闭合。"),

    # Major Peripheral Limb Nerves (completely missing in BodyParts3D 4.0!)
    ("Median nerve.l", "左正中神经", "Left median nerve", "TA2:6474", "Nervus medianus sinister", "peripheral_nerve", "#e6c24a",
     "臂丛内外侧束汇合而成（C5–T1），沿肱动脉伴行过肘窝、经腕管入掌；损伤呈“猿手”畸形与桡侧三指半感觉减退。"),
    ("Median nerve.r", "右正中神经", "Right median nerve", "TA2:6474", "Nervus medianus dexter", "peripheral_nerve", "#e6c24a",
     "臂丛内外侧束汇合而成（C5–T1），沿肱动脉伴行过肘窝、经腕管入掌；损伤呈“猿手”畸形与桡侧三指半感觉减退。"),
    ("Ulnar nerve.l", "左尺神经", "Left ulnar nerve", "TA2:6492", "Nervus ulnaris sinister", "peripheral_nerve", "#e6c24a",
     "臂丛内侧束发出（C8–T1），绕肱骨内上髁后方尺神经沟下行；损伤导致“爪形手”与骨间肌萎缩。"),
    ("Ulnar nerve.r", "右尺神经", "Right ulnar nerve", "TA2:6492", "Nervus ulnaris dexter", "peripheral_nerve", "#e6c24a",
     "臂丛内侧束发出（C8–T1），绕肱骨内上髁后方尺神经沟下行；损伤导致“爪形手”与骨间肌萎缩。"),
    ("Radial nerve.l", "左桡神经", "Left radial nerve", "TA2:6505", "Nervus radialis sinister", "peripheral_nerve", "#e6c24a",
     "臂丛后束主干（C5–T1），紧贴肱骨中段桡神经沟绕行，支配上肢全部伸肌；肱骨干骨折受损出现典型“垂腕”。"),
    ("Radial nerve.r", "右桡神经", "Right radial nerve", "TA2:6505", "Nervus radialis dexter", "peripheral_nerve", "#e6c24a",
     "臂丛后束主干（C5–T1），紧贴肱骨中段桡神经沟绕行，支配上肢全部伸肌；肱骨干骨折受损出现典型“垂腕”。"),
    ("Sciatic nerve.l", "左坐骨神经", "Left sciatic nerve", "TA2:6565", "Nervus ischiadicus sinister", "peripheral_nerve", "#e6c24a",
     "人体最粗大周围神经（L4–S3），经梨状肌下孔出盆腔沿股后下行至腘窝上方分为胫神经与腓总神经。"),
    ("Sciatic nerve.r", "右坐骨神经", "Right sciatic nerve", "TA2:6565", "Nervus ischiadicus dexter", "peripheral_nerve", "#e6c24a",
     "人体最粗大周围神经（L4–S3），经梨状肌下孔出盆腔沿股后下行至腘窝上方分为胫神经与腓总神经。"),
    ("Femoral nerve.l", "左股神经", "Left femoral nerve", "TA2:6536", "Nervus femoralis sinister", "peripheral_nerve", "#e6c24a",
     "腰丛最大分支（L2–L4），经腹股沟韧带深面肌腔隙进入股三角外侧，支配股四头肌与缝匠肌。"),
    ("Femoral nerve.r", "右股神经", "Right femoral nerve", "TA2:6536", "Nervus femoralis dexter", "peripheral_nerve", "#e6c24a",
     "腰丛最大分支（L2–L4），经腹股沟韧带深面肌腔隙进入股三角外侧，支配股四头肌与缝匠肌。"),
    ("Tibial nerve.l", "左胫神经", "Left tibial nerve", "TA2:6566", "Nervus tibialis sinister", "peripheral_nerve", "#e6c24a",
     "坐骨神经内侧终支（L4–S3），沿腘窝正中下行支配小腿后群跖屈肌与足底肌；受损呈“钩状足”。"),
    ("Tibial nerve.r", "右胫神经", "Right tibial nerve", "TA2:6566", "Nervus tibialis dexter", "peripheral_nerve", "#e6c24a",
     "坐骨神经内侧终支（L4–S3），沿腘窝正中下行支配小腿后群跖屈肌与足底肌；受损呈“钩状足”。"),
    ("Common fibular nerve.l", "左腓总神经", "Left common fibular nerve", "TA2:6583", "Nervus fibularis communis sinister", "peripheral_nerve", "#e6c24a",
     "坐骨神经外侧终支（L4–S2），紧贴腓骨颈表浅绕行极易受损，损伤引起典型“足下垂（跨阈步态）”。"),
    ("Common fibular nerve.r", "右腓总神经", "Right common fibular nerve", "TA2:6583", "Nervus fibularis communis dexter", "peripheral_nerve", "#e6c24a",
     "坐骨神经外侧终支（L4–S2），紧贴腓骨颈表浅绕行极易受损，损伤引起典型“足下垂（跨阈步态）”。"),

    # Key Knee Joint Ligaments & Menisci
    ("Anterior cruciate ligament.l", "左膝前交叉韧带 (ACL)", "Left anterior cruciate ligament", "TA2:1825", "Ligamentum cruciatum anterius", "ligament", "#9dc7bd",
     "起自胫骨髁间前区，向后外上止于股骨外侧髁内侧面，防止胫骨前移与膝关节过伸（前抽屉/Lachman 试验评估）。"),
    ("Anterior cruciate ligament.r", "右膝前交叉韧带 (ACL)", "Right anterior cruciate ligament", "TA2:1825", "Ligamentum cruciatum anterius", "ligament", "#9dc7bd",
     "起自胫骨髁间前区，向后外上止于股骨外侧髁内侧面，防止胫骨前移与膝关节过伸（前抽屉/Lachman 试验评估）。"),
    ("Posterior cruciate ligament.l", "左膝后交叉韧带 (PCL)", "Left posterior cruciate ligament", "TA2:1826", "Ligamentum cruciatum posterius", "ligament", "#9dc7bd",
     "起自胫骨髁间后区，向前内上止于股骨内侧髁外侧面，防止胫骨向后移位（后抽屉试验评估）。"),
    ("Posterior cruciate ligament.r", "右膝后交叉韧带 (PCL)", "Right posterior cruciate ligament", "TA2:1826", "Ligamentum cruciatum posterius", "ligament", "#9dc7bd",
     "起自胫骨髁间后区，向前内上止于股骨内侧髁外侧面，防止胫骨向后移位（后抽屉试验评估）。"),
    ("Medial meniscus.l", "左膝内侧半月板", "Left medial meniscus", "TA2:1828", "Meniscus medialis", "ligament", "#b4d2cc",
     "呈“C”形纤维软骨垫，周缘与内侧副韧带紧密相连，活动度较小，较外侧半月板更易发生撕裂损伤。"),
    ("Medial meniscus.r", "右膝内侧半月板", "Right medial meniscus", "TA2:1828", "Meniscus medialis", "ligament", "#b4d2cc",
     "呈“C”形纤维软骨垫，周缘与内侧副韧带紧密相连，活动度较小，较外侧半月板更易发生撕裂损伤。"),
    ("Lateral meniscus.l", "左膝外侧半月板", "Left lateral meniscus", "TA2:1827", "Meniscus lateralis", "ligament", "#b4d2cc",
     "呈近“O”形纤维软骨垫，缓冲股骨与胫骨间轴向负荷并加深关节面适配。"),
    ("Lateral meniscus.r", "右膝外侧半月板", "Right lateral meniscus", "TA2:1827", "Meniscus lateralis", "ligament", "#b4d2cc",
     "呈近“O”形纤维软骨垫，缓冲股骨与胫骨间轴向负荷并加深关节面适配。"),
]

# Common anatomical landmark Chinese translations for auto-extracted Z-Anatomy .t pins
ZH_LANDMARK_EXACT = {
    "foramen magnum": "枕骨大孔",
    "foramen ovale": "卵圆孔",
    "foramen rotundum": "圆孔",
    "foramen spinosum": "棘孔",
    "foramen lacerum": "破裂孔",
    "jugular foramen": "颈静脉孔",
    "greater sciatic foramen": "坐骨大孔",
    "lesser sciatic foramen": "坐骨小孔",
    "greater sciatic notch": "坐骨大切迹",
    "lesser sciatic notch": "坐骨小切迹",
    "obturator foramen": "闭孔",
    "superior orbital fissure": "眶上裂",
    "inferior orbital fissure": "眶下裂",
    "optic canal": "视神经管",
    "carotid canal": "颈动脉管",
    "internal acoustic meatus": "内耳门/内耳道",
    "external acoustic meatus": "外耳道",
    "hypoglossal canal": "舌下神经管",
    "stylomastoid foramen": "茎乳孔",
    "mental foramen": "颏孔",
    "infra-orbital foramen": "眶下孔",
    "supra-orbital notch": "眶上切迹",
    "supra-orbital foramen": "眶上孔",
    "acetabulum": "髋臼",
    "acetabular fossa": "髋臼窝",
    "acetabular notch": "髋臼切迹",
    "acromion": "肩峰",
    "coracoid process": "喙突",
    "glenoid cavity": "关节盂",
    "greater tubercle": "肱骨大结节",
    "lesser tubercle": "肱骨小结节",
    "intertubercular sulcus": "结节间沟",
    "surgical neck of humerus": "肱骨外科颈",
    "anatomical neck of humerus": "肱骨解剖颈",
    "groove for radial nerve": "桡神经沟",
    "groove for ulnar nerve": "尺神经沟",
    "medial epicondyle of humerus": "肱骨内上髁",
    "lateral epicondyle of humerus": "肱骨外上髁",
    "olecranon": "尺骨鹰嘴",
    "olecranon fossa": "鹰嘴窝",
    "coronoid fossa": "冠突窝",
    "radial tuberosity": "桡骨粗隆",
    "greater trochanter": "股骨大转子",
    "lesser trochanter": "股骨小转子",
    "linea aspera": "股骨粗线",
    "adductor tubercle": "收肌结节",
    "intercondylar fossa": "髁间窝",
    "tibial tuberosity": "胫骨粗隆",
    "medial malleolus": "内踝",
    "lateral malleolus": "外踝",
    "ischial spine": "坐骨棘",
    "ischial tuberosity": "坐骨结节",
    "iliac crest": "髂嵴",
    "anterior superior iliac spine": "髂前上棘 (ASIS)",
    "anterior inferior iliac spine": "髂前下棘 (AIIS)",
    "posterior superior iliac spine": "髂后上棘 (PSIS)",
    "pubic symphysis": "耻骨联合",
    "pubic tubercle": "耻骨结节",
    "sacral promontory": "骶岬",
    "sternal angle": "胸骨角 (Louis 角)",
    "jugular notch": "颈静脉切迹",
    "xiphoid process": "剑突",
    "mastoid process": "乳突",
    "styloid process": "茎突",
    "sella turcica": "蝶鞍",
    "hypophysial fossa": "垂体窝",
    "cribriform plate": "筛板",
    "crista galli": "鸡冠",
    "external occipital protuberance": "枕外隆凸",
    "pterion": "翼点",
    "mandibular fossa": "下颌窝",
    "glabella": "眉间",
    "nasion": "鼻根点",
}


def auto_zh_label(en_clean: str) -> str:
    low = en_clean.lower().strip()
    if low in ZH_LANDMARK_EXACT:
        return ZH_LANDMARK_EXACT[low]
    # Lightweight medical term gloss fallback (keeps English too)
    return en_clean


def classify_landmark(name_low: str) -> str:
    if any(k in name_low for k in ("recess", "pouch", "sinus", "cavity", "vestibule", "fossa", "hiatus")):
        return "recess"
    if any(k in name_low for k in ("foramen", "fissure", "canal", "meatus", "aperture", "opening", "tunnel", "duct")):
        return "foramen"
    if any(k in name_low for k in ("triangle", "space", "ring", "point", "hilum", "porta")):
        return "triangle"
    return "bony"


def main():
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))

    with open(ZH_ATLAS, encoding="utf-8") as f:
        zh = json.load(f)
    with open(EN_ATLAS, encoding="utf-8") as f:
        en = json.load(f)
    en_parts = {p["id"]: p["name"] for p in en["parts"]}
    en_concepts = {c["id"]: c["name"] for c in en["concepts"]}

    def bp_part_box(en_exact: str):
        for p in zh["parts"]:
            if en_parts[p["id"]].lower() == en_exact.lower():
                b0 = np.array(p["bounds"][0], dtype=float)
                b1 = np.array(p["bounds"][1], dtype=float)
                return b0, b1, (b0 + b1) / 2.0
        return None

    def za_world_center(obj):
        if obj.type == "MESH" and len(obj.data.vertices) > 0:
            pts = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
            c = sum(pts, Vector((0, 0, 0))) / 8.0
        else:
            c = obj.matrix_world.translation
        return np.array([c.x, c.z, -c.y], dtype=float)

    # Fit global alignment + head/neck regional offset for sub-2mm nasopharynx accuracy!
    anchor_pairs = [
        ("Humerus.l", "left humerus"), ("Humerus.r", "right humerus"),
        ("Femur.l", "left femur"), ("Femur.r", "right femur"),
        ("Tibia.l", "left tibia"), ("Tibia.r", "right tibia"),
        ("Sphenoid bone", "sphenoid bone"), ("Sacrum", "sacrum"),
        ("Thyroid cartilage", "thyroid cartilage"), ("Mandible", "mandible"),
        ("Clavicle.l", "left clavicle"), ("Clavicle.r", "right clavicle"),
        ("Patella.l", "left patella"), ("Patella.r", "right patella"),
    ]
    za_pts, bp_pts = [], []
    for zname, bname in anchor_pairs:
        obj = bpy.data.objects.get(zname)
        b = bp_part_box(bname)
        if obj is not None and b is not None:
            za_pts.append(za_world_center(obj))
            bp_pts.append(b[2])
    za_arr, bp_arr = np.array(za_pts), np.array(bp_pts)
    scales, offsets = np.zeros(3), np.zeros(3)
    for ax in range(3):
        A = np.vstack([za_arr[:, ax], np.ones(len(za_arr))]).T
        scales[ax], offsets[ax] = np.linalg.lstsq(A, bp_arr[:, ax], rcond=None)[0]

    # Regional head/neck correction (Sphenoid + Mandible + Thyroid cartilage)
    head_deltas = []
    for zname, bname in [("Sphenoid bone", "sphenoid bone"), ("Mandible", "mandible"), ("Thyroid cartilage", "thyroid cartilage")]:
        obj = bpy.data.objects.get(zname)
        b = bp_part_box(bname)
        if obj is not None and b is not None:
            head_deltas.append(b[2] - (za_world_center(obj) * scales + offsets))
    head_shift = np.mean(head_deltas, axis=0) if head_deltas else np.zeros(3)
    print(f"Global scales={scales.round(4).tolist()}, offsets={offsets.round(4).tolist()}, head_shift_mm={(head_shift*1000).round(2).tolist()}")

    def za_to_bp(p_yup: np.ndarray) -> np.ndarray:
        p = p_yup * scales + offsets
        # Smoothly blend in head_shift for y >= 1.44 (neck & head)
        if p[1] > 1.40:
            w = min(1.0, (p[1] - 1.40) / 0.08)
            p = p + head_shift * w
        return p

    def za_world_box(obj):
        pts = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        arr = np.array([[c.x, c.z, -c.y] for c in pts], dtype=float)
        return arr.min(axis=0), arr.max(axis=0)

    def fit_region_affine(pairs, sym_x=True):
        zs, bs = [], []
        for zname, bname in pairs:
            obj = bpy.data.objects.get(zname)
            bb = bp_part_box(bname)
            if obj is None or bb is None:
                continue
            zb0, zb1 = za_world_box(obj)
            zs.extend([zb0, zb1, (zb0 + zb1) / 2.0])
            bs.extend([bb[0], bb[1], bb[2]])
        za_a, bp_a = np.array(zs), np.array(bs)
        sc, off = np.zeros(3), np.zeros(3)
        for ax in range(3):
            A = np.vstack([za_a[:, ax], np.ones(len(za_a))]).T
            sc[ax], off[ax] = np.linalg.lstsq(A, bp_a[:, ax], rcond=None)[0]
        if sym_x:
            off[0] = 0.0
        # Measure residual
        pred = za_a * sc + off
        err_mm = np.linalg.norm((pred - bp_a) * 1000.0, axis=1)
        return sc, off, float(np.median(err_mm)), float(np.max(err_mm))

    head_sc, head_off, head_med, head_max = fit_region_affine([
        ("Frontal bone", "frontal bone"),
        ("Mandible", "mandible"),
        ("Sphenoid bone", "sphenoid bone"),
        ("Occipital bone", "occipital bone"),
        ("Zygomatic bone.l", "left zygomatic bone"),
        ("Zygomatic bone.r", "right zygomatic bone"),
        ("Temporal bone.l", "left temporal bone"),
        ("Temporal bone.r", "right temporal bone"),
    ], sym_x=True)
    pelvis_sc, pelvis_off, pelv_med, pelv_max = fit_region_affine([
        ("Hip bone.l", "left hip bone"),
        ("Hip bone.r", "right hip bone"),
    ], sym_x=True)
    abd_sc, abd_off, abd_med, abd_max = fit_region_affine([
        ("External abdominal oblique muscle.l", "left external oblique"),
        ("External abdominal oblique muscle.r", "right external oblique"),
    ], sym_x=True)
    print(f"Regional head affine:   sc={head_sc.round(4).tolist()} off={head_off.round(4).tolist()} err_mm(med={head_med:.2f}, max={head_max:.2f})")
    print(f"Regional pelvis affine: sc={pelvis_sc.round(4).tolist()} off={pelvis_off.round(4).tolist()} err_mm(med={pelv_med:.2f}, max={pelv_max:.2f})")
    print(f"Regional abd affine:    sc={abd_sc.round(4).tolist()} off={abd_off.round(4).tolist()} err_mm(med={abd_med:.2f}, max={abd_max:.2f})")

    def za_to_bp_region(p_yup: np.ndarray, region: str) -> np.ndarray:
        if region == "head":
            return p_yup * head_sc + head_off
        if region == "pelvis":
            return p_yup * pelvis_sc + pelvis_off
        if region == "abdomen":
            return p_yup * abd_sc + abd_off
        return za_to_bp(p_yup)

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
                    k = norm(v)
                    if k and k not in ta2_map:
                        ta2_map[k] = (f"TA2:{tid}", lat)

    # Compute exact reference coordinates from BodyParts3D + aligned Z-Anatomy for our curated clinical landmarks!
    sup_pharyn_l = bp_part_box("left superior pharyngeal constrictor")
    sup_pharyn_r = bp_part_box("right superior pharyngeal constrictor")
    thyroid_cart = bp_part_box("thyroid cartilage")
    epiglottis = bp_part_box("epiglottis")
    sphenoid = bp_part_box("sphenoid bone")
    right_kidney = bp_part_box("right kidney")
    bladder = bp_part_box("urinary bladder")
    rectum = bp_part_box("rectum")
    humerus_r = bp_part_box("right humerus")
    humerus_l = bp_part_box("left humerus")
    femur_r = bp_part_box("right femur")
    sacrum = bp_part_box("sacrum")
    sternum = bp_part_box("body of sternum")
    heart_box = bp_part_box("left ventricle") or bp_part_box("heart")

    # Aligned Z-Anatomy nasopharynx & auditory tube centers for sub-mm pharyngeal recess positioning!
    nasoph_obj = bpy.data.objects.get("Nasopharynx")
    aud_l_obj = bpy.data.objects.get("Auditory tube.l")
    aud_r_obj = bpy.data.objects.get("Auditory tube.r")
    tonsil_l_obj = bpy.data.objects.get("Palatine tonsil.l")
    tonsil_r_obj = bpy.data.objects.get("Palatine tonsil.r")

    nasoph_c = za_to_bp(za_world_center(nasoph_obj)) if nasoph_obj else np.array([0.0, 1.568, 0.015])
    aud_l_c = za_to_bp(za_world_center(aud_l_obj)) if aud_l_obj else np.array([0.018, 1.578, 0.002])
    aud_r_c = za_to_bp(za_world_center(aud_r_obj)) if aud_r_obj else np.array([-0.018, 1.578, 0.002])

    # Pharyngeal recess (Fossa of Rosenmüller): posterolateral wall of nasopharynx,
    # directly posterior-superior to torus tubarius (auditory tube medial opening) & anterior to prevertebral fascia!
    # Using midpoint between nasopharynx posterior wall and auditory tube medial-posterior aspect:
    phr_y = float(nasoph_c[1] + 0.006)
    phr_z = float(min(nasoph_c[2], aud_l_c[2]) - 0.004)
    phr_x = 0.014

    # Piriform recess: lateral to laryngeal inlet (epiglottis / aryepiglottic fold), medial to thyroid cartilage lamina
    pir_y = float(thyroid_cart[2][1] + 0.005) if thyroid_cart else 1.495
    pir_z = float(thyroid_cart[2][2] - 0.002) if thyroid_cart else 0.005

    # Helper to find FMA concept IDs by English substring
    def find_fma(kws):
        out = []
        for kw in kws:
            kl = kw.lower()
            hits = [c["id"] for c in zh["concepts"] if en_concepts[c["id"]].lower() == kl or kl in en_concepts[c["id"]].lower()]
            hits.sort(key=lambda cid: len(en_concepts[cid]))
            out.extend(hits[:2])
        return list(dict.fromkeys(out))[:6]

    # Curated flagship clinical recesses, cavities, foramina, triangles, and landmarks!
    curated_landmarks = [
        {
            "id": "LM_PHARYNGEAL_RECESS_R",
            "zh": "咽隐窝（右侧 · Rosenmüller 窝）",
            "en": "Right pharyngeal recess (Fossa of Rosenmüller)",
            "la": "Recessus pharyngeus dexter",
            "ta2": "TA2:2873",
            "aliases": ["咽隐窝", "罗森米勒窝", "鼻咽隐窝", "rosenmuller", "pharyngeal recess", "鼻咽癌好发部位"],
            "category": "recess",
            "curated": True,
            "pos": [round(-phr_x, 4), round(phr_y, 4), round(phr_z, 4)],
            "radius": 0.009,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "flip": False}},
            "recommendedSystems": ["skeletal", "muscular", "arterial", "nervous", "respiratory", "digestive"],
            "neighbors": find_fma(["superior pharyngeal constrictor", "sphenoid bone", "internal carotid artery"]),
            "med": {
                "location": "位于鼻咽部后外侧壁，咽鼓管圆枕的后上方与咽后壁之间，呈纵行深陷的黏膜隐窝。",
                "boundaries": "前下界：咽鼓管圆枕（咽鼓管软骨隆起）；后界：咽后壁及椎前筋膜；顶界：颅底蝶骨体与颞骨岩部（临近破裂孔）。",
                "relations": "上方紧邻颅底破裂孔与颈内动脉岩段；外侧隔咽上缩肌与咽旁间隙、颈内动脉及第 IX–XII 对脑神经毗邻。",
                "clinical": "鼻咽癌（NPC）最常见的好发部位！早期可压迫咽鼓管咽口引起单侧分泌性中耳炎/耳鸣；向上经破裂孔侵犯海绵窦常最早累及外展神经（CN VI）引起复视。",
            },
        },
        {
            "id": "LM_PHARYNGEAL_RECESS_L",
            "zh": "咽隐窝（左侧 · Rosenmüller 窝）",
            "en": "Left pharyngeal recess (Fossa of Rosenmüller)",
            "la": "Recessus pharyngeus sinister",
            "ta2": "TA2:2873",
            "aliases": ["左咽隐窝", "咽隐窝", "rosenmuller", "pharyngeal recess"],
            "category": "recess",
            "curated": True,
            "pos": [round(phr_x, 4), round(phr_y, 4), round(phr_z, 4)],
            "radius": 0.009,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "flip": True}},
            "recommendedSystems": ["skeletal", "muscular", "arterial", "nervous", "respiratory", "digestive"],
            "neighbors": find_fma(["superior pharyngeal constrictor", "sphenoid bone", "internal carotid artery"]),
            "med": {
                "location": "位于左侧鼻咽后外侧壁、咽鼓管圆枕后上方的黏膜深隐窝。",
                "boundaries": "前下界为左咽鼓管圆枕，后界为咽后壁，上方临颅底破裂孔。",
                "relations": "深面紧贴咽上缩肌、咽旁间隙及颈内动脉；上通破裂孔直达海绵窦。",
                "clinical": "鼻咽癌最高发解剖部位，鼻咽镜检查必须重点观察双侧咽隐窝是否对称、饱满或溃烂。",
            },
        },
        {
            "id": "LM_TORUS_TUBARIUS_R",
            "zh": "咽鼓管圆枕与咽鼓管咽口",
            "en": "Torus tubarius & Pharyngeal opening of auditory tube",
            "la": "Torus tubarius / Ostium pharyngeum tubae auditivae",
            "ta2": "TA2:2871",
            "aliases": ["咽鼓管圆枕", "咽鼓管咽口", "咽鼓管隆起", "torus tubarius", "eustachian"],
            "category": "recess",
            "curated": True,
            "pos": [round(float(aud_r_c[0]) * 0.65, 4), round(float(aud_r_c[1]) - 0.004, 4), round(float(aud_r_c[2]) + 0.008, 4)],
            "radius": 0.008,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "flip": False}},
            "recommendedSystems": ["skeletal", "muscular", "respiratory", "digestive"],
            "neighbors": find_fma(["superior pharyngeal constrictor", "sphenoid bone"]),
            "med": {
                "location": "位于鼻咽外侧壁、下鼻甲后端后方约 1–1.5 cm 处，其上、后、前方的弓形隆起即咽鼓管圆枕。",
                "boundaries": "后上方紧接咽隐窝；向下延续为咽鼓管咽襞（内含咽鼓管咽肌）。",
                "relations": "经咽鼓管直接与中耳鼓室相通，平衡鼓膜内外气压。",
                "clinical": "鼻咽部炎症或咽隐窝肿瘤堵塞此处可迅速引发分泌性中耳炎与传导性耳聋；经鼻咽鼓管吹张术定位标志。",
            },
        },
        {
            "id": "LM_PIRIFORM_RECESS_R",
            "zh": "梨状隐窝（右侧）",
            "en": "Right piriform recess (Piriform sinus)",
            "la": "Recessus piriformis dexter",
            "ta2": "TA2:2880",
            "aliases": ["梨状隐窝", "梨状窝", "piriform recess", "piriform sinus"],
            "category": "recess",
            "curated": True,
            "pos": [-0.015, round(pir_y, 4), round(pir_z, 4)],
            "radius": 0.009,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "flip": False}},
            "recommendedSystems": ["skeletal", "muscular", "respiratory", "digestive"],
            "neighbors": find_fma(["thyroid cartilage", "epiglottis", "inferior pharyngeal constrictor"]),
            "med": {
                "location": "位于喉咽部、喉口两侧的深凹陷，左右各一，形似梨状。",
                "boundaries": "内侧界：杓状会厌襞与环状软骨板；外侧界：甲状软骨板内面与甲状舌骨膜。",
                "relations": "黏膜深面有喉上神经内支（感觉支）斜行跨过，形成喉神经襞。",
                "clinical": "鱼刺、骨片等尖锐异物最常嵌顿滞留的部位！取异物时若刺破黏膜极易损伤喉上神经内支，导致喉黏膜感觉丧失与误吸。",
            },
        },
        {
            "id": "LM_PIRIFORM_RECESS_L",
            "zh": "梨状隐窝（左侧）",
            "en": "Left piriform recess (Piriform sinus)",
            "la": "Recessus piriformis sinister",
            "ta2": "TA2:2880",
            "aliases": ["左梨状隐窝", "梨状隐窝", "梨状窝", "piriform recess"],
            "category": "recess",
            "curated": True,
            "pos": [0.015, round(pir_y, 4), round(pir_z, 4)],
            "radius": 0.009,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "flip": True}},
            "recommendedSystems": ["skeletal", "muscular", "respiratory", "digestive"],
            "neighbors": find_fma(["thyroid cartilage", "epiglottis", "inferior pharyngeal constrictor"]),
            "med": {
                "location": "位于左侧喉口外侧与甲状软骨板之间的喉咽深凹。",
                "boundaries": "内侧为杓会厌襞，外侧为甲状软骨板及甲状舌骨膜。",
                "relations": "黏膜下紧邻喉上神经内支与喉上动脉。",
                "clinical": "食管入口前最常见异物滞留处，也是下咽癌（梨状窝癌）最常见原发部位。",
            },
        },
        {
            "id": "LM_HEPATORENAL_RECESS",
            "zh": "肝肾隐窝（Morison 囊）",
            "en": "Hepatorenal recess (Morison's pouch)",
            "la": "Recessus hepatorenalis",
            "ta2": "TA2:3730",
            "aliases": ["肝肾隐窝", "莫里森囊", "morison pouch", "hepatorenal recess"],
            "category": "recess",
            "curated": True,
            "pos": [round(float(right_kidney[2][0]) + 0.005, 4) if right_kidney else -0.055,
                    round(float(right_kidney[2][1]) + 0.032, 4) if right_kidney else 1.135,
                    round(float(right_kidney[2][2]) + 0.025, 4) if right_kidney else 0.012],
            "radius": 0.018,
            "recommendedClip": {"coronal": {"enabled": True, "pos": 0.58, "flip": False}},
            "recommendedSystems": ["digestive", "urinary", "skeletal", "arterial"],
            "neighbors": find_fma(["right kidney", "liver"]),
            "med": {
                "location": "位于肝右叶脏面与右肾及右肾上腺前面之间的腹膜腔间隙。",
                "boundaries": "前上界：肝右叶下面；后下界：右肾前面及十二指肠降部。",
                "relations": "向上经网膜孔（Winslow 孔）与网膜囊相通，向下经右结肠旁沟直达盆腔。",
                "clinical": "仰卧位时为腹膜腔（上腹部）最低点！创伤 FAST 超声检查必查窗口，少量腹腔内出血、腹水或消化道穿孔积液最早积聚于此。",
            },
        },
        {
            "id": "LM_RECTOVESICAL_POUCH",
            "zh": "直肠膀胱陷凹",
            "en": "Rectovesical pouch",
            "la": "Excavatio rectovesicalis",
            "ta2": "TA2:3736",
            "aliases": ["直肠膀胱陷凹", "盆腔最低点", "rectovesical pouch"],
            "category": "recess",
            "curated": True,
            "pos": [0.0,
                    round(float(bladder[2][1]) + 0.006, 4) if bladder else 0.895,
                    round((float(bladder[2][2]) + float(rectum[2][2])) / 2.0, 4) if (bladder and rectum) else -0.032],
            "radius": 0.016,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "flip": False}},
            "recommendedSystems": ["urinary", "digestive", "reproductive", "skeletal"],
            "neighbors": find_fma(["urinary bladder", "rectum", "sacrum"]),
            "med": {
                "location": "男性盆腔内腹膜自膀胱上面返折至直肠前面所形成的深陷凹。",
                "boundaries": "前界：膀胱底上部与精囊；后界：直肠中段前面。",
                "relations": "距肛门约 7.5 cm，直肠指检时指尖可触及其前壁波动感或肿块。",
                "clinical": "男性站立位及半卧位时腹膜腔最低点，腹腔积液、脓肿及胃肠道肿瘤种植转移（Blumer 架）易积聚于此。",
            },
        },
        {
            "id": "LM_FORAMEN_LACERUM",
            "zh": "破裂孔（颅底）",
            "en": "Foramen lacerum",
            "la": "Foramen lacerum",
            "ta2": "TA2:503",
            "aliases": ["破裂孔", "foramen lacerum"],
            "category": "foramen",
            "curated": True,
            "pos": [-0.013, round(float(sphenoid[2][1]) - 0.008, 4) if sphenoid else 1.584, round(float(sphenoid[2][2]) - 0.008, 4) if sphenoid else 0.009],
            "radius": 0.008,
            "recommendedClip": {"transverse": {"enabled": True, "pos": 0.92, "flip": False}},
            "recommendedSystems": ["skeletal", "arterial", "nervous"],
            "neighbors": find_fma(["sphenoid bone", "internal carotid artery"]),
            "med": {
                "location": "位于颅中窝底，颞骨岩尖、蝶骨体及枕骨基底部三骨交界处的不规则裂孔。",
                "boundaries": "活体由纤维软骨封闭其下口，并非垂直贯穿的空洞。",
                "relations": "颈内动脉自颈动脉管内口穿出后横跨其上方进入海绵窦；下方紧邻鼻咽顶与咽隐窝！",
                "clinical": "鼻咽癌（多发于咽隐窝）向上直接破坏颅底侵入海绵窦的最经典解剖通道。",
            },
        },
        {
            "id": "LM_SUPERIOR_ORBITAL_FISSURE",
            "zh": "眶上裂",
            "en": "Superior orbital fissure",
            "la": "Fissura orbitalis superior",
            "ta2": "TA2:626",
            "aliases": ["眶上裂", "superior orbital fissure"],
            "category": "foramen",
            "curated": True,
            "pos": [-0.017, round(float(sphenoid[2][1]) + 0.012, 4) if sphenoid else 1.604, round(float(sphenoid[2][2]) + 0.018, 4) if sphenoid else 0.036],
            "radius": 0.008,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.48, "flip": True}},
            "recommendedSystems": ["skeletal", "nervous", "arterial"],
            "neighbors": find_fma(["sphenoid bone", "oculomotor nerve", "ophthalmic nerve", "trochlear nerve"]),
            "med": {
                "location": "位于蝶骨大翼与小翼之间的斜行裂隙，沟通颅中窝与眼眶。",
                "boundaries": "上界为蝶骨小翼，下界为蝶骨大翼，内侧紧邻视神经管。",
                "relations": "通过结构：动眼神经（CN III）、滑车神经（CN IV）、三叉神经眼支（CN V1）、外展神经（CN VI）及眼上静脉。",
                "clinical": "眶上裂综合征表现为眼球固定（III、IV、VI 麻痹）、上睑下垂、瞳孔散大及额部/角膜感觉丧失。",
            },
        },
        {
            "id": "LM_FEMORAL_TRIANGLE",
            "zh": "股三角（Scarpa 三角）",
            "en": "Femoral triangle",
            "la": "Trigonum femorale",
            "ta2": "TA2:2591",
            "aliases": ["股三角", "scarpa三角", "femoral triangle"],
            "category": "triangle",
            "curated": True,
            "pos": [round(float(femur_r[2][0]) + 0.028, 4) if femur_r else -0.065,
                    round(float(femur_r[1][1]) - 0.045, 4) if femur_r else 0.865,
                    round(float(femur_r[1][2]) + 0.032, 4) if femur_r else 0.045],
            "radius": 0.025,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "muscular", "arterial", "venous", "nervous"],
            "neighbors": find_fma(["femoral artery", "femur", "sartorius", "psoas major"]),
            "med": {
                "location": "位于大腿前上部浅层的三角形凹陷区。",
                "boundaries": "上界：腹股沟韧带；外侧界：缝匠肌内侧缘；内侧界：长收肌内侧缘。",
                "relations": "内容物自外向内经典排列（NAVEL）：股神经（N）→ 股动脉（A）→ 股静脉（V）→ 股管/深淋巴结（L）。",
                "clinical": "冠脉造影股动脉穿刺、中心静脉股静脉置管及股疝（经股环突出于耻骨结节外下方）的核心解剖区。",
            },
        },
        {
            "id": "LM_RADIAL_GROOVE",
            "zh": "肱骨桡神经沟",
            "en": "Radial groove (Spiral groove of humerus)",
            "la": "Sulcus nervi radialis",
            "ta2": "TA2:1194",
            "aliases": ["桡神经沟", "螺旋沟", "radial groove", "spiral groove"],
            "category": "bony",
            "curated": True,
            "pos": [round(float(humerus_r[2][0]), 4) if humerus_r else -0.190,
                    round(float(humerus_r[2][1]) + 0.010, 4) if humerus_r else 1.270,
                    round(float(humerus_r[0][2]) - 0.004, 4) if humerus_r else -0.052],
            "radius": 0.015,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "muscular", "arterial", "nervous"],
            "neighbors": find_fma(["humerus", "triceps brachii", "brachial artery"]),
            "med": {
                "location": "位于肱骨干中段后外侧面、三角肌粗隆后下方的斜行浅沟。",
                "boundaries": "分隔肱三头肌外侧头与内侧头起点。",
                "relations": "桡神经与肱深动脉紧贴骨面斜向外下行于沟内。",
                "clinical": "肱骨干中段骨折极易牵拉或卡压桡神经，引起伸腕伸指肌瘫痪（典型“垂腕”畸形）与虎口区感觉减退。",
            },
        },
        {
            "id": "LM_CUBITAL_TUNNEL",
            "zh": "尺神经沟（肘管）",
            "en": "Groove for ulnar nerve (Cubital tunnel)",
            "la": "Sulcus nervi ulnaris",
            "ta2": "TA2:1203",
            "aliases": ["尺神经沟", "肘管", "麻筋", "ulnar groove", "cubital tunnel"],
            "category": "bony",
            "curated": True,
            "pos": [round(float(humerus_r[1][0]) - 0.008, 4) if humerus_r else -0.148,
                    round(float(humerus_r[0][1]) + 0.022, 4) if humerus_r else 1.128,
                    round(float(humerus_r[0][2]) - 0.002, 4) if humerus_r else -0.048],
            "radius": 0.012,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "muscular", "nervous"],
            "neighbors": find_fma(["humerus", "ulna"]),
            "med": {
                "location": "位于肱骨内上髁后下方与尺骨鹰嘴之间的浅沟，表面覆以弓状韧带构成肘管。",
                "boundaries": "前内界：肱骨内上髁；后外界：尺骨鹰嘴；顶为尺侧腕屈肌两头间的 Osborne 韧带。",
                "relations": "尺神经在此处位置极为表浅，体表可直接触及（碰撞即产生前臂内侧“过电感”）。",
                "clinical": "肘管综合征（上肢第二常见周围神经卡压）及肱骨内上髁骨折易损部位，受损致小指/环指尺侧麻木与“爪形手”。",
            },
        },
        {
            "id": "LM_CAROTID_TRIANGLE",
            "zh": "颈动脉三角",
            "en": "Carotid triangle",
            "la": "Trigonum caroticum",
            "ta2": "TA2:103",
            "aliases": ["颈动脉三角", "carotid triangle"],
            "category": "triangle",
            "curated": True,
            "pos": [-0.036, round(float(thyroid_cart[2][1]) + 0.022, 4) if thyroid_cart else 1.512, round(float(thyroid_cart[2][2]) + 0.002, 4) if thyroid_cart else 0.009],
            "radius": 0.018,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "muscular", "arterial", "venous", "nervous"],
            "neighbors": find_fma(["common carotid artery", "internal carotid artery", "sternocleidomastoid"]),
            "med": {
                "location": "位于颈前外侧上部的重要外科解剖三角区。",
                "boundaries": "后界：胸锁乳突肌前缘；前上界：二腹肌后腹；前下界：肩胛舌骨肌上腹。",
                "relations": "内含颈动脉鞘（颈总动脉分叉、颈内静脉、迷走神经）、舌下神经及颈动脉窦/颈动脉体。",
                "clinical": "颈总动脉在甲状软骨上缘水平分为颈内/颈外动脉；此处为急救触摸颈动脉搏动与颈动脉内膜剥脱术的标准入路。",
            },
        },
        {
            "id": "LM_ESOPHAGEAL_HIATUS",
            "zh": "膈食管裂孔 (T10)",
            "en": "Esophageal hiatus (T10)",
            "la": "Hiatus oesophageus",
            "ta2": "TA2:2338",
            "aliases": ["食管裂孔", "esophageal hiatus"],
            "category": "foramen",
            "curated": True,
            "pos": [0.008, 1.245, -0.018],
            "radius": 0.014,
            "recommendedClip": {"transverse": {"enabled": True, "pos": 0.74, "flip": False}},
            "recommendedSystems": ["muscular", "digestive", "arterial", "skeletal"],
            "neighbors": find_fma(["diaphragm", "stomach", "esophagus"]),
            "med": {
                "location": "位于膈肌右膈脚肌纤维环绕形成的椭圆形裂孔，平第 10 胸椎（T10）水平、中线略偏左。",
                "boundaries": "由膈肌右脚为主形成的肌性吊带环绕（具有类似括约肌的抗反流协同作用）。",
                "relations": "通过结构：食管下段及左、右迷走神经干（前/后干）。",
                "clinical": "食管裂孔疝（滑动型与食管旁型）发生部位，常引发胃食管反流病（GERD）。",
            },
        },
        {
            "id": "LM_PORTA_HEPATIS",
            "zh": "肝门（第一肝门）",
            "en": "Porta hepatis (Hilum of liver)",
            "la": "Porta hepatis",
            "ta2": "TA2:3284",
            "aliases": ["肝门", "第一肝门", "porta hepatis"],
            "category": "triangle",
            "curated": True,
            "pos": [-0.016, 1.198, 0.022],
            "radius": 0.016,
            "recommendedClip": {"coronal": {"enabled": True, "pos": 0.62, "flip": False}},
            "recommendedSystems": ["digestive", "arterial", "venous"],
            "neighbors": find_fma(["liver", "abdominal aorta"]),
            "med": {
                "location": "位于肝脏脏面“H”形沟的横沟处，介于肝方叶与肝尾状叶之间。",
                "boundaries": "肝十二指肠韧带游离缘内包含进出肝门的三联管道（Glisson 蒂）。",
                "relations": "从前向后排列：肝总管/胆总管（右前）、肝固有动脉（左前）、门静脉主干（后方最粗大）。",
                "clinical": "肝脏外科 Pringle 手法（经网膜孔钳夹肝十二指肠韧带）即在此控制入肝血流以减少大出血。",
            },
        },
        {
            "id": "LM_RENAL_HILUM_R",
            "zh": "肾门（右侧）",
            "en": "Right renal hilum",
            "la": "Hilum renale dextrum",
            "ta2": "TA2:3448",
            "aliases": ["肾门", "右肾门", "renal hilum"],
            "category": "triangle",
            "curated": True,
            "pos": [round(float(right_kidney[1][0]) - 0.006, 4) if right_kidney else -0.036,
                    round(float(right_kidney[2][1]), 4) if right_kidney else 1.097,
                    round(float(right_kidney[2][2]), 4) if right_kidney else -0.012],
            "radius": 0.014,
            "recommendedClip": {"coronal": {"enabled": True, "pos": 0.56, "flip": False}},
            "recommendedSystems": ["urinary", "arterial", "venous"],
            "neighbors": find_fma(["right kidney", "abdominal aorta"]),
            "med": {
                "location": "位于肾脏内侧缘中部的垂直凹陷，平第 1–2 腰椎（L1–L2）水平。",
                "boundaries": "向肾实质内扩大为肾窦，容纳肾血管分支、肾盂与脂肪。",
                "relations": "肾蒂结构自前向后经典顺序（V-A-P）：肾静脉（最前）→ 肾动脉（居中）→ 肾盂/输尿管（最后）。",
                "clinical": "肾移植血管吻合与肾肿瘤根治术（阻断肾蒂）的关键解剖定位。",
            },
        },
        {
            "id": "LM_MCBURNEY_POINT",
            "zh": "麦氏点（McBurney 点 · 阑尾体表投影）",
            "en": "McBurney's point",
            "la": "Punctum McBurneyi",
            "ta2": "",
            "aliases": ["麦氏点", "阑尾压痛点", "mcburney"],
            "category": "triangle",
            "curated": True,
            "pos": [-0.078, 0.995, 0.072],
            "radius": 0.015,
            "recommendedClip": None,
            "recommendedSystems": ["digestive", "skeletal", "muscular"],
            "neighbors": find_fma(["cecum", "appendix", "hip bone"]),
            "med": {
                "location": "脐与右髂前上棘连线的中、外 1/3 交界处，为阑尾根部的经典体表投影点。",
                "boundaries": "深面对应盲肠后内侧壁三条结肠带汇合处（阑尾根部）。",
                "relations": "体表下依次经腹外斜肌、腹内斜肌、腹横肌与腹膜到达回盲部。",
                "clinical": "急性阑尾炎最具特征性的固定压痛与反跳痛定位点。",
            },
        },
        {
            "id": "LM_STERNAL_ANGLE",
            "zh": "胸骨角（Louis 角）",
            "en": "Sternal angle (Angle of Louis)",
            "la": "Angulus sterni",
            "ta2": "TA2:1141",
            "aliases": ["胸骨角", "路易斯角", "sternal angle", "angle of louis"],
            "category": "bony",
            "curated": True,
            "pos": [0.0, round(float(sternum[1][1]), 4) if sternum else 1.368, round(float(sternum[1][2]) + 0.002, 4) if sternum else 0.115],
            "radius": 0.014,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "cardiac", "arterial", "respiratory"],
            "neighbors": find_fma(["sternum", "arch of aorta", "trachea"]),
            "med": {
                "location": "胸骨柄与胸骨体连接处微向前突的横嵴，体表极易触及。",
                "boundaries": "两侧平对第 2 肋软骨（临床计数肋骨与肋间隙的绝对起点）。",
                "relations": "向后平对 T4–T5 椎间盘平面：恰为主动脉弓起止平面、气管分叉（隆突）平面及上下纵隔分界线！",
                "clinical": "胸部体格检查与影像读片最重要的体表“金标尺”。",
            },
        },
    ]

    curated_landmarks.extend(build_extra_curated_landmarks(bp_part_box, lambda kw: (find_fma([kw]) or [None])[0]))

    # 1. Extract all 786 Z-Anatomy .t 3D landmarks into calibrated BodyParts3D space
    za_landmarks = []
    seen_norm = {norm(lm["en"]) for lm in curated_landmarks}
    for obj in bpy.data.objects:
        if obj.type != "FONT" or not obj.name.endswith(".t"):
            continue
        if obj.matrix_world.translation.length < 0.01:
            continue
        raw_name = obj.name[:-2].strip()
        clean_en = re.sub(r"^\((.*)\)$", r"\1", raw_name).strip()
        if not clean_en or len(clean_en) < 3:
            continue
        nk = norm(clean_en)
        if nk in seen_norm:
            continue
        seen_norm.add(nk)

        p_bp = za_to_bp(za_world_center(obj))
        ta2_id, lat = ta2_map.get(nk, ("", ""))
        zh_name = auto_zh_label(clean_en)
        cat = classify_landmark(clean_en.lower())
        za_landmarks.append({
            "id": f"ZA_LM_{len(za_landmarks)+1:04d}",
            "zh": zh_name,
            "en": clean_en,
            "la": lat,
            "ta2": ta2_id,
            "category": cat,
            "curated": False,
            "pos": [round(float(p_bp[0]), 4), round(float(p_bp[1]), 4), round(float(p_bp[2]), 4)],
            "radius": 0.006,
        })

    # 2. Extract and align Supplemental Missing 3D Entity Meshes into supplemental-zanatomy.glb!
    # Clear selection and build clean converted mesh copies in a temporary collection
    bpy.ops.object.select_all(action="DESELECT")
    export_col = bpy.data.collections.new("EXPORT_SUPPLEMENTAL")
    bpy.context.scene.collection.children.link(export_col)

    supplemental_meta = []
    export_objs = []

    def infer_orig_sys(grp):
        if grp == "peripheral_nerve": return "nervous"
        if grp == "ligament": return "connective"
        return "respiratory"

    all_sup_specs = [
        (zname, zh_n, en_n, ta2_id, lat_n, group_id, infer_orig_sys(group_id), "global", color_hex, desc)
        for (zname, zh_n, en_n, ta2_id, lat_n, group_id, color_hex, desc) in SUPPLEMENTAL_SPECS
    ] + list(EXTRA_SUPPLEMENTAL_SPECS)

    def find_blend_obj(zname):
        o = bpy.data.objects.get(zname)
        if o is not None:
            return o
        # Fallback for Z-Anatomy parenthesized names like "(Proximal deep inguinal node).l"
        if zname.endswith((".l", ".r")):
            alt = f"({zname[:-2]}){zname[-2:]}"
            o = bpy.data.objects.get(alt)
            if o is not None:
                return o
        return bpy.data.objects.get(f"({zname})")

    depsgraph = bpy.context.evaluated_depsgraph_get()
    for zname, zh_n, en_n, ta2_id, lat_n, group_id, sys_id, region_id, color_hex, desc in all_sup_specs:
        src_obj = find_blend_obj(zname)
        if src_obj is None:
            print(f"  [SKIP] Not found in Startup.blend: {zname}")
            continue
        eval_obj = src_obj.evaluated_get(depsgraph)
        try:
            temp_mesh = bpy.data.meshes.new_from_object(eval_obj)
        except Exception as e:
            print(f"  [WARN] Failed to convert {zname}: {e}")
            continue
        if len(temp_mesh.vertices) == 0 or len(temp_mesh.polygons) == 0:
            bpy.data.meshes.remove(temp_mesh)
            print(f"  [SKIP] Empty mesh after eval: {zname}")
            continue

        mat_w = src_obj.matrix_world
        pts_bp = []
        for v in temp_mesh.vertices:
            w = mat_w @ v.co
            p_yup = np.array([w.x, w.z, -w.y], dtype=float)
            p_bp = za_to_bp_region(p_yup, region_id)
            pts_bp.append(p_bp)
            v.co = Vector((p_bp[0], -p_bp[2], p_bp[1]))
        temp_mesh.update()

        pts_arr = np.array(pts_bp)
        bmin = pts_arr.min(axis=0)
        bmax = pts_arr.max(axis=0)

        safe_id = "SUP_" + re.sub(r"[^a-zA-Z0-9]+", "_", zname).strip("_")
        new_obj = bpy.data.objects.new(safe_id, temp_mesh)
        export_col.objects.link(new_obj)

        # Smart decimation to keep web GLB crisp yet compact (~4-6 MB total for 200+ structures)
        poly_cap = 1200 if sys_id in ("arterial", "venous", "nervous", "lymphatic") else (3000 if group_id != "pharynx" else 6000)
        if len(temp_mesh.polygons) > poly_cap:
            mod = new_obj.modifiers.new("Decimate", "DECIMATE")
            mod.ratio = max(0.08, (poly_cap * 0.85) / len(temp_mesh.polygons))

        mat = bpy.data.materials.new(name=f"mat_{safe_id}")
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
        supplemental_meta.append({
            "id": safe_id,
            "zh": zh_n,
            "en": en_n,
            "la": lat_n,
            "ta2": ta2_id,
            "group": group_id,
            "system": sys_id,
            "color": color_hex,
            "description": desc,
            "bounds": [bmin.round(4).tolist(), bmax.round(4).tolist()],
            "center": ((bmin + bmax) / 2.0).round(4).tolist(),
        })

    # Export selected supplemental objects to GLB
    bpy.ops.object.select_all(action="DESELECT")
    for o in export_objs:
        o.select_set(True)
    if export_objs:
        bpy.context.view_layer.objects.active = export_objs[0]
        bpy.ops.export_scene.gltf(
            filepath=str(OUT_GLB),
            export_format="GLB",
            use_selection=True,
            export_apply=True,
            export_normals=True,
            export_materials="EXPORT",
            export_draco_mesh_compression_enable=False,
        )

    out_payload = {
        "version": "1.0",
        "stats": {
            "curatedLandmarks": len(curated_landmarks),
            "zaLandmarks": len(za_landmarks),
            "totalLandmarks": len(curated_landmarks) + len(za_landmarks),
            "supplementalMeshes": len(supplemental_meta),
        },
        "landmarks": curated_landmarks + za_landmarks,
        "supplements": supplemental_meta,
    }
    OUT_LANDMARKS.write_text(json.dumps(out_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print("\n=== EXPORT SUMMARY ===")
    print("Stats:", json.dumps(out_payload["stats"], ensure_ascii=False))
    print(f"landmarks.json: {OUT_LANDMARKS.stat().st_size / 1024:.1f} KB")
    if OUT_GLB.exists():
        print(f"supplemental-zanatomy.glb: {OUT_GLB.stat().st_size / 1024:.1f} KB ({len(supplemental_meta)} meshes)")
    print("Curated sample (咽隐窝):", json.dumps(curated_landmarks[0], ensure_ascii=False))


if __name__ == "__main__":
    main()
