import type {JointMotionId} from '../joint-motion';
import type {Mode} from '../organ-relations';
import type {Sex} from '../anatomy';

export type AiPresetId =
  | 'full'
  | 'skeleton'
  | 'muscular'
  | 'fascia'
  | 'neurovasc'
  | 'viscera'
  | 'ent'
  | 'eye';

export type AiAction =
  | {type: 'focus_structure'; id: string; label?: string}
  | {type: 'show_relations'; mode: Mode}
  | {type: 'open_joint_motion'; motionId: JointMotionId}
  | {type: 'open_preset'; preset: AiPresetId};

export interface AiQuota {
  remaining: number;
  limit: number;
  siteRemaining: number;
  siteLimit: number;
  resetAt: string;
}

export interface AiContext {
  sex: Sex;
  selectedId?: string;
  selectedName?: string;
  selectedTa2?: string;
}

export interface AiChatResponse {
  reply: string;
  actions: AiAction[];
  quota: AiQuota;
}

const DEVICE_ID_KEY = 'anatomy_pro_device_id';
const API_HOME = 'https://api.anatomy.cfopkit.com';
const LEGACY_HOME = 'https://anatomy-3d-pro.pages.dev';
const endpoint = location.origin === API_HOME || location.origin === LEGACY_HOME ? '/api/ai-tutor' : API_HOME + '/api/ai-tutor';
export const CONTACT_EMAIL = 'senki@dotmail.com';

export function getDeviceId(): string {
  try {
    const existing = localStorage.getItem(DEVICE_ID_KEY);
    if (existing && /^[a-zA-Z0-9_-]{12,64}$/.test(existing)) return existing;
    const generated =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID().replace(/-/g, '')
        : `${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 14)}`;
    localStorage.setItem(DEVICE_ID_KEY, generated);
    return generated;
  } catch {
    return 'anonymous_session';
  }
}

export class AiTutorError extends Error {
  status: number;
  quota?: AiQuota;
  constructor(message: string, status: number, quota?: AiQuota) {
    super(message);
    this.status = status;
    this.quota = quota;
  }
}

export interface Session {token:string;expires:number;quota:AiQuota}
type Turnstile={render:(el:HTMLElement,opts:Record<string,unknown>)=>string;remove:(id:string)=>void};
declare global { interface Window { turnstile?:Turnstile } }
const supported=['https://anatomy.cfopkit.com','https://api.anatomy.cfopkit.com','https://anatomy-3d-pro.pages.dev','https://senki-zip.github.io'];
export function challenge(host:HTMLElement,success:(token:string)=>void,fail:(note:string)=>void){
  if(!supported.includes(location.origin)){
    fail('助教仅在官方在线图谱开放。离线版请访问主站。');
    return ()=>{};
  }
  let stopped=false,id:string|undefined;
  const bad=()=>fail('暂时无法验证，请检查网络或稍后重试。');
  const timer=setTimeout(bad,45000);
  const render=()=>{
    if(stopped||!window.turnstile)return;
    try{
      id=window.turnstile.render(host,{
        sitekey:'0x4AAAAAAG_PV2_DQbU5ZYJa',action:'atlas_tutor',size:'flexible',theme:'light',
        callback:(proof:string)=>{clearTimeout(timer);if(!stopped)success(proof)},
        'error-callback':bad,'expired-callback':bad,'timeout-callback':bad
      });
    }catch{bad()}
  };
  let script=document.getElementById('atlas-turnstile') as HTMLScriptElement|null;
  if(window.turnstile)render();
  else{
    if(!script){
      script=document.createElement('script');
      script.src='https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      script.id='atlas-turnstile';script.async=true;
      script.onerror=()=>{script?.remove();bad()};
      document.head.appendChild(script);
    }
    script.addEventListener('load',render,{once:true});
  }
  return ()=>{stopped=true;clearTimeout(timer);script?.removeEventListener('load',render);if(id)window.turnstile?.remove(id)};
}

async function post<T>(suffix:string,body:object,token?:string,signal?:AbortSignal):Promise<T>{
  const ac=new AbortController();
  const cancel=()=>ac.abort();
  const timer=setTimeout(cancel,25000);
  signal?.addEventListener('abort',cancel);
  try{
    const res=await fetch(endpoint+suffix,{
      method:'POST',credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'origin',
      headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},
      body:JSON.stringify(body),signal:ac.signal
    });
    const data=await res.json() as {error?:string;quota?:AiQuota};
    if(!res.ok||!data?.quota)throw new AiTutorError(data?.error||'服务暂不可用，请稍后再试。',res.status,data?.quota);
    return data as T;
  } catch(e) {
    if(e instanceof AiTutorError)throw e;
    throw new AiTutorError('连接超时或网络不可用，图谱仍可正常浏览。',503);
  } finally {clearTimeout(timer);signal?.removeEventListener('abort',cancel)}
}
export function beginSession(proof:string,signal?:AbortSignal){
  return post<Session>('/session',{proof,deviceId:getDeviceId()},undefined,signal);
}
export async function askAiTutor(message:string,context:AiContext,token:string){
  const res=await post<AiChatResponse>('',{
    message,sex:context.sex,selectedId:context.selectedId,requestId:crypto.randomUUID(),version:'atlas-tutor-v1'
  },token);
  if(typeof res.reply!=='string'||!Array.isArray(res.actions))throw new AiTutorError('回复格式错误。',502);
  return res;
}
