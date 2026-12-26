#!/usr/bin/env python3
"""
Build Mode A (whole-body-subtree) detailed-anatomy manifests that reuse
fine-grained subtrees already embedded in `public/models/atlas.json` and
`public/models/atlas-female.json` (0 MB extra download, instant offline load):

  1. lung     — Right (154) & Left (124) bronchopulmonary tree (bronchi + pulmonary arteries/veins)
  2. brain    — 283-region Allen Brain Atlas (100% Chinese neuroanatomy) + 34 cerebral arteries (Willis circle)
  3. mammary  — Female Left & Right mammary gland (16 parts: lobes, lactiferous ducts/sinuses, Cooper ligaments)
  4. placenta — Female placenta & umbilical cord (8 parts: amnion, basal/chorionic plates, placental vessels, umbilical vessels)

Updates `public/models/detailed/registry.json` cleanly (idempotent).
"""

import json
import re
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ATLAS_M_PATH = ROOT / "public" / "models" / "atlas.json"
ATLAS_F_PATH = ROOT / "public" / "models" / "atlas-female.json"
KB_M_PATH = ROOT / "public" / "models" / "medical-kb.json"
KB_F_PATH = ROOT / "public" / "models" / "medical-kb-female.json"
DETAILED_DIR = ROOT / "public" / "models" / "detailed"

