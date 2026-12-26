#!/usr/bin/env python3
"""
Enrich Mode B detailed-anatomy manifests with internal/associated vessels and
exocrine/endocrine ducts from the main BodyParts3D atlas (`public/models/atlas.json`).

Features:
  1. Deduplicates redundant overlapping meshes (IoU >= 0.65) and merges
     complementary multi-branch meshes sharing the same English name into a
     single anatomical entry (`partIds: [...]`) with unified Chinese naming.
  2. Constrains intra-organ vessels & exocrine ducts inside the HRA organ
     boundary (`constrainMode: "inside"`, `anisotropicFit: true`) and clips
     extraparenchymal hilum trunks via `clipBounds` so no duct or vessel
     protrudes awkwardly outside the organ boundary.
"""

import json
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ATLAS_PATH = ROOT / "public" / "models" / "atlas.json"
KB_PATH = ROOT / "public" / "models" / "medical-kb.json"
DETAILED_DIR = ROOT / "public" / "models" / "detailed"

OVERLAY_GROUPS = {
    "overlay_portal_vein": {
        "id": "overlay_portal_vein",
        "zh": "肝内门静脉系统",
        "en": "Intrahepatic Portal Venous System",
        "layer": 3,
        "color": "#7b63a8",
    },
    "overlay_hepatic_vein": {
        "id": "overlay_hepatic_vein",
        "zh": "肝静脉系统（肝左/中/右静脉）",
        "en": "Hepatic Venous System",
        "layer": 3,
        "color": "#4f83b8",
    },
    "overlay_artery": {
        "id": "overlay_artery",
        "zh": "器官供血动脉系统",
        "en": "Organ Arterial Supply",
        "layer": 3,
        "color": "#d64e44",
    },
    "overlay_vein": {
        "id": "overlay_vein",
        "zh": "器官静脉回流系统",
        "en": "Organ Venous Drainage",
        "layer": 3,
        "color": "#4f83b8",
    },
    "overlay_duct": {
        "id": "overlay_duct",
        "zh": "外分泌导管与胆囊（胆道 / 胰管）",
        "en": "Exocrine Ductal & Biliary System",
        "layer": 3,
        "color": "#6aa86e",
    },
    "overlay_nerve": {
        "id": "overlay_nerve",
        "zh": "器官主导神经通路",
        "en": "Associated Neural Pathway",
        "layer": 3,
        "color": "#e3c368",
    },
}

# Canonical Chinese names by English name (lowercase) to resolve inconsistent or
# overly generic Chinese labels across BodyParts3D sub-branches.
CANONICAL_ZH_BY_EN = {
    "left portal vein": "肝门静脉左支",
    "right portal vein": "肝门静脉右支",
    "middle hepatic vein": "肝中静脉主干",
    "tributary of middle hepatic vein": "肝中静脉属支",
    "anterior inferior segmental hepatic artery": "肝右动脉前下段支",
    "anterior superior segmental hepatic artery": "肝右动脉前上段支",
    "posterior inferior segmental hepatic artery": "肝右动脉后下段支",
    "posterior superior segmental hepatic artery": "肝右动脉后上段支",
    "lateral superior segmental hepatic artery": "肝左动脉外上段支",
    "lateral inferior segmental hepatic artery": "肝左动脉外下段支",
    "medial inferior segmental hepatic artery": "肝左动脉内下段支",
    "medial superior segmental hepatic artery": "肝左动脉内上段支",
    "right conus artery": "右动脉圆锥支",
}


def compute_bounds(parts: list[dict]) -> list[list[float]]:
    mins = [min(p["bounds"][0][i] for p in parts) for i in range(3)]
    maxs = [max(p["bounds"][1][i] for p in parts) for i in range(3)]
    return [[round(v, 5) for v in mins], [round(v, 5) for v in maxs]]


