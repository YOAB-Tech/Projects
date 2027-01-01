import {defineConfig} from 'vite';
export default defineConfig({define:{"process.env.NODE_ENV":JSON.stringify("production")},build:{outDir:'dist-test',emptyOutDir:false,lib:{entry:'src/index.tsx',name:'StudioReact',formats:['iife'],fileName:()=> 'studio-components.js'},minify:true}});
