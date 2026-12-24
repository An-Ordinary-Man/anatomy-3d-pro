// Node 22.13+ with --experimental-strip-types. Run after the Vite build.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {relationGraph,labels} from '../../app/organ-relations.ts';
import {JOINT_MOTIONS} from '../../app/joint-motion.ts';
import {bucket,normalize,revision} from './src/catalog.ts';
const root=dirname(fileURLToPath(import.meta.url));
const out=resolve(process.argv[2]||'dist');
const folder=resolve(out,revision);
mkdirSync(folder,{recursive:true});
const read=file=>JSON.parse(readFileSync(resolve(out,file),'utf8'));
const put=(name,data)=>writeFileSync(resolve(folder,name+'.json'),JSON.stringify(data));
for(const sex of ['male','female']){
  const load=n=>read('models/'+n+(sex==='male'?'':'-female')+'.json');
  const atlas=load('atlas'),lm=load('landmarks'),kb=load('medical-kb');
  const g=relationGraph(atlas,lm);
  const lookup=Object.create(null),shards=Array.from({length:8},()=>Object.create(null));
  function add(id,zh,meta,rows,details=[],aliases=[]){
    const item={id,zh,terms:[meta.en,meta.la,meta.ta2].filter(Boolean).join(' · '),details:details.filter(Boolean),
      rows:rows.map(r=>({kind:r.kind,can:r.ids.length>0,text:labels[r.kind]+'：'+[...r.notes,r.names.slice(0,12).join('、')+(r.names.length>12?'等':'')].filter(Boolean).join('；')+(r.ids.length?'':'（仅文字）')+'〔'+r.refs.join('/')+'〕'}))};
    const shard=shards[bucket(id)];
    if(shard[id])throw Error('duplicate '+id);
    shard[id]=item;
    for(const key of [id,zh,meta.en,meta.la,meta.ta2,...aliases]){
      if(!key)continue;
      const n=normalize(key);
      if(!n)continue;
      const ids=lookup[n]??=[];
      if(!ids.includes(id))ids.push(id);
    }
  }
  const clinical=m=>m?.med?[m.med.origin,m.med.insertion,m.med.action,m.med.landmarks]:[];
  for(const c of atlas.concepts){
    const m=kb.concepts[c.id]||{};
    add(c.id,m.zh||c.name,m,g.select(c.elements,c.id),clinical(m),[c.name]);
  }
  for(const p of atlas.parts){
    const m=kb.concepts[p.conceptId]||{},x=kb.parts[p.id]||{};
    const name=x.zh||m.zh||p.name;
    const prev=lookup[normalize(name)]||[];
    add(p.id,name,{...m,...x},g.select([p.id]),clinical(m));
    // A concept and its own single mesh are alternate entry points, not two alternatives.
    if(prev.includes(p.conceptId))for(const key of [name,x.en,m.la,m.ta2]){
      if(!key)continue;
      const ids=lookup[normalize(key)];
      if(ids?.includes(p.conceptId))lookup[normalize(key)]=ids.filter(id=>id!==p.id);
    }
  }
  for(const sp of lm.supplements)add(sp.id,sp.zh,sp,g.select([sp.id]),[sp.description]);
  for(const l of lm.landmarks)add(l.id,l.zh,l,[],[l.med?.location,l.med?.boundaries,l.med?.relations],l.aliases);
  put(sex,lookup);
  shards.forEach((shard,i)=>put(sex+'-'+i,shard));
  console.log(sex,shards.reduce((n,s)=>n+Object.keys(s).length,0),'records');
}
const motions=JOINT_MOTIONS.map(m=>({id:m.id,title:m.title,short:m.shortTitle,positive:m.positiveLabel,
  info:m.positiveLabel+' · '+['agonist','antagonist'].map((r,i)=>(i?'拮抗肌':'原动肌')+'：'+m.muscles.filter(a=>a.role===r).map(a=>a.name).join('、')).join('；')}));
const prompt=readFileSync(resolve(root,'AGENT.md'),'utf8').trim();
if(!prompt||!read('announcements.json').release)throw Error('Missing tutor configuration');
const {build}=createRequire(import.meta.url)('esbuild');
await build({entryPoints:[resolve(root,'src/index.ts')],outfile:resolve(out,'_worker.js'),bundle:true,platform:'browser',format:'esm',target:'es2022',minify:true,
define:{TUTOR_PROMPT:JSON.stringify(prompt),TUTOR_MOTIONS:JSON.stringify(motions),TUTOR_VERSION:JSON.stringify(read('announcements.json').release)}});
writeFileSync(resolve(out,'_routes.json'),JSON.stringify({version:1,include:['/api/*'],exclude:[]}));
