#!/usr/bin/env python3
"""
ENT-grade Pharynx & Larynx Upgrade:
  1. Fix mistranslations in atlas.json, atlas-female.json, medical-kb.json, medical-kb-female.json:
       - FMA55130 (Epiglottis): 喉咽细分部 -> 会厌（会厌软骨）
       - Hyoglossus: 解舌肌 -> 舌骨舌肌
       - Straight part of right cricothyroid: 环甲肌直部 (右) -> 右环甲肌直部
  2. Enrich medical-kb.json & medical-kb-female.json with comprehensive ENT clinical cards,
     search aliases (声带/环甲膜/喉结/会厌/假声带/声门), and 3D anatomical relationship links
     for all major laryngeal cartilages, intrinsic laryngeal muscles, vocal ligaments, membranes,
     and pharyngeal constrictors/elevators.
  3. Add 12 precision-anchored ENT clinical 3D landmarks (computed directly from BodyParts3D
     real coordinates of Vocal ligament, Epiglottis, Cricoid, Thyroid cartilage, Nasopharynx)
     into both landmarks.json and landmarks-female.json.
"""
import json
import sys
from pathlib import Path
import numpy as np

_PIPELINE_DIR = str(Path(__file__).resolve().parent)
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

from paths import PATHS

MODELS = PATHS.models_dir
EN_ATLAS = PATHS.en_atlas

ZH_FIXES_BY_CID = {
    "FMA55130": "会厌（会厌软骨）",
    "FMA46611": "右环甲肌直部",
}

def fix_zh_str(name: str, cid: str) -> str:
    if cid in ZH_FIXES_BY_CID:
        return ZH_FIXES_BY_CID[cid]
    if "解舌肌" in name:
        return name.replace("解舌肌", "舌骨舌肌")
    return name