# 100% textbook Chinese neuroanatomy mapping for all 139 unique English Allen Brain base names
# Format: base_en -> (zh_name, group_id, layer, summary, clinical)
BRAIN_CATALOG: dict[str, tuple[str, str, int, str, str]] = {
    # Cortex (layer 0, translucent outer shell in layered mode)
    "Primary motor cortex": ("初级运动皮层（中央前回）", "cortex", 0, "位于额叶中央前回（Brodmann 4区），呈倒置躯体运动定位，发出皮质脊髓束支配对侧躯体随意运动。", "损伤可致对侧中枢性偏瘫（上运动神经元瘫痪），伴肌张力增高及病理征阳性。"),
    "Postcentral gyrus": ("中央后回（初级躯体感觉皮层）", "cortex", 0, "位于顶叶中央沟后方（Brodmann 3,1,2区），接收丘脑腹后核传入的对侧躯体痛温触压与本体感觉。", "损伤可引起对侧精细触觉、实体觉及位置觉减退或感觉性癫痫发作。"),
    "Superior frontal gyrus": ("额上回", "cortex", 0, "位于额叶背外侧上部与内侧面，含辅助运动区（SMA）与前额叶背外侧部，参与运动规划与工作记忆。", "损伤可引起意志减退、运动启动困难及高级执行功能障碍。"),
    "Middle frontal gyrus": ("额中回", "cortex", 0, "位于额叶背外侧中部，含额叶眼动区（FEF）及背外侧前额叶核心区，主导注意力、工作记忆与决策。", "额中回后部病变可致双眼向病灶侧共同偏斜及执行功能受损。"),
    "Inferior frontal gyrus opercular part": ("额下回盖部（Broca 区后部）", "cortex", 0, "位于额下回后部（Brodmann 44区），优势半球属运动性语言中枢（Broca 区）核心组成部分。", "优势半球损伤可致运动性失语（Broca 失语），表现为理解相对保留而表达困难。"),
    "Inferior frontal gyrus triangular part": ("额下回三角部（Broca 区前部）", "cortex", 0, "位于额下回中部（Brodmann 45区），与盖部共同构成运动性语言中枢，参与语义检索与句法组织。", "优势半球病变常引起语法缺失与言语流畅度显著下降。"),
    "Frontal pole": ("额极", "cortex", 0, "额叶最前端（Brodmann 10区），是人类进化最发达的前额叶区域，负责多任务协调、远期规划与元认知。", "额极挫裂伤或占位病变常引起人格改变、判断力下降及情感淡漠。"),
    "Frontal operculum": ("额盖", "cortex", 0, "覆盖于外侧沟前上方与岛叶前部的额叶皮层，参与言语发声协调与味觉/内脏感觉整合。", "双侧前岛盖综合征（Foix-Chavany-Marie 综合征）可表现为皮层性假性球麻痹。"),
    "Frontomarginal gyrus": ("额缘回", "cortex", 0, "位于额极下缘与眶额皮层交界处，参与情绪价值评估与决策调控。", "眶额-额极区损伤常导致冲动控制障碍与社会行为异常。"),
    "Gyrus rectus straight gyrus": ("直回", "cortex", 0, "位于额叶眶面最内侧、嗅束内侧，属腹内侧前额叶一部分，参与情绪调节与自主神经整合。", "前交通动脉瘤破裂或手术入路常紧邻直回。"),
    "Medial orbital gyrus": ("眶内侧回", "cortex", 0, "位于额叶眶面内侧部，参与奖赏评估、情绪记忆与嗅觉-味觉整合。", "眶额叶病变可引起情绪不稳定及嗅觉辨别障碍。"),
    "Lateral orbital gyrus": ("眶外侧回", "cortex", 0, "位于额叶眶面外侧，参与行为抑制与负性反馈学习。", "眶外侧皮层功能异常与强迫行为及冲动控制障碍相关。"),
    "Anterior intermediate orbital gyrus": ("眶前中间回", "cortex", 0, "额叶眶面中央前部皮层，连接嗅觉与多模态感觉奖赏网络。", "颅前窝底外伤易累及眶面皮层，导致性格与情绪改变。"),
    "Posterior intermediate orbital gyrus": ("眶后中间回", "cortex", 0, "额叶眶面后部皮层，与岛叶前部及杏仁核纤维联系密切。", "参与内脏情绪体验与自主神经反应调控。"),
    "Rostral gyrus": ("嘴侧回（额叶内侧前部）", "cortex", 0, "位于额叶内侧面扣带回前下方，属内侧前额叶网络组成部分。", "参与自我参照思维与情绪评价。"),
    "Paracentral lobule rostral part": ("中央旁小叶前部", "cortex", 0, "位于大脑内侧面中央沟上端前方，支配对侧下肢及会阴部随意运动。", "大脑前动脉闭塞累及此处可致对侧下肢为主的偏瘫及排尿障碍。"),
    "Paracentral lobule caudal part": ("中央旁小叶后部", "cortex", 0, "位于大脑内侧面中央沟上端后方，接收对侧下肢与会阴部躯体感觉。", "病变引起对侧下肢感觉障碍及尿失禁。"),
    "Supraparietal lobule": ("顶上小叶", "cortex", 0, "位于顶内沟上方（Brodmann 5,7区），负责躯体感觉联合整合、空间定位与手眼协调。", "损伤可致对侧实体觉丧失（触觉失认）与视空间定向障碍。"),
    "Supramarginal gyrus": ("缘上回", "cortex", 0, "位于顶下小叶前部（Brodmann 40区），环绕外侧沟后支末端，参与语音处理、触觉辨识与运用功能。", "优势半球损伤可致观念运动性失用与传导性失语。"),
    "Angular gyrus": ("角回", "cortex", 0, "位于顶下小叶后部（Brodmann 39区），是视觉、听觉与躯体感觉的高级联络中枢，参与阅读与计算。", "优势半球角回病变可引起 Gerstmann 综合征（失写、失算、手指失认、左右定向障碍）。"),
    "Precuneus": ("楔前叶", "cortex", 0, "位于顶叶内侧面扣带沟边缘支与顶枕沟之间，是默认模式网络（DMN）核心枢纽，参与情景记忆与自我意识。", "阿尔茨海默病早期常出现楔前叶与后扣带回代谢减低。"),
    "Parietal operculum": ("顶盖（次级躯体感觉皮层）", "cortex", 0, "位于外侧沟上壁后部、覆盖岛叶后部，含次级躯体感觉皮层（SII），参与痛觉与精细触觉加工。", "损伤可引起对侧痛温觉异常或触觉辨别能力下降。"),
    "Superior temporal gyrus": ("颞上回", "cortex", 0, "位于颞叶外侧面最上方，后部在优势半球包含感觉性语言中枢（Wernicke 区），负责听觉与语言理解。", "优势半球颞上回后部病变可致感觉性失语（流畅但答非所问、听理解障碍）。"),
    "Middle temporal gyrus": ("颞中回", "cortex", 0, "位于颞上沟与颞下沟之间，参与语义理解、听觉-视觉联合与面部/文字识别。", "病变可引起命名性失语与语义记忆提取障碍。"),
    "Inferior temporal gyrus": ("颞下回", "cortex", 0, "位于颞叶外侧下部，属腹侧视觉通路终点，负责复杂物体形状、面孔与文字的高级视觉识别。", "双侧或优势侧病变可导致视觉失认症。"),
    "Temporal pole": ("颞极", "cortex", 0, "颞叶最前端（Brodmann 38区），是边缘系统与多模态语义网络的交汇枢纽，参与社会情感与语义记忆。", "额颞叶痴呆（语义性痴呆）常以颞极显著萎缩为特征。"),
    "Transverse temporal gyrus Heschls gyrus": ("颞横回（Heschl 回 · 初级听觉皮层）", "cortex", 0, "隐于外侧沟下壁颞上回内面（Brodmann 41,42区），接收内侧膝状体听辐射传入，为初级听觉皮层。", "因双侧听觉通路交叉投射，单侧损伤极少全聋，双侧损伤可致皮层性耳聋。"),
    "Planum temporale": ("颞平面", "cortex", 0, "位于颞横回后方的颞上回上表面，通常左侧显著大于右侧，是语言听觉加工的关键区域。", "左侧颞平面不对称性减弱与部分发育性阅读障碍相关。"),
    "Planum polare": ("颞极平面", "cortex", 0, "位于颞横回前方的颞上回上表面，参与听觉高级加工与音乐/韵律感知。", "参与复杂声学特征的听觉联合处理。"),
    "Occipitotemporal fusiform gyrus temporal part": ("枕颞外侧回（梭状回颞部）", "cortex", 0, "位于颞叶底面，参与面孔识别（FFA）与物体视觉表征。", "病变可引起面孔失认症（脸盲症）。"),
    "Lateral occipitotemporal fusiform gyrus occipital part": ("枕颞外侧回（梭状回枕部）", "cortex", 0, "位于枕颞交界底面，参与颜色、文字形态与复杂物体视觉加工。", "损伤可致获得性色盲（皮层色觉障碍）或纯失读。"),
    "Superior occipital gyrus": ("枕上回", "cortex", 0, "位于枕叶背外侧上部，属视觉联合皮层，参与空间运动视觉信息处理。", "大脑后动脉或分水岭梗死可累及枕叶联合皮层。"),
    "Inferior occipital gyrus": ("枕下回", "cortex", 0, "位于枕叶外侧下部，参与物体形态与早期视觉特征整合。", "枕叶病变常伴视野缺损或视觉空间加工障碍。"),
    "Occipital pole": ("枕极", "cortex", 0, "枕叶最后端，主要对应视网膜黄斑中心凹的初级视觉皮层投射区。", "因常获大脑中/后动脉双重血供，大脑后动脉闭塞时常出现“黄斑回避”。"),
    "Cuneus": ("楔叶", "cortex", 0, "位于枕叶内侧面顶枕沟与距状沟之间，距状沟上唇代表对侧下方视野初级视觉皮层。", "楔叶病变可引起对侧下象限盲。"),
    "Lingual gyrus medial occipitotemporal gyrus": ("舌回（枕颞内侧回）", "cortex", 0, "位于距状沟下方、枕叶内侧底面，代表对侧上方视野初级视觉皮层并参与文字与面孔处理。", "舌回损伤可致对侧上象限盲或视觉性失认。"),
    "Short insular gyri": ("岛短回（前岛叶）", "cortex", 0, "深藏于外侧沟底部的岛叶前部，负责内感受（心跳、疼痛、恶心）、味觉与情绪共情。", "前岛叶功能异常与慢性疼痛、成瘾渴求及自主神经失调密切相关。"),
    "Long insular gyri": ("岛长回（后岛叶）", "cortex", 0, "位于岛中央沟后方的岛叶后部，接收脊髓丘脑束痛温觉与前庭信息投射。", "后岛叶病变可导致痛温觉异常或眩晕感。"),
    "Limen insula": ("岛阈", "cortex", 0, "岛叶前下缘与前穿质交界处，大脑中动脉主干紧贴此处分叉。", "翼点入路分离外侧裂时，岛阈是辨认大脑中动脉分叉的重要解剖标志。"),
    "Frontal agranular insular cortex area Fl": ("额无颗粒岛叶皮层（Fl区）", "cortex", 0, "位于岛叶最前下缘与眶额叶移行区，整合内脏自主神经与情绪动机信号。", "参与内感受-情绪转换及摄食行为调节。"),
    "Temporal agranular insular cortex area Tl": ("颞无颗粒岛叶皮层（Tl区）", "cortex", 0, "位于岛叶前下与颞极移行区，连接嗅觉、味觉及边缘情绪环路。", "颞叶内侧癫痫常可向岛叶前下部扩散。"),
    "Paracingulate gyrus": ("旁扣带回", "cortex", 0, "位于额叶内侧面扣带回上方，参与社会认知、冲突监测与执行控制。", "作为前扣带-内侧额叶网络延伸，参与错误检测与情绪调节。"),
    "Cingulate gyrus rostral anterior part": ("前扣带回（嘴侧部）", "limbic", 1, "位于胼胝体膝部周围，连接前额叶与边缘系统，调控情绪评价、疼痛情感体验与自主神经活动。", "前扣带回功能紊乱与抑郁症、慢性疼痛及缄默症（无动性缄默）相关。"),
    "Cingulate gyrus caudal posterior part": ("后扣带回（尾侧部）", "limbic", 1, "位于胼胝体压部上方，与楔前叶共同构成默认模式网络核心，参与空间记忆与情景回忆。", "阿尔茨海默病最早出现淀粉样蛋白沉积与代谢降低的区域之一。"),
    "Subcallosal gyrus parolfactory gyrus": ("胼胝体下回（旁嗅回）", "limbic", 1, "位于胼胝体嘴下方，属边缘皮层与腹内侧前额叶关键节点（Brodmann 25区）。", "是难治性抑郁症深部脑刺激（DBS）研究的重要靶点区域。"),
    "Ingulo parahippocampal isthmus": ("扣带回峡（扣带-海马旁回峡）", "limbic", 1, "连接后扣带回与海马旁回的狭窄皮层移行带，环绕胼胝体压部后下方。", "作为 Papez 记忆环路的关键通道，连接海马结构与扣带皮层。"),
    "Anterior parahippocampal gyrus": ("海马旁回前部（内嗅皮层区）", "limbic", 1, "位于颞叶内侧底面前部，含内嗅皮层，是大脑新皮层通往海马的主要门户。", "阿尔茨海默病最早出现神经原纤维缠结与神经元丢失的部位。"),
    "Posterior parahippocampal gyrus": ("海马旁回后部", "limbic", 1, "位于颞叶内侧底面后部，含海马旁位置区（PPA），参与场景与空间环境记忆。", "病变可导致地形定向障碍（迷路）。"),
    "Perirhinal gyrus rostral part of FuGt": ("嗅周回（鼻周皮层）", "limbic", 1, "位于侧副沟前部周围，负责物体再认记忆与多模态语义整合。", "颞叶内侧病变累及嗅周皮层会显著损害物体辨认记忆。"),
    "Gyrus ambiens": ("环回", "limbic", 1, "位于颞叶内侧钩回前内侧的小回，紧邻杏仁核皮层与内嗅皮层。", "颅内压增高致小脑幕切迹疝时，钩回与环回易向下疝出压迫动眼神经。"),
    "Piriform region": ("梨状区（初级嗅觉皮层）", "limbic", 1, "位于外侧嗅纹末端及颞叶内侧前部，直接接收嗅球传入，为初级嗅觉皮层。", "梨状区异常放电可引发嗅幻觉（钩回发作）。"),
    "Lateral olfactory gyrus": ("外侧嗅回", "limbic", 1, "沿外侧嗅纹分布的古皮层带，将嗅球冲动传导至梨状皮层与杏仁核。", "属初级嗅觉通路重要皮层结构。"),
    "Anterior olfactory nucleus": ("前嗅核", "limbic", 1, "位于嗅球与嗅束交界处，接收嗅球输出并经前连合投射至对侧嗅球。", "帕金森病早期常于前嗅核出现 α-突触核蛋白沉积，伴早期嗅觉减退。"),
    "Olfactory bulb": ("嗅球", "limbic", 1, "位于筛板上方、额叶眶面下方，是嗅神经第一级中继站，接收鼻腔嗅黏膜传入。", "颅前窝骨折撕裂嗅丝或嗅球挫伤常引起永久性嗅觉丧失。"),
    "Olfactory tract": ("嗅束", "limbic", 1, "自嗅球向后走行于嗅沟内，将嗅觉冲动传导至梨状皮层、杏仁核与内嗅皮层。", "嗅沟脑膜瘤常压迫嗅束并可引起 Foster-Kennedy 综合征。"),

    # White matter & commissures (layer 1)
    "White matter of forebrain": ("前脑白质（大脑半球髓质）", "white_matter", 1, "由大脑半球内大量有髓神经纤维组成，包括投射纤维（内囊）、联络纤维与连合纤维。", "脑白质高信号（脑小血管病）与多发性硬化常累及前脑白质。"),
    "White matter of hindbrain": ("后脑白质（小脑与脑桥髓质）", "white_matter", 1, "包含小脑髓体与脑干主要传导束，负责小脑与大脑、脊髓之间的高速信息联络。", "后颅窝脱髓鞘或脑桥中央髓鞘溶解症可累及此区。"),
    "Anterior commissure": ("前连合", "white_matter", 1, "横跨中线位于穹窿柱前方的白质纤维束，连接左右颞叶前部、杏仁核与嗅觉结构。", "神经影像中常与后连合共同构成 AC-PC 标准立体定向参考平面。"),
    "Fornix": ("穹窿", "limbic", 2, "弓形白质纤维束，起自海马伞，经穹窿脚、体、柱投射至乳头体，是 Papez 记忆环路主干。", "双侧穹窿受损（如第三脑室肿瘤术后）可导致严重顺行性遗忘。"),
    "Mammillothalamic tract": ("乳头丘脑束", "limbic", 2, "连接下丘脑乳头体与丘脑前核群的致密纤维束，属 Papez 记忆环路关键环节。", "乳头丘脑束梗死可导致显著的近期记忆障碍（丘脑性遗忘）。"),
    "Optic chiasm": ("视交叉", "white_matter", 2, "位于蝶鞍上方、垂体柄前方，双侧视网膜鼻侧纤维在此交叉至对侧视束。", "垂体瘤向上压迫视交叉中央部可引起典型的双颞侧偏盲。"),
    "Optic tract": ("视束", "white_matter", 2, "起自视交叉向后外绕大脑脚至外侧膝状体，传导对侧同向视野视觉信息。", "视束病变表现为对侧同向偏盲，常伴相对性传入性瞳孔障碍。"),
    "Optic radiation": ("视辐射（膝状体距状束）", "white_matter", 1, "起自丘脑外侧膝状体，经内囊后肢及颞顶叶白质（含 Meyer 袢）投射至枕叶距状沟皮层。", "颞叶病变伤及 Meyer 袢可致对侧上象限盲；顶叶病变可致对侧下象限盲。"),

    # Limbic deep structures: Hippocampus & Amygdala (layer 2)
    "Head of hippocampus": ("海马头", "limbic", 2, "海马最前端膨大部，呈趾状隆起（海马足），紧邻杏仁核后方，参与情景记忆编码与情绪整合。", "颞叶内侧硬化（海马硬化）是成人难治性颞叶癫痫最常见病因。"),
    "Body of hippocampus": ("海马体", "limbic", 2, "位于侧脑室下角底壁中部，与齿状回共同完成短期记忆向长期记忆的巩固。", "海马萎缩是阿尔茨海默病早期结构影像学核心标志。"),
    "Tail of hippocampus": ("海马尾", "limbic", 2, "海马后部向内上弯曲移行为穹窿脚，参与空间导航与记忆检索。", "参与海马-新皮层记忆回路的后部输出。"),
    "Amygdaloid complex": ("杏仁核复合体", "limbic", 2, "位于颞叶内侧钩回深面、海马头前方，主导恐惧条件反射、情绪记忆与自主神经应激反应。", "双侧杏仁核损伤可致 Klüver-Bucy 综合征（情绪淡漠、恐惧消失、过度口欲）。"),
    "Amygdalohippocampal area": ("杏仁海马移行区", "limbic", 2, "位于杏仁核后内侧与海马头交界处，协调情绪与情景记忆编码。", "参与情绪事件强化记忆形成的神经机制。"),
    "Anterior amygdaloid area": ("杏仁核前区", "limbic", 2, "杏仁核前端过渡区，与基底前脑及嗅觉系统纤维联系密切。", "参与嗅觉触发的情绪与警觉反应。"),
    "Anterior cortical nucleus": ("杏仁核前皮质核", "limbic", 2, "接收嗅球直接投射的杏仁核表层核团，参与嗅觉情绪与社会行为调节。", "属嗅觉-边缘整合核团。"),
    "Posterior cortical nucleus": ("杏仁核后皮质核", "limbic", 2, "位于杏仁核后内侧表层，与海马及下丘脑联系密切。", "参与本能行为与内分泌应激调节。"),
    "Basolateral nucleus basal nucleus": ("杏仁核基底外侧核（基底核）", "limbic", 2, "杏仁核最大核团之一，接收广泛大脑皮层与丘脑感觉输入，负责情绪价值评估。", "是恐惧记忆形成与焦虑调控的核心微环路节点。"),
    "Basomedial nucleus accessory basal nucleus": ("杏仁核基底内侧核（副基底核）", "limbic", 2, "位于基底核内侧，将皮层情绪信息整合后投射至中央核与下丘脑。", "参与应激反应与情绪相关行为选择。"),
    "Lateral nucleus": ("杏仁核外侧核", "limbic", 2, "杏仁核主要感觉信息输入门户，接收听觉、视觉与躯体感觉皮层投射。", "在恐惧条件化学习的突触可塑性中起关键启动作用。"),
    "Medial nucleus": ("杏仁核内侧核", "limbic", 2, "与嗅觉系统及下丘脑密切联系，调节防御、社交与生殖本能行为。", "参与信息素与情绪驱动的下丘脑内分泌活动。"),
    "Central nuclear group": ("杏仁核中央核群", "limbic", 2, "杏仁核主要输出核团，下行投射至脑干自主神经核与导水管周围灰质，触发心率/血压与僵直反应。", "主导焦虑与恐惧时的自主神经及行为表达。"),
    "Bed nucleus of stria terminalis": ("终纹床核（BNST）", "limbic", 2, "位于前连合上方、尾状核头内侧，属延伸杏仁核，介导持续性焦虑与慢性应激反应。", "在应激诱发的焦虑障碍与成瘾复发中起重要作用。"),
    "Septal nuclei": ("隔核", "limbic", 2, "位于透明隔底部、前连合前方，与海马经穹窿双向联系，参与奖赏、情绪平复与海马 θ 节律生成。", "隔区受损可引起情绪易激惹（隔区综合征）及记忆障碍。"),
    "Basal forebrain": ("基底前脑（含 Meynert 基底核）", "limbic", 2, "位于前穿质与无名质区域，是全脑乙酰胆碱能神经元的主要起源，投射至广泛大脑皮层与海马。", "基底前脑胆碱能神经元退变是阿尔茨海默病认知衰退的重要机制。"),

    # Basal ganglia (layer 2)
    "Head of caudate": ("尾状核头", "basal_ganglia", 2, "新纹状体前部膨大，构成侧脑室前角外侧壁，参与认知执行、动机与运动计划。", "亨廷顿舞蹈病以尾状核头显著萎缩（侧脑室前角扩大）为典型影像特征。"),
    "Body of caudate": ("尾状核体", "basal_ganglia", 2, "沿侧脑室中央部外侧壁向后弓形延伸，参与皮层-纹状体-丘脑环路。", "与前额叶及顶叶皮层形成认知与眼动控制环路。"),
    "Tail of caudate": ("尾状核尾", "basal_ganglia", 2, "沿侧脑室下角顶壁向前延伸止于杏仁核后方，参与视觉习惯学习与工作记忆。", "紧贴终纹走行，构成侧脑室下角顶壁。"),
    "Posteroventral putamen": ("后腹侧壳核", "basal_ganglia", 2, "壳核后下部，接收感觉运动皮层密集投射，是基底节运动环路核心输入站。", "高血压脑出血最常见的好发部位（壳核/基底节区出血）。"),
    "Nucleus accumbens": ("伏隔核（腹侧纹状体）", "basal_ganglia", 2, "位于尾状核头与壳核前下方融合处，接收腹侧被盖区多巴胺投射，为脑内奖赏与动机中枢。", "在药物成瘾、愉悦体验与抑郁症快感缺失中起核心作用。"),
    "External segment of globus pallidus": ("苍白球外侧部（GPe）", "basal_ganglia", 2, "豆状核内侧部外层，属基底节间接通路关键中继站，抑制丘脑底核活动。", "帕金森病中 GPe 抑制减弱导致丘脑底核过度兴奋。"),
    "Internal segment of globus pallidus": ("苍白球内侧部（GPi）", "basal_ganglia", 2, "基底节主要输出核团之一，发出 GABA 能纤维抑制丘脑运动核团。", "是帕金森病与肌张力障碍深部脑刺激（DBS）的经典手术靶点。"),
    "Claustrum": ("屏状核", "basal_ganglia", 2, "位于壳核外囊与岛叶最外囊之间的薄层灰质，与全脑几乎所有皮层区存在广泛双向连接。", "被认为参与多模态意识整合与注意聚焦。"),
    "Subthalamic nucleus": ("丘脑底核（STN）", "basal_ganglia", 2, "位于中脑与间脑交界、内囊内侧的双凸透镜状核团，是基底节中唯一谷氨酸能兴奋性核团。", "单侧病变可致对侧偏身投掷症；亦是帕金森病 DBS 最常用靶点。"),
    "Zona incerta": ("未定带", "basal_ganglia", 2, "位于丘脑下方、丘脑底核背侧的薄层灰质，连接基底节、脑干与感觉运动系统。", "参与姿势调节、痛觉调制及震颤控制（后丘脑底区 DBS 靶区）。"),
    "Substantia nigra": ("黑质", "brainstem", 2, "位于中脑大脑脚底与被盖之间，致密部富含多巴胺能神经元，经黑质纹状体通路调控随意运动。", "黑质致密部多巴胺神经元变性缺失是帕金森病的根本病理基础。"),

    # Diencephalon: Thalamus, Hypothalamus, Epithalamus (layer 2)
    "Anterior nuclear complex of thalamus": ("丘脑前核群", "diencephalon", 2, "位于丘脑前端，接收乳头丘脑束并投射至扣带回，为边缘记忆环路（Papez 环路）重要中继站。", "是难治性癫痫深部脑刺激（ANT-DBS）的临床靶点。"),
    "Mediodorsal nucleus of thalamus": ("丘脑背内侧核（MD核）", "diencephalon", 2, "位于丘脑内侧部，与前额叶皮层双向联系，主导执行功能、情绪与情景记忆。", "Wernicke-Korsakoff 综合征常累及此核与乳头体，致严重记忆障碍。"),
    "Ventral anterior nucleus of thalamus": ("丘脑腹前核（VA核）", "diencephalon", 2, "接收苍白球与黑质输出并投射至前运动皮层，参与运动启动与规划。", "属基底节-丘脑-皮层运动环路的关键中继核。"),
    "Ventral lateral nucleus of thalamus": ("丘脑腹外侧核（VL核）", "diencephalon", 2, "接收小脑深部核团及苍白球输入，投射至初级运动皮层，精准协调运动执行。", "腹中间核（Vim）是特发性震颤与帕金森震颤射频/DBS/磁波刀治疗靶点。"),
    "Ventral posterior lateral nucleus of thalamus": ("丘脑腹后外侧核（VPL核）", "diencephalon", 2, "接收内侧丘系与脊髓丘脑束传入，投射至中央后回，传导对侧躯干四肢躯体感觉。", "病变可引起对侧半身感觉减退及顽固性丘脑痛（Dejerine-Roussy 综合征）。"),
    "Ventral posterior lateral nucleus": ("丘脑腹后外侧核（VPL核）", "diencephalon", 2, "接收内侧丘系与脊髓丘脑束传入，投射至中央后回，传导对侧躯干四肢躯体感觉。", "病变可引起对侧半身感觉减退及顽固性丘脑痛（Dejerine-Roussy 综合征）。"),
    "Ventral posterior medial nucleus of thalamus": ("丘脑腹后内侧核（VPM核）", "diencephalon", 2, "接收三叉丘系与味觉纤维传入，投射至中央后回下部，传导对侧面部感觉与味觉。", "损伤可致对侧面部感觉障碍与味觉减退。"),
    "Ventral posterior medial nucleus": ("丘脑腹后内侧核（VPM核）", "diencephalon", 2, "接收三叉丘系与味觉纤维传入，投射至中央后回下部，传导对侧面部感觉与味觉。", "损伤可致对侧面部感觉障碍与味觉减退。"),
    "Lateral dorsal nucleus of thalamus": ("丘脑外侧背核（LD核）", "diencephalon", 2, "位于丘脑背外侧前部，与后扣带回及海马旁回联系，参与空间学习与记忆。", "功能上与丘脑前核群相近，属边缘丘脑系统。"),
    "Lateral posterior nucleus of thalamus": ("丘脑外侧后核（LP核）", "diencephalon", 2, "与顶上小叶双向联系，参与多模态躯体感觉与视觉空间整合。", "协助整合空间注意与躯体运动引导。"),
    "Pulvinar of thalamus": ("丘脑枕", "diencephalon", 2, "丘脑最后端最大核团，与顶枕颞联合皮层广泛联系，调控视觉注意与多感觉整合。", "丘脑枕病变可引起对侧视觉忽略与注意分配障碍。"),
    "Dorsal lateral geniculate nucleus": ("外侧膝状体（LGN）", "diencephalon", 2, "位于丘脑后下方，接收视束传入并发出视辐射投射至初级视觉皮层，为视觉中继核心。", "具六层视网膜拓扑结构，损伤可致对侧扇形同向偏盲。"),
    "Medial geniculate nuclei": ("内侧膝状体（MGN）", "diencephalon", 2, "位于外侧膝状体内侧，接收下丘听觉纤维并发出听辐射至颞横回，为听觉中继站。", "负责听觉频率与空间声源信息向皮层的精准传递。"),
    "Centromedian nucleus of thalamus": ("丘脑中央中核（CM核）", "diencephalon", 2, "属丘脑板内核群，接收脑干网状结构与苍白球输入，广泛投射至纹状体与运动皮层。", "参与觉醒维持、痛觉调制及全面性癫痫调控。"),
    "Parafascicular nucleus of thalamus": ("丘脑束旁核（Pf核）", "diencephalon", 2, "紧邻中央中核内侧，参与疼痛情绪感知、觉醒与基底节行为灵活性调控。", "与中央中核共同构成板内核尾侧复合体。"),
    "Midline nuclear complex": ("丘脑中线核群", "diencephalon", 2, "位于第三脑室侧壁室管膜下，与边缘皮层、杏仁核及海马联系密切。", "参与觉醒状态调节、内脏反应与应激情绪记忆。"),
    "Reuniens nucleus medioventral nucleus of thalamus": ("丘脑连合核（内侧腹核）", "diencephalon", 2, "位于中线核群腹侧，是内侧前额叶与海马之间双向信息传递的核心桥梁。", "在情景记忆巩固与空间工作记忆中发挥关键作用。"),
    "Habenular nuclei": ("缰核", "diencephalon", 2, "位于上丘脑松果体前方，连接边缘前脑与中脑单胺能核团，编码负性奖赏预测误差。", "缰核过度活跃与抑郁症快感缺失及习得性无助密切相关。"),
    "Pineal body": ("松果体", "diencephalon", 2, "位于上丘脑后方、四叠体池内，分泌褪黑素调控昼夜节律与睡眠周期。", "松果体区肿瘤可压迫中脑上丘致 Parinaud 综合征（上视麻痹）及梗阻性脑积水。"),
    "Hypothalamus": ("下丘脑", "diencephalon", 2, "位于丘脑下方、第三脑室底与侧壁，是自主神经、内分泌（垂体轴）、体温、摄食与睡眠总中枢。", "下丘脑病变可致尿崩症、体温调节障碍、嗜睡及内分泌紊乱。"),
    "Preoptic region of HTH": ("下丘脑视前区", "diencephalon", 2, "位于视交叉前方，主导体温散热中枢、慢波睡眠启动及促性腺激素释放调节。", "视前区腹外侧核（VLPO）受损可导致严重顽固性失眠。"),
    "Supraoptic region of HTH": ("下丘脑视上区（含视上核/室旁核/视交叉上核）", "diencephalon", 2, "位于视交叉上方，合成抗利尿激素（ADH）与催产素，并含生物钟主起搏点（SCN）。", "视上核与室旁核受损可致中枢性尿崩症。"),
    "Tuberal region of HTH": ("下丘脑结节区（含弓状核/腹内侧核）", "diencephalon", 2, "位于灰结节与漏斗上方，调控能量代谢、摄食饱腹感及腺垂体激素释放。", "此区病变可致下丘脑性肥胖或厌食消瘦。"),
    "Mammillary region of HTH": ("下丘脑乳头体区", "diencephalon", 2, "位于下丘脑后部，接收海马穹窿传入并发出乳头丘脑束，参与情景记忆巩固。", "维生素 B1 缺乏致 Wernicke 脑病时乳头体常出现对称性出血坏死。"),

    # Brainstem & Cerebellum (layer 2)
    "Cerebral peduncle crus cerebri": ("大脑脚底", "brainstem", 2, "位于中脑腹侧，由下行皮质脊髓束、皮质核束与皮质脑桥束组成。", "大脑脚底病变伴动眼神经麻痹称为 Weber 综合征（同侧动眼神经麻痹+对侧偏瘫）。"),
    "Midbrain tegmentum": ("中脑被盖", "brainstem", 2, "位于黑质背侧、中脑导水管腹侧，含动眼/滑车神经核、红核、网状结构及上行感觉束。", "中脑被盖病变可引起眼球运动障碍、共济失调及意识水平下降。"),
    "Red nucleus": ("红核", "brainstem", 2, "位于中脑被盖中央的卵圆形核团，连接小脑齿状核与下橄榄核，参与肢体运动协调与肌张力调节。", "红核病变可致对侧意向性震颤、共济失调（Benedikt / Claude 综合征）。"),
    "Superior colliculus": ("上丘（中脑顶盖上部）", "brainstem", 2, "位于中脑背侧四叠体上部，整合视觉与听觉空间地图，调控快速扫视眼动与定向反射。", "压迫上丘可致垂直注视麻痹（Parinaud 综合征）。"),
    "Inferior colliculus": ("下丘（中脑顶盖下部）", "brainstem", 2, "位于中脑背侧四叠体下部，是听觉传导通路必经中继站，负责声源定位与听觉反射。", "双侧下丘受累可致严重中枢性听力与声源定位障碍。"),
    "Pretectal region": ("顶盖前区", "brainstem", 2, "位于上丘前方、中脑与间脑交界处，是瞳孔对光反射的中枢中继站。", "顶盖前区病变可致 Argyll Robertson 瞳孔（对光反射消失而调节反射存在）。"),
    "Basilar part of pons": ("脑桥基底部", "brainstem", 2, "脑桥腹侧膨大部，含皮质脊髓束、脑桥核及横行脑桥小脑纤维。", "双侧脑桥基底部梗死可致闭锁综合征（意识清醒但四肢瘫痪与不能言语，仅保留垂直眼动）。"),
    "Pontine tegmentum": ("脑桥被盖", "brainstem", 2, "脑桥背侧部，含三叉、展、面、前庭蜗神经核、内侧纵束及上行网状激活系统。", "脑桥被盖病变常引起交叉性瘫痪、水平注视麻痹及核间性眼肌麻痹。"),
    "Pyramidal part of medulla oblongata": ("延髓锥体（腹侧部）", "brainstem", 2, "位于延髓腹侧中线两侧，内含皮质脊髓束，在延髓下端大部交叉至对侧形成锥体交叉。", "延髓内侧综合征（Dejerine 综合征）表现为同侧舌下神经瘫及对侧偏瘫。"),
    "Tegmentum of medulla oblongata": ("延髓被盖", "brainstem", 2, "延髓背侧核心区，含舌咽/迷走/副/舌下神经核及呼吸、心血管生命中枢。", "延髓背外侧梗死（Wallenberg 综合征）表现为眩晕、吞咽困难、Horner 征及交叉性痛温觉障碍。"),
    "Inferior olive": ("下橄榄核", "brainstem", 2, "位于延髓腹外侧锥体外侧，发出攀缘纤维投射至对侧小脑皮层，参与运动误差学习与节律控制。", "Guillain-Mollaret 三角受损可引起下橄榄核肥大变性伴腭肌阵挛。"),
    "Lateral hemisphere of cerebellum": ("小脑外侧半球（新小脑）", "cerebellum", 2, "小脑半球外侧部，与大脑皮层经脑桥核形成闭环，主导精细随意运动的计划与协调。", "病变引起同侧肢体意向性震颤、指鼻不准及轮替动作笨拙。"),
    "Paravermis of cerebellum": ("小脑旁蚓部（中间带）", "cerebellum", 2, "位于小脑蚓部两侧，接收脊髓小脑束传入，实时校正执行中的肢体远端运动误差。", "受损可引起同侧肢体共济失调与肌张力减低。"),
    "Cerebellar vermis": ("小脑蚓部", "cerebellum", 2, "位于小脑中线，调控躯干姿势平衡、步态稳定与眼球协同运动。", "蚓部病变（如酒精性小脑变性或儿童髓母细胞瘤）表现为躯干共济失调与醉酒步态。"),
    "Cerebellar deep nuclei": ("小脑深部核团（齿状/栓状/球状/顶核）", "cerebellum", 2, "埋藏于小脑髓质深部，是小脑皮层几乎全部输出信息的最终汇总站。", "齿状核及小脑深部核团受损会引起严重且持久的共济失调。"),
    "Superior cerebellar peduncle brachium conjunctivum": ("小脑上脚（结合臂）", "cerebellum", 2, "连接小脑与中脑的主要传出纤维束，将齿状核冲动交叉投射至对侧红核与丘脑 VL 核。", "损伤可引起显著的意向性震颤与小脑性共济失调。"),
    "Middle cerebellar peduncle": ("小脑中脚（脑桥臂）", "cerebellum", 2, "最大的小脑脚，由脑桥核发出交叉纤维组成，将大脑皮层运动计划传入对侧小脑半球。", "多系统萎缩（MSA-C）常在 MRI 上出现小脑中脚及脑桥“十字征”。"),
    "Inferior cerebellar peduncle": ("小脑下脚（绳状体）", "cerebellum", 2, "连接延髓/脊髓与小脑，传导脊髓小脑后束本体感觉、前庭信息及下橄榄核攀缘纤维。", "延髓背外侧梗死累及小脑下脚可致同侧明显共济失调。"),

    # Ventricular system (layer 3, core fluid chambers)
    "Anterior horn of lateral ventricle": ("侧脑室前角（额角）", "ventricles", 3, "侧脑室伸入额叶的前部腔隙，内侧壁为透明隔，外侧壁为尾状核头，内含脑脊液。", "脑积水或脑萎缩时侧脑室前角显著扩大（Evans 指数 > 0.3）。"),
    "Body of lateral ventricle": ("侧脑室中央部（体部）", "ventricles", 3, "位于顶叶深部、胼胝体下方，底壁含脉络丛，负责脑脊液分泌与循环。", "室间孔（Monro 孔）阻塞可引起单侧或双侧侧脑室扩大。"),
    "Atrium of lateral ventricle": ("侧脑室三角区（房部）", "ventricles", 3, "侧脑室体部、后角与下角的汇合膨大区，内含发达的脉络丛球。", "脑室内脑膜瘤最常见于侧脑室三角区。"),
    "Posterior horn of lateral ventricle": ("侧脑室后角（枕角）", "ventricles", 3, "侧脑室向后伸入枕叶的腔隙，形态个体变异较大。", "脑室穿刺或后颅窝病变评估中常作为脑室扩张参考标志。"),
    "Inferior horn of lateral ventricle": ("侧脑室下角（颞角）", "ventricles", 3, "侧脑室沿颞叶内侧向前下延伸的腔隙，底壁紧贴海马，顶壁为尾状核尾。", "颞角扩大是急性梗阻性脑积水最早出现的影像学征象之一。"),
    "Third ventricle": ("第三脑室", "ventricles", 3, "位于左右丘脑与下丘脑之间的中线裂隙状脑室，前经室间孔通侧脑室，后经中脑导水管通第四脑室。", "第三脑室胶样囊肿可急性阻塞室间孔导致突发剧烈头痛甚至猝死。"),
    "Cerebral aqueduct": ("中脑导水管（Sylvius 导水管）", "ventricles", 3, "贯穿中脑连接第三与第四脑室的细长管道，是脑脊液循环最狭窄的解剖瓶颈。", "先天性导水管狭窄或肿瘤压迫极易引发梗阻性三脑室及以上脑积水。"),
    "Fourth ventricle": ("第四脑室", "ventricles", 3, "位于脑桥/延髓背侧与小脑腹侧之间的菱形腔室，经正中孔与外侧孔将脑脊液排入蛛网膜下腔。", "第四脑室占位（如髓母细胞瘤、室管膜瘤）常早期引起颅内压增高与共济失调。"),
    "Central canal of medulla oblongata": ("延髓中央管", "ventricles", 3, "第四脑室下端（闩部）向下延续进入延髓下部及脊髓的细管。", "脊髓空洞症或 Chiari 畸形常伴中央管异常扩张。"),

    # 6 already-Chinese entries in atlas-female.json
    "左丘脑": ("左丘脑", "diencephalon", 2, "位于间脑背侧，是除嗅觉外几乎所有感觉通路传入大脑皮层的核心中继站，并深度参与运动与意识调控。", "丘脑梗死或出血可致对侧半身感觉障碍、丘脑痛及意识水平改变。"),
    "右丘脑": ("右丘脑", "diencephalon", 2, "位于间脑背侧，是除嗅觉外几乎所有感觉通路传入大脑皮层的核心中继站，并深度参与运动与意识调控。", "丘脑梗死或出血可致对侧半身感觉障碍、丘脑痛及意识水平改变。"),
    "左壳核": ("左壳核", "basal_ganglia", 2, "位于豆状核外侧部，与尾状核共同构成新纹状体，是基底节运动调节环路的核心输入核团。", "豆纹动脉破裂所致的壳核出血是最常见的基底节区高血压脑出血。"),
    "右壳核": ("右壳核", "basal_ganglia", 2, "位于豆状核外侧部，与尾状核共同构成新纹状体，是基底节运动调节环路的核心输入核团。", "豆纹动脉破裂所致的壳核出血是最常见的基底节区高血压脑出血。"),
    "左胼胝体": ("左胼胝体", "white_matter", 1, "大脑最大连合纤维束左半部，由数亿条有髓轴突组成，负责左右大脑半球间高速信息同步。", "胼胝体损伤可引起裂脑综合征（半球间信息传导失联）。"),
    "右胼胝体": ("右胼胝体", "white_matter", 1, "大脑最大连合纤维束右半部，由数亿条有髓轴突组成，负责左右大脑半球间高速信息同步。", "胼胝体损伤可引起裂脑综合征（半球间信息传导失联）。"),
}


