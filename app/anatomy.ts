export type SystemId = 'skeletal'|'muscular'|'fascia'|'arterial'|'venous'|'nervous'|'digestive'|'respiratory'|'urinary'|'reproductive'|'lymphatic'|'endocrine'|'integumentary'|'connective'|'sensory'|'cardiac'|'mammary'|'brain'|'pregnancy'|'donor-muscle'|'borrowed';
export type Sex = 'male'|'female';
export const SYSTEMS: {id:SystemId;name:string;color:string;description:string}[] = [
 {id:'skeletal',name:'骨骼',color:'#e2d9ba',description:'骨骼构成人体的支撑框架，保护内脏，并为肌肉提供附着点。骨组织还储存矿物质并参与血细胞生成。'},
 {id:'muscular',name:'肌肉',color:'#a85b50',description:'骨骼肌通过牵拉附着点产生运动；与肌腱协同完成关节活动、维持姿势并产热。'},
 {id:'fascia',name:'筋膜',color:'#e6dfd3',description:'浅、深筋膜、肌间隔、腱膜、支持带与滑膜腱鞘构成全身连续张力网络，包裹分隔肌群并形成骨筋膜室、血管神经鞘与滑行平面。'},
 {id:'cardiac',name:'心脏',color:'#b96760',description:'心脏是由四个心腔组成的肌性泵。心脏瓣膜引导血液沿肺循环和体循环向前流动。'},
 {id:'sensory',name:'感觉器官',color:'#b0c8ce',description:'这些结构参与视觉、听觉和平衡觉等特殊感觉。其特化组织感受刺激，并与神经系统协作传递信息。'},
 {id:'arterial',name:'动脉',color:'#c05245',description:'心脏推动血液在循环系统中流动。动脉将血液从心脏输送至各组织；在肺循环中则输送至肺。'},
 {id:'venous',name:'静脉',color:'#527c9f',description:'静脉将血液回流至心脏。浅、深静脉网络汇集组织血液；肺静脉则将富含氧的血液从肺带回心脏。'},
 {id:'nervous',name:'神经系统',color:'#d8b565',description:'脑、脊髓和周围神经负责传导与处理信号，支持感觉、运动、协调以及机体功能的自主调节。'},
 {id:'respiratory',name:'呼吸系统',color:'#b98991',description:'气道将空气引入肺，在肺内完成氧和二氧化碳在气体与血液之间的交换。呼吸依靠呼吸肌造成的压力变化。'},
 {id:'digestive',name:'消化系统',color:'#b8916b',description:'消化道分解食物、吸收营养物质和水，并推动残渣向前通过；消化腺等附属器官提供胆汁和消化酶。'},
 {id:'urinary',name:'泌尿系统',color:'#b47961',description:'肾脏滤过血液并调节体液、电解质及酸碱平衡。尿液经输尿管进入膀胱，随后通过尿道排出。'},
 {id:'lymphatic',name:'淋巴系统',color:'#879f7c',description:'淋巴管将多余的组织液回流至血液循环；淋巴结及其他淋巴器官参与免疫监视和免疫应答。'},
 {id:'endocrine',name:'内分泌系统',color:'#c5a09a',description:'内分泌器官将激素释放入血，协调代谢、生长、应激反应和生殖等生理过程。'},
 {id:'reproductive',name:'生殖系统',color:'#bda098',description:'生殖系统由内、外生殖器官组成，负责生殖细胞的生成、成熟与输送，并参与性激素的分泌与调节。'},
 {id:'integumentary',name:'体表',color:'#ba9b7d',description:'体表为外部解剖结构提供参照。皮肤及其附属器构成保护屏障，并参与感觉和体温调节。'},
 {id:'connective',name:'结缔组织',color:'#aec3bb',description:'软骨、韧带及其他结缔组织负责支撑、连接和分隔各结构，并参与关节稳定和机械负荷分配。'},
 {id:'mammary',name:'乳腺系统',color:'#d99ca6',description:'包含双侧乳腺叶、主输乳管、输乳窦、Cooper 悬韧带、乳晕与乳头等精细解剖结构。'},
 {id:'brain',name:'脑区细分',color:'#b3a8c6',description:'成年女性 HuBMAP 参考模型将大脑细分为 283 个独立可选的脑区与核团结构。'},
 {id:'pregnancy',name:'妊娠参考',color:'#c8a6ae',description:'胎盘（底蜕膜板/绒毛膜板/血管）、羊膜与脐带（两动一静）属妊娠参考图层，默认关闭可一键开启。'},
 {id:'donor-muscle',name:'下肢肌群',color:'#a8776e',description:'源自 Visible Human 女性参考的髋部、大腿与小腿骨骼肌群，已配准贴合当前女性骨骼。'},
 {id:'borrowed',name:'补全骨骼',color:'#cfc9b8',description:'用于补齐女性 HuBMAP 原库未建模区域的骨骼参考，已按比例配准至女性体表与关节。'},
];
export interface Part {id:string;name:string;conceptId:string;system:SystemId;chunk:number;positions:number;normals:number;indices:number;vertexCount:number;indexCount:number;bounds:[number[],number[]]}
export interface Concept {id:string;name:string;elements:string[]}
export interface Atlas {version:string;sex?:Sex;source?:string;scope?:string;parts:Part[];concepts:Concept[];chunks:{url:string;bytes:number;gzip?:string;gzipBytes?:number}[];triangles:number}
export type View = 'three-quarter'|'front'|'back'|'side';
import type {ClippingState} from './medical-kb';
import type {LandmarkCategory, SupplementGroup} from './landmarks';
import type {MotionState} from './joint-motion';
export interface SceneState {
  inspectorOpen?: boolean;
  explode: number;
  visible: SystemId[];
  selected: string[];
  isolate: boolean;
  view: View;
  rotate: boolean;
  reset: number;
  hiddenParts?: string[];
  ghostSystems?: SystemId[];
  xrayOthers?: boolean;
  peelMode?: boolean;
  multiSelect?: boolean;
  panMode?: boolean;
  focusRequest?: number;
  relatedContext?: string[];
  relatedArteries?: string[];
  relatedNerves?: string[];
  clipping?: ClippingState;
  showLandmarks?: boolean;
  landmarkFilter?: 'curated' | 'all' | LandmarkCategory;
  selectedLandmarkId?: string | null;
  selectedSupplementId?: string | null;
  supplementGroups?: SupplementGroup[];
  pinMode?: boolean;
  regionFocus?: 'ent_aerodigestive' | 'pharynx_larynx' | 'eye_orbit' | null;
  motion?: MotionState;
}
export const DEFAULT_VISIBLE:SystemId[] = ['cardiac','sensory','skeletal','muscular','fascia','arterial','venous','nervous','respiratory','digestive','urinary','lymphatic','endocrine','reproductive','connective'];
export const DEFAULT_VISIBLE_FEMALE:SystemId[] = ['cardiac','sensory','skeletal','muscular','fascia','arterial','venous','nervous','respiratory','digestive','urinary','lymphatic','endocrine','reproductive','mammary','connective'];
/** 常用英文检索词仅用于兼容输入，不会在界面中展示。 */
export const SEARCH_ALIASES:Record<string,string> = {
 heart:'心脏', brain:'脑', liver:'肝脏', stomach:'胃', spleen:'脾', pancreas:'胰腺',
 'urinary bladder':'膀胱', trachea:'气管', diaphragm:'膈肌', femur:'股骨',
 artery:'动脉', arteries:'动脉', vein:'静脉', veins:'静脉', bone:'骨', bones:'骨',
 muscle:'肌', muscles:'肌', nerve:'神经', nerves:'神经', cartilage:'软骨', ligament:'韧带',
 tendon:'肌腱', fascia:'筋膜', fasciae:'筋膜', aponeurosis:'腱膜', retinaculum:'支持带', septum:'肌间隔', sheath:'腱鞘', skull:'颅骨', rib:'肋骨', vertebra:'椎骨', vertebrae:'椎骨',
 lung:'肺', lungs:'肺', kidney:'肾', kidneys:'肾', esophagus:'食管', oesophagus:'食管',
 intestine:'肠', colon:'结肠', bladder:'膀胱', uterus:'子宫', ovary:'卵巢',
 testis:'睾丸', prostate:'前列腺', thyroid:'甲状腺', parathyroid:'甲状旁腺', 'spinal cord':'脊髓', coccyx:'尾骨', azygos:'奇静脉', cerebellum:'小脑', hypothalamus:'下丘脑', pineal:'松果体', eye:'眼', eyeball:'眼球', cornea:'角膜', sclera:'巩膜', iris:'虹膜', retina:'视网膜', lens:'晶状体', vitreous:'玻璃体', pupil:'瞳孔', macula:'黄斑', lacrimal:'泪腺', chiasm:'视交叉', ear:'耳', tongue:'舌', skin:'皮肤',
 larynx:'喉', pharynx:'咽', sinus:'窦', 'maxillary sinus':'上颌窦', 'ethmoid sinus':'筛窦', 'frontal sinus':'额窦', 'sphenoid sinus':'蝶窦', cochlea:'耳蜗', tympanic:'鼓膜', bronchus:'支气管', carina:'隆突', tonsil:'扁桃体', epiglottis:'会厌', 'vocal cord':'声带', 'olfactory nerve':'嗅神经'
};
export const EXPLANATIONS:Record<string,string> = {
 '心脏':'位于胸腔内的肌性泵。右心将血液泵往肺部，左心则将血液泵入体循环。',
 '心':'位于胸腔内的肌性泵。右心将血液泵往肺部，左心则将血液泵入体循环。',
 '肝脏':'位于膈肌右侧下方的大型器官。它处理吸收的营养物质、生成胆汁，并合成多种随血液运输的蛋白质。',
 '肝':'位于膈肌右侧下方的大型器官。它处理吸收的营养物质、生成胆汁，并合成多种随血液运输的蛋白质。',
 '脑':'神经系统的中枢器官。彼此连接的脑区共同支持感知、运动、记忆、语言以及机体功能调节。',
 '胃':'位于食管与小肠之间的肌性囊状器官。它储存食物，并将食物与胃酸和消化酶混合后排入十二指肠。',
 '脾':'位于左上腹部的淋巴器官。它滤过血液、清除衰老血细胞，并参与免疫应答。',
 '胰腺':'兼具消化和内分泌功能的腹部器官。它向小肠提供消化酶，并释放胰岛素、胰高血糖素等激素。',
 '胰':'兼具消化和内分泌功能的腹部器官。它向小肠提供消化酶，并释放胰岛素、胰高血糖素等激素。',
 '膀胱':'位于骨盆内的肌性储尿器官，储存由肾脏经输尿管输送而来的尿液。',
 '泌尿膀胱':'位于骨盆内的肌性储尿器官，储存由肾脏经输尿管输送而来的尿液。',
 '气管':'连接喉与支气管的主要气道。其软骨支架在呼吸过程中维持气道开放。',
 '膈肌':'分隔胸腔与腹腔的穹隆形宽阔肌肉。收缩时扩大胸腔容积，帮助空气吸入肺内。',
};
export function explanation(name:string,system:SystemId){const key=SEARCH_ALIASES[name.toLowerCase()]??name.toLowerCase();return EXPLANATIONS[key] ?? SYSTEMS.find(s=>s.id===system)?.description ?? '';}