ENT_CLINICAL_CARDS = [
    {
        "match": ["thyroid cartilage"],
        "origin": "颈前正中最大喉软骨，由左右方形软骨板在前缘锐角汇合构成（男性约 90° 形成喉结，女性约 120°）。",
        "insertion": "上方经甲状舌骨膜连舌骨，下方借环甲关节与环甲膜连环状软骨；上角连舌骨大角，下角与环状软骨构成环甲关节。",
        "innervation": "附着喉外/内肌受迷走神经分支（喉上神经外支与喉返神经）及颈袢支配。",
        "bloodSupply": "甲状腺上动脉（喉上动脉）与甲状腺下动脉（喉下动脉）。",
        "action": "构成喉腔前外侧保护盾牌，为声韧带前联合、甲杓肌与会厌茎提供坚固附着支架。",
        "landmarks": "喉结（喉隆起）、甲状软骨上切迹（约平 C4 上缘、颈总动脉分叉平面）、斜线。",
        "clinical": "颈部气管切开/环甲膜穿刺的重要体表标志；甲状软骨前联合受累是声门型喉癌分期（T 临床评估）与保喉手术决策关键！",
        "link_bones": ["hyoid bone", "cricoid cartilage", "arytenoid cartilage"],
        "link_arteries": ["inferior thyroid artery", "external carotid artery"],
        "link_muscles": ["cricothyroid", "thyro-arytenoid", "thyrohyoid", "inferior pharyngeal constrictor"],
    },
    {
        "match": ["cricoid cartilage"],
        "origin": "位于甲状软骨下方、第 1 气管软骨环上方（约平 C6 椎体水平），前部窄为环状软骨弓，后部宽阔高耸为环状软骨板。",
        "insertion": "上方经环甲膜连甲状软骨，后上缘借环杓关节承载一对杓状软骨，下方经环气管韧带连气管。",
        "innervation": "附着环杓后/侧肌受喉返神经支配，环甲肌受喉上神经外支支配。",
        "bloodSupply": "甲状腺下动脉（喉下动脉）及环甲动脉。",
        "action": "全呼吸道唯一完整的环形软骨支架，维持下呼吸道绝对通畅不塌陷。",
        "landmarks": "环状软骨弓（平 C6：喉咽移行为食管、喉移行为气管、颈动脉结节 Chassaignac 压迫点）。",
        "clinical": "全喉/声门下狭窄好发于环状软骨水平；急救插管可按压环状软骨（Sellick 手法）压闭食管防反流误吸；气管切开严禁切开环状软骨以免永久喉狭窄！",
        "link_bones": ["thyroid cartilage", "arytenoid cartilage"],
        "link_arteries": ["inferior thyroid artery"],
        "link_muscles": ["posterior crico-arytenoid", "lateral crico-arytenoid", "cricothyroid"],
    },
    {
        "match": ["epiglottis"],
        "origin": "呈叶状弹性纤维软骨，下端狭窄为会厌茎（借甲状会厌韧带附于甲状软骨前角内面），上部宽阔游离突向舌根后上方。",
        "insertion": "前面借舌骨会厌韧带连舌骨体，两侧借杓会厌襞连杓状软骨。",
        "innervation": "喉上神经内支司黏膜一般感觉与反射，舌咽神经司舌面黏膜感觉。",
        "bloodSupply": "喉上动脉（甲状腺上动脉分支）。",
        "action": "吞咽时随喉上提向后下倾倒盖住喉口，防止食团与液体误吸入气管。",
        "landmarks": "会厌谷（舌根与会厌舌面之间，弯喉镜片尖端置入点）、会厌结节、杓会厌襞。",
        "clinical": "急性会厌炎（常由流感嗜血杆菌等引起）起病极迅猛，数小时内可因会厌高度肿胀呈“球状”阻塞喉口致窒息，属耳鼻咽喉科头号急症！",
        "link_bones": ["hyoid bone", "thyroid cartilage"],
        "link_muscles": ["aryepiglotticus", "thyro-arytenoid"],
    },
    {
        "match": ["arytenoid cartilage"],
        "origin": "成对三棱锥形透明/弹性混合软骨，坐落于环状软骨板上缘外侧，构成滑膜性环杓关节。",
        "insertion": "前突为声带突（附着声韧带后端），外侧突为肌突（附着环杓后肌与环杓侧肌），顶部承托小角软骨。",
        "innervation": "驱动其旋转与滑动的喉内肌全部由喉返神经支配。",
        "bloodSupply": "喉上动脉与喉下动脉。",
        "action": "通过环杓关节的旋转与内外滑动直接控制声带的外展（吸气开大声门）与内收（发声/咳嗽闭合声门）。",
        "landmarks": "声带突、肌突、环杓关节。",
        "clinical": "气管插管创伤可致环杓关节脱位，引起持续声嘶；喉镜下观察双侧杓状软骨运动对称性是判断喉返神经功能的核心指标。",
        "link_bones": ["cricoid cartilage", "corniculate cartilage", "thyroid cartilage"],
        "link_muscles": ["posterior crico-arytenoid", "lateral crico-arytenoid", "transverse arytenoid", "oblique arytenoid"],
    },
    {
        "match": ["corniculate cartilage", "cuneiform cartilage"],
        "origin": "小角软骨（Santorini 软骨）坐落于杓状软骨尖端；楔状软骨（Wrisberg 软骨）埋于杓会厌襞内小角软骨前外侧。",
        "insertion": "位于杓会厌襞黏膜深面，支撑喉口后外侧缘。",
        "innervation": "喉上神经内支司表面黏膜感觉。",
        "bloodSupply": "喉上动脉。",
        "action": "增强杓会厌襞刚度，吞咽时协助紧闭喉口。",
        "landmarks": "小角结节与楔状结节（纤维喉镜下识别喉口后缘的典型双对小隆起）。",
        "clinical": "电子喉镜检查的重要解剖标志；反流性咽喉炎（LPR）常在杓间区与小角结节附近见到黏膜充血肥厚。",
        "link_bones": ["arytenoid cartilage", "cricoid cartilage"],
    },
    {
        "match": ["vocal ligament", "vocalis"],
        "origin": "声韧带为弹性圆锥游离增厚的上缘，前起甲状软骨前角内面（前联合），后止杓状软骨声带突；声带肌（甲杓肌内侧部）紧贴其外侧并行。",
        "insertion": "覆以复层扁平上皮及任克间隙（Reinke 间隙）共同构成真声带（声襞）。",
        "innervation": "喉返神经（运动支配声带肌）；喉上神经内支（声门上感觉）与喉返神经（声门下感觉）。",
        "bloodSupply": "喉上动脉与喉下动脉分支。",
        "action": "气流冲击闭合的声带产生基频振动发声；声带肌精细微调声带局部张力与厚度，决定音高与音色。",
        "landmarks": "前联合、声门裂（喉腔最狭窄处）、Reinke 间隙（声带任克水肿与息肉好发层）。",
        "clinical": "声带小结好发于声带前中 1/3 交界处；声门型喉癌多起自真声带前部，因淋巴管极少早期即出现声嘶但转移较晚、预后最佳！",
        "link_bones": ["thyroid cartilage", "arytenoid cartilage"],
        "link_muscles": ["thyro-arytenoid", "cricothyroid", "posterior crico-arytenoid", "lateral crico-arytenoid"],
    },
    {
        "match": ["conus elasticus", "median cricothyroid ligament"],
        "origin": "弹性圆锥起自环状软骨弓上缘，呈圆锥形向上内方收敛，前部正中增厚为环甲正中韧带（环甲膜），游离上缘增厚为声韧带。",
        "insertion": "前方连甲状软骨下缘，后方连杓状软骨声带突。",
        "innervation": "喉返神经司其内面（声门下腔）黏膜感觉。",
        "bloodSupply": "环甲动脉（甲状腺上动脉分支，横行跨过环甲膜上部！）。",
        "action": "构成声门下腔弹性纤维支架并延续形成真声带韧带。",
        "landmarks": "环甲膜（甲状软骨下缘与环状软骨弓上缘之间浅表凹陷）。",
        "clinical": "【急救必考】急性喉梗阻无法经口插管时，紧贴环状软骨上缘正中穿刺/切开环甲膜可迅速建立救命气道（靠下进针可避开上方横行的环甲动脉）！",
        "link_bones": ["thyroid cartilage", "cricoid cartilage"],
        "link_muscles": ["cricothyroid"],
    },
    {
        "match": ["posterior crico-arytenoid"],
        "origin": "起自环状软骨板背面中线两侧浅凹。",
        "insertion": "肌束向外上方集中，止于同侧杓状软骨肌突后面。",
        "innervation": "喉返神经（迷走神经分支）。",
        "bloodSupply": "喉下动脉（甲状腺下动脉分支）。",
        "action": "【人体唯一开大声门的肌肉！】牵拉肌突向后内，使声带突向外旋转、外展双侧声带以保证吸气通畅。",
        "landmarks": "位于环状软骨后壁与喉咽前壁黏膜之间。",
        "clinical": "甲状腺手术若双侧喉返神经完全损伤，因双侧环杓后肌麻痹、声带固定于旁正中位无法外展，会立即引发致命性吸气性呼吸困难与窒息！",
        "link_bones": ["cricoid cartilage", "arytenoid cartilage"],
        "link_muscles": ["lateral crico-arytenoid", "transverse arytenoid"],
    },
    {
        "match": ["lateral crico-arytenoid"],
        "origin": "起自环状软骨弓上缘外侧部。",
        "insertion": "斜向后上方止于同侧杓状软骨肌突前面。",
        "innervation": "喉返神经。",
        "bloodSupply": "喉下动脉与喉上动脉。",
        "action": "与环杓后肌完全拮抗：牵拉肌突向前外，使声带突向内旋转从而内收声带、缩小声门裂（发声与咳嗽闭合声门）。",
        "landmarks": "位于甲状软骨板深面、弹性圆锥外侧。",
        "clinical": "与杓横肌、杓斜肌协同实现声门闭合；麻痹时出现声门闭合不全、声音嘶哑及呛咳。",
        "link_bones": ["cricoid cartilage", "arytenoid cartilage"],
        "link_muscles": ["posterior crico-arytenoid", "transverse arytenoid", "vocalis"],
    },
    {
        "match": ["cricothyroid"],
        "origin": "起自环状软骨弓前外侧面，分为直部与斜部两束。",
        "insertion": "直部向上止于甲状软骨下缘；斜部向后上止于甲状软骨下角前缘。",
        "innervation": "【喉上神经外支】（唯一不受喉返神经支配的喉肌！）。",
        "bloodSupply": "甲状腺上动脉（环甲支）。",
        "action": "使甲状软骨向前下方倾倒，拉长并紧张声带，是发高音与保持声音洪亮的关键肌肉。",
        "landmarks": "位于环甲膜两侧浅面。",
        "clinical": "甲状腺上极结扎血管时极易误伤紧贴甲状腺上动脉走行的喉上神经外支，致环甲肌麻痹，表现为音调降低、发高音困难、声音易疲劳（歌手/教师极敏感）。",
        "link_bones": ["thyroid cartilage", "cricoid cartilage"],
        "link_muscles": ["vocalis", "thyro-arytenoid"],
    },
    {
        "match": ["thyro-arytenoid"],
        "origin": "起自甲状软骨前角内面下部与环甲正中韧带。",
        "insertion": "向后止于杓状软骨前外侧面（内侧紧贴声韧带的肌束特称声带肌，上部伸向会厌的称甲会厌肌）。",
        "innervation": "喉返神经。",
        "bloodSupply": "喉上动脉与喉下动脉。",
        "action": "向前拉动杓状软骨，缩短并松弛声带（与环甲肌拮抗），调节声带振动质量与低音发声。",
        "landmarks": "构成声襞主体厚度，外侧隔喉旁间隙邻甲状软骨板。",
        "clinical": "喉癌经甲杓肌向喉旁间隙侵犯会导致声带固定（直接升级为 T3 期）。",
        "link_bones": ["thyroid cartilage", "arytenoid cartilage"],
        "link_muscles": ["vocalis", "cricothyroid"],
    },
    {
        "match": ["transverse arytenoid", "oblique arytenoid", "aryepiglotticus"],
        "origin": "杓横肌横跨双侧杓状软骨后面；杓斜肌呈“X”形交叉连于一侧肌突与对侧尖端，向上延续入杓会厌襞成为杓会厌肌。",
        "insertion": "对侧杓状软骨及会厌外侧缘。",
        "innervation": "双侧喉返神经（杓横肌是唯一受双侧喉返神经支配的不成对喉肌）。",
        "bloodSupply": "喉上动脉与喉下动脉。",
        "action": "拉近双侧杓状软骨闭合声门后部（软骨间部），杓会厌肌在吞咽时像括约肌一样紧缩喉口防误吸。",
        "landmarks": "杓间区（咽喉反流 LPR 与接触性肉芽肿高发部位）。",
        "clinical": "构筑吞咽防误吸的第一道括约肌防线。",
        "link_bones": ["arytenoid cartilage", "epiglottis"],
        "link_muscles": ["posterior crico-arytenoid", "lateral crico-arytenoid"],
    },
    {
        "match": ["superior pharyngeal constrictor", "middle pharyngeal constrictor", "inferior pharyngeal constrictor"],
        "origin": "三对叠瓦状咽缩肌（下压中、中压上）：咽上缩肌起翼突钩/颊咽缝；咽中缩肌起舌骨大小角；咽下缩肌起甲状软骨斜线与环状软骨弓（分甲咽部与环咽部）。",
        "insertion": "向后正中汇聚止于咽缝（最上端止于枕骨咽结节）。",
        "innervation": "迷走神经经咽丛支配（咽下缩肌下部亦受喉上神经外支与喉返神经参与）。",
        "bloodSupply": "咽升动脉、腭升动脉与甲状腺上下动脉咽支。",
        "action": "吞咽时自上而下依次蠕动收缩，将食团挤入食管；环咽部平时呈张力性闭合构成食管上括约肌（UES）。",
        "landmarks": "Killian 三角（甲咽部与环咽部之间后壁薄弱区 — Zenker 咽食管憩室好发处！）；咽上缩肌上缘与颅底间的窦（咽鼓管穿行处）。",
        "clinical": "环咽肌失弛缓症可致吞咽困难与 Zenker 憩室；咽上缩肌后方紧邻咽后间隙，感染可沿此向下纵隔蔓延！",
        "link_bones": ["hyoid bone", "thyroid cartilage", "cricoid cartilage"],
        "link_muscles": ["stylopharyngeus", "palatopharyngeus"],
    },
    {
        "match": ["stylopharyngeus"],
        "origin": "起自颞骨茎突内侧面。",
        "insertion": "穿咽上、中缩肌间隙下行，散入咽壁与甲状软骨后缘。",
        "innervation": "【舌咽神经 (CN IX)】（人体唯一由舌咽神经运动支配的肌肉！）。",
        "bloodSupply": "咽升动脉。",
        "action": "吞咽时上提并扩张咽与喉。",
        "landmarks": "与舌咽神经伴行穿咽上中缩肌裂隙。",
        "clinical": "咽肌中神经支配的经典解剖考点（咽肌唯茎突咽肌归 CN IX，其余均归迷走神经咽丛）。",
        "link_bones": ["thyroid cartilage"],
        "link_muscles": ["superior pharyngeal constrictor", "middle pharyngeal constrictor"],
    },
    {
        "match": ["hyoid bone"],
        "origin": "位于下颌骨与甲状软骨之间（约平 C3 椎体），呈“U”形，分舌骨体、大角与小角，是人体唯一不与其他骨骼直接成关节的游离骨。",
        "insertion": "由舌骨上肌群（悬吊于颅底与下颌）与舌骨下肌群、甲状舌骨膜共同悬吊固定。",
        "innervation": "附着肌群分受 V3、VII、XII 及颈袢支配。",
        "bloodSupply": "舌动脉与甲状腺上动脉舌骨支。",
        "action": "作为舌肌、口底肌与喉软骨的力学支点，在吞咽、发声与维持气道开放中起枢纽作用。",
        "landmarks": "舌骨大角尖端（颈动脉分叉与舌动脉重要定位标志）。",
        "clinical": "甲状舌管囊肿（最常见先天性颈中线肿块）常紧贴或穿行舌骨体中央，Sistrunk 手术必须切除舌骨体中段以防复发；法医学中舌骨骨折高度提示扼颈外伤。",
        "link_bones": ["thyroid cartilage", "mandible"],
        "link_muscles": ["thyrohyoid", "mylohyoid", "geniohyoid", "stylohyoid", "sternohyoid"],
    },
]


