import {lesson, refusal, type ChatPlan, type Lesson} from './lesson';
declare const TUTOR_PROMPT:string;
export interface Env {
  ASSETS:Fetcher;
  GUARD:D1Database;
  QUOTA_KV:KVNamespace;
  TURNSTILE_SECRET:string;
  BAILIAN_API_KEY?:string;
  SDU_API_KEY?:string;
  SDU_API_BASE?:string;
  SDU_MODEL?:string;
  STEPFUN_API_KEY?:string;
  STEPFUN_MODEL?:string;
  AI_MODEL?:string;
  ALLOWED_ORIGINS:string;
  USER_DAILY_LIMIT:string;
  SITE_DAILY_LIMIT:string;
  AI_DISABLED?:string;
  DAILY_TOKEN_LIMIT?:string;
  DAILY_FEN_LIMIT?:string;
  MAX_FEN_PER_CALL?:string;
}
const path='/api/ai-tutor';
const main='https://anatomy-3d-pro.pages.dev';
const domestic='https://anatomy.cfopkit.com';
const apiCustom='https://api.anatomy.cfopkit.com';
const apiOrigins=new Set([apiCustom,main]);
const apps=new Set([domestic,apiCustom,main,'https://senki-zip.github.io']);
const idPattern=/^[A-Za-z0-9_-]{12,64}$/;
const encoder=new TextEncoder();
const bound=(v:string|undefined,def:number)=>v===undefined?def:/^\d{1,8}$/.test(v)?Math.min(Number(v),def):0;
const digest=async(s:string)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',encoder.encode(s))),v=>v.toString(16).padStart(2,'0')).join('');
const valid=(v:unknown,fields:string[]):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).every(k=>fields.includes(k));
class Block extends Error {constructor(public status:number,msg:string){super(msg)}}
async function readJson(r:Request|Response,max:number){
  if(Number(r.headers.get('content-length'))>max)throw new Block(413,'内容过长。');
  const reader=r.body?.getReader();
  if(!reader)throw new Block(400,'缺少内容。');
  let bytes=0;const buf=new Uint8Array(max);
  while(true){
    const {done,value}=await reader.read();if(done)break;
    if(bytes+value.length>max){void reader.cancel();throw new Block(413,'内容过长。')}
    buf.set(value,bytes);bytes+=value.length;
  }
  try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(buf.subarray(0,bytes)))}
  catch{throw new Block(400,'数据格式无效。')}
}

type ProviderSpec={name:string;url:string;key:string;body:(system:string,content:string)=>Record<string,unknown>;timeoutMs:number};

function getProviders(env:Env):ProviderSpec[]{
  const list:ProviderSpec[]=[];
  if(env.SDU_API_KEY){
    const sduUrl=(env.SDU_API_BASE||'https://xplt.sdu.edu.cn:4000').replace(/\/+$/,'')+'/v1/chat/completions';
    const sduModel=env.SDU_MODEL||'SDU-AI/DeepSeek-V4-Flash';
    list.push({
      name:'sdu',url:sduUrl,key:env.SDU_API_KEY,timeoutMs:15000,
      body:(system,content)=>({
        model:sduModel,temperature:0.2,max_tokens:500,
        chat_template_kwargs:{enable_thinking:false},
        response_format:{type:'json_object'},
        messages:[{role:'system',content:system},{role:'user',content}],
      }),
    });
  }
  if(env.STEPFUN_API_KEY){
    const stepModel=env.STEPFUN_MODEL||'step-2-mini';
    list.push({
      name:'stepfun',url:'https://api.stepfun.com/v1/chat/completions',key:env.STEPFUN_API_KEY,timeoutMs:15000,
      body:(system,content)=>({
        model:stepModel,temperature:0.2,max_tokens:500,
        response_format:{type:'json_object'},
        messages:[{role:'system',content:system},{role:'user',content}],
      }),
    });
  }
  if(env.BAILIAN_API_KEY){
    const qwenModel=env.AI_MODEL||'qwen-plus';
    list.push({
      name:'bailian',url:'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions',key:env.BAILIAN_API_KEY,timeoutMs:18000,
      body:(system,content)=>({
        model:qwenModel,temperature:0.2,max_tokens:450,enable_thinking:false,
        response_format:{type:'json_object'},
        messages:[{role:'system',content:system},{role:'user',content}],
      }),
    });
  }
  return list;
}

