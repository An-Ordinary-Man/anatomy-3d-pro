import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/postcss';
const path=(relative:string)=>fileURLToPath(new URL(relative,import.meta.url));
const repositoryName=process.env.GITHUB_REPOSITORY?.split('/')[1];
const base=repositoryName?`/${repositoryName}/`:'/';
const bundledNewsRaw = readFileSync(path('./public/announcements.json'), 'utf8');
const bundledNews = JSON.parse(bundledNewsRaw);
export default defineConfig({base,define:{
  __BUNDLED_NEWS__:bundledNewsRaw,
  __ATLAS_VERSION__:JSON.stringify(JSON.parse(readFileSync(path('./package.json'),'utf8')).version),
  __ATLAS_WEB_VERSION__:JSON.stringify(bundledNews.webRelease || bundledNews.release),
},root:path('./web'),publicDir:path('./public'),plugins:[react()],resolve:{alias:{'@':path('./')}},css:{postcss:{plugins:[tailwindcss()]}},server:{watch:{usePolling:true}},build:{outDir:path('./dist'),emptyOutDir:true}});