def compute_bounds(parts: list[dict]) -> list[list[float]]:
    mins = [min(p["bounds"][0][i] for p in parts) for i in range(3)]
    maxs = [max(p["bounds"][1][i] for p in parts) for i in range(3)]
    return [[round(v, 5) for v in mins], [round(v, 5) for v in maxs]]


def build_lung(atlas_m: dict, atlas_f: dict, kb_m: dict, kb_f: dict) -> tuple[dict, dict]:
    pm_m = {p["id"]: p for p in atlas_m["parts"]}
    pm_f = {p["id"]: p for p in atlas_f["parts"]}
    cm_m = {c["id"]: c for c in atlas_m["concepts"]}
    cm_f = {c["id"]: c for c in atlas_f["concepts"]}

    groups = [
        {"id": "parenchyma", "zh": "肺叶实质（半透视外壳）", "en": "Lung Lobes (Parenchyma)", "layer": 0, "color": "#d99aa2"},
        {"id": "bronchus", "zh": "叶与段支气管树", "en": "Bronchial Tree", "layer": 2, "color": "#d9a472"},
        {"id": "pulmonary_artery", "zh": "肺动脉段支（功能性）", "en": "Pulmonary Arterial Tree", "layer": 3, "color": "#4f83b8"},
        {"id": "pulmonary_vein", "zh": "肺静脉属支（富氧回流）", "en": "Pulmonary Venous Tree", "layer": 3, "color": "#c85852"},
    ]

    LUNG_LOBES = {
        "right": [
            {
                "nodeName": "SUP_Superior_lobe_of_right_lung",
                "zh": "右肺上叶",
                "en": "Superior lobe of right lung",
                "la": "Lobus superior pulmonis dextri",
                "fmaId": "FMA7333",
                "uberonId": "UBERON:0002170",
                "color": "#d99aa2",
                "triangles": 6480,
                "bounds": [[-0.11342, 1.30242, -0.0681], [-0.00784, 1.43255, 0.07785]],
                "summary": "位于右肺水平裂上方，肺尖高出锁骨内侧 1/3 上方 2–3 cm，内部包含尖段、后段与前段支气管及伴行肺动静脉。",
                "clinical": "肺结核与肺上沟瘤（Pancoast 瘤）好发于肺尖及右肺上叶后段。",
            },
            {
                "nodeName": "SUP_Middle_lobe_of_right_lung",
                "zh": "右肺中叶",
                "en": "Middle lobe of right lung",
                "la": "Lobus medius pulmonis dextri",
                "fmaId": "FMA7383",
                "uberonId": "UBERON:0002174",
                "color": "#d5949c",
                "triangles": 6480,
                "bounds": [[-0.11904, 1.23293, -0.04498], [-0.0055, 1.32643, 0.10131]],
                "summary": "右肺特有肺叶，夹于水平裂与斜裂之间，贴邻右心缘，含外侧段与内侧段支气管。",
                "clinical": "右肺中叶支气管细长且周围淋巴结密集，易受压引起肺不张（右肺中叶综合征）。",
            },
            {
                "nodeName": "SUP_Inferior_lobe_of_right_lung",
                "zh": "右肺下叶",
                "en": "Inferior lobe of right lung",
                "la": "Lobus inferior pulmonis dextri",
                "fmaId": "FMA7337",
                "uberonId": "UBERON:0002171",
                "color": "#d39099",
                "triangles": 6479,
                "bounds": [[-0.12608, 1.18551, -0.08219], [-0.00332, 1.35556, 0.09067]],
                "summary": "位于右肺斜裂后下方，底面经膈肌与肝右叶膈面相隔，含背段及内/前/外/后 4 个底段支气管。",
                "clinical": "右主支气管粗短陡直，误吸异物与吸入性肺炎最常坠入右肺下叶背段或后底段。",
            },
        ],
        "left": [
            {
                "nodeName": "SUP_Superior_lobe_of_left_lung",
                "zh": "左肺上叶",
                "en": "Superior lobe of left lung",
                "la": "Lobus superior pulmonis sinistri",
                "fmaId": "FMA7370",
                "uberonId": "UBERON:0008952",
                "color": "#d99aa2",
                "triangles": 6478,
                "bounds": [[0.00813, 1.23762, -0.06603], [0.11758, 1.43376, 0.10017]],
                "summary": "左肺由斜裂分为上、下两叶，左肺上叶前缘下部有心切迹与左肺小舌，含尖后段、前段及上下舌段支气管与肺血管。",
                "clinical": "左肺上叶舌段在解剖位置上与右肺中叶对称，紧贴左心室缘。",
            },
            {
                "nodeName": "SUP_Inferior_lobe_of_left_lung",
                "zh": "左肺下叶",
                "en": "Inferior lobe of left lung",
                "la": "Lobus inferior pulmonis sinistri",
                "fmaId": "FMA7371",
                "uberonId": "UBERON:0008953",
                "color": "#d39099",
                "triangles": 6480,
                "bounds": [[0.01666, 1.18449, -0.08106], [0.12411, 1.36519, 0.09758]],
                "summary": "位于左肺斜裂后下方，膈面贴附左侧膈肌，含背段及前内侧/外侧/后底段支气管分支。",
                "clinical": "左肺下叶紧邻降主动脉与左心室后壁，胸片常需侧位片辨认心后区病灶。",
            },
        ],
    }

    variants = []
    trigger_parts: set[str] = set()

    for sex, p_map, c_map, kb in (("male", pm_m, cm_m, kb_m), ("female", pm_f, cm_f, kb_f)):
        kb_c = kb.get("concepts", {})
        kb_p = kb.get("parts", {})
        nodes = []
        all_els = []

        # All 5 outer lung parenchyma lobes (right 3 + left 2, layer 0 translucent shell)
        for side in ("right", "left"):
            for lobe in LUNG_LOBES[side]:
                nodes.append({
                    "id": f"lung-{sex}:{lobe['nodeName']}",
                    "assetId": "supplemental",
                    "nodeName": lobe["nodeName"],
                    "zh": lobe["zh"],
                    "en": lobe["en"],
                    "la": lobe["la"],
                    "groupId": "parenchyma",
                    "layer": 0,
                    "uberonId": lobe["uberonId"],
                    "fmaId": lobe["fmaId"],
                    "color": lobe["color"],
                    "defaultOpacity": 0.32,
                    "triangles": lobe["triangles"],
                    "bounds": lobe["bounds"],
                    "summary": lobe["summary"],
                    "clinical": lobe["clinical"],
                })

        # Both right (FMA7309) & left (FMA7310) internal bronchopulmonary trees together
        seen_pids: set[str] = set()
        for cid in ("FMA7309", "FMA7310"):
            for pid in c_map[cid]["elements"]:
                if pid in seen_pids or pid not in p_map:
                    continue
                seen_pids.add(pid)
                p = p_map[pid]
                all_els.append(p)
                trigger_parts.add(p["id"])
                ck = kb_c.get(p["conceptId"], {})
                pk = kb_p.get(p["id"], {})
                zh = pk.get("zh") or ck.get("zh") or p["name"]
                en = pk.get("en") or ck.get("en") or p["name"]
                la = ck.get("la", "")

                if p["system"] == "respiratory":
                    gid, layer, color, op = "bronchus", 2, "#d9a472", 0.92
                    summary = "肺段支气管树自肺门逐级分支进入各支气管肺段，构成独立通气的解剖与外科切除功能单元。"
                    clinical = "支气管镜检查、肺段切除术及吸入性肺炎/支气管扩张均以支气管肺段为精准定位依据。"
                elif p["system"] == "arterial":
                    gid, layer, color, op = "pulmonary_artery", 3, "#4f83b8", 1.0
                    summary = "肺动脉分支伴随支气管树在肺段中心走行，将右心室泵出的静脉血输送至肺泡毛细血管网进行气体交换。"
                    clinical = "肺动脉血栓栓塞（PTE）常阻塞叶或段肺动脉，CTPA 可清晰显示充盈缺损。"
                else:
                    gid, layer, color, op = "pulmonary_vein", 3, "#c85852", 1.0
                    summary = "肺静脉属支多走行于相邻肺段之间的段间平面，收集肺泡毛细血管氧合血并经四支肺静脉汇入左心房。"
                    clinical = "段间肺静脉是胸腔镜精准肺段切除术中辨认段间平面的核心解剖标志。"

                nodes.append({
                    "id": f"lung-{sex}:{p['id']}",
                    "assetId": f"atlas-{sex}",
                    "nodeName": p["id"],
                    "zh": zh,
                    "en": en,
                    "la": la,
                    "groupId": gid,
                    "layer": layer,
                    "uberonId": p["conceptId"],
                    "fmaId": p["conceptId"],
                    "color": color,
                    "defaultOpacity": op,
                    "triangles": p["indexCount"] // 3,
                    "bounds": p["bounds"],
                    "summary": summary,
                    "clinical": clinical,
                })

        all_bounds_items = all_els + [
            {"bounds": l["bounds"]} for side in ("right", "left") for l in LUNG_LOBES[side]
        ]
        variants.append({
            "id": f"lung-{sex}",
            "sex": sex,
            "side": "midline",
            "labelZh": f"{'男性' if sex == 'male' else '女性'} · 双肺整体",
            "labelEn": f"{'Male' if sex == 'male' else 'Female'} Bilateral Lungs",
            "totalBytes": 0,
            "meshCount": len(nodes),
            "focusBounds": compute_bounds(all_bounds_items),
            "atlasSource": sex,
            "supplementalGlb": "/models/supplemental-organs.glb",
            "assets": [],
            "nodes": nodes,
        })

    manifest = {
        "schemaVersion": "1.0.0",
        "id": "lung",
        "mode": "whole-body-subtree",
        "titleZh": "双肺（肺叶实质 · 支气管与肺段脉管）",
        "titleEn": "Bilateral Lungs & Bronchopulmonary Tree",
        "subtitleZh": "双肺 5 大肺叶实质 · 叶与段支气管树 · 肺动脉段支 · 肺静脉段间属支（双侧共 283 精细结构）",
        "system": "respiratory",
        "license": "CC-BY-4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "BodyParts3D / DBCLS (CC BY-SA 2.1 JP / FMA ontology mapping) — built-in subtree",
        "triggerPartIds": sorted(trigger_parts),
        "triggerConceptIds": ["FMA7309", "FMA7310"],
        "deepPresetLabelZh": "肺动脉与肺静脉树",
        "groups": groups,
        "variants": variants,
    }
    reg_entry = {
        "id": "lung",
        "mode": "whole-body-subtree",
        "titleZh": manifest["titleZh"],
        "titleEn": manifest["titleEn"],
        "subtitleZh": manifest["subtitleZh"],
        "system": "respiratory",
        "manifestUrl": "models/detailed/lung/manifest.json",
        "triggerPartIds": manifest["triggerPartIds"],
        "triggerConceptIds": manifest["triggerConceptIds"],
        "variantCount": len(variants),
        "approxDownloadMb": 0,
        "license": "CC-BY-4.0",
    }
    return manifest, reg_entry