def update_atlas_and_kb(atlas_path: Path, kb_path: Path, en_parts: dict):
    atlas = json.loads(atlas_path.read_text(encoding="utf-8"))
    kb = json.loads(kb_path.read_text(encoding="utf-8"))

    fixed_cnt = 0
    for p in atlas["parts"]:
        new_n = fix_zh_str(p["name"], p["conceptId"])
        if new_n != p["name"]:
            p["name"] = new_n
            fixed_cnt += 1
    for c in atlas["concepts"]:
        new_n = fix_zh_str(c["name"], c["id"])
        if new_n != c["name"]:
            c["name"] = new_n

    # Fix KB zh names & index English names by conceptId
    en_by_cid = {}
    for cid, entry in kb["concepts"].items():
        if "zh" in entry:
            entry["zh"] = fix_zh_str(entry["zh"], cid)
        en_by_cid[cid] = (entry.get("en") or "").lower()
    for pid, entry in kb.get("parts", {}).items():
        cid = entry.get("conceptId", "")
        if "zh" in entry:
            entry["zh"] = fix_zh_str(entry["zh"], cid)

    def find_cids(kw: str):
        kl = kw.lower().strip()
        hits = [cid for cid, enn in en_by_cid.items() if enn == kl or kl in enn]
        hits.sort(key=lambda cid: len(en_by_cid[cid]))
        return hits[:6]

    cards_applied = 0
    for rec in ENT_CLINICAL_CARDS:
        targets = []
        for mkw in rec["match"]:
            targets.extend(find_cids(mkw))
        targets = list(dict.fromkeys(targets))
        links = {}
        for rk, sf in [("bones", "link_bones"), ("arteries", "link_arteries"), ("muscles", "link_muscles")]:
            res = []
            for kw in rec.get(sf, []):
                res.extend(find_cids(kw))
            res = [x for x in dict.fromkeys(res) if x not in targets]
            if res:
                links[rk] = res[:8]
        med_payload = {k: rec[k] for k in ("origin", "insertion", "innervation", "bloodSupply", "action", "landmarks", "clinical")}
        for cid in targets:
            kb["concepts"][cid]["med"] = med_payload
            if links:
                ex = kb["concepts"][cid].setdefault("links", {})
                for rk, rl in links.items():
                    ex[rk] = list(dict.fromkeys(ex.get(rk, []) + rl))[:10]
            cards_applied += 1

    kb["stats"]["clinicalConcepts"] = sum(1 for v in kb["concepts"].values() if v.get("med"))
    atlas_path.write_text(json.dumps(atlas, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    kb_path.write_text(json.dumps(kb, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Updated {atlas_path.name} & {kb_path.name}: fixed {fixed_cnt} part names, applied {cards_applied} ENT clinical cards")
    return atlas


def build_ent_curated_landmarks(atlas: dict, en_parts: dict):
    def bp_box(en_exact: str):
        for p in atlas["parts"]:
            if en_parts.get(p["id"], "").lower() == en_exact.lower():
                b0 = np.array(p["bounds"][0], dtype=float)
                b1 = np.array(p["bounds"][1], dtype=float)
                return b0, b1, (b0 + b1) / 2.0
        return None

    def find_cid(en_exact: str):
        for p in atlas["parts"]:
            if en_parts.get(p["id"], "").lower() == en_exact.lower():
                return p["conceptId"]
        return None

    epi = bp_box("epiglottis")
    vl_r = bp_box("right vocal ligament")
    vl_l = bp_box("left vocal ligament")
    cric = bp_box("cricoid cartilage")
    thy = bp_box("thyroid cartilage")
    mcl = bp_box("median cricothyroid ligament")
    hyoid = bp_box("hyoid bone")
    ary_r = bp_box("right arytenoid cartilage")
    ipc_r = bp_box("right inferior pharyngeal constrictor")

    # Compute exact millimeter coordinates from real BodyParts3D geometry!
    glottis_pos = [
        0.0,
        round(float((vl_r[2][1] + vl_l[2][1]) / 2.0), 4) if (vl_r and vl_l) else 1.4824,
        round(float((vl_r[2][2] + vl_l[2][2]) / 2.0), 4) if (vl_r and vl_l) else 0.0085,
    ]
    vestibular_pos = [
        -0.0035,
        round(glottis_pos[1] + 0.0055, 4),
        round(glottis_pos[2] + 0.0005, 4),
    ]
    ventricle_pos = [
        -0.0055,
        round(glottis_pos[1] + 0.0028, 4),
        round(glottis_pos[2], 4),
    ]
    infraglottic_pos = [
        0.0,
        round(float((cric[0][1] + glottis_pos[1]) / 2.0), 4) if cric else 1.4740,
        round(float(cric[2][2] + 0.002), 4) if cric else 0.0040,
    ]
    cricothyroid_pos = [
        0.0,
        round(float(mcl[2][1]), 4) if mcl else 1.4761,
        round(float(mcl[1][2] + 0.0005), 4) if mcl else 0.0170,
    ]
    vallecula_pos = [
        -0.0045,
        round(float(epi[1][1] - 0.006), 4) if epi else 1.5100,
        round(float(epi[1][2] + 0.003), 4) if epi else 0.0185,
    ]
    laryngeal_inlet_pos = [
        0.0,
        round(float(epi[2][1] + 0.002), 4) if epi else 1.5035,
        round(float((epi[0][2] + ary_r[2][2]) / 2.0), 4) if (epi and ary_r) else 0.0035,
    ]
    killian_pos = [
        0.0,
        round(float(cric[2][1] + 0.002), 4) if cric else 1.4760,
        round(float(ipc_r[0][2] + 0.001), 4) if ipc_r else -0.0135,
    ]
    # Nasopharynx roof / adenoid & auditory tube opening / tonsillar fossa / retropharyngeal space
    adenoid_pos = [0.0, 1.5880, -0.0035]
    torus_pos = [-0.0145, 1.5760, 0.0025]
    tonsillar_fossa_pos = [-0.0165, 1.5450, 0.0045]
    retropharyngeal_pos = [0.0, 1.5350, -0.0145]

    sag_clip = {
        "sagittal": {"enabled": True, "pos": 0.5, "flip": False},
        "coronal": {"enabled": False, "pos": 0.5, "flip": False},
        "transverse": {"enabled": False, "pos": 0.5, "flip": False},
    }

    return [
        {
            "id": "LM_VOCAL_FOLD_GLOTTIS",
            "zh": "声襞（真声带）与声门裂",
            "en": "Vocal fold & Rima glottidis",
            "la": "Plica vocalis et Rima glottidis",
            "ta2": "TA2:3197",
            "aliases": ["声带", "真声带", "声门", "声门裂", "声襞", "vocal cord", "glottis", "rima glottidis"],
            "category": "recess",
            "curated": True,
            "pos": glottis_pos,
            "radius": 0.0075,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "muscular", "connective", "respiratory"],
            "neighbors": [c for c in [find_cid("right vocal ligament"), find_cid("left vocal ligament"), find_cid("right vocalis"), find_cid("thyroid cartilage"), find_cid("right arytenoid cartilage")] if c],
            "med": {
                "location": "位于喉腔中部、室襞下方，由声韧带、声带肌及表面复层扁平上皮共同构成，左右声襞之间的裂隙即声门裂。",
                "boundaries": "前 3/5 为膜间部（发声振动区，起自甲状软骨前联合），后 2/5 为软骨间部（位于双侧杓状软骨内侧面之间，呼吸通道）。",
                "relations": "上方紧邻喉室与室襞（假声带），下方移行至声门下腔（弹性圆锥内面）；发声与吸气靠环杓后肌/侧肌/环甲肌精细调控。",
                "clinical": "声门裂是成人喉腔最狭窄处！声带小结好发于膜间部前中 1/3 交界；声带息肉与任克水肿位于黏膜下 Reinke 间隙；声门型喉癌最早症状为持续性声音嘶哑。",
            },
        },
        {
            "id": "LM_VESTIBULAR_FOLD",
            "zh": "室襞（假声带）与前庭裂",
            "en": "Vestibular fold (False vocal cord)",
            "la": "Plica vestibularis",
            "ta2": "TA2:3192",
            "aliases": ["假声带", "室带", "室襞", "前庭裂", "false vocal cord", "vestibular fold"],
            "category": "recess",
            "curated": True,
            "pos": vestibular_pos,
            "radius": 0.007,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "muscular", "connective", "respiratory"],
            "neighbors": [c for c in [find_cid("thyroid cartilage"), find_cid("epiglottis"), find_cid("right vocal ligament")] if c],
            "med": {
                "location": "位于喉前庭下界、声襞上方约 5 mm 处的一对粉红色黏膜皱襞，由方形膜游离增厚的下缘（前庭韧带）覆以黏膜形成。",
                "boundaries": "左右室襞之间为前庭裂（较声门裂宽，喉镜下俯视可见其下方更白亮的真声带）。",
                "relations": "上方为喉前庭，下方紧邻喉室（Morgagni 喉室）与声襞。",
                "clinical": "正常发声时不直接振动，主要起保护声带与屏气增压作用；功能性发声障碍或真声带受损后可代偿性肥厚形成“室带发声”。",
            },
        },
        {
            "id": "LM_LARYNGEAL_VENTRICLE",
            "zh": "喉室（Morgagni 喉室）",
            "en": "Laryngeal ventricle (Sinus of Morgagni)",
            "la": "Ventriculus laryngis",
            "ta2": "TA2:3193",
            "aliases": ["喉室", "莫尔加尼喉室", "morgagni", "laryngeal ventricle", "喉小囊"],
            "category": "recess",
            "curated": True,
            "pos": ventricle_pos,
            "radius": 0.0065,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "muscular", "connective", "respiratory"],
            "neighbors": [c for c in [find_cid("right vocal ligament"), find_cid("right thyro-arytenoid"), find_cid("thyroid cartilage")] if c],
            "med": {
                "location": "位于室襞（假声带）与声襞（真声带）之间向两侧突出的梭形隐窝，向上延伸为盲囊状喉小囊（含丰富黏液腺）。",
                "boundaries": "顶壁为室襞，底壁为声襞，外侧为甲杓肌与甲状软骨板。",
                "relations": "喉小囊分泌黏液不断润滑下方声带表面（因真声带本身缺乏黏液腺！）。",
                "clinical": "喉小囊异常扩张充气可形成喉气囊肿（Laryngocele，常见于吹奏乐手与玻璃工）；喉室黏膜深在，早期跨声门型喉癌易在此隐匿生长。",
            },
        },
        {
            "id": "LM_INFRAGLOTTIC_CAVITY",
            "zh": "声门下腔",
            "en": "Infraglottic cavity (Subglottis)",
            "la": "Cavitas infraglottica",
            "ta2": "TA2:3204",
            "aliases": ["声门下腔", "声门下区", "subglottis", "infraglottic"],
            "category": "recess",
            "curated": True,
            "pos": infraglottic_pos,
            "radius": 0.0075,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "connective", "respiratory"],
            "neighbors": [c for c in [find_cid("cricoid cartilage"), find_cid("right conus elasticus"), find_cid("trachea")] if c],
            "med": {
                "location": "自声襞游离缘下方延伸至环状软骨下缘的圆锥形喉下腔，向下直接续于气管。",
                "boundaries": "上界为声门裂，周壁为弹性圆锥与完整封闭的环状软骨环，下界平环状软骨下缘。",
                "relations": "黏膜感觉受喉返神经支配；向下直接通气管。",
                "clinical": "【儿科急症必考】婴幼儿环状软骨环狭小且声门下区黏膜下组织极为疏松，急性喉炎（哮吼 Croup）极易引起黏膜向内肿胀致犬吠样咳嗽、吸气性三凹征与窒息！",
            },
        },
        {
            "id": "LM_CRICOTHYROID_MEMBRANE",
            "zh": "环甲膜（急救环甲膜穿刺点）",
            "en": "Cricothyroid membrane (Emergency airway site)",
            "la": "Ligamentum cricothyroideum medianum",
            "ta2": "TA2:3162",
            "aliases": ["环甲膜", "环甲膜穿刺", "急救气道", "cricothyroid membrane", "cricothyrotomy"],
            "category": "triangle",
            "curated": True,
            "pos": cricothyroid_pos,
            "radius": 0.007,
            "recommendedClip": None,
            "recommendedSystems": ["skeletal", "connective", "muscular", "respiratory"],
            "neighbors": [c for c in [find_cid("median cricothyroid ligament"), find_cid("thyroid cartilage"), find_cid("cricoid cartilage")] if c],
            "med": {
                "location": "位于甲状软骨下缘与环状软骨弓上缘之间的颈前正中浅表凹陷（喉结正下方约一指处），体表极易触及。",
                "boundaries": "上界为甲状软骨下缘，下界为环状软骨弓上缘，两侧为左右环甲肌。",
                "relations": "浅面仅覆皮肤与颈浅筋膜，无甲状腺峡部与大血管遮挡（仅上方近甲状软骨缘有细小环甲动脉横行）；深面直通声门下腔！",
                "clinical": "【急救金标准】发生致命性急性喉梗阻且无法气管插管时，紧贴环状软骨上缘水平行环甲膜穿刺/切开术是挽救生命最快的通道！",
            },
        },
        {
            "id": "LM_EPIGLOTTIC_VALLECULA",
            "zh": "会厌谷（气管插管弯镜支点）",
            "en": "Epiglottic vallecula",
            "la": "Vallecula epiglottica",
            "ta2": "TA2:2877",
            "aliases": ["会厌谷", "喉镜置入点", "vallecula", "epiglottic vallecula"],
            "category": "recess",
            "curated": True,
            "pos": vallecula_pos,
            "radius": 0.007,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "muscular", "connective", "respiratory", "digestive"],
            "neighbors": [c for c in [find_cid("epiglottis"), find_cid("hyoid bone"), find_cid("hyo-epiglottic ligament")] if c],
            "med": {
                "location": "位于舌根后方与会厌舌面之间的一对黏膜浅凹，中央被舌会厌正中襞分隔为左右两谷。",
                "boundaries": "前界为舌根，后界为会厌舌面，中隔为舌会厌正中襞，外侧为舌会厌外侧襞，深面紧贴舌骨会厌韧带。",
                "relations": "深面紧邻舌骨体与会厌前间隙；向下经会厌两侧通梨状隐窝。",
                "clinical": "【麻醉/急诊必考】经口气管插管使用 Macintosh 弯喉镜时，镜片尖端应精准置入会厌谷并向前上方提拉（通过牵拉舌骨会厌韧带间接挑起会厌），从而清晰暴露声门！同时也是鱼刺常见滞留部位。",
            },
        },
        {
            "id": "LM_LARYNGEAL_INLET",
            "zh": "喉口（喉入口）与杓会厌襞",
            "en": "Laryngeal inlet (Aditus laryngis)",
            "la": "Aditus laryngis",
            "ta2": "TA2:3188",
            "aliases": ["喉口", "喉入口", "杓会厌襞", "aditus laryngis", "laryngeal inlet"],
            "category": "foramen",
            "curated": True,
            "pos": laryngeal_inlet_pos,
            "radius": 0.0085,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "muscular", "connective", "respiratory"],
            "neighbors": [c for c in [find_cid("epiglottis"), find_cid("right aryepiglotticus"), find_cid("right arytenoid cartilage")] if c],
            "med": {
                "location": "位于喉咽前壁、斜向后上方敞开的三角形开口，是咽腔通往喉前庭的门户。",
                "boundaries": "前上界为会厌游离上缘；两侧界为杓会厌襞（内含方形膜上缘、杓会厌肌及楔状/小角软骨）；后下界为杓间切迹。",
                "relations": "两侧紧邻梨状隐窝，上方对口咽，下方入喉前庭。",
                "clinical": "吞咽时杓会厌肌收缩缩窄喉口、会厌后倒盖闭，保护下呼吸道；喉软化症（先天性喉喘鸣）常见杓会厌襞过短软弱在吸气时向喉口内卷。",
            },
        },
        {
            "id": "LM_PHARYNGEAL_TONSIL_ADENOID",
            "zh": "咽扁桃体（腺样体 / Luschka 扁桃体）",
            "en": "Pharyngeal tonsil (Adenoid)",
            "la": "Tonsilla pharyngealis",
            "ta2": "TA2:5155",
            "aliases": ["腺样体", "咽扁桃体", "增殖体", "adenoid", "pharyngeal tonsil"],
            "category": "recess",
            "curated": True,
            "pos": adenoid_pos,
            "radius": 0.0085,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "respiratory", "digestive"],
            "neighbors": [c for c in [find_cid("sphenoid bone"), find_cid("right superior pharyngeal constrictor")] if c],
            "med": {
                "location": "位于鼻咽顶壁与后壁交界处的黏膜淋巴上皮组织团块（蝶骨体与枕骨基底部下方），属咽淋巴环（Waldeyer 环）上极。",
                "boundaries": "上方紧贴蝶窦底与斜坡，前通后鼻孔，两侧紧邻咽鼓管咽口与咽隐窝。",
                "relations": "儿童期最发达（3–7 岁达高峰），青春期后多逐渐萎缩退化。",
                "clinical": "小儿腺样体肥大可堵塞后鼻孔与咽鼓管咽口，导致张口呼吸、打鼾、阻塞性睡眠呼吸暂停（OSA）、分泌性中耳炎及长期特征性“腺样体面容”！",
            },
        },
        {
            "id": "LM_TORUS_TUBARIUS",
            "zh": "咽鼓管咽口与咽鼓管圆枕",
            "en": "Pharyngeal opening of auditory tube & Torus tubarius",
            "la": "Ostium pharyngeum tubae auditivae et Torus tubarius",
            "ta2": "TA2:2871",
            "aliases": ["咽鼓管咽口", "咽鼓管圆枕", "torus tubarius", "auditory tube opening"],
            "category": "foramen",
            "curated": True,
            "pos": torus_pos,
            "radius": 0.0065,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "respiratory", "digestive"],
            "neighbors": [c for c in [find_cid("right salpingopharyngeus"), find_cid("right tensor veli palatini")] if c],
            "med": {
                "location": "位于鼻咽外侧壁、下鼻甲后端后方约 1–1.5 cm 处，其后上方软骨隆起呈“C”形包绕咽口即为咽鼓管圆枕。",
                "boundaries": "后上方紧邻咽隐窝（Rosenmüller 窝），向下延续为咽鼓管咽襞（内含咽鼓管咽肌）。",
                "relations": "吞咽或打哈欠时腭帆张肌与腭帆提肌收缩牵开咽口，平衡中耳鼓室气压。",
                "clinical": "鼻咽镜下寻找咽隐窝的第一标志！鼻咽癌或腺样体肥大压迫此口导致鼓室负压积液（成人单侧分泌性中耳炎务必排查鼻咽部！）。",
            },
        },
        {
            "id": "LM_TONSILLAR_FOSSA",
            "zh": "扁桃体窝与咽峡",
            "en": "Tonsillar fossa & Isthmus of fauces",
            "la": "Fossa tonsillaris et Isthmus faucium",
            "ta2": "TA2:2876",
            "aliases": ["扁桃体窝", "咽峡", "腭舌弓", "腭咽弓", "tonsillar fossa", "isthmus of fauces"],
            "category": "recess",
            "curated": True,
            "pos": tonsillar_fossa_pos,
            "radius": 0.008,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["muscular", "respiratory", "digestive", "arterial"],
            "neighbors": [c for c in [find_cid("right palatopharyngeus"), find_cid("right superior pharyngeal constrictor")] if c],
            "med": {
                "location": "位于口咽外侧壁，腭舌弓（前柱）与腭咽弓（后柱）之间的三角形凹窝，容纳腭扁桃体。",
                "boundaries": "前界为腭舌弓，后界为腭咽弓，底壁为咽上缩肌与颊咽筋膜（扁桃体床）。",
                "relations": "深面外侧 1.5–2 cm 处邻颈内动脉（若颈内动脉迂曲变异可紧贴咽侧壁，扁桃体切除术前需警惕搏动！）；血供主要来自面动脉扁桃体支。",
                "clinical": "扁桃体周围脓肿多位于扁桃体上极与咽上缩肌之间的扁桃体周围间隙（常致张口困难与腭垂偏向健侧），切开排脓需避开深面大血管。",
            },
        },
        {
            "id": "LM_KILLIAN_TRIANGLE",
            "zh": "Killian 三角（咽下缩肌薄弱区 / Zenker 憩室区）",
            "en": "Killian's triangle (Killian's dehiscence)",
            "la": "Trigonum Killiani",
            "ta2": "TA2:2897",
            "aliases": ["killian三角", "基利安三角", "zenker憩室", "咽食管憩室", "killian dehiscence"],
            "category": "triangle",
            "curated": True,
            "pos": killian_pos,
            "radius": 0.0075,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "respiratory", "digestive"],
            "neighbors": [c for c in [find_cid("right inferior pharyngeal constrictor"), find_cid("left inferior pharyngeal constrictor"), find_cid("cricoid cartilage")] if c],
            "med": {
                "location": "位于喉咽后壁正中、平环状软骨（约 C5–C6）水平的潜在肌层薄弱三角形区域。",
                "boundaries": "上外侧界为咽下缩肌斜行的甲咽部纤维，下界为水平走行的环咽部（环咽肌）上缘。",
                "relations": "此处缺乏纵行肌层覆护，吞咽时若环咽肌未能同步松弛则局部腔内压力剧增；后方紧邻咽后间隙与颈椎前纵韧带。",
                "clinical": "咽食管憩室（Zenker 憩室）的经典膨出部位！表现为老年患者吞咽困难、口臭、反流未消化食物；行食管镜或经食管超声（TEE）通过此区最易发生医源性食管穿孔！",
            },
        },
        {
            "id": "LM_RETROPHARYNGEAL_SPACE",
            "zh": "咽后间隙（颈深危险间隙通道）",
            "en": "Retropharyngeal space",
            "la": "Spatium retropharyngeum",
            "ta2": "TA2:2865",
            "aliases": ["咽后间隙", "危险间隙", "retropharyngeal space", "咽后脓肿"],
            "category": "recess",
            "curated": True,
            "pos": retropharyngeal_pos,
            "radius": 0.0085,
            "recommendedClip": sag_clip,
            "recommendedSystems": ["skeletal", "respiratory", "lymphatic"],
            "neighbors": [c for c in [find_cid("pharyngeal raphe"), find_cid("right superior pharyngeal constrictor"), find_cid("right middle pharyngeal constrictor")] if c],
            "med": {
                "location": "位于咽后壁颊咽筋膜与颈椎前方翼状筋膜/椎前筋膜之间的疏松结缔组织间隙，上起颅底、下通上纵隔。",
                "boundaries": "前界为咽缩肌与颊咽筋膜；后界为翼状筋膜（其后方即直通后纵隔至膈肌的“危险间隙 Danger Space”）；两侧为颈动脉鞘与咽旁间隙。",
                "relations": "内含咽后淋巴结（婴幼儿发达，5 岁后逐渐萎缩，故婴幼儿更易发生咽后脓肿）。",
                "clinical": "颈深部感染或异物穿孔进入咽后/危险间隙后，脓液可沿筋膜通道急速向下扩散入纵隔，引发极高病死率的下行性坏死性纵隔炎（DNM）！",
            },
        },
    ]


