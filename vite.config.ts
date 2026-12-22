import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/postcss';
const path=(relative:string)=>fileURLToPath(new URL(relative,import.meta.url));
const repositoryName=process.env.GITHUB_REPOSITORY?.split('/')[1];
const base=repositoryName?`/${repositoryName}/`:'/';
export default defineConfig({base,define:{
  __BUNDLED_NEWS__:readFileSync(path('./public/announcements.json'),'utf8'),
  __ATLAS_VERSION__:JSON.stringify(JSON.parse(readFileSync(path('./package.json'),'utf8')).version),
},root:path('./web'),publicDir:path('./public'),plugins:[react()],resolve:{alias:{'@':path('./')}},css:{postcss:{plugins:[tailwindcss()]}},server:{watch:{usePolling:true}},build:{outDir:path('./dist'),emptyOutDir:true}});
