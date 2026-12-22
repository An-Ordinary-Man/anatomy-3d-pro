import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {relationGraph,highlight,labels} from '../app/organ-relations.ts';
const read=p=>JSON.parse(readFileSync(new URL('../'+p,import.meta.url)));
const curated=read('app/relations/curated.json'),female=read('app/relations/female.json');
const domain={artery:'arterial',motor:'nervous',nerve:'nervous',sensory:'nervous',autonomic:'nervous',vein:'venous',portal:'venous',attachment:'skeletal',lymph:'lymphatic'};
const union=new Set();
for(const suffix of ['','-female']){
  const load=name=>read('public/models/'+name+suffix+'.json');
  const a=load('atlas'),lm=load('landmarks'),g=relationGraph(a,lm), {mesh,select}=g;
  const mutate=p=>({...p,name:'眼球 心室',zh:'左斜肌',en:'ventricle',bounds:[[0,0,0],[0,0,0]]});
  const other=relationGraph({...a,parts:a.parts.map(mutate).reverse(),concepts:a.concepts.slice().reverse()}, {...lm,supplements:lm.supplements.map(mutate).reverse()});
  const shape=rows=>rows.map(({names,...rest})=>rest);
  const get=(id,kind)=>select([id]).find(r=>r.kind===kind)?.ids??[];
  let count=0,interactive=0,summary=0,muscles=0,both=0,concepts=0,landmarks=0;
  assert.equal(mesh.size,a.parts.length+lm.supplements.length);
  for(const [id,p] of mesh){
    union.add(id);
    const raw=(suffix&&female[id])||curated[id]||{};
    for(const [k,e] of Object.entries(raw)){
      if(k==='region')continue;
      assert(k in labels && e.ref && (e.to.length||e.note),id+' '+k);
      for(const t of e.to)assert(get(id,k).includes(t),[id,k,t].join(' '));
    }
    const rows=select([id]);
    assert.deepEqual(shape(rows),shape(other.select([id])),id);
    assert(rows.length,id);
    count++;
    if(rows.some(r=>r.ids.length))interactive++;
    if(p.system==='muscular'){
      muscles++;
      assert(rows.some(r=>r.kind==='artery'),id);
      assert(rows.some(r=>r.kind==='motor'||r.kind==='autonomic'),id);
      if(rows.some(r=>r.kind==='artery'&&r.ids.length)&&rows.some(r=>['motor','autonomic'].includes(r.kind)&&r.ids.length))both++;
    }
    for(const row of rows){
      if(!row.ids.length)summary++;
      for(const t of row.ids){
        assert(mesh.has(t)&&id!==t);
        if(domain[row.kind]){
          assert.equal(mesh.get(t).system,domain[row.kind]);
          if('左右'.includes(p.name[0])&&'左右'.includes(mesh.get(t).name[0]))assert.equal(p.name[0],mesh.get(t).name[0],id+' '+t);
        }
      }
    }
  }
  for(const c of a.concepts){
    const rows=select(c.elements,c.id);
    if(rows.length)concepts++;
    assert.deepEqual(shape(rows),shape(other.select(c.elements.slice().reverse(),c.id)),c.id);
    for(const r of rows)for(const t of r.ids)assert(!c.elements.includes(t)&&mesh.has(t));
  }
  for(const l of lm.landmarks)for(const t of l.neighbors||[]){assert(mesh.has(t),l.id+' '+t);landmarks++}
  assert.deepEqual(get('FJ1322','motor'),['FJ1330']);
  assert.deepEqual(get('FJ1294','motor'),['FJ1293']);
  assert.deepEqual(get('FJ1433M','motor'),['SUP_Femoral_nerve_l']);
  assert.deepEqual(get('FJ3145','artery'),['FJ2046']);
  assert.deepEqual(get('FJ1452','artery'),['FJ1936','FJ1967','FJ3604']);
  assert.deepEqual(highlight(select(['FJ1452M']),'all').relatedNerves,[]);
  assert.deepEqual(get('SUP_Internal_abdominal_oblique_muscle_l','motor').length,2);
  assert(!get('FJ1730','artery').length);
  assert(get('SUP_Femoral_nerve_l','motorTo').includes('FJ1433M'));
  assert(!highlight(select(['SUP_Thyroid_gland']),'all').relatedNerves.includes('SUP_Recurrent_laryngeal_nerve_l'));
  assert.equal(select(['NOT_A_MESH']).length,0);
  console.log({model:a.sex,count,interactive,summary,muscles,both,concepts,totalConcepts:a.concepts.length,landmarks});
}
for(const id of Object.keys({...curated,...female}))assert(union.has(id),id);