const ENT_AERODIGESTIVE_PAT = /(外耳|耳廓|鼓膜|锤骨|砧骨|镫骨|耳蜗|内耳|鼻骨|鼻中隔|鼻侧软骨|鼻翼大软骨|下鼻甲|犁骨|腭骨|鼻泪管|筛前神经|筛后神经|鼻睫神经|咽|喉|声带|声韧带|会厌|杓状|杓横|杓斜|杓会厌|环状软骨|甲状软骨|甲状舌骨|甲状会厌|环甲|环杓|甲杓|弹性圆锥|小角软骨|楔状软骨|舌骨|腭帆|腭咽|腭垂|颊咽缝|茎突咽|气管|主支气管|支气管动脉|主动脉弓支气管支|食管|甲状腺|颏舌|舌骨舌|下颌下腺|舌下腺)/;
export function isEntAerodigestivePart(p: Part): boolean {
  if (p.bounds[1][1] < 1.18 || p.bounds[0][1] > 1.66) return false;
  if (
    p.name.includes('支气管树') ||
    p.name.includes('胸骨') ||
    p.name.includes('肩胛') ||
    p.name.includes('斜角肌') ||
    p.name.includes('胸锁乳突') ||
    p.name.includes('梨状肌') ||
    p.name.includes('冠状窦')
  ) {
    return false;
  }
  return ENT_AERODIGESTIVE_PAT.test(p.name);
}
export const isPharynxLarynxPart = isEntAerodigestivePart;

