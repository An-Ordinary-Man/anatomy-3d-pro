#!/usr/bin/env python3
"""
Build trilingual (Chinese + English + TA2 Latin) medical knowledge base
and bidirectional 3D anatomical relationship graph for Human Atlas Pro.
"""
import json
import re
from pathlib import Path

BASE = Path("/home/huangtao/Desktop/huangchengqi/Anatomy")
ZH_ATLAS = BASE / "web/public/models/atlas.json"
EN_ATLAS = BASE / "assets/raw/human-atlas-en-atlas.json"
TA2_CSV = BASE / "assets/raw/z-anatomy/TA2.csv"
OUT_KB = BASE / "web/public/models/medical-kb.json"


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


CLINICAL_RECORDS = [
    {
        "match": ["biceps brachii"],
        "origin": "长头起自肩胛骨盂上结节；短头起自肩胛骨喙突",
        "insertion": "桡骨粗隆及前臂筋膜（肱二头肌腱膜）",
        "innervation": "肌皮神经（C5–C6）",
        "bloodSupply": "肱动脉肌支",
        "action": "屈肘关节、强力旋后前臂；长头协助屈肩并稳定肱骨头",
        "landmarks": "肱骨结节间沟（长头肌腱通过）、肘窝内侧肱动脉紧邻其肌腱内侧",
        "clinical": "长头腱炎常引起肩前结节间沟压痛；肱二头肌反射检查 C5–C6 节段。",
        "link_bones": ["humerus", "radius", "scapula"],
        "link_arteries": ["brachial artery", "axillary artery"],
        "link_nerves": [],
        "link_muscles": ["brachialis", "coracobrachialis", "triceps brachii"],
    },
    {
        "match": ["triceps brachii"],
        "origin": "长头起自肩胛骨盂下结节；外侧头起自肱骨后面桡神经沟上方；内侧头起自桡神经沟下方",
        "insertion": "尺骨鹰嘴",
        "innervation": "桡神经（C6–C8）",
        "bloodSupply": "肱深动脉",
        "action": "伸肘关节的主要肌肉；长头协助伸肩与内收肩关节",
        "landmarks": "肱骨桡神经沟、尺骨鹰嘴（肘后明显骨性标志）",
        "clinical": "肱骨中段骨折易损伤桡神经，但长头分支高位发出常得以保留；肱三头肌反射检查 C7。",
        "link_bones": ["humerus", "ulna", "scapula"],
        "link_arteries": ["brachial artery", "profunda brachii artery"],
        "link_nerves": [],
        "link_muscles": ["biceps brachii", "anconeus"],
    },
    {
        "match": ["pectoralis major"],
        "origin": "锁骨内侧半、胸骨前面、第1–6肋软骨及腹直肌鞘前层",
        "insertion": "肱骨大结节嵴",
        "innervation": "胸外侧神经（C5–C7）与胸内侧神经（C8–T1）",
        "bloodSupply": "胸肩峰动脉胸肌支、胸廓内动脉穿支",
        "action": "内收、旋内并前屈肩关节；上肢固定时可提肋助吸气",
        "landmarks": "三角肌胸大肌沟（头静脉走行于此）、腋前襞",
        "clinical": "锁骨下静脉穿刺与起搏器植入的重要体表解剖标志。",
        "link_bones": ["clavicle", "sternum", "humerus"],
        "link_arteries": ["thoraco-acromial artery", "axillary artery", "internal thoracic artery"],
        "link_nerves": [],
        "link_muscles": ["pectoralis minor", "serratus anterior"],
    },
    {
        "match": ["trapezius"],
        "origin": "枕外隆凸、上项线、项韧带及 C7–T12 棘突",
        "insertion": "锁骨外侧 1/3、肩峰及肩胛冈",
        "innervation": "副神经（CN XI，运动）及 C3–C4 脊神经（本体感觉）",
        "bloodSupply": "颈横动脉浅支",
        "action": "上部提肩胛骨、中部后缩肩胛骨、下部降肩胛骨；上下部协同使肩胛骨上回旋",
        "landmarks": "枕外隆凸、C7 隆椎棘突、肩胛冈",
        "clinical": "颈后三角手术损伤副神经可导致耸肩无力和肩胛骨下垂。",
        "link_bones": ["clavicle", "scapula", "occipital bone"],
        "link_arteries": ["subclavian artery", "transverse cervical artery"],
        "link_nerves": ["accessory nerve"],
        "link_muscles": ["sternocleidomastoid", "levator scapulae", "supraspinatus"],
    },
    {
        "match": ["supraspinatus"],
        "origin": "肩胛骨冈上窝",
        "insertion": "肱骨大结节上部",
        "innervation": "肩胛上神经（C5–C6）",
        "bloodSupply": "肩胛上动脉",
        "action": "启动肩关节外展（最初 0°–15°），并将肱骨头稳固压向关节盂（肩袖核心肌）",
        "landmarks": "肩胛切迹、肩峰下间隙、肱骨大结节",
        "clinical": "肩袖撕裂最常累及的肌腱；肩峰下撞击综合征在 60°–120° 出现疼痛弧。",
        "link_bones": ["scapula", "humerus"],
        "link_arteries": ["suprascapular artery"],
        "link_nerves": [],
        "link_muscles": ["infraspinatus", "subscapularis", "teres minor"],
    },
    {
        "match": ["infraspinatus"],
        "origin": "肩胛骨冈下窝",
        "insertion": "肱骨大结节中部",
        "innervation": "肩胛上神经（C5–C6）",
        "bloodSupply": "肩胛上动脉、旋肩胛动脉",
        "action": "外旋肩关节并稳定肱骨头（肩袖肌群）",
        "landmarks": "肩胛冈下方冈下窝、肱骨大结节",
        "clinical": "排球、棒球等过顶运动易引起冈盂切迹处肩胛上神经卡压致冈下肌萎缩。",
        "link_bones": ["scapula", "humerus"],
        "link_arteries": ["suprascapular artery"],
        "link_nerves": [],
        "link_muscles": ["supraspinatus", "teres minor", "subscapularis"],
    },
    {
        "match": ["sternocleidomastoid"],
        "origin": "胸骨头起自胸骨柄前面；锁骨头起自锁骨内侧 1/3 上面",
        "insertion": "颞骨乳突及枕骨上项线外侧部",
        "innervation": "副神经（CN XI）及 C2–C3 颈神经支",
        "bloodSupply": "枕动脉及甲状腺上动脉肌支",
        "action": "单侧收缩使头向同侧屈、面部转向对侧；双侧收缩屈颈（仰卧抬头）",
        "landmarks": "颈前三角与颈后三角分界标志、深面紧邻颈动脉鞘",
        "clinical": "斜颈（Torticollis）常累及此肌；颈内静脉穿刺常以两头间三角为进针定位。",
        "link_bones": ["sternum", "clavicle", "temporal bone"],
        "link_arteries": ["common carotid artery", "occipital artery", "superior thyroid artery"],
        "link_nerves": ["accessory nerve"],
        "link_muscles": ["trapezius"],
    },
    {
        "match": ["diaphragm"],
        "origin": "胸骨部（剑突后）、肋部（下 6 对肋及肋软骨内面）、腰部（左右膈脚起自 L1–L3 椎体）",
        "insertion": "中心腱（呈三叶草形）",
        "innervation": "膈神经（C3–C5，“C3, 4, 5 keeps the diaphragm alive”）",
        "bloodSupply": "膈上动脉、心包膈动脉、肌膈动脉及膈下动脉",
        "action": "最主要的吸气肌：收缩时穹窿下降增大胸腔容积，并协助腹压增加",
        "landmarks": "三大裂孔：腔静脉孔（T8）、食管裂孔（T10）、主动脉裂孔（T12）",
        "clinical": "膈神经受刺激可引起顽固性呃逆或肩部牵涉痛（C3–C5 皮节）；食管裂孔疝多发于 T10 裂孔。",
        "link_bones": ["sternum"],
        "link_arteries": ["thoracic aorta", "abdominal aorta", "internal thoracic artery"],
        "link_nerves": [],
        "link_muscles": [],
        "link_organs": ["heart", "liver", "stomach", "lung"],
    },
    {
        "match": ["rectus femoris"],
        "origin": "直头起自髂前下棘（AIIS）；反折头起自髋臼上缘",
        "insertion": "经髌骨及髌韧带止于胫骨粗隆",
        "innervation": "股神经（L2–L4）",
        "bloodSupply": "旋股外侧动脉降支",
        "action": "伸膝关节，同时是股四头肌中唯一跨髋关节屈髋的肌肉",
        "landmarks": "髂前下棘、髌骨、胫骨粗隆",
        "clinical": "短跑与踢球运动高发拉伤部位；膝腱反射评估 L3–L4 神经根功能。",
        "link_bones": ["femur", "patella", "tibia", "hip bone"],
        "link_arteries": ["lateral circumflex femoral artery", "femoral artery"],
        "link_nerves": [],
        "link_muscles": ["vastus lateralis", "vastus medialis", "vastus intermedius", "sartorius"],
    },
    {
        "match": ["gluteus maximus"],
        "origin": "髂骨臀后面（臀后线后方）、骶骨和尾骨背面及骶结节韧带",
        "insertion": "髂胫束（上部 3/4）及股骨臀肌粗隆（下部 1/4）",
        "innervation": "臀下神经（L5–S2）",
        "bloodSupply": "臀上动脉与臀下动脉",
        "action": "强力伸髋关节、外旋髋关节；起立、登梯及奔跑的核心动力肌",
        "landmarks": "髂嵴、坐骨结节、股骨大转子",
        "clinical": "臀部肌内注射需选择外上象限，避开深面梨状肌下孔穿出的坐骨神经。",
        "link_bones": ["femur", "sacrum", "hip bone"],
        "link_arteries": ["internal iliac artery", "superior gluteal artery", "inferior gluteal artery"],
        "link_nerves": [],
        "link_muscles": ["gluteus medius", "gluteus minimus"],
    },
    {
        "match": ["gastrocnemius"],
        "origin": "内侧头起自股骨内侧髁后面；外侧头起自股骨外侧髁后面",
        "insertion": "与比目鱼肌合为跟腱，止于跟骨结节",
        "innervation": "胫神经（S1–S2）",
        "bloodSupply": "腘动脉腓肠支",
        "action": "强力跖屈踝关节（提踵、跳跃推进），并跨膝协助屈膝",
        "landmarks": "腘窝下界、跟腱（人体最粗大肌腱）、跟骨结节",
        "clinical": "跟腱断裂（Thompson 试验阳性）与“网球腿”（内侧头肌腱结合部撕裂）高发区。",
        "link_bones": ["femur", "calcaneus", "tibia"],
        "link_arteries": ["popliteal artery"],
        "link_nerves": [],
        "link_muscles": ["soleus", "tibialis anterior"],
    },
    {
        "match": ["tibialis anterior"],
        "origin": "胫骨外侧髁、胫骨体上 2/3 外侧面及小腿骨间膜",
        "insertion": "内侧楔骨及第 1 跖骨底内侧面",
        "innervation": "腓深神经（L4–L5）",
        "bloodSupply": "胫前动脉",
        "action": "背屈踝关节并使足内翻；维持足内侧纵弓",
        "landmarks": "胫骨前缘外侧肌腹、伸肌支持带下方可见肌腱隆起",
        "clinical": "腓总/腓深神经受损导致“足下垂（跨阈步态）”；也是小腿前骨筋膜室综合征主要受累肌。",
        "link_bones": ["tibia", "fibula"],
        "link_arteries": ["anterior tibial artery"],
        "link_nerves": [],
        "link_muscles": ["gastrocnemius", "soleus"],
    },
    {
        "match": ["psoas major"],
        "origin": "T12–L5 椎体侧面、椎间盘及腰椎横突",
        "insertion": "与髂肌汇合经腹股沟韧带深面止于股骨小转子",
        "innervation": "腰丛前支（L1–L3）",
        "bloodSupply": "腰动脉与髂腰动脉",
        "action": "强力屈髋关节；下肢固定时前屈腰椎或侧屈脊柱",
        "landmarks": "腰椎旁深层、股三角外侧底、股骨小转子",
        "clinical": "化脓性脊柱炎脓液可沿腰大肌筋膜鞘向下流注至腹股沟形成寒性脓肿；腰大肌征提示腹膜后阑尾炎。",
        "link_bones": ["femur", "sacrum"],
        "link_arteries": ["abdominal aorta", "common iliac artery"],
        "link_nerves": [],
        "link_muscles": ["iliacus", "rectus femoris"],
    },
    {
        "match": ["humerus"],
        "origin": "上臂唯一长骨，上端连肩胛骨构成盂肱关节，下端连尺桡骨构成肘关节",
        "insertion": "上端含肱骨头、解剖颈、外科颈、大/小结节；下端含滑车、小头、内外上髁",
        "innervation": "骨膜由腋神经、桡神经、肌皮神经及正中神经分支支配",
        "bloodSupply": "肱动脉滋养动脉、旋肱前/后动脉",
        "action": "承担上肢力学杠杆传导，为肩袖肌、三角肌、肱二/三头肌提供关键附着",
        "landmarks": "外科颈（腋神经绕行）、桡神经沟（桡神经紧贴）、内上髁后方尺神经沟",
        "clinical": "“三大易伤神经部位”：外科颈骨折伤腋神经、中段骨折伤桡神经（垂腕）、内上髁骨折伤尺神经（爪形手）。",
        "link_bones": ["scapula", "radius", "ulna"],
        "link_arteries": ["brachial artery", "axillary artery"],
        "link_nerves": [],
        "link_muscles": ["biceps brachii", "triceps brachii", "supraspinatus", "pectoralis major"],
    },
    {
        "match": ["femur"],
        "origin": "人体最长、最粗壮的管状骨，约占身高的 1/4",
        "insertion": "近端含股骨头、股骨颈、大/小转子；远端含内外侧髁与髌面",
        "innervation": "闭孔神经、股神经及坐骨神经关节支与骨膜支",
        "bloodSupply": "旋股内/外侧动脉（主要供应股骨头）、股骨头韧带动脉、股深动脉穿支",
        "action": "承重、行走与奔跑的核心力学支柱，颈干角约 125°–130°",
        "landmarks": "大转子、小转子、粗线（Linea aspera）、收肌结节、内外侧髁",
        "clinical": "老年人股骨颈囊内骨折易破坏旋股内侧动脉支持带血管，引发股骨头缺血性坏死。",
        "link_bones": ["hip bone", "patella", "tibia"],
        "link_arteries": ["femoral artery", "lateral circumflex femoral artery", "popliteal artery"],
        "link_nerves": [],
        "link_muscles": ["rectus femoris", "gluteus maximus", "gastrocnemius", "psoas major"],
    },
    {
        "match": ["heart"],
        "origin": "位于中纵隔心包腔内，约 2/3 居正中线左侧，1/3 居右侧",
        "insertion": "由左/右心房与左/右心室四腔及四大瓣膜（二尖瓣、三尖瓣、主动脉瓣、肺动脉瓣）组成",
        "innervation": "心丛（交感神经 T1–T5 加快心率与心肌收缩；迷走神经 CN X 减慢心率）",
        "bloodSupply": "左冠状动脉（前降支 LAD、回旋支 LCX）与右冠状动脉（RCA）",
        "action": "体循环与肺循环的双泵引擎，每分钟泵血约 5 L（心输出量）",
        "landmarks": "心尖搏动位于左第 5 肋间锁骨中线内侧 1–2 cm；冠状沟、前/后室间沟",
        "clinical": "左前降支（LAD）狭窄是前壁心肌梗死最常见病因；四大瓣膜听诊区对应血流方向投射。",
        "link_bones": ["sternum"],
        "link_arteries": ["ascending aorta", "arch of aorta", "coronary artery", "pulmonary trunk"],
        "link_nerves": [],
        "link_muscles": ["diaphragm"],
        "link_organs": ["lung"],
    },
    {
        "match": ["ascending aorta", "arch of aorta", "descending aorta", "abdominal aorta", "thoracic aorta"],
        "origin": "起自左心室主动脉口（主动脉瓣上方窦部）",
        "insertion": "经升主动脉→主动脉弓→胸主动脉→腹主动脉，在 L4 水平分叉为左右髂总动脉",
        "innervation": "主动脉弓壁含压力感受器与化学感受器（经迷走神经传入）",
        "bloodSupply": "壁外滋养血管（Vasa vasorum）",
        "action": "人体最大弹性动脉主干，借助管壁弹性维持舒张压并向全身各器官输送富氧血",
        "landmarks": "主动脉弓三大分支：头臂干、左颈总动脉、左锁骨下动脉；T12 穿主动脉裂孔",
        "clinical": "主动脉夹层（Stanford A/B 型）与腹主动脉瘤（多位于肾动脉以下）属危急心血管疾病。",
        "link_bones": [],
        "link_arteries": ["common carotid artery", "subclavian artery", "brachial artery"],
        "link_nerves": [],
        "link_muscles": ["diaphragm"],
        "link_organs": ["heart", "kidney", "liver"],
    },
    {
        "match": ["brachial artery"],
        "origin": "在大圆肌下缘续于腋动脉",
        "insertion": "沿肱二头肌内侧沟下行至肘窝桡骨颈水平，分为桡动脉与尺动脉",
        "innervation": "交感缩血管神经纤维伴随外膜走行",
        "bloodSupply": "发出肱深动脉、尺侧上/下副动脉并参与肘关节动脉网",
        "action": "上臂、肘部及前臂与手部的主要动脉主干",
        "landmarks": "肱二头肌内侧沟（可触及搏动并压迫止血）、肘窝肱二头肌腱内侧",
        "clinical": "常规袖带血压测量（柯氏音听诊）标准部位；肱骨髁上骨折需警惕损伤引起前臂缺血挛缩。",
        "link_bones": ["humerus", "radius", "ulna"],
        "link_arteries": ["axillary artery", "radial artery", "ulnar artery"],
        "link_nerves": [],
        "link_muscles": ["biceps brachii", "triceps brachii"],
    },
    {
        "match": ["liver"],
        "origin": "人体最大实质性消化腺，位于右上腹膈下（右季肋区及腹上区）",
        "insertion": "由镰状韧带分为左右叶，按门静脉/肝静脉 Couinaud 分段法划分为 8 个功能肝段（I–VIII）",
        "innervation": "肝丛（交感来自腹腔神经节，副交感来自迷走神经）",
        "bloodSupply": "双重血供：门静脉（约占 75%，富营养静脉血）+ 肝固有动脉（约占 25%，富氧动脉血）",
        "action": "代谢中枢、解毒、合成血浆蛋白与凝血因子、分泌胆汁及储存糖原",
        "landmarks": "肝门（门静脉、肝固有动脉、肝总管出入处）、第一/二/三肝门、胆囊窝",
        "clinical": "Couinaud 8 段解剖是精准肝段切除术基础；门静脉高压导致食管胃底静脉曲张与腹水。",
        "link_bones": [],
        "link_arteries": ["abdominal aorta", "celiac trunk", "hepatic artery"],
        "link_nerves": [],
        "link_muscles": ["diaphragm"],
        "link_organs": ["stomach", "gallbladder", "pancreas", "heart"],
    },
    {
        "match": ["stomach"],
        "origin": "上接食管贲门（约 T11 左侧），下续十二指肠幽门（约 L1 右侧）",
        "insertion": "分为贲门部、胃底、胃体与幽门部（幽门窦/幽门管），具胃大弯与胃小弯",
        "innervation": "迷走神经（促分泌与蠕动）与腹腔丛交感神经（抑制运动、传导痛觉）",
        "bloodSupply": "胃左/右动脉（胃小弯动脉弓）、胃网膜左/右动脉（胃大弯动脉弓）、胃短动脉",
        "action": "机械研磨食物、分泌胃酸（HCl）与胃蛋白酶原进行初步化学消化并吸收少量水/酒精",
        "landmarks": "角切迹（胃小弯最易发溃疡处）、幽门括约肌、胃床（紧邻胰腺与脾动脉）",
        "clinical": "胃后壁溃疡穿孔易侵蚀后方脾动脉引发大出血；胃癌淋巴结清扫沿腹腔干三大分支分站进行。",
        "link_bones": [],
        "link_arteries": ["abdominal aorta", "celiac trunk", "splenic artery"],
        "link_nerves": [],
        "link_muscles": ["diaphragm"],
        "link_organs": ["liver", "spleen", "pancreas", "esophagus"],
    },
    {
        "match": ["kidney"],
        "origin": "腹膜后实质器官，位于脊柱两侧（约 T12–L3 水平，右肾因肝压迫略低于左肾 1–2 cm）",
        "insertion": "内部由肾皮质、肾髓质（肾锥体）、肾小盏、肾大盏与肾盂构成，续为输尿管",
        "innervation": "肾丛（T10–L1 交感神经及迷走神经纤维）",
        "bloodSupply": "肾动脉直接发自腹主动脉（约占心输出量 20%–25%），分段动脉为终末动脉无吻合",
        "action": "滤过血浆生成尿液、调节水电解质与酸碱平衡、分泌肾素与促红细胞生成素（EPO）",
        "landmarks": "肾门由前向后排列：肾静脉（V）→ 肾动脉（A）→ 肾盂（P）；第 12 肋斜跨肾后方",
        "clinical": "肾结石易嵌顿于输尿管三处生理狭窄（肾盂输尿管移行处、跨髂血管处、膀胱壁内段）。",
        "link_bones": [],
        "link_arteries": ["abdominal aorta", "renal artery"],
        "link_nerves": [],
        "link_muscles": ["psoas major", "diaphragm"],
        "link_organs": ["urinary bladder", "liver"],
    },
    {
        "match": ["optic nerve"],
        "origin": "第 II 对脑神经（CN II），由视网膜神经节细胞轴突汇聚而成",
        "insertion": "经视神经管入颅中窝，于蝶鞍上方形成视交叉，续为视束止于外侧膝状体",
        "innervation": "特殊躯体感觉纤维（视觉传入），外包三层脑膜及蛛网膜下腔",
        "bloodSupply": "眼动脉及视网膜中央动脉",
        "action": "传导视觉信号及瞳孔对光反射传入通路",
        "landmarks": "视神经盘（生理盲点）、视神经管、视交叉（紧邻垂体上方）",
        "clinical": "颅内压增高经视神经鞘传导引发视乳头水肿；垂体瘤压迫视交叉导致双颞侧偏盲。",
        "link_bones": ["sphenoid bone"],
        "link_arteries": ["internal carotid artery", "ophthalmic artery"],
        "link_nerves": ["oculomotor nerve", "ophthalmic nerve"],
        "link_muscles": [],
        "link_organs": ["brain"],
    },
    {
        "match": ["oculomotor nerve"],
        "origin": "第 III 对脑神经（CN III），起自中脑动眼神经核及 Edinger-Westphal 副交感核",
        "insertion": "经海绵窦外侧壁及眶上裂入眶，分上、下两支支配多数眼外肌与瞳孔括约肌",
        "innervation": "支配上直肌、下直肌、内直肌、下斜肌、提上睑肌及瞳孔括约肌/睫状肌",
        "bloodSupply": "大脑后动脉与小脑上动脉穿支、海绵窦段颈内动脉小支",
        "action": "控制眼球上/下/内转、提上睑及缩瞳、晶状体调节反射",
        "landmarks": "脚间窝出脑、紧邻后交通动脉走行、眶上裂总腱环",
        "clinical": "后交通动脉瘤或小脑幕切迹疝压迫可致动眼神经麻痹：上睑下垂、眼球外下斜视、瞳孔散大。",
        "link_bones": ["sphenoid bone"],
        "link_arteries": ["internal carotid artery", "posterior communicating artery"],
        "link_nerves": ["trochlear nerve", "optic nerve", "ophthalmic nerve"],
        "link_muscles": [],
    },
    {
        "match": ["ophthalmic nerve", "trigeminal nerve"],
        "origin": "第 V 对脑神经（CN V）第一支（V1，眼神经），发自三叉神经节",
        "insertion": "经海绵窦外侧壁及眶上裂入眶，分泪腺神经、额神经与鼻睫神经三支",
        "innervation": "纯躯体感觉神经，传导额部、上睑、角膜、鼻背及鼻窦黏膜痛温触觉",
        "bloodSupply": "脑膜中动脉与眼动脉神经滋养支",
        "action": "角膜反射的感觉传入通路及面部上 1/3 区域感觉传导",
        "landmarks": "眶上切迹/孔（眶上神经出口，三叉神经痛常见压痛点）",
        "clinical": "眼带状疱疹累及鼻睫神经时，鼻尖出现水疱（Hutchinson 征）高度提示角膜受累风险。",
        "link_bones": ["frontal bone", "sphenoid bone"],
        "link_arteries": ["internal carotid artery", "ophthalmic artery"],
        "link_nerves": ["oculomotor nerve", "optic nerve", "trochlear nerve"],
        "link_muscles": [],
    },
]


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

    en_norm_to_cids = {}
    for c in zh["concepts"]:
        ename = en_concepts.get(c["id"], "")
        nk = norm(ename)
        en_norm_to_cids.setdefault(nk, []).append(c["id"])

    def find_concept_ids(keyword: str):
        kw = norm(keyword)
        if kw in en_norm_to_cids:
            cids = sorted(en_norm_to_cids[kw], key=lambda cid: len(en_concepts.get(cid, "")))
            return cids[:3]
        matched = []
        for c in zh["concepts"]:
            en_low = en_concepts.get(c["id"], "").lower()
            if en_low == kw or en_low == f"left {kw}" or en_low == f"right {kw}" or kw in en_low:
                matched.append(c["id"])
        matched.sort(key=lambda cid: len(en_concepts.get(cid, "")))
        return matched[:3]

    concepts_kb = {}
    ta2_matched_count = 0
    zh_fixed_count = 0

    for c in zh["concepts"]:
        cid = c["id"]
        en_name = en_concepts.get(cid, "")
        orig_zh = c["name"]
        fixed_zh = apply_zh_fix(en_name, orig_zh)
        if fixed_zh != orig_zh:
            zh_fixed_count += 1
        tid, lat = lookup_ta2(en_name)
        if tid:
            ta2_matched_count += 1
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

    clinical_linked_concepts = 0
    for rec in CLINICAL_RECORDS:
        target_cids = []
        for mkw in rec["match"]:
            mkw_l = mkw.lower()
            for c in zh["concepts"]:
                en_l = en_concepts.get(c["id"], "").lower()
                is_exact = en_l == mkw_l or en_l == f"left {mkw_l}" or en_l == f"right {mkw_l}"
                is_sub = (
                    mkw_l in en_l
                    and len(en_l) <= len(mkw_l) + 28
                    and "branch of" not in en_l
                    and ("artery" in mkw_l or "artery" not in en_l)
                    and ("vein" in mkw_l or "vein" not in en_l)
                )
                if is_exact or is_sub:
                    target_cids.append(c["id"])
        target_cids = list(dict.fromkeys(target_cids))

        links = {}
        for role_key, src_field in [
            ("bones", "link_bones"),
            ("arteries", "link_arteries"),
            ("nerves", "link_nerves"),
            ("muscles", "link_muscles"),
            ("organs", "link_organs"),
        ]:
            resolved = []
            for kw in rec.get(src_field, []):
                resolved.extend(find_concept_ids(kw))
            resolved = [cid for cid in dict.fromkeys(resolved) if cid not in target_cids]
            if resolved:
                links[role_key] = resolved[:8]

        clinical_payload = {
            "origin": rec["origin"],
            "insertion": rec["insertion"],
            "innervation": rec["innervation"],
            "bloodSupply": rec["bloodSupply"],
            "action": rec["action"],
            "landmarks": rec["landmarks"],
            "clinical": rec["clinical"],
        }

        for cid in target_cids:
            entry = concepts_kb[cid]
            entry["med"] = clinical_payload
            if links:
                existing_links = entry.setdefault("links", {})
                for rk, rlist in links.items():
                    merged = list(dict.fromkeys(existing_links.get(rk, []) + rlist))
                    existing_links[rk] = merged[:10]
            clinical_linked_concepts += 1

        primary_rep = target_cids[:2]
        if primary_rep:
            for rk, rlist in links.items():
                for other_cid in rlist:
                    other_entry = concepts_kb.get(other_cid)
                    if not other_entry:
                        continue
                    rev_role = "muscles" if rec.get("link_bones") and rk in ("bones", "arteries", "nerves") else "organs"
                    rev_links = other_entry.setdefault("links", {})
                    merged = list(dict.fromkeys(rev_links.get(rev_role, []) + primary_rep))
                    rev_links[rev_role] = merged[:10]

    output = {
        "version": "1.0",
        "sources": {
            "geometry": "BodyParts3D 4.0 (CC BY-SA 2.1 JP / 4.0)",
            "terminology": "Terminologia Anatomica 2 via Z-Anatomy TA2.csv (CC BY-SA 4.0)",
        },
        "stats": {
            "parts": len(parts_kb),
            "concepts": len(concepts_kb),
            "ta2Matched": ta2_matched_count,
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
    for sample_kw in ["biceps brachii", "humerus", "heart", "rectus femoris", "diaphragm", "brachial artery"]:
        cids = find_concept_ids(sample_kw)
        if cids:
            cid = cids[0]
            e = concepts_kb[cid]
            print(f"Sample [{sample_kw}] -> {cid}: zh={e.get('zh')}, en={e.get('en')}, ta2={e.get('ta2')}, la={e.get('la')}, links={e.get('links')}")


if __name__ == "__main__":
    main()
