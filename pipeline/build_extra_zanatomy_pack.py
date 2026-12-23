#!/usr/bin/env python3
"""
Extract ALL remaining high-value missing Z-Anatomy 3D structures into a dedicated
lightweight GLB pack (`public/models/supplemental-extra.glb`) with sub-millimeter
regional skeletal affine calibration (head, pelvis, left/right upper limb, left/right
lower limb, global trunk) and merge metadata into landmarks.json + landmarks-female.json.

Groups added:
  - cranial_nerve  (12 cranial nerves, brachial/lumbosacral plexuses, sympathetic trunk, cauda equina, falx/tentorium) -> nervous
  - lymph_nodes    (full-body cervical, axillary, mediastinal, abdominal, pelvic, popliteal lymph nodes) -> lymphatic
  - joint_ligament (shoulder, elbow, wrist, hip, pelvis, knee MCL/LCL, ankle ATFL/CFL/deltoid, spine, TMJ ligaments/labra/discs) -> connective
  - viscera_gland  (parotid gland & duct, submandibular duct, parathyroids, pineal gland, ear ossicles, tympanic membrane, cochlea, vestibule) -> digestive/endocrine/sensory
  - fascia_bursa   (greater/lesser omentum, mesocolon, pleura, retinacula, palmar/plantar aponeuroses, thoracolumbar/lata fasciae, key bursae) -> connective/digestive/respiratory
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
from model_metadata import apply_neighbors, apply_supplement_overrides

BLEND = PATHS.blend
ZH_ATLAS = PATHS.male_atlas
EN_ATLAS = PATHS.en_atlas
TA2_CSV = PATHS.ta2_csv
LM_MALE = PATHS.male_landmarks
LM_FEMALE = PATHS.female_landmarks
OUT_EXTRA_GLB = PATHS.supplemental_extra_glb


def norm(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"^\((.*)\)$", r"\1", s)
    s = re.sub(r"\.(l|r|t|j|s|g|i)$", "", s)
    s = re.sub(r"^(left|right)\s+", "", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _lr(zbase, zh_base, en_base, group, system, region, color, desc):
    reg_l = f"{region}_l" if region in ("upper_limb", "lower_limb") else region
    reg_r = f"{region}_r" if region in ("upper_limb", "lower_limb") else region
    return [
        (f"{zbase}.l", f"左{zh_base}", f"Left {en_base}", group, system, reg_l, color, desc),
        (f"{zbase}.r", f"右{zh_base}", f"Right {en_base}", group, system, reg_r, color, desc),
    ]


CURATED_EXTRA_SPECS = [
    # =========================================================================
    # 1. CRANIAL NERVES (I-XII), MAJOR PLEXUSES, AUTONOMIC & DURAL FOLDS
    # =========================================================================
    *_lr("Olfactory nerve (I)", "嗅神经 (CN I)", "olfactory nerve (CN I)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 I 对脑神经，起自鼻腔嗅区黏膜，穿筛板入颅前窝止于嗅球，司嗅觉。"),
    *_lr("Optic nerve (II)", "视神经 (CN II)", "optic nerve (CN II)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 II 对脑神经，由视网膜神经节细胞轴突汇聚而成，经视神经管入颅汇于视交叉，司视觉传导。"),
    *_lr("Oculomotor nerve (III)", "动眼神经 (CN III)", "oculomotor nerve (CN III)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 III 对脑神经，穿海绵窦外侧壁经眶上裂入眶，支配上睑提肌、大部分眼外肌及瞳孔括约肌。"),
    *_lr("Trochlear nerve (IV)", "滑车神经 (CN IV)", "trochlear nerve (CN IV)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 IV 对脑神经，唯一自脑干背侧穿出的最细长脑神经，经眶上裂入眶单独支配上斜肌。"),
    *_lr("Trigeminal nerve (V)", "三叉神经 (CN V)", "trigeminal nerve (CN V)", "cranial_nerve", "nervous", "head", "#e5c14a",
         "第 V 对脑神经（最粗大混合性脑神经），分为眼神经(V1)、上颌神经(V2)、下颌神经(V3)，司头面部感觉与咀嚼肌运动。"),
    *_lr("Ophthalmic nerve", "眼神经 (CN V1)", "ophthalmic nerve (CN V1)", "cranial_nerve", "nervous", "head", "#ebd057",
         "三叉神经第 1 支（纯感觉），经海绵窦外侧壁及眶上裂入眶，司额部、上睑、角膜与鼻背感觉。"),
    *_lr("Maxillary nerve", "上颌神经 (CN V2)", "maxillary nerve (CN V2)", "cranial_nerve", "nervous", "head", "#ebd057",
         "三叉神经第 2 支（纯感觉），经圆孔出颅入翼腭窝，司面中部、上唇、上颌牙与硬腭感觉。"),
    *_lr("Anterior division of mandibular nerve", "下颌神经前干 (CN V3)", "anterior division of mandibular nerve (V3)", "cranial_nerve", "nervous", "head", "#ebd057",
         "三叉神经第 3 支（混合神经，经卵圆孔出颅）前干，发出咀嚼肌运动支及颊神经。"),
    *_lr("Posterior division of mandibular nerve", "下颌神经后干 (CN V3)", "posterior division of mandibular nerve (V3)", "cranial_nerve", "nervous", "head", "#ebd057",
         "下颌神经后干，分为耳颞神经、舌神经与下牙槽神经，司舌前 2/3 一般感觉及下颌牙齿感觉。"),
    *_lr("Mental nerve", "颏神经", "mental nerve", "cranial_nerve", "nervous", "head", "#ebd057",
         "下牙槽神经终支，经颏孔穿出支配下唇及颏部皮肤黏膜感觉。"),
    *_lr("Abducens nerve (VI)", "展神经 (CN VI)", "abducens nerve (CN VI)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 VI 对脑神经，穿海绵窦内颈内动脉外侧经眶上裂入眶支配外直肌；颅内压增高或鼻咽癌侵犯最易受损致内斜视与复视。"),
    *_lr("Facial nerve (VII)", "面神经 (CN VII)", "facial nerve (CN VII)", "cranial_nerve", "nervous", "head", "#e5c14a",
         "第 VII 对脑神经，经内耳门、面神经管出茎乳孔穿腮腺呈扇形分布，支配全部面部表情肌、泪腺/下颌下腺及舌前 2/3 味觉。"),
    *_lr("Chorda tympani", "鼓索神经", "chorda tympani", "cranial_nerve", "nervous", "head", "#f0d96e",
         "面神经重要分支，穿鼓室经岩鼓裂汇入舌神经，传导舌前 2/3 味觉及下颌下腺/舌下腺副交感分泌。"),
    *_lr("Vestibulocochlear nerve (VIII)", "前庭蜗神经 / 位听神经 (CN VIII)", "vestibulocochlear nerve (CN VIII)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 VIII 对脑神经，经内耳道连接内耳与脑桥小脑角，由耳蜗神经（听觉）与前庭神经（平衡觉）组成。"),
    *_lr("Glossopharyngeal nerve (IX)", "舌咽神经 (CN IX)", "glossopharyngeal nerve (CN IX)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 IX 对脑神经，经颈静脉孔出颅，支配咽部感觉、舌后 1/3 味觉/感觉、腮腺分泌及颈动脉窦/体反射。"),
    *_lr("Vagus nerve (X)", "迷走神经 (CN X)", "vagus nerve (CN X)", "cranial_nerve", "nervous", "global", "#e5c14a",
         "第 X 对脑神经，行程最长、分布最广的混合神经，经颈静脉孔下行至胸腹腔，提供绝大部分胸腹腔内脏副交感支配及喉肌运动。"),
    *_lr("Accessory nerve (XI)", "副神经 (CN XI)", "accessory nerve (CN XI)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 XI 对脑神经，经颈静脉孔出颅斜穿颈后三角，支配胸锁乳突肌与斜方肌（颈清扫术重点保护神经）。"),
    *_lr("Hypoglossal nerve (XII)", "舌下神经 (CN XII)", "hypoglossal nerve (CN XII)", "cranial_nerve", "nervous", "head", "#ebd057",
         "第 XII 对脑神经，经舌下神经管出颅支配全部舌内肌及大部分舌外肌；单侧损伤伸舌偏向患侧。"),

    # Brachial plexus & Upper limb core missing nerves
    *_lr("Roots of brachial plexus", "臂丛神经根 (C5–T1)", "roots of brachial plexus", "cranial_nerve", "nervous", "global", "#e6c24a",
         "由 C5–C8 及 T1 脊神经前支组成，穿前、中斜角肌间隙形成臂丛上/中/下干。"),
    *_lr("Superior trunk of brachial plexus", "臂丛上干 (C5–C6)", "superior trunk of brachial plexus", "cranial_nerve", "nervous", "global", "#e6c24a",
         "由 C5–C6 前支汇合而成，受损可致 Erb-Duchenne 麻痹（“侍者小费”畸形）。"),
    *_lr("Middle trunk of brachial plexus", "臂丛中干 (C7)", "middle trunk of brachial plexus", "cranial_nerve", "nervous", "global", "#e6c24a",
         "由 C7 前支独立延续而成，参与构成臂丛外侧束与后束。"),
    *_lr("Inferior trunk of brachial plexus", "臂丛下干 (C8–T1)", "inferior trunk of brachial plexus", "cranial_nerve", "nervous", "global", "#e6c24a",
         "由 C8–T1 前支汇合而成，跨第 1 肋上方，受损致 Klumpke 麻痹（爪形手）。"),
    *_lr("Posterior cord of brachial plexus", "臂丛后束", "posterior cord of brachial plexus", "cranial_nerve", "nervous", "upper_limb", "#e6c24a",
         "位于腋动脉后方，由三干后股汇合而成，发出腋神经与桡神经。"),
    *_lr("Axillary nerve", "腋神经", "axillary nerve", "cranial_nerve", "nervous", "upper_limb", "#ebd057",
         "臂丛后束分支（C5–C6），穿四边孔紧贴肱骨外科颈绕行，支配三角肌与小圆肌；肩关节脱位/外科颈骨折极易损伤致“方肩”。"),
    *_lr("Musculocutaneous nerve", "肌皮神经", "musculocutaneous nerve", "cranial_nerve", "nervous", "upper_limb", "#ebd057",
         "臂丛外侧束终支（C5–C7），穿喙肱肌支配臂前群屈肌（肱二头肌/肱肌），终支为前臂外侧皮神经。"),
    *_lr("Long thoracic nerve", "胸长神经", "long thoracic nerve", "cranial_nerve", "nervous", "global", "#ebd057",
         "起自 C5–C7 根，沿胸侧壁前锯肌表面下行，支配前锯肌；乳腺癌腋窝清扫受损致“翼状肩胛”。"),
    *_lr("Suprascapular nerve", "肩胛上神经", "suprascapular nerve", "cranial_nerve", "nervous", "upper_limb", "#ebd057",
         "起自臂丛上干，经肩胛切迹支配冈上肌与冈下肌。"),
    *_lr("Thoracodorsal nerve", "胸背神经", "thoracodorsal nerve", "cranial_nerve", "nervous", "upper_limb", "#ebd057",
         "臂丛后束分支（C6–C8），伴胸背血管沿腋窝后壁下行支配背阔肌。"),
    *_lr("Dorsal scapular nerve", "肩胛背神经", "dorsal scapular nerve", "cranial_nerve", "nervous", "global", "#ebd057",
         "起自 C5 根，支配肩胛提肌与菱形肌。"),
    *_lr("Anterior interosseous nerve of forearm", "前臂骨间前神经", "anterior interosseous nerve", "cranial_nerve", "nervous", "upper_limb", "#f0d96e",
         "正中神经纯运动支，支配拇长屈肌、示中指指深屈肌与旋前方肌；受损出现典型“OK 手势不能”。"),
    *_lr("Posterior interosseous nerve of forearm", "前臂骨间后神经", "posterior interosseous nerve", "cranial_nerve", "nervous", "upper_limb", "#f0d96e",
         "桡神经深支穿旋后肌后延续，支配前臂伸肌群。"),
    *_lr("Superficial branch of radial nerve", "桡神经浅支", "superficial branch of radial nerve", "cranial_nerve", "nervous", "upper_limb", "#f0d96e",
         "纯感觉支，沿肱桡肌深面下行分布至手背桡侧两指半皮肤。"),

    # Lower limb, Pelvis, Autonomic, Cauda equina & Dural partitions
    *_lr("Obturator nerve", "闭孔神经", "obturator nerve", "cranial_nerve", "nervous", "pelvis", "#e6c24a",
         "腰丛分支（L2–L4），经闭膜管出骨盆，支配大腿内收肌群与股内侧皮肤。"),
    *_lr("Pudendal nerve", "阴部神经", "pudendal nerve", "cranial_nerve", "nervous", "pelvis", "#ebd057",
         "骶丛分支（S2–S4），出梨状肌下孔绕坐骨棘经坐骨小孔入阴部管，为会阴与盆底最重要神经（坐骨棘为阴部神经阻滞定位点）。"),
    *_lr("Superior gluteal nerve", "臀上神经", "superior gluteal nerve", "cranial_nerve", "nervous", "pelvis", "#ebd057",
         "出梨状肌上孔，支配臀中肌、臀小肌与阔筋膜张肌；受损出现 Trendelenburg 步态。"),
    *_lr("Posterior femoral cutaneous nerve", "股后皮神经", "posterior femoral cutaneous nerve", "cranial_nerve", "nervous", "lower_limb", "#f0d96e",
         "经梨状肌下孔出盆腔，支配臀下部、大腿后侧及腘窝皮肤感觉。"),
    *_lr("Saphenous nerve", "隐神经", "saphenous nerve", "cranial_nerve", "nervous", "lower_limb", "#f0d96e",
         "股神经最长皮支，经收肌管穿出伴大隐静脉下行分布于小腿内侧与足内侧缘皮肤。"),
    *_lr("Deep fibular nerve", "腓深神经", "deep fibular nerve", "cranial_nerve", "nervous", "lower_limb", "#ebd057",
         "腓总神经终支，支配小腿前群伸肌与足背肌，并司第 1–2 趾蹼间虎口区皮肤感觉。"),
    *_lr("Superficial fibular nerve", "腓浅神经", "superficial fibular nerve", "cranial_nerve", "nervous", "lower_limb", "#ebd057",
         "腓总神经终支，支配腓骨长、短肌及小腿外侧和大部分足背皮肤。"),
    *_lr("Sural nerve", "腓肠神经", "sural nerve", "cranial_nerve", "nervous", "lower_limb", "#f0d96e",
         "伴小隐静脉沿跟腱外侧下行至外踝后方，临床最常用的神经活检与自体神经移植供体神经。"),
    *_lr("Sympathetic trunk", "交感干", "sympathetic trunk", "cranial_nerve", "nervous", "global", "#e0b83e",
         "位于脊柱两侧、纵贯颅底至尾骨的自主神经链，串联颈、胸、腰、骶交感神经节，调控全身血管与内脏交感活动。"),
    *_lr("Ganglia of sympathetic trunk", "交感干神经节", "ganglia of sympathetic trunk", "cranial_nerve", "nervous", "global", "#d9ae34",
         "椎旁交感神经节链（含颈上/中/星状神经节及胸腰骶节），为节前与节后交感纤维换元站。"),
    ("Cauda equina", "马尾神经", "Cauda equina", "cranial_nerve", "nervous", "global", "#ebd057",
     "成人脊髓止于 L1–L2 下缘，其下方 L2–Co 神经根在硬膜囊内垂直下行形似马尾；椎间盘巨大型突出压迫致马尾综合征（鞍区麻木、二便障碍）。"),
    ("Falx cerebri", "大脑镰", "Falx cerebri", "cranial_nerve", "nervous", "head", "#cfc9bd",
     "硬脑膜内层折叠伸入大脑纵裂形成的镰刀状隔膜，上缘含上矢状窦、下缘含下矢状窦，限制大脑半球横向移位。"),
    *_lr("Tentorium cerebelli", "小脑幕", "tentorium cerebelli", "cranial_nerve", "nervous", "head", "#cfc9bd",
         "分隔大脑枕叶与小脑的帐篷状硬脑膜皱襞，前缘围成小脑幕切迹（小脑幕切迹疝/海马钩回疝发生部位！）。"),

    # =========================================================================
    # 2. MAJOR JOINT LIGAMENTS, LABRA, DISCS & SPINAL LIGAMENTS
    # =========================================================================
    # Shoulder & Sternoclavicular
    *_lr("Acromioclavicular ligament", "肩锁韧带", "acromioclavicular ligament", "joint_ligament", "connective", "upper_limb", "#a5ccc3",
         "加强肩锁关节上部稳定性，与喙锁韧带共同防止锁骨外侧端上翘脱位。"),
    *_lr("Coraco-acromial ligament", "喙肩韧带", "coraco-acromial ligament", "joint_ligament", "connective", "upper_limb", "#a5ccc3",
         "架于喙突与肩峰之间构成喙肩弓，防止肱骨头向上脱位（肩峰下撞击综合征核心解剖结构）。"),
    *_lr("Coracohumeral ligament", "喙肱韧带", "coracohumeral ligament", "joint_ligament", "connective", "upper_limb", "#a5ccc3",
         "起自喙突止于肱骨大小结节，加强肩关节囊上部并在垂臂时悬吊肱骨头。"),
    *_lr("Superior glenohumeral ligament", "盂肱上韧带", "superior glenohumeral ligament", "joint_ligament", "connective", "upper_limb", "#9dc7bd",
         "加强肩关节前上部，限制垂臂时肱骨头向下移位。"),
    *_lr("Middle glenohumeral ligament", "盂肱中韧带", "middle glenohumeral ligament", "joint_ligament", "connective", "upper_limb", "#9dc7bd",
         "肩外展 45° 时提供关键前方稳定性，防止肩关节前脱位。"),
    *_lr("Inferior glenohumeral ligament", "盂肱下韧带", "inferior glenohumeral ligament", "joint_ligament", "connective", "upper_limb", "#9dc7bd",
         "呈吊床状支撑肩关节前下部，为外展外旋位抗前脱位的最重要静力稳定结构（Bankart 损伤常累及）。"),
    *_lr("Glenoid labrum", "肩关节盂唇", "glenoid labrum", "joint_ligament", "connective", "upper_limb", "#b2d3cb",
         "附着于肩胛盂周缘的纤维软骨环，加深关节盂；上方撕裂称 SLAP 损伤，前下方撕裂称 Bankart 损伤。"),
    *_lr("Costoclavicular ligament", "肋锁韧带", "costoclavicular ligament", "joint_ligament", "connective", "global", "#a5ccc3",
         "连接第 1 肋软骨与锁骨内侧端下方，为胸锁关节最强稳定韧带。"),
    *_lr("Anterior sternoclavicular ligament", "胸锁前韧带", "anterior sternoclavicular ligament", "joint_ligament", "connective", "global", "#a5ccc3",
         "加固胸锁关节前面，防止锁骨胸骨端向前上方移位。"),
    *_lr("Posterior sternoclavicular ligament", "胸锁后韧带", "posterior sternoclavicular ligament", "joint_ligament", "connective", "global", "#a5ccc3",
         "加固胸锁关节后面，防止锁骨向纵隔大血管方向后脱位。"),
    *_lr("Articular disc of sternoclavicular joint", "胸锁关节盘", "articular disc of sternoclavicular joint", "joint_ligament", "connective", "global", "#b8d6cf",
         "将胸锁关节腔分为内外两半的纤维软骨盘，缓冲上肢传向躯干的轴向冲击。"),

    # Elbow, Forearm & Wrist
    *_lr("Annular ligament of radius", "桡骨环状韧带", "annular ligament of radius", "joint_ligament", "connective", "upper_limb", "#a5ccc3",
         "环绕桡骨头并与尺骨桡切迹构成骨纤维环，允许前臂旋前旋后；幼儿牵拉上肢易致桡骨头半脱位（牵拉肘）。"),
    *_lr("Ulnar collateral ligament", "肘尺侧副韧带 (UCL)", "ulnar collateral ligament of elbow", "joint_ligament", "connective", "upper_limb", "#9dc7bd",
         "起自肱骨内上髁呈扇形止于尺骨冠突与鹰嘴，抗肘关节外翻应力（投掷运动员 Tommy John 手术重建对象）。"),
    *_lr("Radial collateral ligament", "肘桡侧副韧带 (RCL)", "radial collateral ligament of elbow", "joint_ligament", "connective", "upper_limb", "#9dc7bd",
         "起自肱骨外上髁向下与环状韧带融合，提供肘外侧抗内翻与后外侧旋转稳定。"),
    *_lr("Interosseous membrane of forearm", "前臂骨间膜", "interosseous membrane of forearm", "joint_ligament", "connective", "upper_limb", "#c5d9d4",
         "连接桡尺骨干的坚韧纤维膜，将手部传来的轴向负荷从桡骨传导至尺骨，并分隔前臂前后肌群。"),
    *_lr("Articular disc of distal radio-ulnar joint", "下尺桡关节盘 (TFCC)", "articular disc of distal radio-ulnar joint (TFCC)", "joint_ligament", "connective", "upper_limb", "#b8d6cf",
         "三角纤维软骨复合体核心成分，隔开尺骨头与腕骨并维持下尺桡关节稳定。"),
    *_lr("Flexor retinaculum of wrist", "腕横韧带（腕屈肌支持带）", "flexor retinaculum of wrist (transverse carpal ligament)", "joint_ligament", "connective", "upper_limb", "#b5d2ca",
         "横跨腕骨沟前方构成腕管顶壁，其深面通过正中神经与 9 条屈指肌腱；增厚卡压即导致腕管综合征！"),
    *_lr("Radial collateral ligament of wrist joint", "腕桡侧副韧带", "radial collateral ligament of wrist", "joint_ligament", "connective", "upper_limb", "#a5ccc3",
         "连于桡骨茎突与手舟骨，限制腕关节过度尺偏。"),
    *_lr("Ulnar collateral ligament of wrist joint", "腕尺侧副韧带", "ulnar collateral ligament of wrist", "joint_ligament", "connective", "upper_limb", "#a5ccc3",
         "连于尺骨茎突与三角骨/豌豆骨，限制腕关节过度桡偏。"),

    # Hip & Pelvis
    *_lr("Descending part of iliofemoral ligament", "髂股韧带降部 (Y 形韧带)", "descending part of iliofemoral ligament", "joint_ligament", "connective", "pelvis", "#9dc7bd",
         "人体最坚韧韧带之一（Bigelow Y 形韧带），限制髋关节过伸，使直立位无需持续肌力即可锁定髋关节。"),
    *_lr("Transverse part of iliofemoral ligament", "髂股韧带横部", "transverse part of iliofemoral ligament", "joint_ligament", "connective", "pelvis", "#9dc7bd",
         "髂股韧带外上束，限制髋关节过度外旋与内收。"),
    *_lr("Pubofemoral ligament", "耻股韧带", "pubofemoral ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "位于髋关节前下方，限制髋关节过度外展与过伸。"),
    *_lr("Ischiofemoral ligament", "坐股韧带", "ischiofemoral ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "位于髋关节后方螺旋状加强关节囊，限制髋关节过度内旋与过伸。"),
    *_lr("Ligament of head of femur", "股骨头韧带（圆韧带）", "ligament of head of femur", "joint_ligament", "connective", "pelvis", "#b2d3cb",
         "连于髋臼切迹与股骨头凹，内含闭孔动脉髋臼支参与股骨头血供。"),
    *_lr("Acetabular labrum", "髋臼唇", "acetabular labrum", "joint_ligament", "connective", "pelvis", "#b2d3cb",
         "附于髋臼缘的纤维软骨环，加深髋臼并维持关节内负压密封效应（髋关节撞击 FAI 常致盂唇撕裂）。"),
    *_lr("Transverse acetabular ligament", "髋臼横韧带", "transverse acetabular ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "架于髋臼切迹两端将切迹围成骨纤维孔，供血管神经穿入髋关节。"),
    *_lr("Obturator membrane", "闭孔膜", "obturator membrane", "joint_ligament", "connective", "pelvis", "#c5d9d4",
         "封闭大部分闭孔的致密纤维膜，前上方留有闭膜管供闭孔血管神经通过。"),
    *_lr("Sacrotuberous ligament", "骶结节韧带", "sacrotuberous ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "连于骶尾骨外侧缘与坐骨结节，与骶棘韧带共同围成坐骨大孔与坐骨小孔，防止骶骨上端在负重时前倾。"),
    *_lr("Sacrospinous ligament", "骶棘韧带", "sacrospinous ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "呈三角形连于骶尾骨缘与坐骨棘，分隔坐骨大孔与坐骨小孔。"),
    *_lr("Anterior sacro-iliac ligament", "骶髂前韧带", "anterior sacro-iliac ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "覆盖骶髂关节前面，加固骨盆后环稳定。"),
    *_lr("Posterior sacro-iliac ligament", "骶髂后韧带", "posterior sacro-iliac ligament", "joint_ligament", "connective", "pelvis", "#a5ccc3",
         "位于骶髂关节后方，为传递躯干重量至下肢的核心张力韧带。"),
    ("Interpubic disc", "耻骨间盘（耻骨联合纤维软骨）", "Interpubic disc", "joint_ligament", "connective", "pelvis", "#b8d6cf",
     "位于左右耻骨联合面之间的纤维软骨盘，缓冲骨盆前环剪切与压力负荷。"),

    # Knee (complementing existing ACL/PCL/Menisci) & Leg & Ankle/Foot
    *_lr("Superficial part of tibial collateral ligament", "膝内侧副韧带浅部 (MCL)", "superficial tibial collateral ligament (MCL)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "起自股骨内上髁止于胫骨内侧干骺端，是膝关节抗外翻应力的首要稳定结构（膝外翻伤与“不幸三联征”常累及）。"),
    *_lr("Deep part of tibial collateral ligament", "膝内侧副韧带深部 (MCL 深层)", "deep tibial collateral ligament", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "与膝关节囊及内侧半月板边缘紧密融合，因此内侧半月板更易伴发撕裂。"),
    *_lr("Fibular collateral ligament", "膝外侧副韧带 (LCL)", "fibular collateral ligament (LCL)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "呈圆索状连于股骨外上髁与腓骨头，独立于外侧半月板之外，抗膝内翻应力。"),
    *_lr("Transverse ligament of knee", "膝横韧带", "transverse ligament of knee", "joint_ligament", "connective", "lower_limb", "#a5ccc3",
         "连接内外侧半月板前角，协同半月板在屈伸时同步滑动。"),
    *_lr("Oblique popliteal ligament", "腘斜韧带", "oblique popliteal ligament", "joint_ligament", "connective", "lower_limb", "#a5ccc3",
         "半膜肌腱反折延伸而成，加强膝关节囊后壁并防止过伸。"),
    *_lr("Interosseous membrane of leg", "小腿骨间膜", "interosseous membrane of leg", "joint_ligament", "connective", "lower_limb", "#c5d9d4",
         "连接胫腓骨干的坚韧纤维膜，分隔小腿前群与后群肌室。"),
    *_lr("Anterior talofibular ligament", "距腓前韧带 (ATFL)", "anterior talofibular ligament (ATFL)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "踝关节外侧最薄弱、最常在足内翻跖屈崴脚时撕裂的韧带（约占踝扭伤 80% 以上！）。"),
    *_lr("Calcaneofibular ligament", "跟腓韧带 (CFL)", "calcaneofibular ligament (CFL)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "起自外踝尖斜向后下止于跟骨外侧面，跨踝与距下两关节，背屈内翻位易受损。"),
    *_lr("Posterior talofibular ligament", "距腓后韧带 (PTFL)", "posterior talofibular ligament (PTFL)", "joint_ligament", "connective", "lower_limb", "#a5ccc3",
         "踝外侧副韧带中最强壮的一束，限制距骨向后脱位。"),
    *_lr("Tibionavicular ligament", "胫舟韧带（踝三角韧带前部）", "tibionavicular ligament (deltoid)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "踝内侧三角韧带前束，起自内踝止于足舟骨，强力抗足外翻。"),
    *_lr("Tibiocalcaneal ligament", "胫跟韧带（踝三角韧带中部）", "tibiocalcaneal ligament (deltoid)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "踝内侧三角韧带垂直束，止于跟骨载距突，维持内侧纵弓与距下稳定。"),
    *_lr("Posterior tibiotalar ligament", "胫距后韧带（踝三角韧带深后部）", "posterior tibiotalar ligament (deltoid)", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "踝内侧三角韧带最强深层束，稳定踝穴内侧。"),
    *_lr("Anterior tibiofibular ligament", "下胫腓前韧带 (AITFL)", "anterior inferior tibiofibular ligament", "joint_ligament", "connective", "lower_limb", "#a5ccc3",
         "维持下胫腓联合稳定，高位踝扭伤（外旋伤）常累及。"),
    *_lr("Posterior tibiofibular ligament", "下胫腓后韧带 (PITFL)", "posterior inferior tibiofibular ligament", "joint_ligament", "connective", "lower_limb", "#a5ccc3",
         "加固下胫腓联合后方并加深踝穴后缘。"),
    *_lr("Long plantar ligament", "足底长韧带", "long plantar ligament", "joint_ligament", "connective", "lower_limb", "#a5ccc3",
         "足底最长的坚韧韧带，起自跟骨止于跖骨底，为维持足外侧纵弓核心结构。"),
    *_lr("Plantar calcaneonavicular ligament", "跟舟足底韧带（弹簧韧带）", "plantar calcaneonavicular (spring) ligament", "joint_ligament", "connective", "lower_limb", "#9dc7bd",
         "托承距骨头下方，维持足内侧纵弓的核心韧带，松弛可导致扁平足。"),

    # Spine & TMJ
    ("Anterior longitudinal ligament", "前纵韧带", "Anterior longitudinal ligament", "joint_ligament", "connective", "global", "#a5ccc3",
     "纵行于全部椎体与椎间盘前面（自枕骨底至骶骨），宽而坚韧，防止脊柱过度后伸与椎间盘前突。"),
    ("Posterior longitudinal ligament", "后纵韧带", "Posterior longitudinal ligament", "joint_ligament", "connective", "global", "#a5ccc3",
     "位于椎管内椎体后面，中线较厚而两侧薄弱（故腰椎间盘突出多向后外侧压迫神经根）；骨化称 OPLL。"),
    ("Ligamenta flava", "黄韧带", "Ligamenta flava", "joint_ligament", "connective", "global", "#c8bf8c",
     "富含弹性纤维呈淡黄色，连接相邻椎弓板围成椎管后壁；肥厚钙化是腰椎管狭窄症的重要病因，腰穿针需穿透此韧带！"),
    ("Supraspinous ligament", "棘上韧带", "Supraspinous ligament", "joint_ligament", "connective", "global", "#a5ccc3",
     "连于 C7 至骶骨各棘突尖端的纤维索，限制脊柱过度前屈。"),
    ("Interspinous ligaments", "棘间韧带", "Interspinous ligaments", "joint_ligament", "connective", "global", "#a5ccc3",
     "连接相邻棘突之间的薄层纤维膜，腰穿进针依次经棘上、棘间与黄韧带。"),
    ("Nuchal ligament", "项韧带", "Nuchal ligament", "joint_ligament", "connective", "head", "#a5ccc3",
     "棘上韧带在颈部向后扩展而成的三角形纤维板，起自枕外隆凸至 C7 棘突，提供颈肌附着并稳定头颈。"),
    *_lr("Articular disc of temporomandibular joint", "颞下颌关节盘 (TMJ)", "articular disc of temporomandibular joint", "joint_ligament", "connective", "head", "#b8d6cf",
         "双凹形纤维软骨盘，将颞下颌关节分为上滑动、下铰链两腔；前移位可致弹响与张口受限（TMD）。"),
    *_lr("Lateral temporomandibular ligament", "颞下颌外侧韧带", "lateral temporomandibular ligament", "joint_ligament", "connective", "head", "#a5ccc3",
         "加固颞下颌关节囊外侧面，防止下颌髁突向后下脱位。"),
    *_lr("Sphenomandibular ligament", "蝶下颌韧带", "sphenomandibular ligament", "joint_ligament", "connective", "head", "#a5ccc3",
         "连于蝶骨角棘与下颌小舌，为下牙槽神经阻滞麻醉重要深面毗邻标志。"),
    *_lr("Stylomandibular ligament", "茎突下颌韧带", "stylomandibular ligament", "joint_ligament", "connective", "head", "#a5ccc3",
         "连于茎突与下颌角后缘，分隔腮腺与下颌下腺。"),

    # =========================================================================
    # 3. SALIVARY GLANDS, ENDOCRINE GLANDS & MIDDLE/INNER EAR (感官与腺体遗漏)
    # =========================================================================
    *_lr("Parotid gland", "腮腺", "parotid gland", "viscera_gland", "digestive", "head", "#cfa678",
         "人体最大唾液腺，位于外耳道前下方下颌后窝内；面神经主干穿行其内形成“面神经丛”，腮腺手术核心警戒解剖！"),
    *_lr("Parotid duct", "腮腺管（Stensen 管）", "parotid duct (Stensen's duct)", "viscera_gland", "digestive", "head", "#d6b286",
         "自腮腺前缘发出，横跨咬肌表面、穿颊肌开口于上颌第 2 磨牙相对颊黏膜乳头。"),
    *_lr("Accessory parotid gland", "副腮腺", "accessory parotid gland", "viscera_gland", "digestive", "head", "#cfa678",
         "位于腮腺管上方咬肌浅面的独立副腺叶（约见于 20% 正常人）。"),
    *_lr("Submandibular duct", "下颌下腺管（Wharton 管）", "submandibular duct (Wharton's duct)", "viscera_gland", "digestive", "head", "#d6b286",
         "自下颌下腺深部前行于口底舌下肉阜开口；因走行自下而上且分泌较黏稠，最易发生涎石阻塞。"),
    *_lr("Superior parathyroid gland", "上甲状旁腺", "superior parathyroid gland", "viscera_gland", "endocrine", "global", "#d9a54c",
         "位于甲状腺侧叶背面中上 1/3 交界处，分泌甲状旁腺激素（PTH）调控血钙平衡（甲状腺手术需原位保留血供）。"),
    *_lr("Inferior parathyroid gland", "下甲状旁腺", "inferior parathyroid gland", "viscera_gland", "endocrine", "global", "#d9a54c",
         "位于甲状腺下极背侧、喉返神经与甲状腺下动脉交叉附近，解剖位置变异度较上甲状旁腺更大。"),
    ("Pineal gland", "松果体", "Pineal gland", "viscera_gland", "endocrine", "head", "#d9a54c",
     "位于间脑后上方（四叠体上丘上方、第三脑室后壁），分泌褪黑素调控昼夜节律；成人常钙化可作头颅 CT 中线标志。"),
    *_lr("Tympanic membrane", "鼓膜", "tympanic membrane", "viscera_gland", "sensory", "head", "#b9cfd9",
         "分隔外耳道与中耳鼓室的半透明椭圆形薄膜，将声波振动传递至锤骨柄。"),
    *_lr("Malleus", "锤骨", "malleus", "viscera_gland", "sensory", "head", "#e2d9ba",
         "中耳三块听小骨中最外侧一块，锤骨柄附于鼓膜内面，头与砧骨相关节。"),
    *_lr("Incus", "砧骨", "incus", "viscera_gland", "sensory", "head", "#e2d9ba",
         "中耳听骨链中间骨，连接锤骨与镫骨，起杠杆放大声波振动的作用。"),
    *_lr("Stapes", "镫骨", "stapes", "viscera_gland", "sensory", "head", "#e2d9ba",
         "人体最小骨骼，镫骨底板嵌于前庭窗（卵圆窗）内，将机械振动传入内耳外淋巴。"),
    *_lr("Cochlea", "耳蜗", "cochlea", "viscera_gland", "sensory", "head", "#a9c5d4",
         "内耳骨迷路前部呈 2.5–2.75 圈蜗牛壳状骨管，内含螺旋器（Corti 器），负责听觉换能。"),
    *_lr("Vestibule", "内耳前庭", "vestibule of inner ear", "viscera_gland", "sensory", "head", "#a9c5d4",
         "位于耳蜗与半规管之间的内耳骨迷路中央膨大腔，内含椭圆囊与球囊，感受直线加速度与重力平衡。"),

    # =========================================================================
    # 4. OMENTA, PLEURA, CORE FASCIAE, RETINACULA & CLINICAL BURSAE (按需可选包)
    # =========================================================================
    ("Greater omentum", "大网膜", "Greater omentum", "fascia_bursa", "digestive", "abdomen", "#d6b97a",
     "连于胃大弯与横结肠之间的四层腹膜围裙状皱襞，富含脂肪与巨噬细胞，腹腔感染时可游走包裹病灶（“腹腔警察”）。"),
    ("Lesser omentum", "小网膜", "Lesser omentum", "fascia_bursa", "digestive", "abdomen", "#d6b97a",
     "连于肝门与胃小弯、十二指肠上部（肝胃韧带 + 肝十二指肠韧带）；右侧游离缘内含门静脉、肝固有动脉与胆总管（肝蒂）！"),
    ("Mesocolon", "结肠系膜", "Mesocolon", "fascia_bursa", "digestive", "abdomen", "#cfb276",
     "将横结肠与乙状结肠悬系于腹后壁的双层腹膜结构，内含结肠血管、淋巴结与自主神经。"),
    ("Meso-appendix", "阑尾系膜", "Meso-appendix", "fascia_bursa", "digestive", "abdomen", "#cfb276",
     "三角形双层腹膜皱襞，其游离缘内含阑尾动脉（阑尾切除术需结扎处）。"),
    ("Pleura", "胸膜（壁胸膜与脏胸膜）", "Pleura", "fascia_bursa", "respiratory", "global", "#b4ccd4",
     "覆盖肺表面与胸壁内面的浆膜囊，两层间的密闭负压胸膜腔维持肺膨胀；积气/积液即成气胸/胸腔积液。"),
    *_lr("Extensor retinaculum of wrist", "腕伸肌支持带", "extensor retinaculum of wrist", "fascia_bursa", "connective", "upper_limb", "#cfc8b8",
         "腕背侧深筋膜增厚带，分隔为 6 个骨纤维鞘固定伸肌腱；第 1 鞘狭窄即桡骨茎突狭窄性腱鞘炎（De Quervain 病）。"),
    *_lr("Flexor retinaculum of ankle", "踝屈肌支持带（分裂韧带）", "flexor retinaculum of ankle", "fascia_bursa", "connective", "lower_limb", "#cfc8b8",
         "连于内踝与跟骨构成跗管顶壁，其深面依次通过胫骨后肌腱、趾长屈肌腱、胫后血管、胫神经与拇长屈肌腱（跗管综合征）。"),
    *_lr("Superior extensor retinaculum of ankle", "踝伸肌上支持带", "superior extensor retinaculum of ankle", "fascia_bursa", "connective", "lower_limb", "#cfc8b8",
         "跨越踝前方胫腓骨下端，约束小腿前群伸肌腱防止弓弦隆起。"),
    *_lr("Inferior extensor retinaculum of ankle", "踝伸肌下支持带", "inferior extensor retinaculum of ankle", "fascia_bursa", "connective", "lower_limb", "#cfc8b8",
         "呈“Y”形位于足背近端，固定趾长伸肌、拇长伸肌与胫骨前肌腱。"),
    *_lr("Palmar aponeurosis", "掌腱膜", "palmar aponeurosis", "fascia_bursa", "connective", "upper_limb", "#d6d0c2",
         "掌心中央三角形致密纤维腱膜，保护深面神经血管与屈肌腱；纤维挛缩即掌腱膜挛缩症（Dupuytren 病）。"),
    *_lr("Plantar aponeurosis", "跖腱膜（足底筋膜）", "plantar aponeurosis (plantar fascia)", "fascia_bursa", "connective", "lower_limb", "#d6d0c2",
         "起自跟骨结节向前呈扇形止于趾底，支撑足纵弓（绞盘机制）；跟骨止点劳损即足底筋膜炎。"),
    *_lr("Posterior layer of thoracolumbar fascia", "胸腰筋膜后层", "posterior layer of thoracolumbar fascia", "fascia_bursa", "connective", "global", "#d0cab8",
         "覆盖竖脊肌表面的致密菱形筋膜，连接背阔肌、臀大肌与腹横肌，传递核心与下肢张力。"),
    *_lr("Fascia lata", "阔筋膜（含髂胫束）", "fascia lata", "fascia_bursa", "connective", "lower_limb", "#cec8b8",
         "包绕大腿肌群的致密深筋膜鞘，外侧增厚形成髂胫束（ITB），稳定膝外侧。"),
    *_lr("Clavipectoral fascia", "锁胸筋膜", "clavipectoral fascia", "fascia_bursa", "connective", "global", "#cfc9bb",
         "位于胸大肌深面、锁骨下肌与胸小肌之间，有头静脉、胸肩峰动脉与胸外侧神经穿行。"),
    *_lr("Subacromial bursa", "肩峰下滑囊", "subacromial bursa", "fascia_bursa", "connective", "upper_limb", "#9ec5cf",
         "位于肩峰/喙肩弓与冈上肌腱之间，减少肩外展摩擦；肩袖损伤/撞击常伴滑囊炎。"),
    *_lr("Suprapatellar bursa", "髌上囊", "suprapatellar bursa", "fascia_bursa", "connective", "lower_limb", "#9ec5cf",
         "位于股四头肌腱深面、股骨下端前方，与膝关节腔直接相通，膝关节积液时最先肿胀膨隆（浮髌试验阳性）。"),
    *_lr("Anserine bursa", "鹅足滑囊", "anserine bursa", "fascia_bursa", "connective", "lower_limb", "#9ec5cf",
         "位于胫骨内上侧鹅足腱（缝匠肌/股薄肌/半腱肌）深面，跑者及膝骨关节炎患者常见内侧疼痛压痛点。"),
    *_lr("Trochanteric bursa of gluteus maximus muscle", "股骨大转子滑囊", "trochanteric bursa", "fascia_bursa", "connective", "lower_limb", "#9ec5cf",
         "位于臀大肌/髂胫束与股骨大转子外侧面之间，大转子疼痛综合征（GTPS）常见病变滑囊。"),
    *_lr("Common flexor tendon sheath", "腕屈肌总腱鞘（尺侧囊）", "common flexor tendon sheath", "fascia_bursa", "connective", "upper_limb", "#a6cbd4",
         "包绕腕管内 8 条指浅/深屈肌腱的滑膜囊，向远端延续至小指屈肌腱鞘。"),

    # =========================================================================
    # 5. FINE PHARYNX, LARYNX, TONGUE & NASAL CAVITY ENT ADDITIONS
    # =========================================================================
    *_lr("Quadrangular membrane", "方形膜（喉前庭弹性膜）", "quadrangular membrane", "pharynx", "connective", "larynx_pharynx", "#c9b8d4",
         "位于喉前庭两侧黏膜深面的弹性纤维膜：前连会厌软骨外缘，后连杓状与小角软骨；游离上缘形成杓会厌襞，游离下缘增厚形成前庭韧带（室襞/假声带支架）！"),
    *_lr("Cricopharyngeal ligament", "环咽韧带", "cricopharyngeal ligament", "pharynx", "connective", "larynx_pharynx", "#b8d2cb",
         "连于环状软骨板背面与食管纵肌上端之间的中线韧带，固定喉咽与食管上端过渡区。"),
    ("Tongue", "舌体（舌背与舌根黏膜）", "Tongue", "pharynx", "digestive", "head", "#cf7b84",
     "位于口腔底与口咽前壁的肌性黏膜器官：前 2/3 为舌体（三叉神经舌神经司一般感觉、鼓索司味觉），后 1/3 为舌根（舌咽神经支配，含舌扁桃体，向后隔会厌谷紧邻会厌）！"),
    ("Mucosa of nasal cavity", "鼻腔黏膜（鼻道与后鼻孔）", "Mucosa of nasal cavity", "pharynx", "respiratory", "head", "#d68c94",
     "衬于鼻腔壁与上中下鼻甲表面的呼吸区/嗅区黏膜，向后经后鼻孔直接延续为鼻咽黏膜；下鼻道外侧壁有鼻泪管开口，中鼻道有额窦/前筛窦/上颌窦开口。"),
    ("Sinus of sphenoid bone", "蝶窦（鼻旁窦）", "Sphenoid sinus", "pharynx", "respiratory", "head", "#b4ccd9",
     "位于蝶骨体内的成对含气鼻旁窦，向下紧贴鼻咽顶壁（腺样体与咽隐窝上方），上方紧邻垂体窝与视交叉，两侧紧贴海绵窦与颈内动脉（经鼻蝶入路垂体手术通道）！"),
    ("Sinus of frontal bone", "额窦（鼻旁窦）", "Frontal sinus", "pharynx", "respiratory", "head", "#b4ccd9",
     "位于眉弓深面额骨鳞部内的含气鼻旁窦，经额隐窝/鼻额管开口于中鼻道。"),
    *_lr("Superior thyroid vein", "甲状腺上静脉", "superior thyroid vein", "head_vein", "venous", "larynx_pharynx", "#4c79b3",
         "与甲状腺上动脉伴行，引流甲状腺上极与喉部静脉血直接注入颈内静脉。"),
    *_lr("Anterior jugular vein", "颈前静脉", "anterior jugular vein", "head_vein", "venous", "larynx_pharynx", "#5482bc",
         "起自颏下区沿颈前正中线两侧浅面下行，于胸骨上间隙内借颈静脉弓与对侧交通（低位气管切开术需注意避开出血）。"),
    ("Posterior septal branches of sphenopalatine artery.l", "左蝶腭动脉鼻后中隔支", "Left posterior septal branches of sphenopalatine artery", "head_artery", "arterial", "head", "#cf484c",
     "经蝶腭孔入鼻腔跨越蝶窦前壁走行于鼻中隔后部，向前下参与 Kiesselbach 丛；是顽固性后鼻出血电凝/结扎止血的核心责任动脉！"),
    ("Posterior septal branches of sphenopalatine artery.r", "右蝶腭动脉鼻后中隔支", "Right posterior septal branches of sphenopalatine artery", "head_artery", "arterial", "head", "#cf484c",
     "经蝶腭孔入鼻腔跨越蝶窦前壁走行于鼻中隔后部，向前下参与 Kiesselbach 丛；是顽固性后鼻出血电凝/结扎止血的核心责任动脉！"),
    ("Posterior lateral nasal branches of sphenopalatine artery..l", "左蝶腭动脉鼻后外侧支", "Left posterior lateral nasal branches of sphenopalatine artery", "head_artery", "arterial", "head", "#cf484c",
     "分布于鼻腔外侧壁与中、下鼻甲黏膜的主要供血动脉，鼻内镜下蝶腭动脉结扎术靶血管。"),
    ("Posterior lateral nasal branches of sphenopalatine artery..r", "右蝶腭动脉鼻后外侧支", "Right posterior lateral nasal branches of sphenopalatine artery", "head_artery", "arterial", "head", "#cf484c",
     "分布于鼻腔外侧壁与中、下鼻甲黏膜的主要供血动脉，鼻内镜下蝶腭动脉结扎术靶血管。"),
]


# Chinese translation helper for all remaining Z-Anatomy lymphoid nodes
LYMPH_ZH_DICT = {
    "anterior axillary nodes": "腋窝前群（胸肌）淋巴结",
    "posterior axillary nodes": "腋窝后群（肩胛下）淋巴结",
    "lateral axillary nodes": "腋窝外侧（肱）淋巴结",
    "central axillary nodes": "腋窝中央群淋巴结",
    "apical axillary nodes": "腋窝尖群淋巴结",
    "interpectoral nodes": "胸肌间（Rotter）淋巴结",
    "infraclavicular nodes": "锁骨下淋巴结",
    "cubital nodes": "肘淋巴结",
    "brachial nodes": "肱淋巴结",
    "jugulodigastric node": "颈静脉二腹肌淋巴结（扁桃体淋巴结）",
    "jugulo-omohyoid node": "颈静脉肩胛舌骨肌淋巴结",
    "inferior deep lateral cervical nodes": "颈外侧深下淋巴结（锁骨上淋巴结）",
    "superior deep lateral cervical nodes": "颈外侧深上淋巴结",
    "anterior inferior jugular nodes": "颈前下深淋巴结",
    "lateral superior jugular node": "颈上外侧淋巴结",
    "superficial cervical nodes": "颈浅淋巴结",
    "paratracheal cervical nodes": "颈部气管旁淋巴结",
    "paratracheal thoracic nodes": "胸部气管旁淋巴结",
    "retropharyngeal nodes": "咽后淋巴结",
    "submandibular nodes": "下颌下淋巴结",
    "submental nodes": "颏下淋巴结",
    "superficial parotid nodes": "腮腺浅淋巴结",
    "intraglandular parotid nodes": "腮腺深（腺内）淋巴结",
    "mastoid nodes": "乳突（耳后）淋巴结",
    "occipital nodes": "枕淋巴结",
    "infra-auricular nodes": "耳下淋巴结",
    "mandibular node": "下颌淋巴结",
    "bucinator node": "颊淋巴结",
    "nasolabial node": "鼻唇淋巴结",
    "brachiocephalic nodes": "头臂（前纵隔）淋巴结",
    "parasternal nodes": "胸骨旁（内乳）淋巴结",
    "intercostal nodes": "肋间淋巴结",
    "inferior tracheobronchial nodes": "气管支气管下（隆突下）淋巴结",
    "superior tracheobronchial nodes": "气管支气管上淋巴结",
    "bronchopulmonary nodes": "支气管肺（肺门）淋巴结",
    "intrapulmonary nodes": "肺内淋巴结",
    "pulmonary nodes": "肺淋巴结",
    "juxta-oesophageal nodes": "食管旁淋巴结",
    "lateral pericardial nodes": "心包外侧淋巴结",
    "prepericardial nodes": "心包前淋巴结",
    "inferior diaphragmatic nodes": "膈下淋巴结",
    "superior diaphragmatic nodes": "膈上淋巴结",
    "node of arch of azygos vein": "奇静脉弓淋巴结",
    "node of ligamentum arteriosum": "动脉韧带淋巴结",
    "coeliac nodes": "腹腔干淋巴结",
    "left gastric nodes": "胃左淋巴结",
    "right gastric nodes": "胃右淋巴结",
    "left gastro-omental nodes": "胃网膜左淋巴结",
    "right gastro-omental nodes": "胃网膜右淋巴结",
    "pyloric nodes": "幽门淋巴结",
    "suprapyloric node": "幽门上淋巴结",
    "subpyloric nodes": "幽门下淋巴结",
    "retropyloric nodes": "幽门后淋巴结",
    "hepatic nodes": "肝淋巴结",
    "cystic node": "胆囊淋巴结",
    "splenic nodes": "脾淋巴结",
    "pancreaticosplenic nodes": "胰脾淋巴结",
    "superior pancreatic nodes": "胰上淋巴结",
    "inferior pancreatic nodes": "胰下淋巴结",
    "central superior mesenteric nodes": "肠系膜上中央淋巴结",
    "juxta-intestinal mesenteric nodes": "肠壁旁肠系膜淋巴结",
    "paracolic superior mesenteric nodes": "结肠旁（肠系膜上）淋巴结",
    "ileocolic nodes": "回结肠淋巴结",
    "appendicular nodes": "阑尾淋巴结",
    "right colic nodes": "右结肠淋巴结",
    "middle colic nodes": "中结肠淋巴结",
    "left colic nodes": "左结肠淋巴结",
    "inferior mesenteric nodes": "肠系膜下淋巴结",
    "sigmoid nodes": "乙状结肠淋巴结",
    "superior rectal nodes": "直肠上淋巴结",
    "pararectal nodes": "直肠旁淋巴结",
    "lateral aortic nodes": "主动脉外侧（腰）淋巴结",
    "pre-aortic nodes": "主动脉前淋巴结",
    "postaortic nodes": "主动脉后淋巴结",
    "lateral caval nodes": "下腔静脉外侧淋巴结",
    "precaval nodes": "下腔静脉前淋巴结",
    "postcaval nodes": "下腔静脉后淋巴结",
    "intermediate lumbar nodes": "腰中间淋巴结",
    "lateral common iliac nodes": "髂总外侧淋巴结",
    "medial common iliac nodes": "髂总内侧淋巴结",
    "intermediate common iliac nodes": "髂总中间淋巴结",
    "sub-aortic common iliac nodes": "主动脉分叉下髂总淋巴结",
    "lateral external iliac nodes": "髂外外侧淋巴结",
    "medial external iliac nodes": "髂外内侧淋巴结",
    "intermediate external iliac nodes": "髂外中间淋巴结",
    "internal iliac nodes": "髂内淋巴结",
    "obturator nodes": "闭孔淋巴结",
    "lateral sacral nodes": "骶外侧淋巴结",
    "median sacral nodes": "骶正中淋巴结",
    "inferior gluteal nodes": "臀下淋巴结",
    "superior gluteal nodes": "臀上淋巴结",
    "lateral vesical nodes": "膀胱外侧淋巴结",
    "prevesical nodes": "膀胱前淋巴结",
    "postvesical nodes": "膀胱后淋巴结",
    "inferior epigastric nodes": "腹壁下淋巴结",
    "medial lacunar node": "陷窝内侧淋巴结",
    "intermediate lacunar node": "陷窝中间淋巴结",
    "lateral lacunar node": "陷窝外侧淋巴结",
    "intermediate deep inguinal node": "腹股沟深中间淋巴结",
    "deep popliteal nodes": "腘窝深淋巴结",
    "superficial popliteal nodes": "腘窝浅淋巴结",
    "anterior tibial node": "胫前淋巴结",
    "posterior tibial node": "胫后淋巴结",
    "fibular node": "腓淋巴结",
}


def lymph_region(name_low: str, z_mid: float) -> str:
    if any(k in name_low for k in ("parotid", "mastoid", "occipital", "auricular", "mandibular", "bucinator", "nasolabial", "submental", "submandibular", "retropharyngeal")):
        return "head"
    if any(k in name_low for k in ("axillary", "cubital", "brachial", "interpectoral")):
        return "upper_limb"
    if any(k in name_low for k in ("popliteal", "tibial", "fibular")):
        return "lower_limb"
    if any(k in name_low for k in ("iliac", "obturator", "sacral", "gluteal", "vesical", "lacunar", "inguinal", "epigastric", "rectal")):
        return "pelvis"
    if z_mid > 1.48:
        return "head"
    return "global"


def main():
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))

    zh = json.loads(ZH_ATLAS.read_text(encoding="utf-8"))
    en = json.loads(EN_ATLAS.read_text(encoding="utf-8"))
    en_parts = {p["id"]: p["name"] for p in en["parts"]}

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

    def bp_part_box(en_exact: str):
        for p in zh["parts"]:
            if en_parts.get(p["id"], "").lower() == en_exact.lower():
                b0 = np.array(p["bounds"][0], dtype=float)
                b1 = np.array(p["bounds"][1], dtype=float)
                return b0, b1, (b0 + b1) / 2.0
        return None

    def za_world_box(obj):
        pts = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        arr = np.array([[c.x, c.z, -c.y] for c in pts], dtype=float)
        return arr.min(axis=0), arr.max(axis=0)

    def fit_region_affine(pairs, sym_x=False):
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
        pred = za_a * sc + off
        err_mm = np.linalg.norm((pred - bp_a) * 1000.0, axis=1)
        return sc, off, float(np.median(err_mm)), float(np.max(err_mm))

    # Fit 7 precision regional affines!
    affines = {}
    affines["global"] = fit_region_affine([
        ("Humerus.l", "left humerus"), ("Humerus.r", "right humerus"),
        ("Femur.l", "left femur"), ("Femur.r", "right femur"),
        ("Tibia.l", "left tibia"), ("Tibia.r", "right tibia"),
        ("Sphenoid bone", "sphenoid bone"), ("Sacrum", "sacrum"),
        ("Clavicle.l", "left clavicle"), ("Clavicle.r", "right clavicle"),
    ], sym_x=True)
    affines["larynx_pharynx"] = fit_region_affine([
        ("Thyroid cartilage", "thyroid cartilage"),
        ("Cricoid cartilage", "cricoid cartilage"),
        ("Hyoid bone", "hyoid bone"),
        ("Epiglottis", "epiglottis"),
    ], sym_x=True)
    affines["head"] = fit_region_affine([
        ("Frontal bone", "frontal bone"), ("Mandible", "mandible"),
        ("Sphenoid bone", "sphenoid bone"), ("Occipital bone", "occipital bone"),
        ("Zygomatic bone.l", "left zygomatic bone"), ("Zygomatic bone.r", "right zygomatic bone"),
        ("Temporal bone.l", "left temporal bone"), ("Temporal bone.r", "right temporal bone"),
    ], sym_x=True)
    affines["pelvis"] = fit_region_affine([
        ("Hip bone.l", "left hip bone"), ("Hip bone.r", "right hip bone"),
    ], sym_x=True)
    affines["abdomen"] = fit_region_affine([
        ("External abdominal oblique muscle.l", "left external oblique"),
        ("External abdominal oblique muscle.r", "right external oblique"),
    ], sym_x=True)
    affines["upper_limb_l"] = fit_region_affine([
        ("Clavicle.l", "left clavicle"), ("Scapula.l", "left scapula"),
        ("Humerus.l", "left humerus"), ("Radius.l", "left radius"), ("Ulna.l", "left ulna"),
    ], sym_x=False)
    affines["upper_limb_r"] = fit_region_affine([
        ("Clavicle.r", "right clavicle"), ("Scapula.r", "right scapula"),
        ("Humerus.r", "right humerus"), ("Radius.r", "right radius"), ("Ulna.r", "right ulna"),
    ], sym_x=False)
    affines["lower_limb_l"] = fit_region_affine([
        ("Femur.l", "left femur"), ("Patella.l", "left patella"),
        ("Tibia.l", "left tibia"), ("Fibula.l", "left fibula"),
    ], sym_x=False)
    affines["lower_limb_r"] = fit_region_affine([
        ("Femur.r", "right femur"), ("Patella.r", "right patella"),
        ("Tibia.r", "right tibia"), ("Fibula.r", "right fibula"),
    ], sym_x=False)

    for rk, (sc, off, med, mx) in affines.items():
        print(f"Affine [{rk:12s}]: sc={sc.round(3).tolist()} err_mm(med={med:.2f}, max={mx:.2f})")

    def transform_pt(p_yup: np.ndarray, region: str) -> np.ndarray:
        sc, off, _, _ = affines.get(region, affines["global"])
        return p_yup * sc + off

    # Load existing supplements so we never duplicate an already-exported entity!
    lm_male = json.loads(LM_MALE.read_text(encoding="utf-8"))
    # Remove any previous extra-pack items (source == 'extra') so script is 100% idempotent
    base_sups = [s for s in lm_male["supplements"] if s.get("pack") != "extra"]
    existing_sup_ids = {s["id"] for s in base_sups}

    # Build full spec list = CURATED_EXTRA_SPECS + auto-collected Lymphoid nodes (skipping duplicates)
    specs = list(CURATED_EXTRA_SPECS)
    seen_znames = {x[0] for x in specs}

    # Auto-add ALL lymphoid nodes from "6: Lymphoid organs"
    lym_col = bpy.data.collections.get("6: Lymphoid organs")
    if lym_col:
        seen_o = set()
        def walk(c):
            for o in c.objects:
                if o.name not in seen_o:
                    seen_o.add(o.name)
                    yield o
            for ch in c.children:
                yield from walk(ch)
        for o in walk(lym_col):
            if o.type not in ("MESH", "CURVE"): continue
            if re.search(r"\.(t|j|g|i|s|ol|or|el|er|o\d+[lr]|e\d+[lr])$", o.name): continue
            if o.name.startswith("?"): continue
            nl = o.name.lower()
            # Skip organs already in BodyParts3D (spleen, thymus, tonsils) or already in base inguinal pack
            if any(skip in nl for skip in ("spleen", "thymus", "tonsil", "superomedial superficial inguinal", "superolateral superficial inguinal", "inferior superficial inguinal", "proximal deep inguinal")):
                continue
            safe_id = "SUP_" + re.sub(r"[^a-zA-Z0-9]+", "_", o.name).strip("_")
            if safe_id in existing_sup_ids or o.name in seen_znames:
                continue
            seen_znames.add(o.name)

            side_zh = ""
            side_en = ""
            raw = o.name
            if raw.endswith(".l"):
                side_zh, side_en, raw_base = "左", "Left ", raw[:-2]
                side_suf = "_l"
            elif raw.endswith(".r"):
                side_zh, side_en, raw_base = "右", "Right ", raw[:-2]
                side_suf = "_r"
            else:
                raw_base = raw
                side_suf = ""
            raw_clean = re.sub(r"^\((.*)\)$", r"\1", raw_base).strip()
            zh_base = LYMPH_ZH_DICT.get(raw_clean.lower(), f"{raw_clean} 淋巴结")
            zh_name = f"{side_zh}{zh_base}" if side_zh and not zh_base.startswith(("左", "右")) else zh_base
            en_name = f"{side_en}{raw_clean.lower()}" if side_en else raw_clean
            zb0, zb1 = za_world_box(o)
            reg_base = lymph_region(raw_clean.lower(), float((zb0[1] + zb1[1]) / 2.0))
            reg = f"{reg_base}{side_suf}" if reg_base in ("upper_limb", "lower_limb") and side_suf else reg_base
            desc = f"属于人体淋巴引流网络（{zh_name}），负责滤过引流区域淋巴液并参与局部免疫防御与肿瘤前哨淋巴结评估。"
            specs.append((o.name, zh_name, en_name, "lymph_nodes", "lymphatic", reg, "#79b87a", desc))

    def find_blend_obj(zname):
        o = bpy.data.objects.get(zname)
        if o is not None:
            return o
        if zname.endswith((".l", ".r")):
            alt = f"({zname[:-2]}){zname[-2:]}"
            o = bpy.data.objects.get(alt)
            if o is not None:
                return o
        return bpy.data.objects.get(f"({zname})")

    bpy.ops.object.select_all(action="DESELECT")
    export_col = bpy.data.collections.new("EXPORT_EXTRA_SUPPLEMENTS")
    bpy.context.scene.collection.children.link(export_col)
    depsgraph = bpy.context.evaluated_depsgraph_get()

    export_objs = []
    extra_meta = []
    skipped = []

    for zname, zh_n, en_n, group_id, sys_id, region_id, color_hex, desc in specs:
        safe_id = "SUP_" + re.sub(r"[^a-zA-Z0-9]+", "_", zname).strip("_")
        if safe_id in existing_sup_ids:
            continue
        src_obj = find_blend_obj(zname)
        if src_obj is None:
            skipped.append(zname)
            continue
        eval_obj = src_obj.evaluated_get(depsgraph)
        try:
            temp_mesh = bpy.data.meshes.new_from_object(eval_obj)
        except Exception as e:
            skipped.append(f"{zname} ({e})")
            continue
        if len(temp_mesh.vertices) == 0 or len(temp_mesh.polygons) == 0:
            bpy.data.meshes.remove(temp_mesh)
            skipped.append(f"{zname} (empty)")
            continue

        mat_w = src_obj.matrix_world
        pts_bp = []
        for v in temp_mesh.vertices:
            w = mat_w @ v.co
            p_yup = np.array([w.x, w.z, -w.y], dtype=float)
            p_bp = transform_pt(p_yup, region_id)
            pts_bp.append(p_bp)
            v.co = Vector((p_bp[0], -p_bp[2], p_bp[1]))
        temp_mesh.update()

        pts_arr = np.array(pts_bp)
        bmin = pts_arr.min(axis=0)
        bmax = pts_arr.max(axis=0)

        new_obj = bpy.data.objects.new(safe_id, temp_mesh)
        export_col.objects.link(new_obj)

        # Compact poly caps so 400+ new structures stay ~5-7 MB total!
        if group_id == "lymph_nodes":
            poly_cap = 220
        elif group_id == "cranial_nerve":
            poly_cap = 750
        elif group_id == "joint_ligament":
            poly_cap = 700
        elif group_id == "viscera_gland":
            poly_cap = 1400
        else:
            poly_cap = 1100

        if len(temp_mesh.polygons) > poly_cap:
            mod = new_obj.modifiers.new("Decimate", "DECIMATE")
            mod.ratio = max(0.06, (poly_cap * 0.85) / len(temp_mesh.polygons))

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

        ta2_id, lat_n = ta2_map.get(norm(en_n), ("", ""))
        export_objs.append(new_obj)
        existing_sup_ids.add(safe_id)
        extra_meta.append({
            "id": safe_id,
            "zh": zh_n,
            "en": en_n,
            "la": lat_n,
            "ta2": ta2_id,
            "group": group_id,
            "system": sys_id,
            "pack": "extra",
            "color": color_hex,
            "description": desc,
            "bounds": [bmin.round(4).tolist(), bmax.round(4).tolist()],
            "center": ((bmin + bmax) / 2.0).round(4).tolist(),
        })

    bpy.ops.object.select_all(action="DESELECT")
    for o in export_objs:
        o.select_set(True)
    if export_objs:
        bpy.context.view_layer.objects.active = export_objs[0]
        bpy.ops.export_scene.gltf(
            filepath=str(OUT_EXTRA_GLB),
            export_format="GLB",
            use_selection=True,
            export_apply=True,
            export_normals=True,
            export_materials="EXPORT",
            export_draco_mesh_compression_enable=False,
        )

    # Merge into landmarks.json and landmarks-female.json
    apply_supplement_overrides(extra_meta)
    merged_sups = base_sups + extra_meta
    lm_male["supplements"] = merged_sups
    lm_male["stats"]["supplementalMeshes"] = len(merged_sups)
    apply_neighbors(lm_male, json.loads(PATHS.male_atlas.read_text(encoding="utf-8")), "male")
    LM_MALE.write_text(json.dumps(lm_male, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    lm_female = json.loads(LM_FEMALE.read_text(encoding="utf-8"))
    lm_female["supplements"] = merged_sups
    lm_female["stats"]["supplementalMeshes"] = len(merged_sups)
    apply_neighbors(lm_female, json.loads(PATHS.female_atlas.read_text(encoding="utf-8")), "female")
    LM_FEMALE.write_text(json.dumps(lm_female, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    by_grp = {}
    for m in extra_meta:
        by_grp[m["group"]] = by_grp.get(m["group"], 0) + 1
    print("\n=== EXTRA PACK EXPORT SUMMARY ===")
    print(f"Exported NEW extra entities: {len(extra_meta)} (Total supplements: {len(merged_sups)})")
    print("By group:", by_grp)
    if OUT_EXTRA_GLB.exists():
        print(f"supplemental-extra.glb: {OUT_EXTRA_GLB.stat().st_size / 1024 / 1024:.2f} MB")
    if skipped:
        print(f"Skipped ({len(skipped)}):", skipped[:25])


if __name__ == "__main__":
    main()