def box_iou(b1: list[list[float]], b2: list[list[float]]) -> float:
    inter = 1.0
    v1 = 1.0
    v2 = 1.0
    for i in range(3):
        lo = max(b1[0][i], b2[0][i])
        hi = min(b1[1][i], b2[1][i])
        inter *= max(0.0, hi - lo)
        v1 *= max(1e-12, b1[1][i] - b1[0][i])
        v2 *= max(1e-12, b2[1][i] - b2[0][i])
    denom = v1 + v2 - inter
    return inter / denom if denom > 0 else 0.0


def build_part_entry(
    p: dict,
    kb_concepts: dict,
    kb_parts: dict,
    group_id: str,
    summary: str,
    clinical: str,
    extra_parenchymal: bool = False,
) -> dict:
    ck = kb_concepts.get(p["conceptId"], {})
    pk = kb_parts.get(p["id"], {})
    en = pk.get("en") or ck.get("en") or p["name"]
    zh = CANONICAL_ZH_BY_EN.get(en.strip().lower()) or pk.get("zh") or ck.get("zh") or p["name"]
    la = ck.get("la", "")
    color = OVERLAY_GROUPS[group_id]["color"]
    entry = {
        "id": f"atlas:{p['id']}",
        "partId": p["id"],
        "zh": zh,
        "en": en,
        "la": la,
        "fmaId": p["conceptId"],
        "groupId": group_id,
        "layer": 3,
        "color": color,
        "defaultOpacity": 1.0,
        "summary": summary,
        "clinical": clinical,
    }
    if extra_parenchymal:
        entry["extraParenchymal"] = True
    return entry


def deduplicate_and_merge_overlay_parts(entries: list[dict], p_by_id: dict) -> list[dict]:
    """
    Group overlay entries by (normalized English name, groupId):
      - Drop redundant overlapping meshes (IoU >= 0.65, keeping higher-triangle mesh)
      - Merge remaining complementary sub-branches into ONE entry with `partIds: [...]`
    """
    grouped: OrderedDict[tuple[str, str], list[dict]] = OrderedDict()
    for e in entries:
        key = (e["en"].strip().lower(), e["groupId"])
        grouped.setdefault(key, []).append(e)

    merged: list[dict] = []
    for (_en_key, _gid), items in grouped.items():
        if len(items) == 1:
            merged.append(items[0])
            continue

        # Sort by triangle count descending so primary/higher-detail mesh is kept first
        items_sorted = sorted(
            items,
            key=lambda x: p_by_id.get(x["partId"], {}).get("indexCount", 0),
            reverse=True,
        )
        kept: list[dict] = []
        for cand in items_sorted:
            cb = p_by_id.get(cand["partId"], {}).get("bounds")
            is_dup = False
            if cb:
                for prev in kept:
                    pb = p_by_id.get(prev["partId"], {}).get("bounds")
                    if pb and box_iou(cb, pb) >= 0.65:
                        is_dup = True
                        break
            if not is_dup:
                kept.append(cand)

        primary = dict(kept[0])
        if len(kept) > 1:
            primary["partIds"] = [k["partId"] for k in kept]
        if any(k.get("extraParenchymal") for k in kept):
            primary["extraParenchymal"] = True
        merged.append(primary)
    return merged