def build_brain(atlas_m: dict, atlas_f: dict, kb_f: dict) -> tuple[dict, dict]:
    br_parts = [p for p in atlas_f["parts"] if p["system"] == "brain"]
    cm_m = {c["id"]: c for c in atlas_m["concepts"]}
    kb_c = kb_f.get("concepts", {})
    kb_p = kb_f.get("parts", {})

    # Cerebral arteries (Willis circle & ACA/MCA/PCA) from atlas_f (exact same world coords!)
    cerebral_art = [
        p for p in atlas_f["parts"]
        if p["system"] == "arterial"
        and any(k in p["name"] for k in ("大脑前动脉", "大脑中动脉", "大脑后动脉", "基底动脉", "大脑动脉", "前大脑动脉", "中大脑动脉", "后大脑动脉", "交通动脉"))
    ]

    groups = [
        {"id": "cortex", "zh": "大脑皮层分区", "en": "Cerebral Cortex", "layer": 0, "color": "#d4a894"},
        {"id": "white_matter", "zh": "白质与传导通路", "en": "White Matter & Tracts", "layer": 1, "color": "#e6d8c3"},
        {"id": "limbic", "zh": "边缘系统（海马 / 杏仁核 / 扣带回）", "en": "Limbic System", "layer": 2, "color": "#c9866b"},
        {"id": "basal_ganglia", "zh": "基底节（纹状体 / 苍白球 / 丘脑底核）", "en": "Basal Ganglia", "layer": 2, "color": "#b8799e"},
        {"id": "diencephalon", "zh": "间脑（丘脑各核团 / 下丘脑 / 松果体）", "en": "Diencephalon", "layer": 2, "color": "#c99f57"},
        {"id": "brainstem", "zh": "脑干（中脑 / 脑桥 / 延髓）", "en": "Brainstem", "layer": 2, "color": "#a88f7a"},
        {"id": "cerebellum", "zh": "小脑与小脑脚", "en": "Cerebellum", "layer": 2, "color": "#c28e88"},
        {"id": "ventricles", "zh": "脑室系统（侧/三/四脑室与导水管）", "en": "Ventricular System", "layer": 3, "color": "#5ca3c9"},
        {"id": "overlay_artery", "zh": "脑动脉环（Willis 环与大脑前/中/后动脉）", "en": "Cerebral Arterial Supply", "layer": 3, "color": "#d64e44"},
    ]
    group_colors = {g["id"]: g["color"] for g in groups}

    base_nodes = []
    missing_keys = []
    for p in br_parts:
        raw_name = p["name"]
        side_prefix = ""
        if raw_name.endswith(" (left)"):
            side_prefix = "左"
            base = raw_name[:-7]
        elif raw_name.endswith(" (right)"):
            side_prefix = "右"
            base = raw_name[:-8]
        else:
            base = raw_name

        info = BRAIN_CATALOG.get(base)
        if not info:
            missing_keys.append(base)
            zh_base, gid, layer, summary, clinical = base, "cortex", 0, "大脑细分区结构（Allen Brain Atlas 283 区）。", ""
        else:
            zh_base, gid, layer, summary, clinical = info

        zh = f"{side_prefix}{zh_base}" if side_prefix and not zh_base.startswith(("左", "右")) else zh_base
        default_op = 0.42 if layer == 0 else (0.72 if layer == 1 else 1.0)
        base_nodes.append({
            "id": f"brain:{p['id']}",
            "assetId": "atlas-female",
            "nodeName": p["id"],
            "zh": zh,
            "en": raw_name,
            "la": "",
            "groupId": gid,
            "layer": layer,
            "uberonId": p["conceptId"],
            "fmaId": p["conceptId"],
            "color": group_colors[gid],
            "defaultOpacity": default_op,
            "triangles": p["indexCount"] // 3,
            "bounds": p["bounds"],
            "summary": summary,
            "clinical": clinical,
        })

    if missing_keys:
        raise ValueError(f"Unmapped Allen Brain keys: {missing_keys}")

    # Append cerebral arteries directly in same atlas-female world space (1:1 exact alignment!)
    for p in cerebral_art:
        ck = kb_c.get(p["conceptId"], {})
        pk = kb_p.get(p["id"], {})
        zh = pk.get("zh") or ck.get("zh") or p["name"]
        en = pk.get("en") or ck.get("en") or p["name"]
        base_nodes.append({
            "id": f"brain:{p['id']}",
            "assetId": "atlas-female",
            "nodeName": p["id"],
            "zh": zh,
            "en": en,
            "la": ck.get("la", ""),
            "groupId": "overlay_artery",
            "layer": 3,
            "uberonId": p["conceptId"],
            "fmaId": p["conceptId"],
            "color": "#d64e44",
            "defaultOpacity": 1.0,
            "triangles": p["indexCount"] // 3,
            "bounds": p["bounds"],
            "summary": "大脑动脉环（Willis 环）及大脑前、中、后动脉为全脑皮层与深部核团提供侧支代偿与区域血供。",
            "clinical": "大脑中动脉闭塞致对侧偏瘫偏身感觉障碍与失语；Willis 环分叉处为颅内囊状动脉瘤最高发部位。",
        })

    focus_bounds = compute_bounds(br_parts)
    # Offer both male & female variants pointing to atlasSource="female" so all users get the 283-region Chinese brain
    variants = []
    for sex, label_zh, label_en in (
        ("male", "标准脑图谱（283 核团分区 + 脑血管）", "Allen Brain 283 Regions + Cerebral Arteries (Male Entry)"),
        ("female", "标准脑图谱（283 核团分区 + 脑血管）", "Allen Brain 283 Regions + Cerebral Arteries (Female Entry)"),
    ):
        v_nodes = [{**n, "id": f"brain-{sex}:{n['nodeName']}"} for n in base_nodes]
        variants.append({
            "id": f"brain-{sex}",
            "sex": sex,
            "side": "midline",
            "labelZh": label_zh,
            "labelEn": label_en,
            "totalBytes": 0,
            "meshCount": len(v_nodes),
            "focusBounds": focus_bounds,
            "atlasSource": "female",
            "assets": [],
            "nodes": v_nodes,
        })

    # Trigger from both male BodyParts3D brain parts (FMA50801) AND female 283 Allen brain parts
    trigger_parts = sorted(set(cm_m["FMA50801"]["elements"]) | {p["id"] for p in br_parts})
    manifest = {
        "schemaVersion": "1.0.0",
        "id": "brain",
        "mode": "whole-body-subtree",
        "titleZh": "大脑与深部核团",
        "titleEn": "Brain (283-Region Allen Atlas)",
        "subtitleZh": "283 个脑区核团全中文标注 · 皮层/海马/杏仁核/基底节/丘脑/脑干/小脑/脑室 · Willis 脑动脉环",
        "system": "brain",
        "license": "CC-BY-4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "HuBMAP HRA Allen Brain Reference Organ (CC-BY-4.0) + BodyParts3D Cerebral Arteries",
        "triggerPartIds": trigger_parts,
        "triggerConceptIds": ["FMA50801"],
        "deepPresetLabelZh": "脑室与脑动脉环",
        "groups": groups,
        "variants": variants,
    }
    reg_entry = {
        "id": "brain",
        "mode": "whole-body-subtree",
        "titleZh": manifest["titleZh"],
        "titleEn": manifest["titleEn"],
        "subtitleZh": manifest["subtitleZh"],
        "system": "brain",
        "manifestUrl": "models/detailed/brain/manifest.json",
        "triggerPartIds": manifest["triggerPartIds"],
        "triggerConceptIds": manifest["triggerConceptIds"],
        "variantCount": len(variants),
        "approxDownloadMb": 0,
        "license": "CC-BY-4.0",
    }
    return manifest, reg_entry