async function askModel(plan:ChatPlan,env:Env):Promise<{reply:string;focusId:string|null}>{
  const allowedIds=new Set<string>();
  if(plan.selected)allowedIds.add(plan.selected.id);
  for(const c of plan.candidates)allowedIds.add(c.id);
  const payload={
    sex:plan.sex,
    want_action:plan.wantAction,
    selected:plan.selected||null,
    candidates:plan.candidates,
    question:plan.question,
  };
  const system=TUTOR_PROMPT;
  const content=JSON.stringify(payload);
  if(encoder.encode(system+content).length>14000)throw Error('input budget');
  const providers=getProviders(env);
  if(!providers.length)throw Error('no provider');
  let lastErr:unknown=Error('model unavailable');
  for(const p of providers){
    try{
      const r=await fetch(p.url,{
        method:'POST',redirect:'manual',signal:AbortSignal.timeout(p.timeoutMs),
        headers:{Authorization:'Bearer '+p.key,'Content-Type':'application/json'},
        body:JSON.stringify(p.body(system,content)),
      });
      if(!r.ok)throw Error(p.name+' http '+r.status);
      const msg=(await readJson(r,65536))?.choices?.[0]?.message;
      if(msg?.tool_calls||msg?.function_call||typeof msg?.content!=='string')throw Error(p.name+' invalid reply');
      let raw=msg.content.trim();
      if(raw.startsWith('```'))raw=raw.replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,'').trim();
      const result=JSON.parse(raw);
      if(typeof result?.in_scope!=='boolean'||typeof result?.reply!=='string'||!result.reply.trim())throw Error(p.name+' invalid json');
      if(!result.in_scope)return {reply:refusal,focusId:null};
      const focusId=plan.wantAction&&typeof result.focus_id==='string'&&allowedIds.has(result.focus_id.trim())
        ? result.focus_id.trim()
        : null;
      return {reply:result.reply.trim().slice(0,1200),focusId};
    }catch(e){
      lastErr=e;
      console.log(JSON.stringify({event:'provider_failed',provider:p.name}));
    }
  }
  throw lastErr;
}

