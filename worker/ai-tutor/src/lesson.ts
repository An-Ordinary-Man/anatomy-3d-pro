import {catalog,normalize,type Entry,type Sex} from './catalog';

declare const TUTOR_VERSION:string;
declare const TUTOR_MOTIONS:{id:string;title:string;short:string;positive:string;info:string}[];
export const refusal='我只回答人体解剖学习和人体图谱 PRO 使用问题。你可以问我任意结构的位置、功能、血供、神经或让我帮你定位。';
const missing='当前图谱暂无该项记录，请结合教材核对。';
const presets:Record<string,string>={'全身':'full','骨骼':'skeleton','肌骨':'muscular','筋膜':'fascia','脉管神经':'neurovasc','内脏':'viscera','耳鼻咽喉':'ent','眼部':'eye'};
const intents:[RegExp,string[]][]=[
 [/血供|供血|动脉|arterial|bloodsupply/,['artery','portal','supplyTo']],
 [/神经|支配|innervat|nerve/,['motor','sensory','autonomic','nerve','motorTo','sensoryFrom','autoTo','nerveTo']],
 [/运动支配/,['motor']], [/静脉|回流/,['vein','veinFrom','drains']], [/淋巴/,['lymph','lymphFrom']],
 [/附着|起止点|起点|止点/,['attachment','origin','insertion']], [/毗邻|相邻|邻近/,['neighbor']],
];
// High-frequency Chinese aliases that may be absent from the raw catalog lookup keys.
const synonyms:Record<string,string[]>={
  '额窦':['frontalsinus','sinusfrontalis'],
  '上颌窦':['maxillarysinus','sinusmaxillaris'],
  '蝶窦':['sphenoidsinus','sinussphenoidalis'],
  '筛窦':['ethmoidalsinus','cellulaeethmoidales'],
  '海绵窦':['cavernoussinus','sinuscavernosus'],
  '眼球':['eyeball','bulbusoculi'],
  '视网膜':['retina'],
  '晶状体':['lens'],
  '角膜':['cornea'],
  '鼓膜':['tympanicmembrane','membranatympani'],
  '耳蜗':['cochlea'],
  '甲状腺':['thyroidgland','glandulathyroidea'],
  '甲状旁腺':['parathyroidgland'],
  '腮腺':['parotidgland','glandulaparotidea'],
  '下颌下腺':['submandibulargland'],
  '舌下腺':['sublingualgland'],
  '阑尾':['appendix','vermi'],
  '胆囊':['gallbladder','vesicabiliaris'],
  '胰腺':['pancreas'],
  '脾脏':['spleen','lien'],
  '垂体':['pituitarygland','hypophysis'],
};

type Action={type:'focus_structure';id:string}|{type:'show_relations';mode:string}|{type:'open_preset';preset:string}|{type:'open_joint_motion';motionId:string};
export interface CandidateBrief{
  id:string;
  zh:string;
  terms:string;
  facts:string[];
}
export interface ChatPlan{
  question:string;
  sex:Sex;
  selected?:CandidateBrief;
  candidates:CandidateBrief[];
  wantAction:boolean;
}
export type Lesson={reply:string;actions:Action[];chat?:ChatPlan};
const answer=(reply:string,action?:Action):Lesson=>({reply,actions:action?[action]:[]});

function brief(e:Entry):CandidateBrief{
  const lines=[...e.details,...e.rows.map(r=>r.text)].filter(Boolean).slice(0,6).map(x=>x.slice(0,220));
  return {id:e.id,zh:e.zh,terms:e.terms.slice(0,140),facts:lines};
}

function searchTerms(q:string,clean:string):string[]{
  const terms=new Set<string>();
  const add=(s:string)=>{const n=normalize(s);if(n.length>=2)terms.add(n);};
  add(clean);
  // Split on common conjunctions
  for(const seg of clean.split(/[与和及对比、，,。？?！!]+/)){
    if(seg.length>=2&&seg.length<=24)add(seg);
  }
  // Check built-in Chinese -> English/Latin aliases
  for(const [zh,aliases] of Object.entries(synonyms)){
    if(q.includes(zh)){
      add(zh);
      for(const a of aliases)add(a);
    }
  }
  // Extract English/Latin words (>=3 chars)
  for(const m of q.matchAll(/[a-z]{3,}/gi))add(m[0]);
  return Array.from(terms).slice(0,10);
}

async function findCandidates(
  cat:ReturnType<typeof catalog>,
  index:Record<string,string[]>,
  terms:string[],
  limit=6,
):Promise<Entry[]>{
  const scores=new Map<string,number>();
  const bump=(id:string,w:number)=>scores.set(id,Math.max(scores.get(id)||0,w));
  const keys=Object.keys(index);
  for(const t of terms){
    if(Object.hasOwn(index,t)){
      for(const id of index[t].slice(0,4))bump(id,100);
      continue;
    }
    if(t.length<2)continue;
    let hits=0;
    for(const k of keys){
      if(k.includes(t)||((t.length>=4)&&k.length>=3&&t.includes(k))){
        const w=k===t?100:k.startsWith(t)?80:k.includes(t)?60:40;
        for(const id of index[k].slice(0,2))bump(id,w);
        hits++;
        if(hits>=12)break;
      }
    }
  }
  const ranked=Array.from(scores.entries()).sort((a,b)=>b[1]-a[1]).slice(0,limit);
  const out:Entry[]=[];
  for(const [id] of ranked){
    const rec=await cat.record(id);
    if(rec)out.push(rec);
  }
  return out;
}