def build_mammary(atlas_f: dict) -> tuple[dict, dict]:
    pts = [p for p in atlas_f["parts"] if p["system"] == "mammary"]
    groups = [
        {"id": "adipose", "zh": "乳房脂肪与外轮廓", "en": "Adipose Tissue", "layer": 0, "color": "#eccb9e"},
        {"id": "surface_ligament", "zh": "乳头乳晕与 Cooper 悬韧带", "en": "Nipple, Areola & Cooper Ligaments", "layer": 1, "color": "#c98b82"},
        {"id": "lobes", "zh": "乳腺叶（腺体实质）", "en": "Mammary Lobes", "layer": 2, "color": "#d6949e"},
        {"id": "ducts", "zh": "主输乳管与输乳窦（外分泌道）", "en": "Lactiferous Ducts & Sinuses", "layer": 3, "color": "#e3ba68"},
    ]

    info_by_key = {
        "fat": ("adipose", 0, "#eccb9e", 0.36, "Mammary adipose tissue", "乳房脂肪组织填充于乳腺叶之间，决定乳房外轮廓与柔软度。", "乳腺 X 线摄影（钼靶）中脂肪呈低密度透亮影，与致密腺体形成对比。"),
        "areolar_tubercles": ("surface_ligament", 1, "#b8746d", 0.95, "Areolar tubercles (Montgomery glands)", "蒙氏结节为乳晕皮下改良皮脂腺，哺乳期分泌脂性物质润滑并保护乳头乳晕皮肤。", "妊娠早期蒙氏结节显著增大是早孕常见体征之一。"),
        "nipple": ("surface_ligament", 1, "#b56a66", 1.0, "Nipple", "乳头位于乳晕中央，表面有 15–20 个输乳管开口，富含平滑肌与感觉神经末梢。", "乳腺癌侵犯乳头下大导管可致乳头内陷或血性溢液。"),
        "areola": ("surface_ligament", 1, "#c47d74", 0.92, "Areola", "乳晕为环绕乳头的色素沉着环形皮肤区，含平滑肌与蒙氏腺。", "Paget 病（湿疹样乳腺癌）常以乳头乳晕区顽固性糜烂结痂起病。"),
        "suspensory_ligaments": ("surface_ligament", 1, "#dfd2b8", 0.85, "Suspensory ligaments of breast (Cooper ligaments)", "Cooper 悬韧带起自胸筋膜浅层，穿过乳腺叶附着于真皮，起悬吊固定乳房的作用。", "乳腺癌浸润缩短 Cooper 韧带时可牵拉局部皮肤凹陷，形成典型“酒窝征”。"),
        "mammary_lobes": ("lobes", 2, "#d6949e", 0.94, "Mammary lobes", "每侧乳房由 15–20 个呈放射状排列的乳腺叶组成，各叶由腺泡小叶构成，负责泌乳。", "乳腺增生、纤维腺瘤及浸润性导管/小叶癌均起源于乳腺终末导管小叶单位（TDLU）。"),
        "main_lactiferous_ducts": ("ducts", 3, "#e3ba68", 1.0, "Main lactiferous ducts", "主输乳管汇集各乳腺叶分泌的乳汁，呈放射状向乳头集中走行。", "乳腺手术切口常以乳头为中心作放射状切开，以减少横断主输乳管。"),
        "main_lactiferous_sinuses": ("ducts", 3, "#d9a24c", 1.0, "Lactiferous sinuses", "输乳窦为乳晕深面输乳管末端膨大部，用于哺乳前短暂贮存乳汁。", "导管内乳头状瘤好发于乳晕下大导管及输乳窦，常表现为无痛性血性乳头溢液。"),
    }

    variants = []
    trigger_parts = []
    default_by_trigger = {}
    for side, suffix, zh_side, en_side in (("left", "_L", "左乳腺", "Left Mammary Gland"), ("right", "_R", "右乳腺", "Right Mammary Gland")):
        side_pts = [p for p in pts if p["conceptId"].endswith(suffix)]
        nodes = []
        for p in side_pts:
            trigger_parts.append(p["id"])
            default_by_trigger[p["id"]] = side
            key = p["conceptId"].replace("HRA:", "")[:-2]
            gid, layer, color, op, en, summary, clinical = info_by_key[key]
            nodes.append({
                "id": f"mammary-female-{side}:{p['id']}",
                "assetId": "atlas-female",
                "nodeName": p["id"],
                "zh": p["name"],
                "en": f"{en} ({side})",
                "la": "",
                "groupId": gid,
                "layer": layer,
                "uberonId": p["conceptId"],
                "fmaId": p["conceptId"],
                "color": color,
                "defaultOpacity": op,
                "triangles": p["indexCount"] // 3,
                "bounds": p["bounds"],
                "summary": summary,
                "clinical": clinical,
            })
        variants.append({
            "id": f"mammary-female-{side}",
            "sex": "female",
            "side": side,
            "labelZh": f"女性 · {zh_side}",
            "labelEn": f"Female {en_side}",
            "totalBytes": 0,
            "meshCount": len(nodes),
            "focusBounds": compute_bounds(side_pts),
            "atlasSource": "female",
            "assets": [],
            "nodes": nodes,
        })

    manifest = {
        "schemaVersion": "1.0.0",
        "id": "mammary",
        "mode": "whole-body-subtree",
        "titleZh": "乳腺与乳房结构",
        "titleEn": "Mammary Gland",
        "subtitleZh": "乳腺叶 · 主输乳管与输乳窦 · Cooper 悬韧带 · 乳头乳晕与蒙氏结节（女性专属）",
        "system": "mammary",
        "license": "CC-BY-4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "HuBMAP HRA Mammary Gland Reference Organ (CC-BY-4.0) — built-in female subtree",
        "triggerPartIds": sorted(trigger_parts),
        "triggerConceptIds": [],
        "defaultVariantByTrigger": default_by_trigger,
        "deepPresetLabelZh": "输乳管与输乳窦",
        "groups": groups,
        "variants": variants,
    }
    reg_entry = {
        "id": "mammary",
        "mode": "whole-body-subtree",
        "titleZh": manifest["titleZh"],
        "titleEn": manifest["titleEn"],
        "subtitleZh": manifest["subtitleZh"],
        "system": "mammary",
        "manifestUrl": "models/detailed/mammary/manifest.json",
        "triggerPartIds": manifest["triggerPartIds"],
        "triggerConceptIds": [],
        "defaultVariantByTrigger": default_by_trigger,
        "variantCount": len(variants),
        "approxDownloadMb": 0,
        "license": "CC-BY-4.0",
    }
    return manifest, reg_entry