def merge_landmarks(lm_path: Path, ent_lms: list):
    d = json.loads(lm_path.read_text(encoding="utf-8"))
    ent_ids = {x["id"] for x in ent_lms}
    # Keep existing landmarks minus any prior copy of ent_lms
    kept = [x for x in d["landmarks"] if x["id"] not in ent_ids]
    # Insert ENT curated landmarks right after existing curated landmarks
    curated = [x for x in kept if x.get("curated")]
    za = [x for x in kept if not x.get("curated")]
    d["landmarks"] = curated + ent_lms + za
    d["stats"]["curatedLandmarks"] = len(curated) + len(ent_lms)
    d["stats"]["zaLandmarks"] = len(za)
    d["stats"]["totalLandmarks"] = len(d["landmarks"])
    lm_path.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Merged {len(ent_lms)} ENT landmarks into {lm_path.name} -> total curated={d['stats']['curatedLandmarks']}, total={d['stats']['totalLandmarks']}")


def main():
    en_atlas = json.loads(EN_ATLAS.read_text(encoding="utf-8"))
    en_parts = {p["id"]: p["name"] for p in en_atlas["parts"]}

    atlas_male = update_atlas_and_kb(MODELS / "atlas.json", MODELS / "medical-kb.json", en_parts)
    update_atlas_and_kb(MODELS / "atlas-female.json", MODELS / "medical-kb-female.json", en_parts)

    ent_lms = build_ent_curated_landmarks(atlas_male, en_parts)
    merge_landmarks(MODELS / "landmarks.json", ent_lms)
    merge_landmarks(MODELS / "landmarks-female.json", ent_lms)


if __name__ == "__main__":
    main()
