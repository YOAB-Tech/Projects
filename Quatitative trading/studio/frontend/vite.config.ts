import {defineConfig} from 'vite';
export default defineConfig({
 define:{"process.env.NODE_ENV":JSON.stringify("production")},
 build:{outDir:'../static/react',emptyOutDir:false,minify:true,
  rollupOptions:{input:'src/main.ts',output:{entryFileNames:'studio-react.js',chunkFileNames:'[name]-[hash].js'}}}
});
