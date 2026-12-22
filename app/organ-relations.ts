import type {Atlas} from './anatomy';
import type {LandmarksDataset, SupplementalItem} from './landmarks';
import type {MedicalKB} from './medical-kb';

export interface ResolvedRelations {
  bones: string[];
  arteries: string[];
  nerves: string[];
  /** Human-readable summary notes shown inside the Relation Card */
  arterySummary?: string;
  nerveSummary?: string;
}

interface OrganRelationRule {
  /** Match against target zh / en / id */
  match: RegExp;
  /** Use only named matches, preferring native meshes over duplicate supplements. */
  exactOnly?: boolean;
  /** Keywords matched against arterial parts + arterial supplements */
  arteryPatterns: RegExp[];
  /** Keywords matched against nervous parts + nervous supplements */
  nervePatterns: RegExp[];
  /** Optional skeletal neighbor patterns */
  bonePatterns?: RegExp[];
  arterySummary: string;
  nerveSummary: string;
}

/**
 * 全身核心器官、腺体与头颈/躯干结构的标准临床血供与神经支配知识规则。
 * 同时打通 BodyParts3D 主网格 (FJ/HRA) 与 Z-Anatomy 补充实体 (SUP_*)！
 */
const ORGAN_RELATION_RULES: OrganRelationRule[] = [
  {
    match: /(^|[^旁])甲状腺($|（|\s)|thyroid gland/i,
    arteryPatterns: [/甲状腺上动脉|甲状腺下动脉|superior thyroid artery|inferior thyroid artery/i],
    nervePatterns: [/喉返神经|迷走神经|交感干|recurrent laryngeal|vagus nerve|sympathetic trunk/i],
    arterySummary: '左/右甲状腺上动脉（颈外动脉）+ 甲状腺下动脉（甲状颈干）',
    nerveSummary: '交感干颈神经节（缩血管）+ 迷走神经/喉返神经（邻近紧贴）',
  },
  {
    match: /甲状旁腺|parathyroid/i,
    arteryPatterns: [/甲状腺下动脉|甲状腺上动脉|inferior thyroid artery/i],
    nervePatterns: [/喉返神经|交感干|recurrent laryngeal|sympathetic trunk/i],
    arterySummary: '主要来自甲状腺下动脉终末腺支',
    nerveSummary: '颈交感神经节（血管舒缩），紧邻喉返神经',
  },
  {
    match: /肺叶|支气管树|气管|主支气管|lung|bronch|trachea/i,
    arteryPatterns: [/肺动脉|肺动脉干|支气管动脉|主动脉弓支气管支|甲状腺下动脉|pulmonary artery|pulmonary trunk|bronchial artery|inferior thyroid artery/i],
    nervePatterns: [/迷走神经|喉返神经|交感干|交感神经|vagus nerve|recurrent laryngeal|sympathetic/i],
    arterySummary: '甲状腺下动脉（颈段气管）+ 支气管动脉（胸段气管与主支气管）+ 肺动脉（肺功能血供）',
    nerveSummary: '迷走神经与喉返神经（气管支气管收缩/黏膜感觉）+ 交感神经（舒张）',
  },
  {
    match: /心脏|心室|心房|二尖瓣|三尖瓣|主动脉瓣|肺动脉瓣|heart|ventricle|atrium|mitral|tricuspid/i,
    arteryPatterns: [/冠状动脉|前室间|回旋支|coronary artery|interventricular|circumflex/i],
    nervePatterns: [/迷走神经|交感干|交感神经|vagus nerve|sympathetic/i],
    arterySummary: '左、右冠状动脉及其前室间支、回旋支',
    nerveSummary: '心丛（迷走神经抑制心率 + 交感神经加速/增强收缩）',
  },
  {
    match: /肝脏|肝尾状叶|肝管|胆管|liver|hepatic|caudate lobe/i,
    arteryPatterns: [/肝固有动脉|肝总动脉|肝动脉|腹腔干|proper hepatic|common hepatic|hepatic artery|celiac/i],
    nervePatterns: [/迷走神经|交感神经|交感干|vagus nerve|sympathetic/i],
    arterySummary: '肝固有动脉（25% 含氧血）+ 肝门静脉（75% 营养血）',
    nerveSummary: '肝丛（迷走神经 + 腹腔交感神经节）',
  },
  {
    match: /胆囊|gallbladder|cystic duct/i,
    arteryPatterns: [/肝固有动脉|肝总动脉|胆囊动脉|proper hepatic|common hepatic|cystic artery/i],
    nervePatterns: [/迷走神经|膈神经|交感神经|vagus nerve|phrenic|sympathetic/i],
    arterySummary: '胆囊动脉（发自肝右动脉 / 肝固有动脉）',
    nerveSummary: '迷走神经 + 交感神经（胆囊炎症可经右膈神经牵涉右肩痛）',
  },
  {
    match: /^胃$|胃黏膜|stomach/i,
    arteryPatterns: [/腹腔干|胃左动脉|胃右动脉|胃网膜|胃十二指肠动脉|脾动脉|celiac|gastric artery|gastroduodenal|gastroepiploic|splenic artery/i],
    nervePatterns: [/迷走神经|交感神经|交感干|vagus nerve|sympathetic/i],
    arterySummary: '腹腔干分支（胃左/右动脉、胃网膜左/右动脉、胃短动脉）',
    nerveSummary: '迷走神经（促进胃酸与蠕动）+ 腹腔丛交感神经',
  },
  {
    match: /脾脏|^脾$|spleen/i,
    arteryPatterns: [/脾动脉|腹腔干|splenic artery|celiac/i],
    nervePatterns: [/交感神经|交感干|迷走神经|sympathetic|vagus/i],
    arterySummary: '脾动脉（腹腔干最大分支）',
    nerveSummary: '腹腔丛交感神经（伴脾动脉入脾门）',
  },
  {
    match: /胰腺|胰管|pancreas/i,
    arteryPatterns: [/脾动脉|胃十二指肠动脉|胰十二指肠|肠系膜上动脉|splenic artery|gastroduodenal|pancreaticoduodenal|superior mesenteric artery/i],
    nervePatterns: [/迷走神经|交感神经|交感干|vagus|sympathetic/i],
    arterySummary: '脾动脉胰支 + 胃十二指肠/肠系膜上动脉的胰十二指肠弓',
    nerveSummary: '迷走神经 + 腹腔丛交感神经',
  },
  {
    match: /食管|esophagus|oesophagus/i,
    arteryPatterns: [/食管动脉|胸主动脉食管支|甲状腺下动脉|胃左动脉|esophageal|inferior thyroid artery|left gastric/i],
    nervePatterns: [/迷走神经|喉返神经|交感干|vagus nerve|recurrent laryngeal|sympathetic/i],
    arterySummary: '甲状腺下动脉（颈段）+ 胸主动脉食管支（胸段）+ 胃左动脉（腹段）',
    nerveSummary: '迷走神经食管丛 + 喉返神经 + 交感干',
  },
  {
    match: /十二指肠|空肠|回肠|阑尾|升结肠|横结肠|小肠|duodenum|jejunum|ileum|appendix|ascending colon|transverse colon/i,
    arteryPatterns: [/肠系膜上动脉|胃十二指肠动脉|回结肠动脉|superior mesenteric artery|gastroduodenal|ileocolic/i],
    nervePatterns: [/迷走神经|交感神经|交感干|vagus nerve|sympathetic/i],
    arterySummary: '肠系膜上动脉及其空回肠支、回结肠/右结肠/中结肠动脉',
    nerveSummary: '迷走神经（副交感）+ 肠系膜上丛交感神经',
  },
  {
    match: /降结肠|乙状结肠|直肠|descending colon|sigmoid colon|rectum/i,
    arteryPatterns: [/肠系膜下动脉|乙状结肠动脉|直肠上动脉|髂内动脉|阴部内动脉|inferior mesenteric artery|sigmoid|rectal|internal iliac|internal pudendal/i],
    nervePatterns: [/交感神经|交感干|阴部神经|sympathetic|pudendal/i],
    arterySummary: '肠系膜下动脉（左结肠/乙状结肠/直肠上动脉）+ 髂内动脉分支',
    nerveSummary: '盆内脏神经 (S2–S4) + 肠系膜下丛交感神经',
  },
  {
    match: /肾$|肾脏|肾盂|输尿管|kidney|renal pelvis|ureter/i,
    arteryPatterns: [/肾动脉|腹主动脉|renal artery/i],
    nervePatterns: [/交感神经|交感干|迷走神经|sympathetic|vagus/i],
    arterySummary: '左、右肾动脉（直接发自腹主动脉）',
    nerveSummary: '肾丛（T10–L1 交感神经 + 迷走神经）',
  },
  {
    match: /肾上腺|adrenal|suprarenal/i,
    arteryPatterns: [/肾上腺.*动脉|肾动脉|膈下动脉|suprarenal|adrenal.*artery|renal artery/i],
    nervePatterns: [/交感干|交感神经|sympathetic/i],
    arterySummary: '肾上腺上/中/下动脉（分别发自膈下动脉、腹主动脉、肾动脉）',
    nerveSummary: '胸交感节前纤维直接支配肾上腺髓质嗜铬细胞',
  },
  {
    match: /膀胱|尿道|bladder|urethra/i,
    arteryPatterns: [/髂内动脉|膀胱.*动脉|闭孔动脉|阴部内动脉|internal iliac artery|vesical|internal pudendal/i],
    nervePatterns: [/阴部神经|交感干|交感神经|pudendal|sympathetic/i],
    arterySummary: '髂内动脉分支（膀胱上、下动脉）',
    nerveSummary: '盆内脏神经 (S2–S4 逼尿肌收缩) + 交感神经 + 阴部神经（外括约肌）',
  },
  {
    match: /前列腺|精囊|输精管|睾丸|附睾|阴茎|prostate|seminal|testis|epididymis|penis/i,
    arteryPatterns: [/睾丸动脉|髂内动脉|阴部内动脉|testicular artery|internal iliac artery|internal pudendal/i],
    nervePatterns: [/阴部神经|生殖股神经|髂腹股沟神经|交感神经|pudendal|genitofemoral|ilioinguinal|sympathetic/i],
    arterySummary: '睾丸动脉（腹主动脉）+ 髂内动脉 / 阴部内动脉',
    nerveSummary: '生殖股神经生殖支 + 盆丛自主神经 + 阴部神经',
  },
  {
    match: /子宫|卵巢|输卵管|阴道|uterus|ovary|uterine tube|vagina/i,
    arteryPatterns: [/髂内动脉|子宫动脉|卵巢动脉|阴部内动脉|internal iliac artery|uterine artery|ovarian artery|internal pudendal/i],
    nervePatterns: [/阴部神经|交感神经|交感干|pudendal|sympathetic/i],
    arterySummary: '子宫动脉（髂内动脉）+ 卵巢动脉（腹主动脉）',
    nerveSummary: '子宫阴道丛（盆内脏神经 + 交感神经）+ 阴部神经',
  },
  {
    match: /乳腺|乳头|乳晕|mammary|breast/i,
    arteryPatterns: [/胸廓内动脉|胸外侧动脉|胸肩峰动脉|肋间后动脉|internal thoracic artery|lateral thoracic|thoracoacromial/i],
    nervePatterns: [/肋间神经|胸外侧神经|胸内侧神经|intercostal nerve/i],
    arterySummary: '胸廓内动脉穿支 + 胸外侧动脉 + 肋间后动脉穿支',
    nerveSummary: '第 2–6 肋间神经前/外侧皮支',
  },
  {
    match: /胸腺|thymus/i,
    arteryPatterns: [/胸廓内动脉|甲状腺下动脉|internal thoracic artery|inferior thyroid artery/i],
    nervePatterns: [/迷走神经|交感干|vagus nerve|sympathetic/i],
    arterySummary: '胸廓内动脉胸腺支 + 甲状腺下动脉分支',
    nerveSummary: '迷走神经 + 颈胸交感神经',
  },
  {
    match: /垂体|松果体|pituitary|hypophysis|pineal/i,
    arteryPatterns: [/颈内动脉|后交通动脉|大脑后动脉|internal carotid artery|posterior cerebral/i],
    nervePatterns: [/交感干|sympathetic/i],
    arterySummary: '颈内动脉垂体上/下动脉（垂体门脉系统）与大脑后动脉分支',
    nerveSummary: '下丘脑-垂体束 + 颈上交感神经节（支配松果体昼夜节律）',
  },
  {
    match: /咽|喉|扁桃体|会厌|声带|甲状软骨|环状软骨|方形膜|环咽|pharynx|larynx|tonsil|epiglottis|vocal|quadrangular|cricopharyngeal/i,
    arteryPatterns: [/咽升动脉|甲状腺上动脉|甲状腺下动脉|面动脉|ascending pharyngeal|superior thyroid artery|inferior thyroid artery|facial artery/i],
    nervePatterns: [/喉上神经|喉返神经|迷走神经|舌咽神经|superior laryngeal|recurrent laryngeal|vagus nerve|glossopharyngeal/i],
    arterySummary: '咽升动脉、甲状腺上动脉（含喉上动脉）与甲状腺下动脉（含喉下动脉）',
    nerveSummary: '咽丛（舌咽神经 CN IX + 迷走神经 CN X）、喉上神经（内支感觉/外支环甲肌）与喉返神经（其余喉内肌）',
  },
  {
    match: /鼻腔|鼻中隔|鼻甲|鼻翼|鼻侧软骨|鼻骨|上颌窦|筛窦|额窦|蝶窦|nasal|sinus of|maxillary sinus|ethmoidal cells/i,
    arteryPatterns: [/蝶腭动脉|筛前动脉|筛后动脉|腭降动脉|腭大动脉|面动脉|sphenopalatine|ethmoidal artery|palatine artery|facial artery/i],
    nervePatterns: [/嗅神经|筛前神经|筛后神经|鼻睫神经|上颌神经|olfactory|ethmoidal nerve|nasociliary|maxillary nerve/i],
    arterySummary: '蝶腭动脉（鼻后外侧/中隔支）、筛前/筛后动脉与腭大动脉（汇集构成利特尔区）',
    nerveSummary: '嗅神经 (CN I 嗅觉) + 眼神经筛前/筛后支 (V1) + 上颌神经翼腭支 (V2)',
  },
  {
    match: /^舌$|舌肌|tongue/i,
    arteryPatterns: [/舌动脉|颈外动脉|面动脉|lingual artery|external carotid/i],
    nervePatterns: [/舌下神经|舌神经|舌咽神经|迷走神经|hypoglossal|lingual nerve|glossopharyngeal/i],
    arterySummary: '舌动脉（颈外动脉）',
    nerveSummary: '舌下神经 (CN XII 运动) + 舌神经/鼓索 (前 2/3 感觉味觉) + 舌咽神经 (后 1/3)',
  },
  {
    match: /腮腺|下颌下腺|舌下腺|parotid|submandibular|sublingual/i,
    arteryPatterns: [/颈外动脉|颞浅动脉|面动脉|舌动脉|external carotid|superficial temporal|facial artery|lingual artery/i],
    nervePatterns: [/面神经|舌咽神经|舌神经|耳颞神经|facial nerve|glossopharyngeal|lingual nerve|auriculotemporal/i],
    arterySummary: '颈外动脉 / 颞浅动脉（腮腺）、面动脉与舌动脉（下颌下/舌下腺）',
    nerveSummary: '舌咽神经经耳神经节（腮腺分泌）；面神经鼓索经舌神经（下颌下/舌下腺分泌）',
  },
  {
    // https://www.kenhub.com/en/library/anatomy/external-abdominal-oblique-muscle
    // https://www.elsevier.com/resources/anatomy/muscular-system/muscles-of-abdomen/external-abdominal-oblique-muscle/21869
    match: /^(?:左|右)?腹外斜肌(?:\s|$)|\bexternal (?:abdominal )?oblique(?: muscle)?\b/i,
    exactOnly: true,
    // Avoid whole intercostal bundles and duplicate superior epigastric meshes.
    arteryPatterns: [/^[左右]?(?:肋下动脉|旋髂深动脉|腹壁[上下]动脉)(?:\s|$)/],
    nervePatterns: [/^[左右]?(?:肋下神经|第(?:[7-9]|10|11)肋间神经)(?:\s|$)/],
    arterySummary: '上部主要由下位肋间后动脉和肋下动脉的分支供血，下部主要由旋髂深动脉供血。腹壁上、下动脉的分支也参与供血。当前模型仅高亮肋下动脉和腹壁上、下动脉。',
    nerveSummary: '第 7–11 胸神经前支（胸腹神经，T7–T11）及肋下神经（T12）。模型未单独分出这些节段，暂不高亮。',
  },
  {
    match: /角膜|巩膜|虹膜|晶状体|视网膜|玻璃体|脉络膜|泪腺|泪囊|眼球|^(?:左|右)?(?:眼|眼球)?(?:[上下]斜肌|(?:上|下|内侧?|外侧?)直肌)(?:\s|$)|上睑提肌|cornea|sclera|iris|lens|retina|vitreous|lacrimal|eyeball|rectus.*eye|oblique.*eye/i,
    arteryPatterns: [/眼动脉|视网膜中央动脉|睫状后|泪腺动脉|眶上动脉|ophthalmic artery|central retinal|posterior ciliary|lacrimal artery/i],
    nervePatterns: [/视神经|动眼神经|滑车神经|展神经|眼神经|睫状神经|optic nerve|oculomotor|trochlear|abducens|ophthalmic nerve/i],
    arterySummary: '眼动脉及其视网膜中央动脉、睫状后长/短动脉与泪腺动脉',
    nerveSummary: '视神经 (CN II) + 动眼/滑车/展神经 (CN III/IV/VI) + 眼神经 (V1)',
  },
  {
    match: /耳蜗|前庭|鼓膜|锤骨|砧骨|镫骨|外耳|外耳道|咽鼓管|cochlea|vestibule|tympanic|malleus|incus|stapes|external ear|external acoustic meatus|auditory tube/i,
    arteryPatterns: [/耳后动脉|咽升动脉|基底动脉|小脑前下动脉|上颌动脉|posterior auricular|ascending pharyngeal|basilar artery|anterior inferior cerebellar|maxillary artery/i],
    nervePatterns: [/前庭蜗神经|前庭神经|蜗神经|面神经|鼓索|舌咽神经|vestibulocochlear|vestibular nerve|cochlear nerve|facial nerve|glossopharyngeal/i],
    arterySummary: '迷路动脉（小脑前下动脉/基底动脉）、耳后动脉、上颌动脉鼓室支与咽升动脉（咽鼓管）',
    nerveSummary: '前庭蜗神经 (CN VIII，前庭 + 蜗神经)、面神经鼓索支与舌咽神经鼓室支',
  },
  {
    match: /脊髓|硬脊膜|spinal cord|spinal dura/i,
    arteryPatterns: [/椎动脉|肋间后动脉|腰动脉|vertebral artery|posterior intercostal|lumbar arteries/i],
    nervePatterns: [/脊神经前根|脊神经后根|交感干|anterior root of spinal|posterior root of spinal/i],
    arterySummary: '脊髓前/后动脉（椎动脉）+ 肋间后/腰动脉根髓支（含 Adamkiewicz 动脉）',
    nerveSummary: '发出 31 对脊神经前根（运动）与后根（感觉）',
  },
  {
    match: /脑|额|顶|颞|枕|丘脑|海马|杏仁|尾状核|壳|苍白球|胼胝体|小脑|脑桥|延髓|中脑|脑室|cerebr|frontal|parietal|temporal|occipital|thalamus|hippocampus|amygdala|cerebellum|pons|medulla|midbrain/i,
    arteryPatterns: [/大脑前动脉|大脑中动脉|大脑后动脉|颈内动脉|基底动脉|椎动脉|小脑.*动脉|anterior cerebral|middle cerebral|posterior cerebral|internal carotid|basilar artery|vertebral artery/i],
    nervePatterns: [/视神经|动眼神经|三叉神经|面神经|迷走神经|optic nerve|trigeminal|vagus/i],
    arterySummary: '颈内动脉系统（大脑前/中动脉）+ 椎-基底动脉系统（大脑后/小脑动脉）构成 Willis 环',
    nerveSummary: '中枢神经系统核心，发出 12 对脑神经并下行形成锥体束与锥体外系',
  },
  {
    match: /膈肌|diaphragm/i,
    arteryPatterns: [/胸廓内动脉|膈下动脉|膈上动脉|肌膈动脉|internal thoracic|phrenic arter/i],
    nervePatterns: [/膈神经|肋间神经|phrenic nerve|intercostal/i],
    arterySummary: '心包膈动脉、肌膈动脉、膈上动脉与膈下动脉',
    nerveSummary: '左、右膈神经 (C3–C5 唯一运动支配) + 下 6 对肋间神经（周边感觉）',
  },
  {
    match: /颞肌|咬肌|翼内肌|翼外肌|颊肌|眼轮匝肌|口轮匝肌|额肌|皱眉肌|表情肌|temporalis|masseter|pterygoid|buccinator|orbicularis|frontalis|corrugator/i,
    arteryPatterns: [/面动脉|上颌动脉|颞浅动脉|面横动脉|facial artery|maxillary artery|superficial temporal/i],
    nervePatterns: [/面神经|三叉神经|下颌神经|颊神经|facial nerve|mandibular nerve|buccal nerve/i],
    arterySummary: '面动脉、上颌动脉与颞浅动脉分支',
    nerveSummary: '面神经 (CN VII 支配面部表情肌) / 三叉神经下颌支 (V3 支配咀嚼肌)',
  },
];