const EYE_ORBIT_PAT = /(角膜|巩膜|虹膜|脉络膜|睫状冠|晶状体|玻璃体|视网膜|眼前房|泪腺|泪囊|泪小管|泪湖|鼻泪管|上直肌|下直肌|内侧直肌|外侧直肌|上斜肌|下斜肌|上睑提肌|节制韧带|滑车|视神经|动眼神经|眼神经|睫状神经|眶上神经|滑车上神经|滑车下神经|泪神经|鼻睫神经|眼动脉)/;
export function isEyeOrbitPart(p: Part): boolean {
  if (p.bounds[1][1] < 1.54 || p.bounds[0][1] > 1.66) return false;
  if (p.bounds[1][2] < 0.0) return false;
  if (
    p.name.includes('睑板') ||
    p.name.includes('脉络膜丛') ||
    p.name.includes('脉络膜前动脉') ||
    p.name.includes('后内侧脉络膜动脉') ||
    p.name.includes('杓斜肌') ||
    p.name.includes('头侧直肌') ||
    p.name.includes('头上斜肌') ||
    p.name.includes('头下斜肌') ||
    p.name.includes('头后大直肌') ||
    p.name.includes('头后小直肌') ||
    p.name.includes('头前直肌')
  ) {
    return false;
  }
  return EYE_ORBIT_PAT.test(p.name);
}