def build_placenta(atlas_f: dict) -> tuple[dict, dict]:
    pts = [p for p in atlas_f["parts"] if p["system"] == "pregnancy"]
    groups = [
        {"id": "membranes", "zh": "羊膜与胎盘界面", "en": "Amnion & Placental Plates", "layer": 0, "color": "#d9c9b8"},
        {"id": "cord", "zh": "脐带结构", "en": "Umbilical Cord", "layer": 2, "color": "#c9a896"},
        {"id": "vessels", "zh": "胎盘血管网与脐动静脉", "en": "Placental & Umbilical Vessels", "layer": 3, "color": "#c9534e"},
    ]
    info_by_key = {
        "amnion": ("membranes", 0, "#e6dfd3", 0.38, "Amnion", "羊膜为包绕胎儿与羊水的透明无血管内层胎膜，紧贴绒毛膜内面。", "胎膜早破（PROM）增加宫内感染与早产风险。"),
        "basal_plate": ("membranes", 1, "#a85652", 0.85, "Basal plate of placenta (maternal surface)", "底蜕膜板构成胎盘母体面，分为多个胎盘小叶，螺旋动脉经此向绒毛间隙灌注母血。", "胎盘植入谱系疾病（PAS）因底蜕膜缺损致绒毛异常侵入子宫肌层。"),
        "chorionic_plate": ("membranes", 1, "#c77d76", 0.82, "Chorionic plate (fetal surface)", "绒毛膜板构成胎盘胎儿面，表面光滑，脐血管在此分支形成绒毛膜血管网。", "绒毛膜羊膜炎是早产及新生儿败血症的重要原因。"),
        "placenta_vessels": ("vessels", 3, "#b84d62", 1.0, "Placental vascular network", "胎盘绒毛膜及干绒毛血管网完成母体-胎儿间的氧气、营养物质与代谢产物交换（胎盘屏障）。", "子痫前期常伴螺旋动脉重塑不足与胎盘灌注不良，导致胎儿生长受限（FGR）。"),
        "umbilical_cord": ("cord", 2, "#d4b5a0", 0.65, "Umbilical cord (Wharton jelly)", "脐带内含两条脐动脉、一条脐静脉及起缓冲保护作用的华通氏胶（Wharton jelly），连接胎儿脐部与胎盘。", "脐带绕颈、脐带脱垂或真结可急性阻断胎儿血供，需严密胎心监护。"),
        "umbilical_artery_1": ("vessels", 3, "#4f83b8", 1.0, "Umbilical artery 1", "两条脐动脉之一，将胎儿体内含氧量较低的静脉血输送回胎盘进行气体与物质交换。", "单脐动脉（SUA）是常见超声软指标，需排查胎儿心血管或泌尿系畸形。"),
        "umbilical_artery_2": ("vessels", 3, "#4f83b8", 1.0, "Umbilical artery 2", "两条脐动脉之一，与另一支脐动脉呈螺旋状缠绕脐静脉，降低血管受压闭塞风险。", "产前超声多普勒测定脐动脉 S/D 比值是评估胎盘阻力的核心指标。"),
        "umbilical_vein": ("vessels", 3, "#d64e44", 1.0, "Umbilical vein", "单支脐静脉将胎盘氧合后的富氧血液输回胎儿肝脏与静脉导管，最终进入下腔静脉。", "出生后脐静脉闭锁形成肝圆韧带。"),
    }

    nodes = []
    trigger_parts = []
    for p in pts:
        trigger_parts.append(p["id"])
        key = p["conceptId"].replace("HRA:", "")
        gid, layer, color, op, en, summary, clinical = info_by_key[key]
        nodes.append({
            "id": f"placenta-female:{p['id']}",
            "assetId": "atlas-female",
            "nodeName": p["id"],
            "zh": p["name"],
            "en": en,
            "la": "",
            "groupId": gid,
            "layer": layer,
            "uberonId": p["conceptId"],
            "fmaId": p["conceptId"],
            "color": color,
            "defaultOpacity": op,
            "triangles": p["indexCount"] // 3,
            "bounds": p["bounds"],
            "summary": summary,
            "clinical": clinical,
        })

    variant = {
        "id": "placenta-female",
        "sex": "female",
        "side": "midline",
        "labelZh": "女性 · 妊娠胎盘与脐带",
        "labelEn": "Female Placenta & Umbilical Cord",
        "totalBytes": 0,
        "meshCount": len(nodes),
        "focusBounds": compute_bounds(pts),
        "atlasSource": "female",
        "assets": [],
        "nodes": nodes,
    }
    manifest = {
        "schemaVersion": "1.0.0",
        "id": "placenta",
        "mode": "whole-body-subtree",
        "titleZh": "胎盘与脐带（妊娠）",
        "titleEn": "Placenta & Umbilical Cord",
        "subtitleZh": "羊膜 · 底蜕膜板与绒毛膜板 · 胎盘血管网 · 脐带与双脐动脉/脐静脉（女性专属）",
        "system": "pregnancy",
        "license": "CC-BY-4.0",
        "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "HuBMAP HRA Placenta Reference Organ (CC-BY-4.0) — built-in female subtree",
        "triggerPartIds": sorted(trigger_parts),
        "triggerConceptIds": [],
        "deepPresetLabelZh": "胎盘与脐带血管",
        "groups": groups,
        "variants": [variant],
    }
    reg_entry = {
        "id": "placenta",
        "mode": "whole-body-subtree",
        "titleZh": manifest["titleZh"],
        "titleEn": manifest["titleEn"],
        "subtitleZh": manifest["subtitleZh"],
        "system": "pregnancy",
        "manifestUrl": "models/detailed/placenta/manifest.json",
        "triggerPartIds": manifest["triggerPartIds"],
        "triggerConceptIds": [],
        "variantCount": 1,
        "approxDownloadMb": 0,
        "license": "CC-BY-4.0",
    }
    return manifest, reg_entry


