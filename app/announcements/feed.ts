import {z} from 'zod';

const stable = z.string().regex(/^(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})$/);
const text = z.string().max(8192);
const item = z.object({
  id: text, date: text, version: text.optional(), tag: text.optional(), pinned: z.boolean().optional(),
  title: text, summary: text, closing: text.optional(),
  highlights: z.array(z.object({label:text, detail:text})).optional(),
  links: z.array(z.object({label:text, url:z.string().url().refine(url=>url.startsWith('https://'))})).optional(),
  aside: z.object({title:text,intro:text,jokes:z.array(text),finding:text,quote:text,closing:z.array(text),signature:text}).optional()
});
export const feed = z.object({
  latestId:text, updatedAt:text, release:stable, webRelease:stable.optional(), authorNote:text.optional(), contact:z.string().email().optional(),
  items:z.array(item).min(1)
}).refine(d=>d.items.some(i=>i.id===d.latestId) && d.items.some(i=>i.version==='v'+d.release) && (!d.webRelease || d.items.some(i=>i.version==='v'+d.webRelease)));
export type News = z.infer<typeof feed>;
export type Platform = 'android'|'darwin'|'win32'|'web';
export const releases='https://github.com/Senki-zip/anatomy-3d-pro/releases';
export function targetRelease(news:News,platform:Platform){
  return platform==='web' ? (news.webRelease ?? news.release) : news.release;
}
export function download(version:string,platform:Platform){
  const tag='v'+stable.parse(version);
  if(platform==='web')return releases+'/tag/'+tag;
  const file={android:'Android.apk',darwin:'macOS-arm64.dmg',win32:'Windows-x64-Setup.exe'}[platform];
  return releases+'/download/'+tag+'/Anatomy3D-Pro-'+tag+'-'+file;
}
export function compare(a:string,b:string){
  const x=stable.parse(a).split('.').map(Number), y=stable.parse(b).split('.').map(Number);
  return x[0]-y[0] || x[1]-y[1] || x[2]-y[2];
}
export function canNotify(version:string,skip:string|null,later:string|null,now=Date.now()){
  const [v,until]=(later||'').split('|');
  return skip!==version && !(v===version && Number(until)>now);
}

const hosts=[
  'https://api.anatomy.cfopkit.com/',
  'https://senki-zip.github.io/anatomy-3d-pro/',
  'https://anatomy-3d-pro.pages.dev/',
  'https://anatomy.cfopkit.com/',
];
export async function fetchNews(minimum:string,platform:Platform='web',minUpdatedAt=''):Promise<News>{
  for(const host of hosts){
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),5500);
    try {
      const r=await fetch(host+'announcements.json?t='+Date.now(),{
        cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:controller.signal
      });
      if(!r.ok)continue;
      const raw=await r.text();
      if(raw.length>262144)continue;
      const parsed=feed.safeParse(JSON.parse(raw));
      if(!parsed.success)continue;
      if(compare(targetRelease(parsed.data,platform),minimum)<0)continue;
      if(minUpdatedAt && parsed.data.updatedAt<minUpdatedAt)continue;
      return parsed.data;
    } catch { /* Try the other site. */ }
    finally {clearTimeout(timer)}
  }
  throw new Error('公告服务暂不可用');
}
