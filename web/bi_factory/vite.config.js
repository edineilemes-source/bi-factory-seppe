import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const port=Number(process.env.BI_FACTORY_UI_PORT||8506);
const api="http://127.0.0.1:"+(process.env.BI_FACTORY_API_PORT||"8505");
const domain=process.env.GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN||"app.github.dev";
const allowedHosts=process.env.CODESPACE_NAME?[process.env.CODESPACE_NAME+"-"+port+"."+domain]:[];
export default defineConfig({plugins:[react()],server:{allowedHosts,host:"0.0.0.0",port,strictPort:true,proxy:{
 "/api":{target:api,changeOrigin:true},
 "/visual-editor":{target:api,changeOrigin:true},
 "/echarts-studio.html":{target:api,changeOrigin:true}
}}});