CANONICAL_MODE_A_ZH_BY_EN: dict[str, str] = {
    "anterior part of right apical segmental vein": "右肺上叶尖段静脉前部",
    "inferior lingular bronchial tree": "左肺上叶下舌段支气管树",
    "superior branch of medial segmental artery": "右肺中叶内侧段动脉上支",
    "inferior branch of medial segmental artery": "右肺中叶内侧段动脉下支",
    "superior part of medial segmental vein": "右肺中叶内侧段静脉上支",
    "inferior part of medial segmental vein": "右肺中叶内侧段静脉下支",
    "anterior branch of lateral segmental artery": "右肺中叶外侧段动脉前支",
    "posterior branch of lateral segmental artery": "右肺中叶外侧段动脉后支",
    "anterior part of lateral segmental vein": "右肺中叶外侧段静脉前支",
    "posterior part of lateral segmental vein": "右肺中叶外侧段静脉后支",
}


def _box_iou(b1: list[list[float]], b2: list[list[float]]) -> float:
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


def deduplicate_and_merge_nodes(nodes: list[dict]) -> list[dict]:
    """
    Deduplicate high-overlap redundant meshes (IoU >= 0.65) and merge
    complementary multi-branch meshes sharing the same (en, groupId) into
    a single DetailedNodeSpec with `nodeNames: [...]`.
    """
    grouped: OrderedDict[tuple[str, str], list[dict]] = OrderedDict()
    for n in nodes:
        en_norm = n["en"].strip().lower()
        if en_norm in CANONICAL_MODE_A_ZH_BY_EN:
            n = dict(n)
            n["zh"] = CANONICAL_MODE_A_ZH_BY_EN[en_norm]
        key = (en_norm, n["groupId"])
        grouped.setdefault(key, []).append(n)

    merged: list[dict] = []
    for (_en_key, _gid), items in grouped.items():
        if len(items) == 1:
            merged.append(items[0])
            continue

        items_sorted = sorted(items, key=lambda x: x.get("triangles", 0), reverse=True)
        kept: list[dict] = []
        for cand in items_sorted:
            cb = cand.get("bounds")
            is_dup = False
            if cb:
                for prev in kept:
                    pb = prev.get("bounds")
                    if pb and _box_iou(cb, pb) >= 0.65:
                        is_dup = True
                        break
            if not is_dup:
                kept.append(cand)

        primary = dict(kept[0])
        if len(kept) > 1:
            primary["nodeNames"] = [k["nodeName"] for k in kept]
            primary["triangles"] = sum(k.get("triangles", 0) for k in kept)
            mins = [min(k["bounds"][0][i] for k in kept) for i in range(3)]
            maxs = [max(k["bounds"][1][i] for k in kept) for i in range(3)]
            primary["bounds"] = [[round(v, 5) for v in mins], [round(v, 5) for v in maxs]]
        merged.append(primary)
    return merged