export default {
  async fetch(req:Request,env:Env):Promise<Response>{
    const url=new URL(req.url);
    if(!url.pathname.startsWith('/api/'))return env.ASSETS.fetch(req);
    const origin=req.headers.get('Origin')||'';
    const allowed=apps.has(origin)&&env.ALLOWED_ORIGINS?.split(',').map(v=>v.trim()).includes(origin);
    const headers:Record<string,string>={'Cache-Control':'no-store','Vary':'Origin','X-Content-Type-Options':'nosniff'};
    if(allowed)headers['Access-Control-Allow-Origin']=origin;
    const send=(data:unknown,status=200)=>Response.json(data,{status,headers});
    const error=(status:number,message:string)=>send({error:message},status);
    try{
      if(!apiOrigins.has(url.origin)||![path,path+'/session',path+'/quota'].includes(url.pathname)||url.search)return error(404,'接口不可用。');
      if(req.method==='OPTIONS'&&allowed)return new Response(null,{status:204,headers:{...headers,'Access-Control-Allow-Headers':'Content-Type, Authorization','Access-Control-Allow-Methods':'POST, GET, OPTIONS'}});
      const quotaOnly=url.pathname===path+'/quota';
      if((!allowed&&!(quotaOnly&&!origin))||!req.headers.get('CF-Connecting-IP'))return error(403,'请从官方站点打开助教。');
      if(req.method!==(quotaOnly?'GET':'POST'))return error(405,'不支持该请求。');
      if(!env.GUARD||!env.TURNSTILE_SECRET)return error(503,'验证服务暂不可用。');
      const db=env.GUARD;
      const now=Date.now(),day=new Date(now+28800000).toISOString().slice(0,10);
      const resetAt=new Date(Date.parse(day+'T00:00:00Z')+57600000).toISOString();
      const ipRaw=req.headers.get('CF-Connecting-IP')!;
      const hash=(s:string)=>digest(env.TURNSTILE_SECRET+'|'+day+'|'+s);
      const ip=await hash('ip:'+ipRaw);
      const limit=bound(env.USER_DAILY_LIMIT,10);
      const siteLimit=Math.min(bound(env.SITE_DAILY_LIMIT,200),Math.floor(bound(env.DAILY_TOKEN_LIMIT,1600000)/8000),
        Math.floor(bound(env.DAILY_FEN_LIMIT,1000)/Math.max(1,bound(env.MAX_FEN_PER_CALL,5))));
      const session=url.pathname===path+'/session';
      let body:unknown={};
      if(!quotaOnly){
        if(req.headers.get('content-type')?.split(';')[0].trim().toLowerCase()!=='application/json'||req.headers.has('content-encoding'))return error(415,'仅接受 JSON。');
        body=await readJson(req,4096);
      }
      if(!valid(body,session?['deviceId','proof']:['message','sex','selectedId','requestId','version']))return error(400,'不支持的请求字段。');
      const auth=req.headers.get('Authorization')||'';
      let token='',device='',legacy='';
      if(session){
        if(typeof body.deviceId!=='string'||!idPattern.test(body.deviceId)||typeof body.proof!=='string'||!body.proof||body.proof.length>2048)return error(400,'验证参数无效。');
        const proof=body.proof;
        const result=await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify',{
          method:'POST',redirect:'manual',signal:AbortSignal.timeout(6000),body:new URLSearchParams({secret:env.TURNSTILE_SECRET,response:proof,remoteip:ipRaw})
        });
        const check=result.ok?await readJson(result,8192):null;
        if(!check?.success||check.hostname!==new URL(origin).hostname||check.action!=='atlas_tutor')return error(403,'人机验证未通过，请重试。');
        token=crypto.randomUUID();
        device=await hash('device:'+body.deviceId);
        legacy=(await digest(ipRaw+'|'+body.deviceId)).slice(0,32);
        const stored=await db.prepare(`INSERT INTO tutor_sessions(token,ip,device,origin,created,expires,legacy)
          SELECT ?,?,?,?,?,?,? WHERE (SELECT COUNT(*) FROM tutor_sessions WHERE ip=? AND created>?) < 20`)
          .bind(await digest(token),ip,device,origin,now,now+1200000,legacy,ip,now-60000).run();
        if(!stored.meta.changes)return error(429,'验证频繁，请稍后再试。');
        await db.batch([db.prepare('DELETE FROM tutor_sessions WHERE expires<=?').bind(now),
          db.prepare('DELETE FROM tutor_requests WHERE stamp<?').bind(now-172800000)]);
      }else{
        if(!/^Bearer [a-f0-9-]{36}$/.test(auth))return error(401,'请先完成人机验证。');
        const row=await db.prepare('SELECT device, legacy FROM tutor_sessions WHERE token=? AND ip=? AND origin=? AND expires>?')
          .bind(await digest(auth.slice(7)),ip,origin||url.origin,now).first<{device:string;legacy:string}>();
        if(!row)return error(401,'验证已过期，请重新验证。');
        device=row.device;legacy=row.legacy;
      }
      const [prevUser,prevSite]=await Promise.all([env.QUOTA_KV.get('u:'+day+':'+legacy),env.QUOTA_KV.get('s:'+day)]);
      const usersLeft=limit-Number(prevUser??0),siteLeft=siteLimit-Number(prevSite??0);
      if(!Number.isFinite(usersLeft+siteLeft))throw Error('bad quota');
      const quota=async()=>{
        const totals=await db.prepare('SELECT coalesce(sum(CASE WHEN device=? THEN paid ELSE 0 END),0) AS used,coalesce(sum(budget),0) AS spent FROM tutor_requests WHERE day=?')
          .bind(device,day).first<{used:number;spent:number}>();
        if(!totals)throw Error('quota unavailable');
        return {remaining:Math.max(0,usersLeft-totals.used),siteRemaining:Math.max(0,siteLeft-totals.spent),limit,siteLimit,resetAt};
      };
      if(session)return send({token,expires:Math.min(now+1200000,Date.parse(resetAt)),quota:await quota()});
      if(quotaOnly)return send(await quota());
      const {message,sex,selectedId='',requestId,version}=body;
      if(typeof message!=='string'||!message.trim()||message.length>600||typeof requestId!=='string'||!idPattern.test(requestId)||
         typeof selectedId!=='string'||selectedId.length>180||(sex!=='male'&&sex!=='female'))return error(400,'问题或图谱参数不正确。');
      if(version!=='atlas-tutor-v1')return error(409,'图谱已更新，请刷新页面。');
      const id=await digest(device+'|'+requestId);
      const inserted=await db.prepare(`INSERT OR IGNORE INTO tutor_requests(id,stamp,day,ip,device)
        SELECT ?,?,?,?,? WHERE (SELECT count(*) FROM tutor_requests WHERE device=? AND stamp>?)<3
        AND (SELECT count(*) FROM tutor_requests WHERE ip=? AND stamp>?)<20`)
        .bind(id,now,day,ip,device,device,now-60000,ip,now-60000).run();
      if(!inserted.meta.changes)return error(429,'请求重复或过于频繁，请稍后重试。');
      const choice=await lesson(env.ASSETS,req.url,sex,selectedId,message.trim(),limit,siteLimit);
      const direct=async(reply:string,actions=choice.actions)=>send({reply,actions,quota:await quota()});
      if(!choice.chat)return direct(choice.reply);
      if(env.AI_DISABLED==='1'||!getProviders(env).length)return direct('AI 助教暂不可用。\n'+choice.reply);
      // One statement on D1 primary serializes admission and global/device reservations.
      const charge=await db.prepare(`UPDATE tutor_requests SET paid=1,busy=1,budget=1
        WHERE id=? AND budget=0
        AND (SELECT count(*) FROM tutor_requests WHERE device=? AND day=? AND paid=1)<?
        AND (SELECT count(*) FROM tutor_requests WHERE day=? AND budget=1)<?
        AND (SELECT count(*) FROM tutor_requests WHERE day=? AND ip=? AND budget=1)<40
        AND NOT EXISTS (SELECT 1 FROM tutor_requests WHERE device=? AND busy=1 AND stamp>?)`)
        .bind(id,device,day,usersLeft,day,siteLeft,day,ip,device,now-30000).run();
      if(!charge.meta.changes)return direct('AI 额度已满或仍有请求处理中。\n'+choice.reply);
      let modelOut:{reply:string;focusId:string|null};
      try{modelOut=await askModel(choice.chat,env)}
      catch{
        // Return the user credit; keep a conservative global cost reservation.
        await db.prepare('UPDATE tutor_requests SET paid=0,busy=0 WHERE id=?').bind(id).run();
        return direct('AI 暂不可用，未扣个人次数。\n'+choice.reply);
      }
      await db.prepare('UPDATE tutor_requests SET busy=0 WHERE id=?').bind(id).run();
      return direct(modelOut.reply,modelOut.focusId?[{type:'focus_structure',id:modelOut.focusId}]:[]);
    }catch(e){
      if(e instanceof Block&&e.status<500)return error(e.status,e.message);
      console.log(JSON.stringify({event:'tutor_unavailable'}));
      return error(503,'助教服务暂不可用，请稍后重试。');
    }
  }
};