function sideFromText(text: string): 'l' | 'r' | null {
  if (/^左|\bleft\b|_l$/i.test(text)) return 'l';
  if (/^右|\bright\b|_r$/i.test(text)) return 'r';
  return null;
}

function matchesSide(itemText: string, itemId: string, side: 'l' | 'r' | null): boolean {
  if (!side) return true;
  const s = sideFromText(itemText) ?? sideFromText(itemId);
  if (!s) return true; // midline structure (e.g. celiac trunk, basilar artery)
  return s === side;
}

export function resolveOrganRelations(
  target: {id: string; zh: string; en?: string; system?: string; bounds?: [number[], number[]]},
  atlas: Atlas,
  kb: MedicalKB | null,
  landmarksData: LandmarksDataset | null,
  existingLinks?: {bones?: string[]; arteries?: string[]; nerves?: string[]; muscles?: string[]; organs?: string[]},
): ResolvedRelations | null {
  const bones = new Set<string>();
  const arteries = new Set<string>();
  const nerves = new Set<string>();

  // 1. Start with curated medical-kb links if present
  if (existingLinks) {
    const cMap = new Map(atlas.concepts.map(c => [c.id, c.elements]));
    const addConcepts = (ids: string[] | undefined, bucket: Set<string>) => {
      if (!ids) return;
      for (const cid of ids) {
        const els = cMap.get(cid);
        if (els) for (const el of els) bucket.add(el);
      }
    };
    addConcepts(existingLinks.bones, bones);
    addConcepts(existingLinks.arteries, arteries);
    addConcepts(existingLinks.nerves, nerves);
    addConcepts(existingLinks.muscles, nerves);
    addConcepts(existingLinks.organs, nerves);
  }

  // 2. Augment with comprehensive clinical organ/gland/CNS rules (resolving BOTH atlas.parts AND landmarksData.supplements!)
  const label = `${target.zh} ${target.en ?? ''} ${target.id}`;
  const side = sideFromText(target.zh) ?? sideFromText(target.en ?? '') ?? sideFromText(target.id);
  let arterySummary: string | undefined;
  let nerveSummary: string | undefined;

  const rule = ORGAN_RELATION_RULES.find(r => r.match.test(label));
  if (rule) {
    arterySummary = rule.arterySummary;
    nerveSummary = rule.nerveSummary;

    const collect = (patterns: RegExp[], sysId: 'arterial' | 'nervous' | 'skeletal', bucket: Set<string>, cap: number) => {
      let count = 0;
      const nativeNames = new Set<string>();
      for (const p of atlas.parts) {
        if (p.system !== sysId || p.id === target.id) continue;
        const en = kb?.parts[p.id]?.en ?? '';
        const text = `${p.name} ${en}`;
        if (!matchesSide(text, p.id, side)) continue;
        if (patterns.some(rx => rx.test(text))) {
          bucket.add(p.id);
          if (rule.exactOnly) nativeNames.add(p.name);
          if (++count >= cap) break;
        }
      }
      for (const sp of landmarksData?.supplements ?? []) {
        if (sp.system !== sysId || sp.id === target.id) continue;
        if (nativeNames.has(sp.zh)) continue;
        const text = `${sp.zh} ${sp.en}`;
        if (!matchesSide(text, sp.id, side)) continue;
        if (patterns.some(rx => rx.test(text))) {
          bucket.add(sp.id);
          if (++count >= cap + 14) break;
        }
      }
    };

    collect(rule.arteryPatterns, 'arterial', arteries, 22);
    collect(rule.nervePatterns, 'nervous', nerves, 18);
    if (rule.bonePatterns) collect(rule.bonePatterns, 'skeletal', bones, 12);
  }

  // 3. Spatial proximity fallback for any muscle/organ/gland/sense structure that still has 0 arteries or 0 nerves!
  const isConnectable =
    target.bounds &&
    ['muscular', 'digestive', 'respiratory', 'urinary', 'endocrine', 'reproductive', 'lymphatic', 'cardiac', 'sensory', 'mammary', 'brain'].includes(
      target.system ?? '',
    );
  if (!rule?.exactOnly && isConnectable && target.bounds && (arteries.size === 0 || nerves.size === 0)) {
    const [b0, b1] = target.bounds;
    const distToBox = (o0: number[], o1: number[]) => {
      let s = 0;
      for (let i = 0; i < 3; i++) {
        const g = Math.max(0, b0[i] - o1[i], o0[i] - b1[i]);
        s += g * g;
      }
      return Math.sqrt(s);
    };

    const findNearest = (sysId: 'arterial' | 'nervous', maxDist: number, limit: number, bucket: Set<string>) => {
      const cands: {id: string; d: number}[] = [];
      for (const p of atlas.parts) {
        if (p.system !== sysId) continue;
        const d = distToBox(p.bounds[0], p.bounds[1]);
        if (d <= maxDist) cands.push({id: p.id, d});
      }
      for (const sp of landmarksData?.supplements ?? []) {
        if (sp.system !== sysId) continue;
        const d = distToBox(sp.bounds[0], sp.bounds[1]);
        if (d <= maxDist) cands.push({id: sp.id, d});
      }
      cands.sort((a, b) => a.d - b.d);
      for (const c of cands.slice(0, limit)) bucket.add(c.id);
    };

    if (arteries.size === 0) findNearest('arterial', 0.032, 6, arteries);
    if (nerves.size === 0) findNearest('nervous', 0.032, 5, nerves);
  }

  if (bones.size === 0 && arteries.size === 0 && nerves.size === 0) return null;
  return {
    bones: Array.from(bones),
    arteries: Array.from(arteries),
    nerves: Array.from(nerves),
    arterySummary,
    nerveSummary,
  };
}

export function getSupplementTarget(sp: SupplementalItem) {
  return {
    id: sp.id,
    zh: sp.zh,
    en: sp.en,
    system: sp.system,
    bounds: sp.bounds,
  };
}