def main():
    atlas_m = json.loads(ATLAS_M_PATH.read_text(encoding="utf-8"))
    atlas_f = json.loads(ATLAS_F_PATH.read_text(encoding="utf-8"))
    kb_m = json.loads(KB_M_PATH.read_text(encoding="utf-8"))
    kb_f = json.loads(KB_F_PATH.read_text(encoding="utf-8"))

    built = [
        build_lung(atlas_m, atlas_f, kb_m, kb_f),
        build_brain(atlas_m, atlas_f, kb_f),
        build_mammary(atlas_f),
        build_placenta(atlas_f),
    ]

    for manifest, _reg_entry in built:
        for v in manifest["variants"]:
            v["nodes"] = deduplicate_and_merge_nodes(v["nodes"])
            v["meshCount"] = len(v["nodes"])

    reg_path = DETAILED_DIR / "registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    new_ids = {m["id"] for m, _ in built}
    existing = [o for o in reg["organs"] if o["id"] not in new_ids]

    for manifest, reg_entry in built:
        out_dir = DETAILED_DIR / manifest["id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        existing.append(reg_entry)
        total_n = sum(v["meshCount"] for v in manifest["variants"])
        print(f"Built Mode A organ {manifest['id']}: {len(manifest['variants'])} variants, {total_n} total nodes")

    reg["organs"] = existing
    reg_path.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated registry.json -> {len(existing)} total organs")


if __name__ == "__main__":
    main()
