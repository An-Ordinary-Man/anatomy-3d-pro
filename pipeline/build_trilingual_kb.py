#!/usr/bin/env python3
"""
Build trilingual (Chinese + English + TA2 Latin) medical knowledge base
and ID-bound clinical cards for Human Atlas Pro.
"""
import json
import re
import sys
from pathlib import Path

_PIPELINE_DIR = str(Path(__file__).resolve().parent)
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

from paths import PATHS
from model_metadata import apply_cards, apply_terms

ZH_ATLAS = PATHS.male_atlas
EN_ATLAS = PATHS.en_atlas
TA2_CSV = PATHS.ta2_csv
OUT_KB = PATHS.male_kb


def norm(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"^(left|right)\s+", "", s)
    s = re.sub(r"\s*\(.*?\)\s*", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


ZH_CORRECTIONS = {
    "short head of biceps brachii": "肱二头肌短头",
    "long head of biceps brachii": "肱二头肌长头",
    "biceps brachii": "肱二头肌",
    "long head of triceps brachii": "肱三头肌长头",
    "medial head of triceps brachii": "肱三头肌内侧头",
    "lateral head of triceps brachii": "肱三头肌外侧头",
    "triceps brachii": "肱三头肌",
    "clavicular part of pectoralis major": "胸大肌锁骨部",
    "sternocostal part of pectoralis major": "胸大肌胸肋部",
    "abdominal part of pectoralis major": "胸大肌腹部",
    "pectoralis major": "胸大肌",
    "pectoralis minor": "胸小肌",
    "ascending part of trapezius": "斜方肌下部(升部)",
    "transverse part of trapezius": "斜方肌中部(横部)",
    "descending part of trapezius": "斜方肌上部(降部)",
    "trapezius": "斜方肌",
    "rectus femoris": "股直肌",
    "vastus lateralis": "股外侧肌",
    "vastus medialis": "股内侧肌",
    "vastus intermedius": "股中间肌",
    "gluteus maximus": "臀大肌",
    "gluteus medius": "臀中肌",
    "gluteus minimus": "臀小肌",
    "tibialis anterior": "胫骨前肌",
    "tibialis posterior": "胫骨后肌",
    "medial head of gastrocnemius": "腓肠肌内侧头",
    "lateral head of gastrocnemius": "腓肠肌外侧头",
    "gastrocnemius": "腓肠肌",
    "soleus": "比目鱼肌",
    "rectus abdominis": "腹直肌",
    "external oblique": "腹外斜肌",
    "internal oblique": "腹内斜肌",
    "transversus abdominis": "腹横肌",
    "psoas major": "腰大肌",
    "iliacus": "髂肌",
    "sartorius": "缝匠肌",
    "gracilis": "股薄肌",
    "biceps femoris": "股二头肌",
    "semitendinosus": "半腱肌",
    "semimembranosus": "半膜肌",
    "brachialis": "肱肌",
    "brachioradialis": "肱桡肌",
    "coracobrachialis": "喙肱肌",
    "pronator teres": "旋前圆肌",
    "supraspinatus": "冈上肌",
    "infraspinatus": "冈下肌",
    "subscapularis": "肩胛下肌",
    "teres major": "大圆肌",
    "teres minor": "小圆肌",
    "serratus anterior": "前锯肌",
    "rhomboid major": "大菱形肌",
    "rhomboid minor": "小菱形肌",
    "levator scapulae": "肩胛提肌",
    "sternocleidomastoid": "胸锁乳突肌",
    "masseter": "咬肌",
    "temporalis": "颞肌",
    "caudate lobe of liver": "肝尾状叶",
    "quadrate lobe of liver": "肝方叶",
    "heart": "心脏",
    "liver": "肝脏",
    "diaphragm": "膈肌",
}


def apply_zh_fix(en_name: str, orig_zh: str) -> str:
    low = en_name.lower().strip()
    prefix = ""
    base = low
    if low.startswith("left "):
        prefix = "左"
        base = low[5:]
    elif low.startswith("right "):
        prefix = "右"
        base = low[6:]
    if base in ZH_CORRECTIONS:
        fixed = ZH_CORRECTIONS[base]
        return f"{prefix}{fixed}" if prefix and not fixed.startswith(prefix) else fixed
    m = re.match(
        r"^(short head|long head|medial head|lateral head|clavicular part|sternocostal part|abdominal part|ascending part|transverse part|descending part) of (left|right) (.+)$",
        low,
    )
    if m:
        part, side, body = m.groups()
        key = f"{part} of {body}"
        if key in ZH_CORRECTIONS:
            side_zh = "左" if side == "left" else "右"
            return f"{side_zh}{ZH_CORRECTIONS[key]}"
    return orig_zh


def main():
    with open(ZH_ATLAS, encoding="utf-8") as f:
        zh = json.load(f)
    with open(EN_ATLAS, encoding="utf-8") as f:
        en = json.load(f)

    en_parts = {p["id"]: p["name"] for p in en["parts"]}
    en_concepts = {c["id"]: c["name"] for c in en["concepts"]}

    ta2_exact = {}
    ta2_loose = {}
    with open(TA2_CSV, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or "TA2ID" in line:
                continue
            line = line.strip('"')
            cols = line.split(";")
            if len(cols) < 3:
                continue
            tid, eng, lat = cols[0].strip(), cols[1].strip(), cols[2].strip()
            if not tid or not lat:
                continue
            for variant in eng.split(","):
                k = norm(variant)
                if not k:
                    continue
                if k not in ta2_exact:
                    ta2_exact[k] = (tid, lat)
                for suf in (" muscle", " bone", " artery", " vein", " nerve", " ligament", " gland"):
                    if k.endswith(suf):
                        k2 = k[:-len(suf)].strip()
                        if k2 and k2 not in ta2_loose:
                            ta2_loose[k2] = (tid, lat)

    def lookup_ta2(en_name: str):
        k = norm(en_name)
        if not k:
            return None, None
        candidates = [k]
        if k.endswith("s") and len(k) > 3:
            candidates.append(k[:-1])
        for suf in (" muscle", " bone", " artery", " vein", " nerve", " ligament"):
            candidates.append(k + suf)
        for cand in candidates:
            if cand in ta2_exact:
                return ta2_exact[cand]
        for cand in candidates:
            if cand in ta2_loose:
                return ta2_loose[cand]
        return None, None

    concepts_kb = {}
    zh_fixed_count = 0

    for c in zh["concepts"]:
        cid = c["id"]
        en_name = en_concepts.get(cid, "")
        orig_zh = c["name"]
        fixed_zh = apply_zh_fix(en_name, orig_zh)
        if fixed_zh != orig_zh:
            zh_fixed_count += 1
        tid, lat = lookup_ta2(en_name)
        entry = {"en": en_name}
        if fixed_zh != orig_zh:
            entry["zh"] = fixed_zh
        if tid:
            entry["ta2"] = f"TA2:{tid}"
        if lat:
            entry["la"] = lat
        concepts_kb[cid] = entry

    parts_kb = {}
    for p in zh["parts"]:
        pid = p["id"]
        en_name = en_parts.get(pid, "")
        fixed_zh = apply_zh_fix(en_name, p["name"])
        rec = {"en": en_name}
        if fixed_zh != p["name"]:
            rec["zh"] = fixed_zh
        parts_kb[pid] = rec

    apply_terms(parts_kb, concepts_kb)
    clinical_linked_concepts = apply_cards(concepts_kb, "male")
    output = {
        "version": "1.0",
        "sources": {
            "geometry": "BodyParts3D 4.0 (CC BY-SA 2.1 JP / 4.0)",
            "terminology": "Terminologia Anatomica 2 via Z-Anatomy TA2.csv (CC BY-SA 4.0)",
        },
        "stats": {
            "parts": len(parts_kb),
            "concepts": len(concepts_kb),
            "ta2Matched": sum(bool(v.get("ta2")) for v in concepts_kb.values()),
            "zhFixed": zh_fixed_count,
            "clinicalConcepts": clinical_linked_concepts,
        },
        "concepts": concepts_kb,
        "parts": parts_kb,
    }

    OUT_KB.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size_kb = OUT_KB.stat().st_size / 1024
    print(f"Wrote {OUT_KB} ({size_kb:.1f} KB)")
    print("Stats:", json.dumps(output["stats"], ensure_ascii=False))


if __name__ == "__main__":
    main()
