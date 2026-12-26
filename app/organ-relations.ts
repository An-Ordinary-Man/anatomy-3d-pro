import type {Atlas} from './anatomy';
import type {LandmarksDataset} from './landmarks';
import female from './relations/female.json' with {type:'json'};
import pairs from './relations/pairs.json' with {type:'json'};
import clinical from './relations/curated.json' with {type:'json'};
import conceptClinical from './relations/concepts.json' with {type:'json'};
import ontology from './relations/fma.json' with {type:'json'};

export const labels = {
  artery:'动脉血供', motor:'运动支配', sensory:'感觉传入', autonomic:'自主神经', nerve:'神经支配',
  vein:'静脉回流', portal:'门静脉供血', lymph:'淋巴引流', attachment:'附着骨', origin:'起点', insertion:'止点',
  segment:'节段支配', neighbor:'毗邻', joint:'关节连接', attaches:'连接结构', branch:'分支', parent:'分支来源',
  tributary:'属支', drains:'汇入', continuous:'连续结构', contains:'组成部分', container:'所属结构',
  supplyTo:'动脉供应范围', motorTo:'运动支配对象', sensoryFrom:'感觉来源', autoTo:'自主神经关联对象',
  nerveTo:'神经分布对象', veinFrom:'回流来源', lymphFrom:'淋巴来源', attachmentOf:'附着肌', portalTo:'门静脉供应范围',counterpart:'对侧对应结构',
} as const;
export type Kind = keyof typeof labels;
export type Mode = Kind | 'none' | 'all';
export type Section = {kind:Kind; ids:string[]; names:string[]; notes:string[]; refs:string[]};
type Edge = {to:string[]; note:string; ref:string};
type RecordByType = Partial<Record<Kind,Edge>> & {region?:string};
const pairIds=new Set<string>(pairs);
const records:Record<string,RecordByType> = clinical;
const conceptRecords:Record<string,RecordByType> = conceptClinical;
const fma:Record<string,Record<string,Record<string,string>>> = ontology;
const kinds:Record<string,Kind>={
  arterial_supply:'artery', nerve_supply:'nerve', sensory_nerve_supply:'sensory', venous_drainage:'vein',
  lymphatic_drainage:'lymph', has_origin:'origin', has_insertion:'insertion', branch:'branch', branch_of:'parent',
  tributary:'tributary', tributary_of:'drains', drains_into:'drains', articulates_with:'joint', attaches_to:'attaches',
  continuous_with:'continuous', regional_part:'contains', constitutional_part:'contains', regional_part_of:'container',
  constitutional_part_of:'container', contained_in:'container', bounded_by:'neighbor', segmental_supply:'segment',
  primary_segmental_supply:'segment', secondary_segmental_supply:'segment',
};
const inverse:Partial<Record<Kind,Kind>>={
  artery:'supplyTo', motor:'motorTo', sensory:'sensoryFrom', autonomic:'autoTo', nerve:'nerveTo',
  vein:'veinFrom', lymph:'lymphFrom', attachment:'attachmentOf', portal:'portalTo',
};
const systems:Partial<Record<Kind,string>>={
  artery:'arterial',nerve:'nervous',sensory:'nervous',motor:'nervous',autonomic:'nervous',
  portal:'venous',vein:'venous',lymph:'lymphatic',attachment:'skeletal',
};
export function channel(k:Kind) {
  if(k==='artery') return 'arteries';
  if(systems[k]==='nervous') return 'nerves';
  return 'context';
}