def main():
    atlas = json.loads(ATLAS_PATH.read_text(encoding="utf-8"))
    kb = json.loads(KB_PATH.read_text(encoding="utf-8"))
    p_by_id = {p["id"]: p for p in atlas["parts"]}
    c_by_id = {c["id"]: c for c in atlas["concepts"]}
    kb_concepts = kb.get("concepts", {})
    kb_parts = kb.get("parts", {})

    # 1. LIVER: hepatic veins (L/M/R), intrahepatic portal veins, hepatic arteries,
    #    intrahepatic bile ducts + gallbladder & extrahepatic biliary tract
    liver_path = DETAILED_DIR / "liver" / "manifest.json"
    liver_m = json.loads(liver_path.read_text(encoding="utf-8"))
    liver_els = [p_by_id[pid] for pid in c_by_id["FMA7197"]["elements"] if pid in p_by_id]
    liver_ref_bounds = compute_bounds(liver_els)

    LIVER_PARENCHYMA_CONCEPTS = {
        "FMA13365",  # caudate lobe (segment I)
        "FMA15739", "FMA15741", "FMA15742", "FMA15743",
        "FMA15744", "FMA15745", "FMA15746", "FMA15747",
    }
    extra_liver_parts = [
        p_by_id[pid]
        for pid in ("FJ1867", "FJ2414", "FJ2817", "FJ3080", "FJ3079")
        if pid in p_by_id
    ]
    seen_liver_pids = set()
    liver_candidates = []
    for p in liver_els + extra_liver_parts:
        if p["id"] in seen_liver_pids:
            continue
        seen_liver_pids.add(p["id"])
        liver_candidates.append(p)

    liver_overlay_parts = []
    used_groups = set()
    for p in liver_candidates:
        if p["conceptId"] in LIVER_PARENCHYMA_CONCEPTS:
            continue
        custom_color = None
        extra_parenchymal = False
        if p["id"] == "FJ2817":
            gid = "overlay_duct"
            custom_color = "#549c59"
            extra_parenchymal = True
            summary = "胆囊位于肝脏面胆囊窝内（Couinaud IVb 与 V 段之间），分为胆囊底、体、颈与 Hartmann 袋，负责储存与浓缩肝细胞分泌的胆汁。"
            clinical = "急性胆囊炎体查可见 Murphy 征阳性；胆囊结石嵌顿于胆囊颈或胆囊管可诱发胆绞痛或急性化脓性胆囊炎。"
        elif p["id"] == "FJ3080":
            gid = "overlay_duct"
            custom_color = "#63aa67"
            extra_parenchymal = True
            summary = "胆囊管连接胆囊颈与肝总管，管腔内有 Heister 螺旋瓣，与肝总管汇合形成胆总管，共同构成胆囊三角（Calot 三角）的下外侧界。"
            clinical = "腹腔镜胆囊切除术（LC）中必须精准辨认 Calot 三角内的胆囊管与胆囊动脉，避免误伤肝总管或胆总管。"
        elif p["id"] == "FJ3079":
            gid = "overlay_duct"
            custom_color = "#63aa67"
            extra_parenchymal = True
            summary = "肝总管由左、右肝管在第一肝门处汇合而成，下行于肝十二指肠韧带内，与胆囊管汇合后延续为胆总管。"
            clinical = "肝门部胆管癌（Klatskin 瘤）好发于左右肝管汇合部及肝总管上段，常表现为进行性无痛性梗阻性黄疸。"
        elif p["system"] == "venous":
            if "门静脉" in p["name"]:
                gid = "overlay_portal_vein"
                summary = "肝门静脉在肝内沿 Glisson 鞘分级分支，将富含消化道营养物质的功能性静脉血输送至各 Couinaud 肝段肝血窦。"
                clinical = "肝硬化门脉高压可引起食管胃底静脉曲张、脾大及腹水；肝段切除术需精准辨认各段门静脉蒂。"
            else:
                gid = "overlay_hepatic_vein"
                summary = "肝左、中、右静脉走行于肝叶/肝段间裂内，收集肝血窦回流血液并于第二肝门直接汇入下腔静脉。"
                clinical = "肝静脉主干是 Couinaud 肝段划分的重要解剖界标；肝静脉流出道梗阻可致布-加综合征（Budd-Chiari）。"
        elif p["system"] == "arterial":
            gid = "overlay_artery"
            summary = "肝动脉分支伴随门静脉和胆管共同走行于 Glisson 鞘内，为肝实质与胆管壁提供富含氧的营养性血供。"
            clinical = "肝细胞癌主要依赖肝动脉供血，经动脉化疗栓塞术（TACE）即利用此血供特点精准栓塞肿瘤供血分支。"
        elif p["system"] == "digestive":
            gid = "overlay_duct"
            summary = "肝内胆道树属肝脏外分泌管道，汇集各肝段毛细胆管与小叶间胆管分泌的胆汁，经左右肝管汇入肝总管。"
            clinical = "肝内胆管结石、胆管癌或胆道梗阻常沿特定肝段胆管树分布，MRCP 与 ERCP 可清晰显影其解剖走行。"
        else:
            continue
        used_groups.add(gid)
        entry = build_part_entry(
            p, kb_concepts, kb_parts, gid, summary, clinical, extra_parenchymal=extra_parenchymal
        )
        if custom_color:
            entry["color"] = custom_color
        liver_overlay_parts.append(entry)

    liver_overlay_parts = deduplicate_and_merge_overlay_parts(liver_overlay_parts, p_by_id)

    existing_gids = {g["id"] for g in liver_m["groups"]}
    for gid in ("overlay_hepatic_vein", "overlay_portal_vein", "overlay_artery", "overlay_duct"):
        if gid in used_groups:
            if gid not in existing_gids:
                liver_m["groups"].append(OVERLAY_GROUPS[gid])
            else:
                for g in liver_m["groups"]:
                    if g["id"] == gid:
                        g["zh"] = OVERLAY_GROUPS[gid]["zh"]
                        g["en"] = OVERLAY_GROUPS[gid]["en"]
    liver_m["deepPresetLabelZh"] = "肝内脉管与胆囊胆道"
    liver_m["subtitleZh"] = "Couinaud I–VIII 肝段 · 肝静脉与门静脉 · 肝动脉 · 胆囊与肝内外胆道 · 肝门与韧带"
    for pid in ("FJ2817", "FJ3080", "FJ3079"):
        if pid not in liver_m["triggerPartIds"]:
            liver_m["triggerPartIds"].append(pid)
    for cid in ("FMA7202", "FMA14539", "FMA14668"):
        if cid not in liver_m["triggerConceptIds"]:
            liver_m["triggerConceptIds"].append(cid)
    for v in liver_m["variants"]:
        v["atlasOverlay"] = {
            "sourceBounds": liver_ref_bounds,
            "constrainMode": "inside",
            "anisotropicFit": True,
            "parts": liver_overlay_parts,
        }
    liver_path.write_text(json.dumps(liver_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"liver: attached {len(liver_overlay_parts)} merged vessel/gallbladder/bile-duct entries")

    # 2. HEART: epicardial coronary arteries + cardiac veins (merged by vessel name)
    heart_path = DETAILED_DIR / "heart" / "manifest.json"
    heart_m = json.loads(heart_path.read_text(encoding="utf-8"))
    heart_els = [p_by_id[pid] for pid in c_by_id["FMA7088"]["elements"] if pid in p_by_id]
    heart_ref_bounds = compute_bounds(heart_els)
    heart_overlay_parts = []
    for p in heart_els:
        if p["system"] == "arterial":
            gid = "overlay_artery"
            summary = "冠状动脉系统起自升主动脉左右主动脉窦，沿冠状沟与前后室间沟分支供血心肌及传导系统。"
            clinical = "冠状动脉粥样硬化性狭窄或血栓闭塞可导致心肌缺血与急性心肌梗死，是冠脉造影与支架介入的直接靶点。"
        elif p["system"] == "venous":
            gid = "overlay_vein"
            summary = "心静脉系统收集心肌毛细血管网静脉血，主要经心大、中、小静脉汇入冠状窦并回流至右心房。"
            clinical = "冠状窦是心脏再同步化治疗（CRT）左心室起搏电极植入的重要解剖通道。"
        else:
            continue
        heart_overlay_parts.append(build_part_entry(p, kb_concepts, kb_parts, gid, summary, clinical))

    heart_overlay_parts = deduplicate_and_merge_overlay_parts(heart_overlay_parts, p_by_id)

    existing_gids = {g["id"] for g in heart_m["groups"]}
    for gid in ("overlay_artery", "overlay_vein"):
        if gid not in existing_gids:
            heart_m["groups"].append(OVERLAY_GROUPS[gid])
    heart_m["deepPresetLabelZh"] = "瓣膜与冠脉血管"
    heart_m["subtitleZh"] = "四心腔 · 四大瓣膜 · 室间隔 · 冠状动脉分支 · 冠状窦与心静脉"
    for v in heart_m["variants"]:
        v["atlasOverlay"] = {
            "sourceBounds": heart_ref_bounds,
            "constrainMode": "none",
            "parts": heart_overlay_parts,
        }
    heart_path.write_text(json.dumps(heart_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"heart: attached {len(heart_overlay_parts)} merged coronary artery/vein entries")

    # 3. PANCREAS: pancreatic ductal tree (FJ2630) — FJ1896 is a 0.817-IoU duplicate of FJ2630
    panc_path = DETAILED_DIR / "pancreas" / "manifest.json"
    panc_m = json.loads(panc_path.read_text(encoding="utf-8"))
    panc_els = [p_by_id[pid] for pid in c_by_id["FMA7198"]["elements"] if pid in p_by_id]
    panc_ref_bounds = compute_bounds(panc_els)
    panc_overlay_parts = []
    for pid in ("FJ2630",):
        p = p_by_id.get(pid)
        if not p:
            continue
        panc_overlay_parts.append(
            build_part_entry(
                p,
                kb_concepts,
                kb_parts,
                "overlay_duct",
                "胰管系统（主胰管 Wirsung 管及分支树）属胰腺外分泌管道，收集胰腺腺泡分泌的胰液并经十二指肠大乳头排入十二指肠。",
                "胆总管下端或壶腹部结石/肿瘤阻塞胰管开口时，可诱发急性胆源性胰腺炎或胰管扩张（双管征）。",
            )
        )
    panc_overlay_parts = deduplicate_and_merge_overlay_parts(panc_overlay_parts, p_by_id)
    if "overlay_duct" not in {g["id"] for g in panc_m["groups"]}:
        panc_m["groups"].append(OVERLAY_GROUPS["overlay_duct"])
    panc_m["deepPresetLabelZh"] = "胰管外分泌道"
    panc_m["subtitleZh"] = "胰头 · 胰颈 · 胰体 · 胰尾 · 钩突 · 主胰管与胰管树（外分泌道）"
    for v in panc_m["variants"]:
        v["atlasOverlay"] = {
            "sourceBounds": panc_ref_bounds,
            "constrainMode": "inside",
            "anisotropicFit": True,
            "parts": panc_overlay_parts,
        }
    panc_path.write_text(json.dumps(panc_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"pancreas: attached {len(panc_overlay_parts)} pancreatic duct entries (inside-constrained)")

    # 4. KIDNEY: intrarenal segmental arteries & renal veins clipped cleanly to kidney boundary
    kid_path = DETAILED_DIR / "kidney" / "manifest.json"
    kid_m = json.loads(kid_path.read_text(encoding="utf-8"))
    # Exclude far-extrarenal aorta/IVC trunks (FJ3477, FJ2046, FJ2038, FJ3577) or clip cleanly
    # to the kidney parenchyma + 8mm medial hilum stub, and constrain intrarenal branches inside!
    left_k_parts = [p for p in atlas["parts"] if p["id"] in ("FJ2046", "FJ2049", "FJ2052", "FJ2053", "FJ2054", "FJ2041M", "FJ2044M", "FJ3477", "FJ3478")]
    right_k_parts = [p for p in atlas["parts"] if p["id"] in ("FJ2038", "FJ2041", "FJ2042", "FJ2043", "FJ2044", "FJ2045", "FJ3577", "FJ3578")]
    left_ref_bounds = compute_bounds([p_by_id["FJ3145"]])
    right_ref_bounds = compute_bounds([p_by_id["FJ3147"]])

    # Clip box in atlas coords: kidney bounds + 8mm on medial hilum side only, 0mm on outer cortex
    left_clip_bounds = [
        [round(left_ref_bounds[0][0] - 0.008, 5), left_ref_bounds[0][1], left_ref_bounds[0][2]],
        [left_ref_bounds[1][0], left_ref_bounds[1][1], left_ref_bounds[1][2]],
    ]
    right_clip_bounds = [
        [right_ref_bounds[0][0], right_ref_bounds[0][1], right_ref_bounds[0][2]],
        [round(right_ref_bounds[1][0] + 0.008, 5), right_ref_bounds[1][1], right_ref_bounds[1][2]],
    ]

    def make_kidney_overlays(plist):
        out = []
        for p in plist:
            if p["system"] == "arterial":
                gid = "overlay_artery"
                summary = "肾动脉经肾门入肾后分为前干、后干及五个肾段动脉，各段动脉之间无吻合支，构成独立肾段血供。"
                clinical = "肾段动脉属终末动脉，某一分支栓塞将导致对应肾段楔形梗死，也为肾部分切除术提供了少出血解剖平面。"
            else:
                gid = "overlay_vein"
                summary = "肾静脉经肾门出肾并汇入下腔静脉，通常位于肾动脉前方；左肾静脉较长且跨腹主动脉前方。"
                clinical = "左肾静脉受肠系膜上动脉与腹主动脉夹角压迫时可引发胡桃夹综合征（血尿、蛋白尿）。"
            out.append(build_part_entry(p, kb_concepts, kb_parts, gid, summary, clinical))
        return deduplicate_and_merge_overlay_parts(out, p_by_id)

    left_k_merged = make_kidney_overlays(left_k_parts)
    right_k_merged = make_kidney_overlays(right_k_parts)

    existing_gids = {g["id"] for g in kid_m["groups"]}
    for gid in ("overlay_artery", "overlay_vein"):
        if gid not in existing_gids:
            kid_m["groups"].append(OVERLAY_GROUPS[gid])
    kid_m["subtitleZh"] = "肾被膜 · 皮质与肾柱 · 肾锥体与乳头 · 肾盏肾盂输尿管 · 肾段动脉与肾静脉"
    for v in kid_m["variants"]:
        is_left = v["side"] == "left"
        v["atlasOverlay"] = {
            "sourceBounds": left_ref_bounds if is_left else right_ref_bounds,
            "clipBounds": left_clip_bounds if is_left else right_clip_bounds,
            "constrainMode": "inside",
            "anisotropicFit": True,
            "parts": left_k_merged if is_left else right_k_merged,
        }
    kid_path.write_text(json.dumps(kid_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"kidney: attached {len(left_k_merged)}L / {len(right_k_merged)}R merged & inside-constrained renal vessels")

    # 5. SPLEEN: splenic artery + splenic vein clipped cleanly at splenic hilum
    # Note: HRA spleen consists of open surface patches + hilum (layer 3), and splenic vessels
    # enter the concave medial hilum depression, so use hilum-clip (no solid-volume discarding).
    spleen_path = DETAILED_DIR / "spleen" / "manifest.json"
    spleen_m = json.loads(spleen_path.read_text(encoding="utf-8"))
    spleen_ref_bounds = compute_bounds([p_by_id["FJ2561"]])
    spleen_clip_bounds = [
        [round(spleen_ref_bounds[0][0], 5), spleen_ref_bounds[0][1], spleen_ref_bounds[0][2]],
        [spleen_ref_bounds[1][0], spleen_ref_bounds[1][1], spleen_ref_bounds[1][2]],
    ]
    spleen_overlay_parts = []
    for pid in ("FJ2562", "FJ3420", "FJ3544", "FJ3640", "FJ3641"):
        p = p_by_id.get(pid)
        if not p:
            continue
        if p["system"] == "arterial":
            gid = "overlay_artery"
            summary = "脾动脉起自腹腔干，沿胰上缘迂曲左行至脾门分为终末脾段动脉分支，为脾实质提供富氧血供。"
            clinical = "脾动脉迂曲粗大，易发生脾动脉瘤；外伤性脾破裂行介入栓塞术（SAE）即以脾动脉主干或分支为靶点。"
        else:
            gid = "overlay_vein"
            summary = "脾静脉自脾门出脾后沿胰后方右行，与肠系膜上静脉汇合构成肝门静脉主干。"
            clinical = "胰腺炎或胰体尾肿瘤压迫脾静脉可导致区域性（左侧）门静脉高压与孤立性胃底静脉曲张。"
        spleen_overlay_parts.append(build_part_entry(p, kb_concepts, kb_parts, gid, summary, clinical))
    spleen_overlay_parts = deduplicate_and_merge_overlay_parts(spleen_overlay_parts, p_by_id)
    existing_gids = {g["id"] for g in spleen_m["groups"]}
    for gid in ("overlay_artery", "overlay_vein"):
        if gid not in existing_gids:
            spleen_m["groups"].append(OVERLAY_GROUPS[gid])
    spleen_m["deepPresetLabelZh"] = "脾动静脉与脾门"
    spleen_m["subtitleZh"] = "脾被膜 · 红髓与白髓 · 脾门 · 脾动脉与脾静脉"
    for v in spleen_m["variants"]:
        v["atlasOverlay"] = {
            "sourceBounds": spleen_ref_bounds,
            "clipBounds": spleen_clip_bounds,
            "constrainMode": "hilum-clip",
            "anisotropicFit": True,
            "parts": spleen_overlay_parts,
        }
    spleen_path.write_text(json.dumps(spleen_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"spleen: attached {len(spleen_overlay_parts)} merged & hilum-clipped splenic vessels")

    # 6. EYE: remove misaligned ultra-low-poly BodyParts3D ophthalmic artery (267 verts, floating above orbit)
    # and optic nerve (280 verts, +12mm vertical offset from eyeball center); HRA eyeball GLB already provides
    # 23 high-resolution native ocular structures including optic disc, retina, macula, fovea & Schlemm's canal.
    eye_path = DETAILED_DIR / "eye" / "manifest.json"
    eye_m = json.loads(eye_path.read_text(encoding="utf-8"))
    eye_m["groups"] = [g for g in eye_m["groups"] if g["id"] not in ("overlay_artery", "overlay_nerve")]
    eye_m["deepPresetLabelZh"] = "视网膜 · 黄斑与视神经盘"
    eye_m["subtitleZh"] = "角膜 · 巩膜静脉窦 · 虹膜睫状体 · 晶状体 · 视网膜黄斑与视神经盘"
    for v in eye_m["variants"]:
        v.pop("atlasOverlay", None)
    eye_path.write_text(json.dumps(eye_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("eye: removed misaligned low-poly BodyParts3D retrobulbar overlay")

    # 7. URINARY BLADDER: remove oversized pelvic internal iliac trunks (protruded 70mm outside bladder)
    blad_path = DETAILED_DIR / "urinary-bladder" / "manifest.json"
    blad_m = json.loads(blad_path.read_text(encoding="utf-8"))
    blad_m["groups"] = [g for g in blad_m["groups"] if g["id"] != "overlay_artery"]
    blad_m["deepPresetLabelZh"] = "膀胱三角与输尿管口"
    blad_m["subtitleZh"] = "膀胱顶体底颈 · 逼尿肌 · 膀胱三角与输尿管口"
    for v in blad_m["variants"]:
        v.pop("atlasOverlay", None)
    blad_path.write_text(json.dumps(blad_m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("urinary-bladder: removed oversized pelvic internal iliac trunk overlay")

    # Sync updated subtitles into registry.json
    reg_path = DETAILED_DIR / "registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    updated_subs = {
        "liver": liver_m["subtitleZh"],
        "heart": heart_m["subtitleZh"],
        "pancreas": panc_m["subtitleZh"],
        "kidney": kid_m["subtitleZh"],
        "spleen": spleen_m["subtitleZh"],
        "eye": eye_m["subtitleZh"],
        "urinary-bladder": blad_m["subtitleZh"],
    }
    for o in reg["organs"]:
        if o["id"] in updated_subs:
            o["subtitleZh"] = updated_subs[o["id"]]
        if o["id"] == "liver":
            o["triggerPartIds"] = liver_m["triggerPartIds"]
            o["triggerConceptIds"] = liver_m["triggerConceptIds"]
    reg_path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Updated registry.json subtitles.")


if __name__ == "__main__":
    main()
