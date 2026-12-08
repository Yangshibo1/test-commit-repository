import {defineConfig} from 'vite';
export default defineConfig({
  esbuild: {jsx: 'automatic'},
  css: {postcss: {plugins: []}},
  server: {host:'127.0.0.1',port:13000,strictPort:true,proxy:{'/api':'http://127.0.0.1:18765'}},
  preview: {host:'127.0.0.1',port:13000,strictPort:true}
});