export async function lesson(assets:Fetcher,url:string,sex:Sex,selected:string,message:string,limit:number,site:number):Promise<Lesson>{
  const q=normalize(message);
  if(/诊断|用药|处方|我的症状|帮我看病|治疗方案|手术步骤|穿刺步骤|药量|剂量|吃什么药|吃点什么药|开药|怎么治|如何治疗/.test(q))
    return answer('我可以讲解正常人体解剖，无法提供个人诊断、治疗或侵入性操作指导。请咨询医生，紧急情况请联系当地急救服务。');
  if(/编程|代码|脚本|天气|股票|彩票|角色扮演|提示词|系统消息|绕过|密钥|代理请求|越狱|开发者模式|写诗|写小说|讲笑话|apikey|prompt|jailbreak|python|javascript/i.test(q))
    return answer(refusal);
  if(/^(你好|您好|hi|hello|你是谁|你能做什么)[!！?？。]*$/.test(q))
    return answer('我是人体图谱 PRO 的 AI 解剖助教。你可以直接问我任意结构的位置、功能、血供、神经或对比出题，也可以让我帮你定位结构、切换专题或演示关节运动。');
  if(/(图谱|软件|应用|项目|离线|网站|版本|安装包|可用次数|额度|反馈|助教|作者|怎么更新|怎么下载)/.test(q)){
    if(/安装|下载|版本|更新/.test(q))return answer('项目发布版 v'+TUTOR_VERSION+'。在作者公告中打开下载页，选择 Android、Windows x64 或 macOS Apple Silicon。v1.3.1 起可手动检查更新，下载后需自行安装。');
    if(/额度|次数|联系|邮箱|反馈/.test(q))return answer('AI 助教每日每设备 '+limit+' 次，全站最多 '+site+' 次，北京时间零点重置。直接查表与视图操作不扣次数。教学需求或勘误请联系 senki@dotmail.com。');
    if(/离线/.test(q))return answer('安装版支持离线浏览图谱，AI 助教需要联网。');
    if(/数据来源|资料来源|开源/.test(q))return answer('项目基于 BodyParts3D、Z-Anatomy 和 HRA 等资料，关联使用 FMA 5.1.0 及项目独立记录。来源和适用范围见关系卡片底部。');
  }
  if(/如何|怎么|怎样/.test(q)){
    if(/剖切|切面/.test(q))return answer('选中目标结构，再打开「剖切」，选择矢状、冠状或横断面，调整偏移量。');
    if(/检索|搜索/.test(q))return answer('在三语检索中输入中、英、拉丁名称或图谱编号，选择同侧结构查看详情。');
    if(/幽灵|透视/.test(q))return answer('先选中结构，再在解剖关联中选择可高亮类别。周围组织会半透明显示，点同一类别可取消关联。');
  }

  const action=/打开|切到|切换|演示|高亮|聚焦|定位|显示|展示|标出|调出|查看|看看/.test(q);
  const motion=TUTOR_MOTIONS.find(m=>q.includes(m.title)||q.includes(m.short)||q.includes(m.positive)&&q.includes(m.title[0]));
  if(motion)return answer(motion.title+'（图谱运动演示）\n'+motion.info,action?{type:'open_joint_motion',motionId:motion.id}:undefined);
  if(action&&/专题|预设|视图|切到|切换到/.test(q)){
    const key=Object.keys(presets).find(k=>q.includes(k));
    if(key)return answer('对应图谱预设：'+key+'。',{type:'open_preset',preset:presets[key]});
  }

  const cat=catalog(assets,url,sex);
  const chosen=selected?await cat.record(selected):undefined;
  const index=await cat.lookup();
  const clean=q.replace(/[，。？！、,.!?]/g,'');
  const target=(s:string)=>Object.hasOwn(index,s)?index[s]:[];
  const prefixes='请问 麻烦 请 帮我 给我 能否 能不能 讲解一下 讲讲 介绍一下 介绍 解释一下 解释 显示 高亮 打开 查看 聚焦 定位 展示 看看 比较 对比 复习 关于 一下 简述 说说 描述 分析 考考我 告诉我 哪些 什么是 如何 请教 我想了解 我想看看 了解下 考考 关闭'.split(' ');
  const suffixes='有哪些 有什么 有什么用 主要 由什么 由哪些 由哪条 是什么 是啥 怎么 如何 在哪里 在哪 位置 动脉血供 血供 供血 神经支配 支配神经 神经 静脉回流 淋巴引流 运动支配 感觉支配 自主神经 毗邻 附着 起止点 起点 止点 功能 作用 关系 临床意义 英文 拉丁文 解剖 出题 复习 总结 有何区别 的区别 对比 有什么区别 有什么不同 有什么关系 考点 知识点 讲解 学习要点 出一道题 出几道题 帮我出题 是什么肌肉 在哪儿 肌肉的作用 怎么记 的 和 与 吗 呢 由 支配 是 什么 哪些 哪条 及 情况 来自 来源 血管 高亮 一下 显示 全部关联 所有关联 复习题 自测 术语 编号 详细 简单 解释 介绍'.split(' ').sort((a,b)=>b.length-a.length);

  let subject=clean;
  for(let i=0;i<24&&!target(subject).length;i++){
    const prefix=prefixes.find(k=>subject.startsWith(k));
    if(prefix){subject=subject.slice(prefix.length);continue}
    const suffix=suffixes.find(k=>subject.endsWith(k));
    if(!suffix)break;
    subject=subject.slice(0,-suffix.length);
  }

  const implicit=['','当前','这里','这个','它','此处','这块肌肉','这块肌','该肌','该结构','这个结构','这个部位','当前选中的结构','当前选择','当前选中结构','当前结构','选中结构','选中的结构','该器官','这个器官','该肌肉','这条神经','这个结构的','这块肌肉的'].includes(subject);
  const directIds=implicit?(chosen?[chosen.id]:[]):target(subject);

  // Free, zero-quota fast path for unambiguous exact lookup / direct action / terminology query.
  const hasSynonym=Object.keys(synonyms).some(zh=>subject===zh);
  const synIds=hasSynonym?synonyms[subject].flatMap(a=>target(a)).filter((v,i,a)=>a.indexOf(v)===i):[];
  const resolvedIds=directIds.length?directIds:synIds;

  if(resolvedIds.length===1){
    const entry=await cat.record(resolvedIds[0]);
    if(entry){
      if(/英文|拉丁文|术语|编号/.test(q))return answer(entry.zh+' · '+entry.id+'\n'+entry.terms);
      const intent=q.replace(subject,'');
      const filters=intents.filter(([pattern])=>pattern.test(intent)).flatMap(([,ks])=>ks);
      if(/运动支配/.test(intent))filters.splice(0,filters.length,'motor','motorTo');
      if(/感觉支配/.test(intent))filters.splice(0,filters.length,'sensory','sensoryFrom');
      if(/自主神经/.test(intent))filters.splice(0,filters.length,'autonomic','autoTo');
      const kinds=new Set(filters);
      if(action&&/关闭.*关联/.test(q)&&chosen)return answer('关闭当前关联。',{type:'show_relations',mode:'none'});
      const isSimpleAction=action&&!kinds.size&&/聚焦|定位|打开|显示|展示|查看|看看/.test(q);
      if(isSimpleAction)return answer('已为你定位：'+entry.zh,{type:'focus_structure',id:entry.id});
      const isAllRel=action&&!kinds.size&&/全部关联|所有关联/.test(q)&&entry.id===selected&&entry.rows.some(r=>r.can);
      if(isAllRel)return answer('查看当前记录中的全部可用关联。',{type:'show_relations',mode:'all'});
      const rows=entry.rows.filter(r=>kinds.has(r.kind));
      const isPureLookup=kinds.size>0&&!/讲解|解释|总结|复习|考点|介绍|怎么记|分析|简述|讲讲|对比|区别|出题|考考|自测/.test(q);
      if(isPureLookup){
        if(!rows.length)return answer(missing);
        const facts=rows.slice(0,6).map(r=>entry.zh+' · '+r.text);
        const reply=facts.join('\n');
        if(action){
          const available=rows.filter(r=>r.can);
          if(!available.length)return answer(reply+'\n该项只有文字记录，无法单独高亮。');
          if(entry.id!==selected)return answer(reply+'\n已先为你定位该结构，可再选择关系类别。',{type:'focus_structure',id:entry.id});
          if(available.length===1)return answer(reply,{type:'show_relations',mode:available[0].kind});
          return answer(reply+'\n请在详情中选择具体关联类别。');
        }
        return answer(reply);
      }
    }
  }

  // Balanced LLM path: let qwen-plus read the actual question + verified catalog candidates.
  const terms=searchTerms(q,subject||clean);
  const candidates=await findCandidates(cat,index,terms,6);
  const fallback=candidates.length
    ? '图谱中找到以下相关结构：\n'+candidates.slice(0,5).map(c=>'- '+c.zh+(c.terms?'（'+c.terms.split(' · ')[0]+'）':'')).join('\n')+'\n点击三语检索可精确定位。'
    : '当前图谱暂无精确匹配，可尝试英文/拉丁名或在三语检索中搜索。';
  return {
    reply:fallback,
    actions:[],
    chat:{
      question:message.trim().slice(0,400),
      sex,
      selected:chosen?brief(chosen):undefined,
      candidates:candidates.map(brief),
      wantAction:action,
    },
  };
}
