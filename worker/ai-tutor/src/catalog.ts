export const revision='atlas-tutor-v1';
export const normalize=(s:string)=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,'').trim();
export const bucket=(id:string)=>Array.from(id).reduce((h,c)=>(h*31+c.charCodeAt(0))%8,0);
export interface Entry {
  id:string;zh:string;terms:string;details:string[];
  rows:{kind:string;can:boolean;text:string}[];
}
export type Sex='male'|'female';
export function catalog(assets:Fetcher,base:string,sex:Sex){
  async function read<T>(name:string):Promise<T>{
    const response=await assets.fetch(new URL('/'+revision+'/'+name+'.json',base).href);
    if(!response.ok)throw Error('catalog unavailable');
    return response.json<T>();
  }
  return {
    lookup:()=>read<Record<string,string[]>>(sex),
    async record(id:string){
      const rows=await read<Record<string,Entry>>(sex+'-'+bucket(id));
      return Object.hasOwn(rows,id)?rows[id]:undefined;
    },
  };
}