// Indexed once per loaded model. Names are display labels only. Never traverse
// ancestors or expand concept.elements to guess a supply relationship.
export function relationGraph(atlas:Atlas, supplemental:LandmarksDataset|null) {
  const mesh=new Map<string,{name:string;system?:string;concept?:string}>();
  const exact=new Map<string,string[]>();
  for(const p of atlas.parts){
    mesh.set(p.id,{name:p.name,system:p.system,concept:p.conceptId});
    if(!exact.has(p.conceptId)) exact.set(p.conceptId,[]);
    exact.get(p.conceptId)!.push(p.id);
  }
  for(const p of supplemental?.supplements??[]) mesh.set(p.id,{name:p.zh,system:p.system});
  const groups=new Map(atlas.concepts.map(c=>[c.id,c.elements]));
  const rows=new Map<string,Map<Kind,Section>>();
  const add=(id:string,kind:Kind,ids:string[],note:string,ref:string)=>{
    const targets=ids.filter(t=>t!==id && mesh.has(t) && (!systems[kind] || mesh.get(t)?.system===systems[kind]));
    if(!targets.length && !note) return;
    if(!rows.has(id))rows.set(id,new Map());
    const row=rows.get(id)!;
    if(!row.has(kind)) row.set(kind,{kind,ids:[],names:[],notes:[],refs:[]});
    const s=row.get(kind)!;
    for(const t of targets) if(!s.ids.includes(t)) s.ids.push(t);
    if(note && !s.notes.includes(note)) s.notes.push(note);
    if(!s.refs.includes(ref)) s.refs.push(ref);
  };
  function addOntology(id:string,cid:string,entry?:RecordByType) {
    for(const [prop,linked] of Object.entries(fma[cid]??{})){
      const kind=kinds[prop];
      if(!kind || entry?.[kind] || (kind==='nerve' && (entry?.motor||entry?.sensory||entry?.autonomic))) continue;
      for(const [dst,name] of Object.entries(linked)){
        let ids=exact.get(dst)??[];
        if(!ids.length && !mesh.has(id) && kind!=='contains' && kind!=='container'){
          const cEls=groups.get(dst);
          if(cEls && cEls.length>0 && cEls.length<=24 && (!systems[kind] || cEls.every(t=>mesh.get(t)?.system===systems[kind]))){
            ids=cEls;
          }
        }
        if(ids.length && systems[kind] && ids.some(t=>mesh.get(t)?.system!==systems[kind]))continue;
        add(id,kind,ids,ids.length?'':name+' · '+dst,'FMA');
      }
    }
  }
  for(const [id,p] of mesh){
    const entry=atlas.sex==='female' ? (female as Record<string,RecordByType>)[id] ?? records[id] : records[id];
    if(entry) for(const kind of Object.keys(labels) as Kind[]){
      const e=entry[kind];
      if(e) add(id,kind,e.to,e.note,e.ref);
    }
    if(p.concept) addOntology(id,p.concept,entry);
  }
  // Inverses are always typed, never included in the nerve or artery columns.
  for(const id of mesh.keys()) for(const row of rows.get(id)?.values()??[]){
    const k=inverse[row.kind];
    if(k) for(const t of row.ids) for(const ref of row.refs) add(t,k,[id],'',ref);
  }
  for(const c of atlas.concepts){
    const entry=conceptRecords[c.id];
    if(entry) for(const kind of Object.keys(labels) as Kind[]){
      const e=entry[kind];
      if(e) add(c.id,kind,e.to,e.note,e.ref);
    }
    addOntology(c.id,c.id,entry);
  }
  // Large collections (e.g. the whole heart) must not inherit supply or
  // reverse links from unrelated member meshes. Use their own FMA record.
  function select(ids:string[],cid?:string){
    const compound=!!cid && ids.length>1 && (groups.get(cid)?.length===ids.length) &&
      ids.some(id=>mesh.get(id)?.concept!==cid) && !pairIds.has(cid);
    const source=new Set(ids);
    const result:Section[]=[];
    for(const kind of Object.keys(labels) as Kind[]){
      const sections=(compound?[cid!]:ids).map(id=>rows.get(id)?.get(kind)).filter((x):x is Section=>!!x);
      if(!sections.length)continue;
      const targets=[...new Set(sections.flatMap(s=>s.ids))].filter(t=>!source.has(t)).sort();
      const notes=[...new Set(sections.flatMap(s=>s.notes))].sort();
      if(!targets.length&&!notes.length)continue;
      const names=[...new Set(targets.map(t=>mesh.get(t)!.name))];
      result.push({kind,ids:targets,names,notes,refs:[...new Set(sections.flatMap(s=>s.refs))].sort()});
    }
    return result;
  }
  return {select,mesh,region:(id:string)=>records[id]?.region};
}

export function highlight(sections:Section[],mode:Mode) {
  const buckets={context:new Set<string>(),arteries:new Set<string>(),nerves:new Set<string>()};
  for(const s of sections) if(mode===s.kind || mode==='all') for(const id of s.ids) buckets[channel(s.kind)].add(id);
  return {relatedContext:[...buckets.context],relatedArteries:[...buckets.arteries],relatedNerves:[...buckets.nerves]};
}
