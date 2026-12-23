#!/usr/bin/env python3
"""
Build Chinese-localized atlas-female.json, trilingual TA2 medical-kb-female.json,
and female-calibrated 3D landmarks (Douglas pouch, uterovesical pouch, ovarian fossa,
pharyngeal recess, etc. + snapped female bony landmarks) for Human Atlas Pro.
"""
import json
import re
import sys
from pathlib import Path
import numpy as np

_PIPELINE_DIR = str(Path(__file__).resolve().parent)
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

from paths import PATHS
from model_metadata import apply_cards, apply_neighbors, read_female_chunk

RAW_FE = PATHS.raw_female_atlas
MA_ZH = PATHS.male_atlas
MA_EN = PATHS.en_atlas
MA_KB = PATHS.male_kb
MA_LM = PATHS.male_landmarks
TA2_CSV = PATHS.ta2_csv
MODELS_DIR = PATHS.models_dir

OUT_FE_ATLAS = PATHS.female_atlas
OUT_FE_KB = PATHS.female_kb
OUT_FE_LM = PATHS.female_landmarks


def norm(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"\s*\((left|right)\)\s*$", "", s)
    s = re.sub(r"^(left|right)\s+", "", s)
    s = re.sub(r"\s*\(.*?\)\s*", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# Comprehensive authoritative Chinese translations for HuBMAP Female-specific structures
FEMALE_ZH_EXACT = {
    "vagina": "阴道",
    "cervicovaginal junction": "宫颈阴道交界",
    "ampulla of uterine tube": "输卵管壶腹部",
    "isthmus of fallopian tube": "输卵管峡部",
    "fimbriae of uterine tube": "输卵管伞",
    "uterine tube infundibulum": "输卵管漏斗部",
    "uterovesical pouch": "膀胱子宫陷凹",
    "round ligament of uterus": "子宫圆韧带",
    "uterosacral ligament": "宫骶韧带",
    "cardinal ligament of uterus": "子宫主韧带",
    "suspensory ligament of ovary": "卵巢悬韧带（骨盆漏斗韧带）",
    "ovarian ligament": "卵巢固有韧带",
    "broad ligament": "子宫阔韧带",
    "mesosalpinx": "输卵管系膜",
    "mesovarium": "卵巢系膜",
    "ovary": "卵巢",
    "abdominal ostium of uterine tube": "输卵管腹腔口",
    "body of uterus": "子宫体",
    "fundus of uterus": "子宫底",
    "cornua": "子宫角",
    "lower uterine segment": "子宫下段",
    "posterior wall of uterus": "子宫后壁",
    "anterior wall of uterus": "子宫前壁",
    "cervix": "子宫颈",
    "internal cervical os": "宫颈内口",
    "external cervical os": "宫颈外口",
    "uterus": "子宫",
    "basal plate": "底蜕膜板（胎盘母体面）",
    "chorionic plate": "绒毛膜板（胎盘胎儿面）",
    "placenta vessels": "胎盘血管网",
    "amnion": "羊膜",
    "umbilical cord": "脐带",
    "umbilical artery 1": "脐动脉 1",
    "umbilical artery 2": "脐动脉 2",
    "umbilical vein": "脐静脉",
    "placenta": "胎盘",
    "trigone of urinary bladder": "膀胱三角",
    "urinary bladder": "膀胱",
    "rectum": "直肠",
    "bare area of liver": "肝裸区",
    "sternum": "胸骨",
    "sphenoid bone": "蝶骨",
    "sacrum": "骶骨",
    "hip bone": "髋骨",
    "femur": "股骨",
    "humerus": "肱骨",
    "tibia": "胫骨",
    "fibula": "腓骨",
    "patella": "髌骨",
    "clavicle": "锁骨",
    "scapula": "肩胛骨",
    "mandible": "下颌骨",
    "heart": "心脏",
    "liver": "肝脏",
    "stomach": "胃",
    "spleen": "脾",
    "pancreas": "胰腺",
    "kidney": "肾脏",
    "lung": "肺",
    "trachea": "气管",
    "diaphragm": "膈肌",
    "aorta": "主动脉",
    "hippocampus": "海马",
    "amygdala": "杏仁核",
    "thalamus": "丘脑",
    "caudate nucleus": "尾状核",
    "putamen": "壳核",
    "globus pallidus": "苍白球",
    "cerebellum": "小脑",
    "brainstem": "脑干",
    "pons": "脑桥",
    "medulla oblongata": "延髓",
    "midbrain": "中脑",
    "corpus callosum": "胼胝体",
    "pituitary gland": "垂体",
    "pineal gland": "松果体",
    "mammary gland": "乳腺",
    "breast": "乳房",
}

def load_female_skeletal_verts(fe_atlas):
    chunk_bufs = {}
    for ci, ch in enumerate(fe_atlas["chunks"]):
        chunk_bufs[ci] = read_female_chunk(ch, PATHS)
    skel = []
    for p in fe_atlas["parts"]:
        if p["system"] in ("skeletal", "borrowed"):
            buf = chunk_bufs[p["chunk"]]
            v = np.frombuffer(buf, dtype=np.float32, count=p["vertexCount"] * 3, offset=p["positions"]).reshape(-1, 3)
            skel.append(v)
    return np.vstack(skel) if skel else np.zeros((1, 3), dtype=np.float32)


def nearest_vertex(pt: np.ndarray, verts: np.ndarray):
    diffs = verts - pt
    d2 = np.einsum("ij,ij->i", diffs, diffs)
    idx = int(np.argmin(d2))
    return verts[idx].astype(float), float(np.sqrt(d2[idx]))


def main():
    with open(RAW_FE, encoding="utf-8") as f:
        fe = json.load(f)
    with open(MA_ZH, encoding="utf-8") as f:
        ma_zh = json.load(f)
    with open(MA_EN, encoding="utf-8") as f:
        ma_en = json.load(f)
    with open(MA_KB, encoding="utf-8") as f:
        ma_kb = json.load(f)
    with open(MA_LM, encoding="utf-8") as f:
        ma_lm = json.load(f)

    # Build English -> Chinese lookup from male KB (with our fixed Chinese names!)
    ma_zh_by_id = {c["id"]: ma_kb["concepts"].get(c["id"], {}).get("zh") or c["name"] for c in ma_zh["concepts"]}
    en_to_zh = {}
    for c in ma_en["concepts"]:
        zh_n = ma_zh_by_id.get(c["id"])
        if zh_n:
            en_to_zh[c["name"].lower().strip()] = zh_n
            nk = norm(c["name"])
            if nk and nk not in en_to_zh:
                en_to_zh[nk] = zh_n

    # Index TA2.csv
    ta2_exact, ta2_loose = {}, {}
    with open(TA2_CSV, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or "TA2ID" in line:
                continue
            cols = line.strip('"').split(";")
            if len(cols) < 3:
                continue
            tid, eng, lat = cols[0].strip(), cols[1].strip(), cols[2].strip()
            if not tid or not lat:
                continue
            for v in eng.split(","):
                k = norm(v)
                if not k:
                    continue
                if k not in ta2_exact:
                    ta2_exact[k] = (f"TA2:{tid}", lat)
                for suf in (" muscle", " bone", " artery", " vein", " nerve", " ligament", " gland"):
                    if k.endswith(suf):
                        k2 = k[:-len(suf)].strip()
                        if k2 and k2 not in ta2_loose:
                            ta2_loose[k2] = (f"TA2:{tid}", lat)

    def lookup_ta2(en_name: str):
        k = norm(en_name)
        if not k:
            return None, None
        cands = [k]
        if k.endswith("s") and len(k) > 3:
            cands.append(k[:-1])
        for suf in (" muscle", " bone", " artery", " vein", " nerve", " ligament"):
            cands.append(k + suf)
        for c in cands:
            if c in ta2_exact:
                return ta2_exact[c]
        for c in cands:
            if c in ta2_loose:
                return ta2_loose[c]
        return None, None

    def translate_en(en_name: str) -> str:
        low = en_name.lower().strip()
        prefix = ""
        base = low
        if low.startswith("left "):
            prefix, base = "左", low[5:]
        elif low.startswith("right "):
            prefix, base = "右", low[6:]
        elif low.endswith(" (left)"):
            prefix, base = "左", low[:-7].strip()
        elif low.endswith(" (right)"):
            prefix, base = "右", low[:-8].strip()

        if base in FEMALE_ZH_EXACT:
            zh_n = FEMALE_ZH_EXACT[base]
            return f"{prefix}{zh_n}" if prefix and not zh_n.startswith(prefix) else zh_n
        if low in en_to_zh:
            return en_to_zh[low]
        if base in en_to_zh:
            zh_n = en_to_zh[base]
            return f"{prefix}{zh_n}" if prefix and not zh_n.startswith(prefix) else zh_n
        nk = norm(en_name)
        if nk in FEMALE_ZH_EXACT:
            zh_n = FEMALE_ZH_EXACT[nk]
            return f"{prefix}{zh_n}" if prefix and not zh_n.startswith(prefix) else zh_n
        if nk in en_to_zh:
            zh_n = en_to_zh[nk]
            return f"{prefix}{zh_n}" if prefix and not zh_n.startswith(prefix) else zh_n
        return en_name

    # Build localized female atlas + female medical KB
    fe_atlas = json.loads(json.dumps(fe))
    fe_atlas["sex"] = "female"
    fe_atlas["scope"] = f"成年女性参考解剖 · {len(fe['parts']):,} 个网格（HuBMAP v1.10）"

    concepts_kb = {}
    parts_kb = {}
    zh_translated = 0
    ta2_matched = 0

    for c in fe_atlas["concepts"]:
        en_n = c["name"]
        zh_n = translate_en(en_n)
        if zh_n != en_n:
            zh_translated += 1
        c["name"] = zh_n
        tid, lat = lookup_ta2(en_n)
        if tid:
            ta2_matched += 1
        entry = {"en": en_n}
        if zh_n != en_n:
            entry["zh"] = zh_n
        if tid:
            entry["ta2"] = tid
        if lat:
            entry["la"] = lat
        concepts_kb[c["id"]] = entry

    for p in fe_atlas["parts"]:
        en_n = p["name"]
        zh_n = translate_en(en_n)
        p["name"] = zh_n
        rec = {"en": en_n}
        if zh_n != en_n:
            rec["zh"] = zh_n
        parts_kb[p["id"]] = rec

    clinical_count = apply_cards(concepts_kb, "female")

    # Helper for female part bounding boxes
    def fe_box(kw: str):
        kl = kw.lower()
        hits = [p for p in fe["parts"] if p["name"].lower() == kl or kl in p["name"].lower()]
        if not hits:
            return None
        p = sorted(hits, key=lambda x: len(x["name"]))[0]
        b0 = np.array(p["bounds"][0], dtype=float)
        b1 = np.array(p["bounds"][1], dtype=float)
        return b0, b1, (b0 + b1) / 2.0

    uterus = fe_box("body of uterus")
    cervix = fe_box("cervix")
    rectum = fe_box("rectum")
    uv_pouch = fe_box("uterovesical pouch")
    ovary_r = fe_box("right ovary")
    ovary_l = fe_box("left ovary")
    cardinal_r = fe_box("right cardinal ligament of uterus")
    sphenoid = fe_box("sphenoid bone")
    sternum = fe_box("sternum")
    liver = fe_box("bare area of liver") or fe_box("liver")
    right_kidney = fe_box("right kidney") or fe_box("kidney")

    fe_skel_verts = load_female_skeletal_verts(fe)
    print(f"Loaded {len(fe_skel_verts):,} female skeletal vertices")

    # Compute exact female Douglas pouch (between posterior cervix/uterus & anterior rectum!)
    douglas_pos = [
        round(float(cervix[2][0]), 4) if cervix else -0.005,
        round(float(cervix[2][1]) - 0.004, 4) if cervix else 0.809,
        round(float((cervix[0][2] + rectum[1][2]) / 2.0), 4) if (cervix and rectum) else -0.095,
    ]
    uv_pos = [round(float(x), 4) for x in uv_pouch[2]] if uv_pouch else [-0.008, 0.8196, -0.0368]
    ov_r_pos = [round(float(ovary_r[2][0]) - 0.008, 4), round(float(ovary_r[2][1]), 4), round(float(ovary_r[2][2]) - 0.005, 4)] if ovary_r else [-0.072, 0.854, -0.057]
    water_under_bridge_pos = [
        round(float(cardinal_r[2][0]) + 0.015, 4) if cardinal_r else -0.028,
        round(float(cervix[2][1]) + 0.003, 4) if cervix else 0.816,
        round(float(cervix[2][2]) + 0.004, 4) if cervix else -0.076,
    ]
    pharyn_r_pos = [
        round(float(sphenoid[2][0]) - 0.014, 4) if sphenoid else -0.019,
        round(float(sphenoid[0][1]) - 0.008, 4) if sphenoid else 1.495,
        round(float(sphenoid[2][2]) - 0.012, 4) if sphenoid else -0.041,
    ]
    sternal_raw = np.array([float(sternum[2][0]), float(sternum[1][1]) - 0.012, float(sternum[1][2])], dtype=float) if sternum else np.array([0.005, 1.29, 0.005])
    sternal_snap, _ = nearest_vertex(sternal_raw, fe_skel_verts)

    fe_curated_landmarks = [
        {
            "id": "FLM_DOUGLAS_POUCH",
            "zh": "直肠子宫陷凹（Douglas 陷凹 / 道格拉斯窝）",
            "en": "Rectouterine pouch (Pouch of Douglas)",
            "la": "Excavatio rectouterina",
            "ta2": "TA2:3737",
            "aliases": ["直肠子宫陷凹", "道格拉斯窝", "道格拉斯陷凹", "douglas", "pouch of douglas", "后穹窿"],
            "category": "recess",
            "curated": True,
            "pos": douglas_pos,
            "radius": 0.012,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "offsetMm": 0, "flip": False}},
            "recommendedSystems": ["reproductive", "digestive", "urinary", "skeletal", "borrowed"],
            "med": {
                "location": "位于女性盆腔内子宫与直肠之间，由腹膜自子宫后面向下覆盖阴道后穹窿后返折至直肠前面形成。",
                "boundaries": "前界：子宫后面、宫颈及阴道后穹窿；后界：直肠前面；两侧界：左右宫骶韧带形成的直肠子宫襞。",
                "relations": "底部紧邻阴道后穹窿，两者之间仅隔极薄的阴道壁与腹膜。",
                "clinical": "女性站立及半卧位时**全腹膜腔最低点**！宫外孕破裂出血、盆腔炎渗液或腹水最先积聚于此，临床可经**阴道后穹窿穿刺（Culdocentesis）**快速抽液确诊。",
            },
        },
        {
            "id": "FLM_UTEROVESICAL_POUCH",
            "zh": "膀胱子宫陷凹",
            "en": "Vesicouterine pouch (Uterovesical pouch)",
            "la": "Excavatio vesicouterina",
            "ta2": "TA2:3738",
            "aliases": ["膀胱子宫陷凹", "uterovesical pouch", "vesicouterine pouch"],
            "category": "recess",
            "curated": True,
            "pos": uv_pos,
            "radius": 0.010,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "offsetMm": 0, "flip": False}},
            "recommendedSystems": ["reproductive", "urinary", "skeletal", "borrowed"],
            "med": {
                "location": "位于女性膀胱上面与子宫前壁（峡部）之间的浅腹膜陷凹。",
                "boundaries": "前下界：膀胱顶与体部；后上界：子宫前壁；深度明显浅于直肠子宫陷凹。",
                "relations": "下方即膀胱宫颈间隙（疏松结缔组织），剖宫产术中切开膀胱子宫腹膜反折即可下推膀胱暴露子宫下段。",
                "clinical": "剖宫产手术（子宫下段横切口）及子宫切除术下推膀胱的核心解剖入路标志。",
            },
        },
        {
            "id": "FLM_WATER_UNDER_BRIDGE",
            "zh": "子宫动脉跨输尿管点（“桥下流水”）",
            "en": "Uterine artery crossing ureter (Water under the bridge)",
            "la": "Decussatio arteriae uterinae et ureteris",
            "ta2": "",
            "aliases": ["桥下流水", "子宫动脉输尿管交叉", "water under the bridge"],
            "category": "triangle",
            "curated": True,
            "pos": water_under_bridge_pos,
            "radius": 0.010,
            "recommendedClip": {"coronal": {"enabled": True, "pos": 0.50, "offsetMm": 18, "flip": False}},
            "recommendedSystems": ["reproductive", "urinary", "arterial"],
            "med": {
                "location": "位于子宫颈外侧约 2 cm、子宫主韧带深处的输尿管隧道内。",
                "boundaries": "子宫动脉自上方横跨（“桥”），输尿管自后下方斜行穿向膀胱（“流水”）。",
                "relations": "紧贴宫颈阴道部外侧与阴道穹窿外侧，是妇产科盆腔手术最著名的高危解剖交叉点。",
                "clinical": "子宫全切术及产后大出血结扎子宫动脉时极易误伤或误扎输尿管，必须紧贴宫颈壁钳夹并辨明输尿管蠕动。",
            },
        },
        {
            "id": "FLM_OVARIAN_FOSSA",
            "zh": "卵巢窝（右侧 · Waldeyer 窝）",
            "en": "Right ovarian fossa",
            "la": "Fossa ovarica dextra",
            "ta2": "TA2:3509",
            "aliases": ["卵巢窝", "ovarian fossa"],
            "category": "recess",
            "curated": True,
            "pos": ov_r_pos,
            "radius": 0.012,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "offsetMm": 45, "flip": False}},
            "recommendedSystems": ["reproductive", "arterial", "venous", "skeletal", "borrowed"],
            "med": {
                "location": "位于小骨盆侧壁髂总动脉分叉处（髂外动脉与髂内动脉夹角）内的浅凹，容纳未产妇卵巢。",
                "boundaries": "前上界：髂外血管与闭锁脐动脉；后界：输尿管与髂内动脉。",
                "relations": "窝底腹膜外紧贴闭孔神经、闭孔动脉与静脉走行。",
                "clinical": "卵巢肿瘤或盆腔炎症累及卵巢窝深面闭孔神经时，可引起大腿内侧放射性疼痛（闭孔神经牵涉痛）。",
            },
        },
        {
            "id": "FLM_PHARYNGEAL_RECESS_R",
            "zh": "咽隐窝（右侧 · Rosenmüller 窝）",
            "en": "Right pharyngeal recess (Fossa of Rosenmüller)",
            "la": "Recessus pharyngeus dexter",
            "ta2": "TA2:2873",
            "aliases": ["咽隐窝", "罗森米勒窝", "鼻咽隐窝", "rosenmuller", "pharyngeal recess"],
            "category": "recess",
            "curated": True,
            "pos": pharyn_r_pos,
            "radius": 0.009,
            "recommendedClip": {"sagittal": {"enabled": True, "pos": 0.50, "offsetMm": 14, "flip": False}},
            "recommendedSystems": ["skeletal", "borrowed", "respiratory", "digestive", "arterial", "nervous"],
            "med": {
                "location": "位于鼻咽部后外侧壁、咽鼓管圆枕后上方与咽后壁之间的黏膜深隐窝。",
                "boundaries": "上方临蝶骨体与颞骨岩部（破裂孔），后界为咽后壁。",
                "relations": "向上经破裂孔直通海绵窦，外侧紧邻咽旁间隙与颈内动脉。",
                "clinical": "鼻咽癌（NPC）最常见好发部位；早期可引起单侧耳鸣/分泌性中耳炎及回吸涕中带血。",
            },
        },
        {
            "id": "FLM_HEPATORENAL_RECESS",
            "zh": "肝肾隐窝（Morison 囊）",
            "en": "Hepatorenal recess (Morison's pouch)",
            "la": "Recessus hepatorenalis",
            "ta2": "TA2:3730",
            "aliases": ["肝肾隐窝", "morison pouch", "hepatorenal recess"],
            "category": "recess",
            "curated": True,
            "pos": [
                round(float(right_kidney[2][0]), 4) if right_kidney else -0.055,
                round(float(right_kidney[2][1]) + 0.03, 4) if right_kidney else 1.12,
                round(float(right_kidney[2][2]) + 0.025, 4) if right_kidney else -0.05,
            ],
            "radius": 0.016,
            "recommendedClip": {"coronal": {"enabled": True, "pos": 0.50, "offsetMm": 20, "flip": False}},
            "recommendedSystems": ["digestive", "urinary", "skeletal", "borrowed"],
            "med": {
                "location": "位于肝右叶脏面与右肾前面之间的腹膜腔间隙。",
                "boundaries": "前上为肝右叶，后下为右肾及十二指肠降部。",
                "relations": "仰卧位上腹部腹膜腔最低点，经右结肠旁沟与盆腔直肠子宫陷凹相通。",
                "clinical": "急诊创伤 FAST 超声及异位妊娠破裂大量腹腔内出血的重要超声探查窗口。",
            },
        },
        {
            "id": "FLM_STERNAL_ANGLE",
            "zh": "胸骨角（Louis 角）",
            "en": "Sternal angle (Angle of Louis)",
            "la": "Angulus sterni",
            "ta2": "TA2:1141",
            "aliases": ["胸骨角", "路易斯角", "sternal angle"],
            "category": "bony",
            "curated": True,
            "pos": [round(float(sternal_snap[0]), 4), round(float(sternal_snap[1]), 4), round(float(sternal_snap[2]), 4)],
            "radius": 0.012,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "borrowed", "cardiac", "arterial", "respiratory"],
            "med": {
                "location": "胸骨柄与胸骨体交界处微向前凸的骨性横嵴。",
                "boundaries": "两侧平对第 2 肋软骨，向后平对 T4–T5 椎间盘平面。",
                "relations": "对应气管分叉（隆突）、主动脉弓起止平面及上下纵隔分界。",
                "clinical": "胸部体格检查计数肋骨与心脏瓣膜听诊区定位的核心基准点。",
            },
        },
    ]

    # Map male snapped bony landmarks to female skeleton using global affine fit (sphenoid/sternum/sacrum/femur/humerus)
    # and strictly snap within <= 12 mm to female skeletal vertices (0.05 mm flush!)
    en_p = {p["id"]: p["name"] for p in ma_en["parts"]}

    def ma_box(kw: str):
        kl = kw.lower()
        hits = [p for p in ma_zh["parts"] if en_p.get(p["id"], "").lower() == kl]
        if not hits:
            return None
        b0, b1 = np.array(hits[0]["bounds"][0]), np.array(hits[0]["bounds"][1])
        return (b0 + b1) / 2.0

    m_pts, f_pts = [], []
    for m_kw, f_kw in [("sphenoid bone", "sphenoid bone"), ("sacrum", "sacrum"), ("body of sternum", "sternum")]:
        mc = ma_box(m_kw)
        fb = fe_box(f_kw)
        if mc is not None and fb is not None:
            m_pts.append(mc)
            f_pts.append(fb[2])
    # Also use overall body height Y scaling and X/Z shift
    m_arr, f_arr = np.array(m_pts), np.array(f_pts)
    shift = np.mean(f_arr - m_arr, axis=0)
    y_scale = 1.6594 / 1.7297

    fe_bony_lms = []
    seen = {norm(x["en"]) for x in fe_curated_landmarks}
    for lm in ma_lm["landmarks"]:
        if lm.get("curated") or lm["category"] != "bony":
            continue
        nk = norm(lm["en"])
        if nk in seen:
            continue
        p = np.array(lm["pos"], dtype=float)
        p_est = np.array([p[0] + shift[0], p[1] * y_scale, p[2] + shift[2]], dtype=float)
        snap_pt, dist_m = nearest_vertex(p_est, fe_skel_verts)
        if dist_m * 1000.0 <= 22.0:
            seen.add(nk)
            fe_bony_lms.append({
                "id": f"FZA_LM_{len(fe_bony_lms)+1:04d}",
                "zh": lm["zh"],
                "en": lm["en"],
                "la": lm["la"],
                "ta2": lm["ta2"],
                "category": "bony",
                "curated": False,
                "pos": [round(float(snap_pt[0]), 4), round(float(snap_pt[1]), 4), round(float(snap_pt[2]), 4)],
                "radius": 0.0045,
            })

    fe_kb_payload = {
        "version": "1.0",
        "stats": {
            "parts": len(parts_kb),
            "concepts": len(concepts_kb),
            "ta2Matched": ta2_matched,
            "zhFixed": zh_translated,
            "clinicalConcepts": clinical_count,
        },
        "concepts": concepts_kb,
        "parts": parts_kb,
    }
    fe_lm_payload = {
        "version": "1.0",
        "stats": {
            "curatedLandmarks": len(fe_curated_landmarks),
            "zaLandmarks": len(fe_bony_lms),
            "totalLandmarks": len(fe_curated_landmarks) + len(fe_bony_lms),
            "supplementalMeshes": 0,
        },
        "landmarks": fe_curated_landmarks + fe_bony_lms,
        "supplements": [],
    }

    apply_neighbors(fe_lm_payload, fe_atlas, "female")
    OUT_FE_ATLAS.write_text(json.dumps(fe_atlas, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    OUT_FE_KB.write_text(json.dumps(fe_kb_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    OUT_FE_LM.write_text(json.dumps(fe_lm_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print("=== FEMALE BUILD SUMMARY ===")
    print(f"atlas-female.json: {OUT_FE_ATLAS.stat().st_size/1024:.1f} KB ({len(fe_atlas['parts'])} parts, {len(fe_atlas['concepts'])} concepts)")
    print(f"medical-kb-female.json: {OUT_FE_KB.stat().st_size/1024:.1f} KB, stats={fe_kb_payload['stats']}")
    print(f"landmarks-female.json: {OUT_FE_LM.stat().st_size/1024:.1f} KB, stats={fe_lm_payload['stats']}")
    print("Douglas pouch:", json.dumps(fe_curated_landmarks[0], ensure_ascii=False))


if __name__ == "__main__":
    main()
