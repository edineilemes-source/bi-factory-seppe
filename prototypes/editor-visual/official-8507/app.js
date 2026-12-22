/* BI Factory SEPPE — Editor Visual OFICIAL da ficha dos Produtos de Informação.
 * Cada produto possui seu próprio layout 8507, sem alterar layouts antigos.
 */
(()=>{
"use strict";
const LAB_BUILD="bi-factory-editor-oficial-8507-r5-tempo";
const OFFICIAL_PARAMS=new URLSearchParams(location.search);
let OFFICIAL_PRODUCT_ID=OFFICIAL_PARAMS.get("product")||null;
const OFFICIAL_PREVIEW=OFFICIAL_PARAMS.get("mode")==="preview";
const OFFICIAL_DRAFT=OFFICIAL_PARAMS.get("draft")==="1";
// Cubo genérico ligado ao produto: ?cube=<projeto>/<cubo>. Sem cubo, o editor usa o RREO legado.
const CUBE_REF=/^[a-z0-9][a-z0-9-]{2,90}\/cub-[a-f0-9]{12}$/.test(OFFICIAL_PARAMS.get("cube")||"")?OFFICIAL_PARAMS.get("cube"):null;
let activeCube=null;
const OFFICIAL_SCOPE="/api/products/";
function officialEndpoint(){
 if(!OFFICIAL_PRODUCT_ID)throw Error("Produto ainda não cadastrado");
 return OFFICIAL_SCOPE+encodeURIComponent(OFFICIAL_PRODUCT_ID)+"/visual-8507";
}
document.documentElement.dataset.labBuild=LAB_BUILD;
const E=window.BIAxesEngine;
if(!E){document.body.textContent="Motor do laboratório não foi carregado.";return}
const $=id=>document.getElementById(id);
const node=(tag,text,cls)=>{const item=document.createElement(tag);if(text!==undefined)item.textContent=text;if(cls)item.className=cls;return item};
const modeLabels={fixed:"Fixo",filterable:"Filtrável no produto",all:"Todos, independente dos filtros"};
const defaultDim=()=>E.scopeDims()[0]||Object.keys(E.DIMENSIONS)[0];
let state={version:1,objects:[],filters:{},selected:null};
let rows=[],currentScreen="visual",editing=null,previewOnly=false;
const SHAPES=new Set(["rectangle","square","diamond","ellipse","arrow","line"]);
const TEXT_TYPES=new Set(["text","title"]);
const OBJECT_TYPES=new Set(["chart","text","title","image","filter","filter_panel","measure_filter",...SHAPES]);
let undoStack=[],redoStack=[];
function checkpoint(){
 undoStack.push(JSON.stringify(snapshotDraft()));
 if(undoStack.length>80)undoStack.shift();
 redoStack=[];
}
function restoreSnapshot(content){
 const snapshot=JSON.parse(content);
 if(!draftValid(snapshot))throw Error("Estado de edição inválido");
 state={version:1,objects:snapshot.objects,filters:snapshot.filters||{},selected:snapshot.selected||null};
 cacheDraft(snapshot,false);
 renderCanvas();renderProperties();
}
function undoVisual(){
 if(!undoStack.length)return;
 redoStack.push(JSON.stringify(snapshotDraft()));
 restoreSnapshot(undoStack.pop());
 status("Última alteração desfeita no laboratório 8507.");
}
function redoVisual(){
 if(!redoStack.length)return;
 undoStack.push(JSON.stringify(snapshotDraft()));
 restoreSnapshot(redoStack.pop());
 status("Alteração refeita no laboratório 8507.");
}
const bounded=(val,min,max,fallback)=>{
 const n=Number(val);return Number.isFinite(n)?Math.max(min,Math.min(max,n)):fallback;
};
const defaults=type=>({
 id:newId(),type,title:"",width:type==="chart"?6:type==="title"?8:4,
 height:type==="chart"?4:type==="text"?2:2,
 bg:"#ffffff",color:"#203047",borderColor:"transparent",borderWidth:0,
 borderRadius:8,fontFamily:"Arial",bold:false,italic:false,size:type==="title"?28:18,
 textAlign:"left",opacity:100,rotation:0,z:1,offsetX:0,offsetY:0
});
function labelOfType(type){
 return {chart:"Gráfico / Indicador ECharts",text:"Texto",title:"Título",
 image:"Imagem",filter:"Filtro de dimensão",filter_panel:"Painel de filtros",
 measure_filter:"Seletor de medidas",rectangle:"Retângulo",square:"Quadrado",
 diamond:"Losango",ellipse:"Elipse",arrow:"Seta",line:"Linha"}[type]||"Objeto";
}
function deleteObject(id){
 if(previewOnly)return;
 const index=state.objects.findIndex(o=>o.id===id);
 if(index<0)return;
 checkpoint();
 state.objects.splice(index,1);
 if(state.selected===id)state.selected=state.objects.at(-1)?.id||null;
 if(state.selected===null)editing=null;
 renderCanvas();renderProperties();
 status("Objeto excluído. Use Desfazer para recuperá-lo.");
}
function duplicateObject(id){
 const src=object(id);if(!src||previewOnly)return;
 checkpoint();const copy=JSON.parse(JSON.stringify(src));copy.id=newId();
 copy.x=bounded(src.x,-4000,15000,12)+22;
 copy.y=bounded(src.y,-4000,15000,12)+22;
 copy.z=bounded(src.z,-1000,1000,1)+1;
 if(copy.chart)copy.chart.id=copy.id;
 state.objects.splice(state.objects.indexOf(src)+1,0,copy);
 selectObject(copy.id);
}
function ensureFreeLayout(canvas){
 // Migração não destrutiva: converter a grade antiga em coordenadas livres UMA VEZ,
 // preservando os objetos e dimensões já salvos no laboratório.
 const avail=Math.max(420,canvas.clientWidth-28),gap=12;
 let nextX=12,nextY=12,rowHeight=0;
 for(const obj of state.objects){
  const legacyW=bounded(obj.width,1,12,4),legacyH=bounded(obj.height,1,12,2);
  const w=bounded(obj.pixelWidth,80,2400,Math.max(90,Math.round(legacyW*(avail+gap)/12-gap)));
  const h=bounded(obj.pixelHeight,45,2000,Math.max(70,legacyH*76-gap));
  const exists=Number.isFinite(Number(obj.x))&&Number.isFinite(Number(obj.y));
  if(!exists){
   if(nextX>12&&nextX+w>avail+12){
    nextX=12;nextY+=rowHeight+gap;rowHeight=0;
   }
   obj.x=nextX+bounded(obj.offsetX,-4000,4000,0);
   obj.y=nextY+bounded(obj.offsetY,-4000,4000,0);
   obj.offsetX=0;obj.offsetY=0;
   nextX+=w+gap;rowHeight=Math.max(rowHeight,h);
  }else{
   nextY=Math.max(nextY,Math.max(0,Number(obj.y))+h+gap);
  }
  obj.pixelWidth=w;obj.pixelHeight=h;
 }
 canvas.style.minHeight=Math.max(560,Math.ceil(window.innerHeight||0),...state.objects.map(o=>
   bounded(o.y,-4000,15000,0)+bounded(o.pixelHeight,45,2000,120)+30))+"px";
}
function updateCanvasHeight(canvas){
 canvas.style.minHeight=Math.max(560,Math.ceil(window.innerHeight||0),...state.objects.map(o=>
   bounded(o.y,-4000,15000,0)+bounded(o.pixelHeight,45,2000,120)+30))+"px";
}
function applyObjectStyle(block,obj){
 block.style.position="absolute";
 block.style.left=bounded(obj.x,-4000,15000,12)+"px";
 block.style.top=bounded(obj.y,-4000,15000,12)+"px";
 block.style.width=bounded(obj.pixelWidth,80,2400,280)+"px";
 block.style.height=bounded(obj.pixelHeight,45,2000,190)+"px";
 block.style.opacity=String(bounded(obj.opacity,0,100,100)/100);
 block.style.background=obj.bg||"transparent";
 block.style.color=obj.color||"#203047";
 block.style.borderColor=obj.borderColor||"transparent";
 block.style.borderWidth=bounded(obj.borderWidth,0,20,0)+"px";
 block.style.borderRadius=bounded(obj.borderRadius,0,80,8)+"px";
 block.style.zIndex=String(bounded(obj.z,-1000,1000,1)+1001);
 block.style.transform="rotate("+bounded(obj.rotation,-180,180,0)+"deg)";
}
const instances=new Map();
let expandedChartId=null;
let zoomFocusOrigin=null;
let zoomEscapeGuard=false;
const formatNumber=v=>v===null||v===undefined?"Valor indisponível":E.money(v);
let statusTimer=null;
function status(message,bad=false){
 const line=$("global-status");
 line.textContent=message;line.style.color=bad?"#a14635":"#496473";
 const floating=$("editor-status");
 if(!floating)return;
 floating.textContent=message;
 floating.classList.toggle("error",Boolean(bad));
 if(document.body.classList.contains("lab-edit-workspace")&&!previewOnly){
  floating.hidden=false;
  if(statusTimer!==null)clearTimeout(statusTimer);
  statusTimer=setTimeout(()=>{floating.hidden=true;statusTimer=null},5000);
 }else floating.hidden=true;
}
function object(id){return state.objects.find(o=>o.id===id)}
function charts(){return state.objects.filter(o=>o.type==="chart"&&o.chart).map(o=>o.chart)}
function newId(){return "o-"+(crypto.randomUUID?crypto.randomUUID():Date.now().toString(36)+Math.random().toString(36).slice(2))}
function elementLabel(o){return o.title||labelOfType(o.type)}
function addObject(type,details={},edit=false){
 if(!OBJECT_TYPES.has(type)){status("Objeto não reconhecido: "+type,true);return null}
 checkpoint();
 const obj={...defaults(type),...details};
 if(type==="chart"){
   // no cubo, gráfico novo já nasce com a "Pergunta do gráfico"
   obj.chart=obj.chart||E.createChart(obj.id,{title:obj.title||"Novo gráfico",type:"LINE",question:E.isLegacy()?false:{...E.newQuestion(),model:"evolucao"}});
   obj.chart.id=obj.id;
   obj.title=obj.title||obj.chart.title;
 }
 if(type==="filter")obj.dimension=obj.dimension||defaultDim();
 if(type==="filter_panel")obj.dimensions=obj.dimensions||E.scopeDims().slice(0,4);
 if(TEXT_TYPES.has(type))obj.text=obj.text??"";
 state.objects.push(obj);
 state.selected=obj.id;
 if(edit&&type==="chart")openChart(obj.id);
 else{
  renderCanvas();renderProperties();
  if(type==="image"){
   // O clique em "+ Imagem" também abre o seletor imediatamente.
   const picker=[...$("visual-canvas").querySelectorAll("[data-object-id]")]
     .find(el=>el.dataset.objectId===obj.id)?.querySelector(".image-file-input");
   picker?.click();
  }
  if(TEXT_TYPES.has(type)){
   requestAnimationFrame(()=>{
    const element=document.querySelector('[data-object-id="'+obj.id+'"] [contenteditable="true"]');
    element?.focus();
  });
  }
 }
 return obj;
}
function disposeAll(){
 for(const chart of instances.values())try{chart.dispose()}catch(_){}
 instances.clear();
}
function closeFilterMenus(except=null){
 for(const dropdown of document.querySelectorAll(".multi-select[open]")){
  if(dropdown!==except){
   if(typeof dropdown.cancelAutoClose==="function")dropdown.cancelAutoClose();
   dropdown.open=false;
  }
 }
}
function refreshPreviewCharts(){
 requestAnimationFrame(()=>{
  for(const chart of instances.values())try{chart.resize()}catch(_){}
 });
}
function setEditorCurtain(which,open){
 const ids={
  tools:["visual-tools-drawer","toggle-tools-drawer"],
  props:["visual-props-drawer","toggle-props-drawer"]
 };
 const pair=ids[which];
 if(!pair)return;
 const curtain=$(pair[0]),toggle=$(pair[1]);
 const willOpen=Boolean(open);
 curtain.classList.toggle("drawer-open",willOpen);
 curtain.setAttribute("aria-hidden",String(!willOpen));
 toggle.setAttribute("aria-expanded",String(willOpen));
 toggle.classList.toggle("active",willOpen);
}
function toggleEditorCurtain(which){
 const id=which==="tools"?"visual-tools-drawer":"visual-props-drawer";
 const opening=!$(id).classList.contains("drawer-open");
 // Se uma cortina estiver aberta, fecha-a antes de abrir a outra.
 if(opening)setEditorCurtain(which==="tools"?"props":"tools",false);
 setEditorCurtain(which,opening);
}
function syncVisualWorkspaceMode(){
 document.body.classList.toggle("lab-edit-workspace",currentScreen==="visual"&&!previewOnly);
}
function collapseEditorToolbar(collapse){
 const page=$("visual-page");
 page.classList.toggle("toolbar-collapsed",Boolean(collapse));
 $("editor-toolbar-show").hidden=!collapse;
}
function toggleEditorNativeFullscreen(){
 const el=$("visual-page");
 if(document.fullscreenElement===el){
  const action=document.exitFullscreen?.();
  if(action?.catch)action.catch(()=>status("Não foi possível sair do modo tela cheia.",true));
 }else if(el.requestFullscreen){
  const action=el.requestFullscreen();
  if(action?.catch)action.catch(()=>status("Seu navegador bloqueou a tela cheia. O canvas continua na largura total.",true));
 }else status("O canvas já ocupa a página inteira; este navegador não oferece tela cheia nativa.",true);
}
function closeExpandedChart(){
 const layer=$("chart-zoom-overlay");
 if(layer.hidden)return;
 const target=$("chart-zoom-host");
 const inner=target.querySelector(".chart-host");
 if(inner&&instances.has(inner)){
  try{instances.get(inner).dispose()}catch(_){}
  instances.delete(inner);
 }
 target.replaceChildren();
 layer.hidden=true;
 document.body.classList.remove("lab-chart-expanded");
 expandedChartId=null;
 if(zoomFocusOrigin?.isConnected)zoomFocusOrigin.focus({preventScroll:true});
 zoomFocusOrigin=null;
}
function resizeExpandedChart(){
 if($("chart-zoom-overlay").hidden)return;
 const target=$("chart-zoom-host");
 target.dataset.chartHeight=String(Math.max(240,target.clientHeight||window.innerHeight-90));
 const inner=target.querySelector(".chart-host");
 if(!inner)return;
 inner.style.height="100%";
 const instance=instances.get(inner);
 if(instance)try{instance.resize()}catch(_){}
}
function openExpandedChart(id){
 if(!previewOnly||currentScreen!=="visual")return;
 const obj=object(id);
 if(!obj||obj.type!=="chart"||!obj.chart)return;
 // Exatamente o mesmo gráfico e os filtros do painel; nenhum objeto novo é criado.
 if(expandedChartId)closeExpandedChart();
 closeFilterMenus();
 zoomFocusOrigin=document.activeElement;
 const layer=$("chart-zoom-overlay");
 $("chart-zoom-title").textContent=obj.chart.title||obj.title||"Gráfico ampliado";
 layer.hidden=false;
 document.body.classList.add("lab-chart-expanded");
 expandedChartId=obj.id;
 const host=$("chart-zoom-host");
 host.dataset.chartHeight=String(Math.max(240,host.clientHeight||window.innerHeight-90));
 renderChartIn(host,obj.chart,state.filters,state.filters.medida||[]);
 $("close-chart-zoom").focus({preventScroll:true});
 requestAnimationFrame(()=>requestAnimationFrame(resizeExpandedChart));
}
function setPanelPreview(enabled){
 if(!enabled)closeExpandedChart();
 previewOnly=Boolean(enabled);
 document.body.classList.toggle("lab-panel-preview",previewOnly);
 syncVisualWorkspaceMode();
 $("exit-panel-preview").hidden=!previewOnly||OFFICIAL_PREVIEW;
 $("visual-preview").textContent=previewOnly?"Voltar à edição":"Visualizar painel";
 closeFilterMenus();
 renderCanvas();
 refreshPreviewCharts();
}
function enterPanelPreview(){
 if(previewOnly)return;
 zoomEscapeGuard=false;
 setPanelPreview(true);
 const panel=$("visual-page");
 // O modo imersivo via CSS funciona mesmo quando o navegador bloqueia a API Fullscreen.
 if(panel.requestFullscreen){
  try{
   const promise=panel.requestFullscreen();
   if(promise&&typeof promise.catch==="function")promise.catch(()=>{});
  }catch(_){}
 }
}
function exitPanelPreview(){
 if(OFFICIAL_PREVIEW||!previewOnly)return;
 zoomEscapeGuard=false;
 setPanelPreview(false);
 if(document.fullscreenElement===$("visual-page")&&document.exitFullscreen){
  const promise=document.exitFullscreen();
  if(promise&&typeof promise.catch==="function")promise.catch(()=>{});
 }
}
function showScreen(screen){
 currentScreen=screen;
 syncVisualWorkspaceMode();
 $("visual-page").hidden=screen!=="visual";
 $("echarts-page").hidden=screen!=="echarts";
 $("go-visual").classList.toggle("active",screen==="visual");
 $("go-charts").classList.toggle("active",screen==="echarts");
 if(screen==="visual"){renderCanvas();renderProperties()}
 else if(editing){fillChartEditor(editing);renderPreview()}
}
function setChartActive(id){
 const obj=object(id);
 if(!obj||obj.type!=="chart")return;
 state.selected=id;editing=obj.chart;
 showScreen("echarts");
 status("Configurando "+(obj.title||"gráfico")+". As restrições ficam salvas com este objeto.");
}
function openChart(id){setChartActive(id)}
function selectObject(id){state.selected=id;renderCanvas();renderProperties()}
function configureOptions(select,values,chosen){
 select.replaceChildren();
 for(const [key,label] of values){const opt=new Option(label,key);select.add(opt)}
 select.value=String(chosen??values[0]?.[0]??"");
}
// ---------------------------------------------------------------- Pergunta do gráfico (consulta no cubo)
async function postJSON(path,body){
 const response=await fetch(path,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json","Accept":"application/json"},body:JSON.stringify(body)});
 let payload;try{payload=await response.json()}catch(_){throw Error("Resposta não JSON (HTTP "+response.status+")")}
 if(!response.ok)throw Error(payload?.error||"HTTP "+response.status);
 return payload;
}
const askCache=new Map();
function askRaw(payload){
 if(!activeCube)return Promise.reject(Error("Nenhum cubo ligado a este produto"));
 const key=JSON.stringify(payload);
 if(!askCache.has(key)){
  if(askCache.size>200)askCache.delete(askCache.keys().next().value);
  askCache.set(key,postJSON("/api/projects/"+encodeURIComponent(activeCube.project_id)+"/cubes/"+encodeURIComponent(activeCube.id)+"/ask",payload)
   .catch(error=>{askCache.delete(key);throw error}));
 }
 return askCache.get(key);
}
function renderQuestionIn(host,chart,filterState={},onView=null){
 const issues=E.validateQuestion(chart);
 const note=text=>{const n=node("div",text,"filter-locked");n.style.margin="12px";host.replaceChildren(n)};
 if(issues.length){note("Pergunta incompleta: "+issues.join("; "));onView?.({error:issues.join("; ")});return}
 const token={};host._askToken=token;
 note("Consultando o cubo…");
 askRaw(E.questionPayload(chart,filterState)).then(res=>{
  if(host._askToken!==token)return;
  const view=E.buildQuestion(chart,res);
  renderView(host,view);onView?.(view);
  const avisos=[...(view.warnings||[]),view.truncated?"Resultado cortado em 5.000 linhas: use filtros ou limite.":""].filter(Boolean);
  if(avisos.length&&!view.error&&!view.empty)host.append(node("div",avisos.join(" "),"chart-note"));
 }).catch(error=>{if(host._askToken===token){note("Não foi possível consultar o cubo: "+error.message);onView?.({error:error.message})}});
}
function renderChartIn(host,chart,filterState={},selectedMeasure=""){
 if(E.isQuestion(chart)){renderQuestionIn(host,chart,filterState);return}
 renderView(host,E.build(chart,rows,filterState,selectedMeasure));
}
function renderView(host,view){
 if(view.error||view.empty){
  const note=node("div",view.error||view.empty,"filter-locked");note.style.margin="12px";host.replaceChildren(note);return;
 }
 if(view.kind==="kpi"){
  host.replaceChildren();
  const value=node("div",view.text??(E.isLegacy()?formatNumber(view.value):E.formatValue(view.fields[0],view.value)),"kpi-value");
  const sub=node("div",(view.metric||"Medida")+" · "+view.period,"kpi-sub");
  host.append(value,sub);return;
 }
 if(view.kind==="table"&&view.columns){
  host.replaceChildren();const wrap=node("div");wrap.style.cssText="max-height:100%;overflow:auto";
  const table=node("table");table.style.cssText="width:100%;font-size:12px;border-collapse:collapse";
  const head=node("tr");for(const c of view.columns){const th=node("th",c.label);th.style.cssText="text-align:"+(c.num?"right":"left")+";padding:7px;border-bottom:1px solid #ddd;position:sticky;top:0;background:#fff";head.append(th)}
  table.append(head);
  for(const record of view.rows){const tr=node("tr");
   for(const c of view.columns){const td=node("td",String(record[c.key]??""));td.style.cssText="font-size:11px;padding:6px 7px;border-bottom:1px solid #eee;text-align:"+(c.num?"right":"left");tr.append(td)}
   table.append(tr)}
  wrap.append(table);host.append(wrap);return;
 }
 if(view.kind==="table"){
  host.replaceChildren();const table=node("table");table.style.cssText="width:100%;font-size:12px;border-collapse:collapse";
  const tdims=view.dims||["ano","bimestre"];
  const head=node("tr");for(const text of [...tdims.map(d=>E.DIMENSIONS[d]||d),...view.fields.map(f=>E.byKey[f])]){
   const th=node("th",text);th.style.cssText="text-align:left;padding:7px;border-bottom:1px solid #ddd";head.append(th);
  }table.append(head);
  for(const record of view.rows){const tr=node("tr");
   for(const text of [...tdims.map(d=>String(record[d]??"")),...view.fields.map(f=>E.isLegacy()?formatNumber(record[f]):E.formatValue(f,record[f]))]){
    const td=node("td",text);td.style.cssText="font-size:11px;padding:7px;border-bottom:1px solid #eee";tr.append(td)}
   table.append(tr)}
  host.append(table);return;
 }
 if(!window.echarts){host.replaceChildren(node("div","ECharts indisponível: verifique a biblioteca de gráficos.","filter-locked"));return}
 const inner=node("div",undefined,"chart-host");
 const h=host.dataset.chartHeight;inner.style.height=(Number(h)||260)+"px";
 host.replaceChildren(inner);
 const chartInstance=echarts.init(inner);
 instances.set(inner,chartInstance);
 if(host.id==="chart-zoom-host"){
  // A ampliação usa opções temporárias; não altera configurações salvas do gráfico.
  const options=view.options;
  if(options.legend)options.legend.textStyle={...(options.legend.textStyle||{}),fontSize:15};
  if(options.tooltip)options.tooltip.textStyle={...(options.tooltip.textStyle||{}),fontSize:15};
  for(const axisName of ["xAxis","yAxis"]){
   const axes=Array.isArray(options[axisName])?options[axisName]:[options[axisName]];
   for(const axis of axes)if(axis){
    axis.axisLabel={...(axis.axisLabel||{}),fontSize:14};
    if(axis.name)axis.nameTextStyle={...(axis.nameTextStyle||{}),fontSize:15};
   }
  }
  for(const series of options.series||[])if(series.label)
   series.label={...series.label,fontSize:14};
 }
 chartInstance.setOption(view.options,{notMerge:true});
}
function previewChart(chart){
 disposeAll();
 const host=$("chart-preview"),fallback=$("preview-fallback");
 host.replaceChildren();host.dataset.chartHeight="405";host.style.height="405px";
 if(E.isQuestion(chart)){
  fallback.hidden=true;$("preview-heading").textContent=chart.title;
  $("binding-summary").textContent=E.describeQuestion(chart.question);
  renderQuestionIn(host,chart,{},view=>{if(view?.header)$("preview-heading").textContent=view.header});
  return;
 }
 const view=E.build(chart,rows);
 $("preview-heading").textContent=view.header||chart.title;
 if(view.error||view.empty){
   fallback.hidden=false;fallback.textContent=view.error||view.empty;return;
 }
 fallback.hidden=true;
 renderChartIn(host,chart);
 $("binding-summary").textContent="X "+E.AXES[chart.axes.x]+" · Y "+E.AXES[chart.axes.y]+" · Z "+
  ({medida:"Nome da medida",valor:"Valor",rotulo:"Categoria",nenhum:"Sem rótulo"}[E.zMode(chart)])+" · Legenda automática · "+chart.measures.length+" medida(s)";
}
function startObjectResize(event,obj,block,canvas){
 if(previewOnly||event.button!==0)return;
 event.preventDefault();event.stopPropagation();
 checkpoint();
 const startX=event.clientX,startY=event.clientY;
 const width=bounded(obj.pixelWidth,80,2400,280);
 const height=bounded(obj.pixelHeight,45,2000,160);
 const move=e=>{
  e.preventDefault();
  obj.pixelWidth=bounded(width+e.clientX-startX,80,2400,width);
  obj.pixelHeight=bounded(height+e.clientY-startY,45,2000,height);
  applyObjectStyle(block,obj);
  updateCanvasHeight(canvas);
 };
 const done=()=>{
  document.removeEventListener("pointermove",move);
  document.removeEventListener("pointerup",done);
  document.removeEventListener("pointercancel",done);
  renderCanvas();renderProperties();
 };
 document.addEventListener("pointermove",move);
 document.addEventListener("pointerup",done);
 document.addEventListener("pointercancel",done);
}
function startFreeMove(event,obj,block,force=false){
 if(previewOnly||event.button!==0)return;
 if(!force&&event.target.closest('input,textarea,select,button,[contenteditable="true"],.filter-control,.chart-host'))return;
 event.preventDefault();event.stopPropagation();
 checkpoint();
 state.selected=obj.id;
 // Selecionar a alça de um objeto antigo também desfaz a seleção visual anterior.
 for(const previous of $("visual-canvas").querySelectorAll(".canvas-object.active")){
  previous.classList.remove("active");
 }
 block.classList.add("active");
 const x=event.clientX,y=event.clientY;
 const oldX=bounded(obj.x,-4000,15000,12),oldY=bounded(obj.y,-4000,15000,12);
 const move=e=>{
  e.preventDefault();
  obj.x=bounded(oldX+e.clientX-x,-4000,15000,oldX);
  obj.y=bounded(oldY+e.clientY-y,-4000,15000,oldY);
  applyObjectStyle(block,obj);
  updateCanvasHeight($("visual-canvas"));
 };
 const finish=()=>{
  document.removeEventListener("pointermove",move);
  document.removeEventListener("pointerup",finish);
  document.removeEventListener("pointercancel",finish);
  renderCanvas();renderProperties();
 };
 document.addEventListener("pointermove",move);
 document.addEventListener("pointerup",finish);
 document.addEventListener("pointercancel",finish);
}
function renderCanvas(){
 // Rascunho do laboratório mantido no navegador, sem acessar os dados da 8506.
 cacheDraft(snapshotDraft(),false);
 disposeAll();
 const canvas=$("visual-canvas");
 canvas.replaceChildren();
 ensureFreeLayout(canvas);
 cacheDraft(snapshotDraft(),false);
 if(!state.objects.length){
  canvas.append(node("div","Produto vazio. Use os objetos à esquerda para começar.","canvas-empty"));
  return;
 }
 for(const obj of state.objects){
   const block=node("section",undefined,"canvas-object");
   block.dataset.objectId=obj.id;
   block.dataset.kind=obj.type==="chart"&&obj.chart?.type==="KPI"?"kpi":obj.type;
   applyObjectStyle(block,obj);
   if(obj.id===state.selected&&!previewOnly)block.classList.add("active");
   block.draggable=false;
   block.addEventListener("click",event=>{
    if(previewOnly||event.target.closest("select,button,input,[contenteditable],textarea,.resize-handle,.move-handle,.multi-select,.filter-control,.image-click-surface"))return;
    if(state.selected!==obj.id)selectObject(obj.id);
   });
   if(!previewOnly&&!TEXT_TYPES.has(obj.type)&&obj.type!=="image")
    block.addEventListener("pointerdown",event=>startFreeMove(event,obj,block));
   const inner=node("div",undefined,"object-inner");
   block.append(inner);
   if(obj.type==="chart"&&obj.chart){
      inner.classList.add("chart-item");
      inner.dataset.chartHeight=String(Math.max(75,bounded(obj.pixelHeight,45,2000,230)-8));
      // Edição direta do gráfico EXISTENTE. O canvas continua livre:
      // movimentar/redimensionar somente pelas alças externas.
      if(!previewOnly){
       inner.classList.add("chart-edit-target");
       inner.tabIndex=0;
       inner.setAttribute("role","button");
       inner.setAttribute("aria-label","Editar no ECharts: "+(obj.chart.title||obj.title||"Gráfico"));
       inner.title="Clique para editar este gráfico no ECharts";
       inner.addEventListener("pointerdown",event=>event.stopPropagation());
       inner.addEventListener("click",event=>{
        event.stopPropagation();
        openChart(obj.id);
       },true); // captura antes do ECharts, mesmo que o canvas intercepte cliques
       inner.addEventListener("keydown",event=>{
        if(event.key==="Enter"||event.key===" "){
         event.preventDefault();event.stopPropagation();
         openChart(obj.id);
        }
       });
      }else{
       // A visualização não é a edição: tocar no gráfico amplia para ler os valores.
       inner.classList.add("chart-zoom-target");
       inner.tabIndex=0;
       inner.setAttribute("role","button");
       inner.setAttribute("aria-label","Ampliar gráfico: "+(obj.chart.title||obj.title||"Gráfico"));
       inner.title="Clique para ampliar o gráfico em tela inteira";
       inner.addEventListener("click",event=>{
        event.stopPropagation();
        openExpandedChart(obj.id);
       },true);
       inner.addEventListener("keydown",event=>{
        if(event.key==="Enter"||event.key===" "){
         event.preventDefault();event.stopPropagation();
         openExpandedChart(obj.id);
        }
       });
      }
   }else if(TEXT_TYPES.has(obj.type)){
      inner.classList.add("text-container");
      const editable=node("div",obj.text??"","text-edit");
      editable.contentEditable=!previewOnly;editable.spellcheck=true;
      editable.style.fontFamily=obj.fontFamily||"Arial";
      editable.style.fontSize=bounded(obj.size,8,120,obj.type==="title"?28:18)+"px";
      editable.style.fontWeight=obj.bold?"700":"400";
      editable.style.fontStyle=obj.italic?"italic":"normal";
      editable.style.textAlign=obj.textAlign||"left";
      editable.style.color=obj.color||"#203047";
      editable.style.background="transparent";
      editable.setAttribute("aria-label",obj.type==="title"?"Editar título":"Escrever texto");
      editable.addEventListener("pointerdown",event=>event.stopPropagation());
      editable.addEventListener("mousedown",event=>event.stopPropagation());
      editable.addEventListener("focus",()=>{
       state.selected=obj.id;
       for(const previous of canvas.querySelectorAll(".canvas-object.active")){
        previous.classList.remove("active");
       }
       block.classList.add("active");
       renderProperties();
      });
      editable.addEventListener("input",()=>{
       obj.text=editable.innerText;
       cacheDraft(snapshotDraft(),false);
       const control=$("visual-props").querySelector('[data-object-text-input]');
       if(control)control.value=obj.text;
      });
      inner.append(editable);
   }else if(obj.type==="image"){
      inner.classList.add("image-picker");
      const picker=node("input");picker.type="file";
      picker.accept="image/png,image/jpeg,image/webp,image/gif";
      picker.className="image-file-input";picker.hidden=true;
      picker.onchange=()=>{
       const file=picker.files?.[0];if(!file)return;
       if(file.size>2*1024*1024||!["image/png","image/jpeg","image/webp","image/gif"].includes(file.type)){
        status("Use PNG, JPG, WebP ou GIF de até 2 MB.",true);return;
       }
       const reader=new FileReader();
       reader.onload=()=>{checkpoint();obj.src=String(reader.result);renderCanvas();renderProperties()};
       reader.readAsDataURL(file);
      };
      inner.append(picker);
      const surface=node("div",undefined,"image-click-surface");
      surface.setAttribute("role","button");surface.tabIndex=previewOnly?-1:0;
      surface.setAttribute("aria-label","Escolher arquivo de imagem");
      if(obj.src){
       const image=node("img");image.src=obj.src;image.alt=obj.title||"Imagem";
       image.draggable=false;surface.append(image);
      }else if(!previewOnly){
       surface.append(node("span","Clique para escolher imagem","image-pick-hint"));
      }
      if(!previewOnly){
       surface.onclick=e=>{e.stopPropagation();state.selected=obj.id;picker.click();};
       surface.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();picker.click()}};
      }
      inner.append(surface);
   }else if(obj.type==="filter"){renderFilterControl(obj,inner)}
   else if(obj.type==="filter_panel"){
      const dims=Array.isArray(obj.dimensions)?obj.dimensions:E.scopeDims();
      const panel=node("div",undefined,"filter-panel-content");
      for(const dim of dims)if(E.DIMENSIONS[dim]){
       const entry=node("div",undefined,"filter-panel-field");
       renderFilterControl({dimension:dim},entry);
       panel.append(entry);
      }
      inner.append(panel);
   }else if(obj.type==="measure_filter"){renderMeasureControl(obj,inner)}
   else if(SHAPES.has(obj.type)){
      inner.classList.add("shape-content");
      const drawing=node("div",undefined,"shape-drawing shape-"+obj.type);
      drawing.style.background=obj.color||"#259ea6";
      inner.append(drawing);
   }
   canvas.append(block);
   // A alça de mover fica disponível em TODOS os objetos durante a edição.
   // Apenas a alça de redimensionar depende de selecionar o objeto.
   if(!previewOnly){
      const moveHandle=node("button","⠿","move-handle");
      moveHandle.type="button";
      moveHandle.title="Arraste para mover este objeto, mesmo quando outro estiver selecionado";
      moveHandle.setAttribute("aria-label","Mover "+elementLabel(obj));
      moveHandle.addEventListener("pointerdown",event=>startFreeMove(event,obj,block,true));
      block.append(moveHandle);
      if(state.selected===obj.id){
         const handle=node("button","", "resize-handle");
         handle.type="button";
         handle.title="Arraste para alterar largura e altura";
         handle.setAttribute("aria-label","Redimensionar "+elementLabel(obj));
         handle.addEventListener("pointerdown",event=>startObjectResize(event,obj,block,canvas));
         block.append(handle);
      }
   }
   if(obj.type==="chart"&&obj.chart)
      renderChartIn(inner,obj.chart,state.filters,state.filters.medida||[]);
   // Alças externas não ocupam a área de texto, imagem ou gráfico.
 }
}
function refreshVisualCharts(){
 for(const chart of instances.values())try{chart.dispose()}catch(_){}
 instances.clear();
 for(const obj of state.objects){
  if(obj.type!=="chart"||!obj.chart)continue;
  const block=[...$("visual-canvas").querySelectorAll("[data-object-id]")]
   .find(el=>el.dataset.objectId===obj.id);
  const host=block?.querySelector(".object-inner.chart-item");
  if(host)renderChartIn(host,obj.chart,state.filters,state.filters.medida||[]);
 }
 cacheDraft(snapshotDraft(),false);
}
function refreshOtherDimensionMenus(changedKey){
 if(!E.DIMENSIONS[changedKey])return;
 const boxes=[...$("visual-canvas").querySelectorAll(".filter-control[data-filter-dimension]")];
 for(const box of boxes){
  const dim=box.dataset.filterDimension;
  if(dim===changedKey||!E.DIMENSIONS[dim])continue;
  const host=box.parentElement;
  box.remove();
  renderFilterControl({dimension:dim},host);
 }
}
function multiSelectControl(key,options,display,caption){
 const selected=E.filterValues(state.filters[key]).filter(v=>options.some(option=>String(option)===v));
 state.filters[key]=selected;
 const root=node("details",undefined,"multi-select");
 root.dataset.filterKey=key;
 root.addEventListener("click",event=>event.stopPropagation());
 root.addEventListener("pointerdown",event=>event.stopPropagation());
 let closeTimeout=null;
 const cancelAutoClose=()=>{
  if(closeTimeout!==null){clearTimeout(closeTimeout);closeTimeout=null}
 };
 const finishSelection=()=>{
  cancelAutoClose();
  root.open=false;
 };
 root.cancelAutoClose=cancelAutoClose;
 root.addEventListener("toggle",()=>{
  if(root.open)closeFilterMenus(root);
  else cancelAutoClose();
 });
 const scheduleAutoClose=()=>{
  cancelAutoClose();
  // Na visualização, permite marcar vários itens em sequência e recolhe a lista
  // após a última escolha; há também um botão Aplicar para fechar imediatamente.
  if(previewOnly)closeTimeout=setTimeout(finishSelection,1600);
 };
 const summary=node("summary",undefined,"multi-select-summary");
 const labelText=()=>{
  const active=E.filterValues(state.filters[key]);
  return active.length===0?"Todos":active.length===1?
    display(active[0]):active.length+" selecionados";
 };
 const summaryText=node("span",labelText(),"multi-select-text");
 summary.append(summaryText);
 root.append(summary);
 const content=node("div",undefined,"multi-select-options");
 content.addEventListener("pointerdown",event=>event.stopPropagation());
 content.addEventListener("click",event=>event.stopPropagation());
 const sync=()=>{
  const active=E.filterValues(state.filters[key]);
  summaryText.textContent=labelText();
  for(const {input,value} of inputs){
   input.checked=value==="__all__"?!active.length:active.includes(value);
  }
 };
 root.syncSelection=sync;
 const apply=next=>{
  checkpoint();
  state.filters[key]=[...new Set(next.map(String))];
  for(const filter of $("visual-canvas").querySelectorAll(".multi-select")){
   if(typeof filter.syncSelection==="function")filter.syncSelection();
  }
  refreshOtherDimensionMenus(key);
  refreshVisualCharts();
  scheduleAutoClose();
 };
 const inputs=[];
 const row=(label,value)=>{
  const line=node("label",undefined,"multi-select-line");
  const input=node("input");input.type="checkbox";
  input.checked=value==="__all__"?!selected.length:selected.includes(value);
  const captionNode=node("span",label);
  line.append(input,captionNode);
  input.addEventListener("change",()=>{
   if(value==="__all__"){apply([]);return}
   const updated=new Set(E.filterValues(state.filters[key]));
   if(input.checked)updated.add(value);else updated.delete(value);
   apply([...updated]);
  });
  inputs.push({input,value});
  content.append(line);
 };
 row("Todos","__all__");
 for(const option of options)row(display(String(option)),String(option));
 const actions=node("div",undefined,"multi-select-actions");
 const done=node("button","Aplicar e fechar","multi-select-done");
 done.type="button";
 done.addEventListener("click",event=>{
  event.preventDefault();event.stopPropagation();
  finishSelection();
 });
 actions.append(done);
 content.append(actions);
 root.append(content);
 root.title=caption;
 return root;
}
function renderFilterControl(obj,host){
 const dim=E.DIMENSIONS[obj.dimension]?obj.dimension:defaultDim();
 const options=E.allowedOptions(charts(),rows,dim,state.filters);
 const box=node("div",undefined,"filter-control");
 box.dataset.filterDimension=dim;
 box.append(node("label","Filtro: "+E.DIMENSIONS[dim]));
 if(!options.length){
  box.append(node("div","Nenhum gráfico autoriza variar "+E.DIMENSIONS[dim]+
   ". Ajuste o escopo para 'Filtrável no produto' dentro do ECharts.","filter-locked"));
 }else{
  const display=v=>dim==="bimestre"&&E.isLegacy()?v+"º bimestre":String(v);
  box.append(multiSelectControl(dim,options,display,"Seleção múltipla de "+E.DIMENSIONS[dim]));
  box.append(node("p","Marque um, vários ou Todos. Gráficos com período fixo não são alterados.","small muted"));
 }
 host.append(box);
}
function renderMeasureControl(obj,host){
 const options=E.allowedMeasures(charts());
 const box=node("div",undefined,"filter-control");
 box.append(node("label","Seletor de medidas"));
 if(!options.length){
  box.append(node("div","Nenhum gráfico autoriza variar medidas. A seleção definida no ECharts permanece fixa.","filter-locked"));
 }else{
  box.append(multiSelectControl("medida",options,
    key=>E.byKey[key]||key,"Seleção múltipla apenas das medidas autorizadas"));
  box.append(node("p","Marque uma, várias ou Todas. Cada gráfico mantém somente suas medidas autorizadas.","small muted"));
 }
 host.append(box);
}
function propertiesField(label,value,onchange,kind="input",options=[]){
 const container=node("label");container.append(node("span",label));
 let field;
 if(kind==="select"){
  field=node("select");for(const [v,t] of options)field.add(new Option(t,v));field.value=String(value);
 }else if(kind==="textarea"){field=node("textarea");field.value=value||"";field.rows=5}
 else{field=node("input");field.type=["number","color"].includes(kind)?kind:"text";field.value=value??""}
 field.addEventListener("change",()=>onchange(field.value));
 container.append(field);return container;
}
function propButton(text,fn,kind=""){
 const btn=node("button",text,kind);btn.onclick=fn;return btn;
}
function propsCheckbox(label,checked,callback){
 const item=node("label",undefined,"props-checkline");
 const input=node("input");input.type="checkbox";input.checked=Boolean(checked);
 input.addEventListener("change",()=>callback(input.checked));
 item.append(input,node("span",label));
 return item;
}
function renderProperties(){
 const root=$("visual-props");root.replaceChildren();
 const o=object(state.selected);
 if(!o){root.append(node("p","Selecione um objeto no canvas.","small muted"));return}
 root.append(node("h3",elementLabel(o)));
 const field=(name,key,kind="input",options=[],parse=v=>v)=>{
  const v=o[key]??(key==="color"?"#203047":key==="fontFamily"?"Arial":kind==="color"?"#ffffff":"");
  const control=propertiesField(name,kind==="color"&&(v==="transparent"||v==="")?"#ffffff":v,
   value=>{checkpoint();o[key]=parse(value);renderCanvas()},kind,options);
  root.append(control);
  return control;
 };
 const number=(name,key,min,max,fallback)=>{
  const element=propertiesField(name,o[key]??fallback,v=>{
   checkpoint();o[key]=bounded(v,min,max,fallback);renderCanvas();renderProperties()
  },"number");
  root.append(element);
 };
 if(o.type==="chart"){
   field("Nome do gráfico","title","input",[],value=>{
    o.chart.title=value;return value
   });
   root.append(propButton(E.isQuestion(o.chart)?"Editar a pergunta e o visual no ECharts":"Editar KPI, medidas, X, Y, Z e Cabeçalho no ECharts",()=>openChart(o.id),"primary"));
   root.append(node("p",E.isQuestion(o.chart)?E.describeQuestion(o.chart.question):E.scopeDims().map(d=>E.fixedBadge(o.chart,d)).join(" · "),"small muted"));
 }else if(TEXT_TYPES.has(o.type)){
   const textField=propertiesField("Texto (edição também direto no canvas)",o.text||"",v=>{
    checkpoint();o.text=v;renderCanvas()
   },"textarea");
   const textarea=textField.querySelector("textarea");
   textarea?.setAttribute("data-object-text-input","");
   root.append(textField);
   field("Fonte","fontFamily","select",[
    ["Arial","Arial"],["Georgia","Georgia"],["Verdana","Verdana"],
    ["Tahoma","Tahoma"],["Times New Roman","Times New Roman"],
    ["Courier New","Courier New"]
   ]);
   number("Tamanho da fonte (px)","size",8,120,o.type==="title"?28:18);
   field("Alinhamento do texto","textAlign","select",[
    ["left","Esquerda"],["center","Centro"],["right","Direita"],["justify","Justificado"]
   ]);
   root.append(propsCheckbox("Negrito",o.bold,checked=>{checkpoint();o.bold=checked;renderCanvas()}));
   root.append(propsCheckbox("Itálico",o.italic,checked=>{checkpoint();o.italic=checked;renderCanvas()}));
 }else if(o.type==="image"){
   field("Nome da imagem","title");
   const source=propertiesField("URL HTTPS da imagem",o.src?.startsWith("https://")?o.src:"",v=>{
    if(v&&!/^https:\/\//i.test(v)){
      status("A URL da imagem precisa começar com https://",true);return
    }
    checkpoint();o.src=v;renderCanvas()
   },"input");
   root.append(source);
   const upload=node("input");upload.type="file";
   upload.accept="image/png,image/jpeg,image/webp,image/gif";
   upload.onchange=()=>{
    const file=upload.files?.[0];if(!file)return;
    if(file.size>2*1024*1024||!["image/png","image/jpeg","image/webp","image/gif"].includes(file.type)){
     status("Selecione PNG, JPG, WebP ou GIF de até 2 MB.",true);return
    }
    const reader=new FileReader();
    reader.onload=()=>{checkpoint();o.src=String(reader.result);renderCanvas()};
    reader.readAsDataURL(file);
   };
   root.append(upload);
 }else if(o.type==="filter"){
   field("Título do filtro","title");
   field("Dimensão","dimension","select",Object.entries(E.DIMENSIONS),v=>{
    const previous=o.dimension;if(previous!==v)delete state.filters[previous];
    return v
   });
   root.append(node("p","Os valores são definidos exclusivamente pelos gráficos que autorizam esse filtro no ECharts.","small muted"));
 }else if(o.type==="filter_panel"){
   field("Título do painel de filtros","title");
   root.append(node("h3","Dimensões exibidas"));
   for(const [key,label] of Object.entries(E.DIMENSIONS)){
    root.append(propsCheckbox(label,(o.dimensions||[]).includes(key),checked=>{
     checkpoint();const allowed=new Set(o.dimensions||[]);
     if(checked)allowed.add(key);else allowed.delete(key);
     o.dimensions=[...allowed];renderCanvas()
    }));
   }
 }else if(o.type==="measure_filter"){
   field("Título do seletor","title");
   root.append(node("p","A seleção de medidas permanece limitada ao contrato de cada gráfico, definido no ECharts.","small muted"));
 }else if(SHAPES.has(o.type)){
   field("Nome da figura","title");
 }
 root.append(node("h3","Dimensões e posição"));
 number("Largura (px)","pixelWidth",80,2400,280);
 number("Altura (px)","pixelHeight",45,2000,160);
 number("Posição horizontal X (px)","x",-4000,15000,12);
 number("Posição vertical Y (px)","y",-4000,15000,12);
 number("Rotação (graus)","rotation",-180,180,0);
 number("Opacidade (%)","opacity",0,100,100);
 root.append(node("h3","Aparência"));
 field(SHAPES.has(o.type)?"Preenchimento":"Cor do texto / gráfico","color","color");
 const bg=propertiesField("Plano de fundo",o.bg==="transparent"?"#ffffff":o.bg||"#ffffff",v=>{
    checkpoint();o.bg=v;renderCanvas()
 },"color");
 root.append(bg);
 root.append(propsCheckbox("Fundo transparente",o.bg==="transparent",checked=>{
   checkpoint();o.bg=checked?"transparent":"#ffffff";renderCanvas();renderProperties()
 }));
 field("Cor do contorno","borderColor","color",[],v=>v);
 number("Espessura da borda (px)","borderWidth",0,20,0);
 number("Arredondamento das bordas (px)","borderRadius",0,80,8);
 const layer=node("div",undefined,"properties-actions");
 layer.append(propButton("Trazer à frente",()=>{
   checkpoint();o.z=bounded((Number(o.z)||1)+100,-1000,1000,101);renderCanvas()
 },"secondary"));
 layer.append(propButton("Enviar para trás",()=>{
   checkpoint();o.z=bounded((Number(o.z)||1)-100,-1000,1000,-99);renderCanvas()
 },"secondary"));
 root.append(layer);
 root.append(node("p","Arraste o objeto ou a alça no canto superior esquerdo. Para ajustes precisos, use as setas do teclado (Shift + seta = 10 px). Redimensione pelo canto inferior direito. A sobreposição é livre.","small muted"));
 root.append(propButton("Duplicar objeto",()=>duplicateObject(o.id),"secondary"));
 root.append(propButton("Excluir objeto",()=>deleteObject(o.id),"danger"));
}
function fillChartEditor(spec){
 if(!spec)return;
 renderQuestionUI(spec);
 configureOptions($("chart-type"),Object.entries(E.TYPES),spec.type);
 const axisChoices=Object.entries(E.AXES);
 configureOptions($("axis-x"),axisChoices,spec.axes.x);
 configureOptions($("axis-y"),axisChoices,spec.axes.y);
 configureOptions($("axis-z"),[["medida","Nome da medida"],["valor","Valor numérico"],["rotulo","Rótulo da categoria"],["nenhum","Nenhum rótulo"]],E.zMode(spec));
 configureOptions($("axis-header"),[...Object.entries(E.DIMENSIONS),["medida","Medida"],["nenhum","Sem cabeçalho"]],spec.axes.header);
 $("chart-title").value=spec.title;
 $("scope-legacy").hidden=!E.isLegacy();
 syncSourceTexts();
 renderGenericScope(spec);
 if(!E.isLegacy()){
  $("allow-measure-filter").checked=Boolean(spec.measureFilterable);
  $("top-n").value=String([0,5,10,15].includes(spec.topN)?spec.topN:10);
  renderMeasureChoices(spec);updateScopeVisibility();return;
 }
 const years=[...new Set(rows.map(r=>r.ano))].sort();
 configureOptions($("year-fixed"),(years.length?years:[2022,2023,2024,2025,2026]).map(y=>[y,String(y)]),spec.scope.ano.fixed);
 configureOptions($("period-fixed"),[1,2,3,4,5,6].map(p=>[p,p+"º bimestre"]),spec.scope.bimestre.fixed);
 $("year-mode").value=spec.scope.ano.mode;
 $("period-mode").value=spec.scope.bimestre.mode;
 $("allow-measure-filter").checked=Boolean(spec.measureFilterable);
 $("show-values").checked=false; // controle legado oculto; Z define os rótulos.
 $("top-n").value=String([0,5,10,15].includes(spec.topN)?spec.topN:10);
 renderMeasureChoices(spec);
 updateScopeVisibility();
}
function renderMeasureChoices(spec){
 const choices=$("measure-choices");choices.replaceChildren();
 for(const [key,label] of E.MEASURES){
  const row=node("label",undefined,"measure-row");
  const input=node("input");input.type="checkbox";input.value=key;
  input.checked=spec.measures.includes(key);
  input.onchange=()=>{const selected=[...choices.querySelectorAll("input:checked")].map(x=>x.value);spec.measures=selected;
    if(selected.length<2&&spec.measureFilterable){spec.measureFilterable=false;$("allow-measure-filter").checked=false}
    renderPreview()};
  row.append(input,node("span",label));choices.append(row)
 }
}
// Escopo por dimensão do cubo: fixo, filtrável no produto ou todos.
function renderGenericScope(spec){
 const host=$("scope-generic");host.replaceChildren();host.hidden=E.isLegacy();
 if(E.isLegacy())return;
 for(const dim of E.scopeDims()){
  const sc=spec.scope[dim]||(spec.scope[dim]={mode:"all",fixed:null});
  const label=node("label",E.DIMENSIONS[dim]);
  const mode=node("select");mode.setAttribute("aria-label","Escopo de "+E.DIMENSIONS[dim]);
  for(const [k,t] of [["all","Todos, sem filtro externo"],["filterable","Filtrável no produto"],["fixed","Fixo: só o valor escolhido"]])mode.add(new Option(t,k));
  mode.value=sc.mode;
  const fixed=node("select");fixed.setAttribute("aria-label",E.DIMENSIONS[dim]+" fixo");
  for(const v of E.sortValues([...new Set(rows.map(r=>r[dim]))]))fixed.add(new Option(v,v));
  if(sc.fixed!=null)fixed.value=String(sc.fixed);
  fixed.hidden=sc.mode!=="fixed";
  mode.onchange=()=>{sc.mode=mode.value;if(sc.mode==="fixed"&&!sc.fixed)sc.fixed=fixed.value;fixed.hidden=sc.mode!=="fixed";renderPreview()};
  fixed.onchange=()=>{sc.fixed=fixed.value;renderPreview()};
  host.append(label,mode,fixed);
 }
}
function updateScopeVisibility(){
 if(E.isLegacy())$("year-fixed").hidden=$("year-mode").value!=="fixed";
 if(E.isLegacy())$("period-fixed").hidden=$("period-mode").value!=="fixed";
 $("top-n").hidden=$("chart-type").value!=="RANKING";
}
function renderContract(chart){
 const root=$("chart-contract");root.replaceChildren();
 const show=(text,style)=>root.append(node("div",text,style));
 if(E.isQuestion(chart)){
  show("Pergunta: "+E.describeQuestion(chart.question),"locked");
  show("Filtros da página: "+(chart.question.pageFilters!==false?"aplicados (exceto nas dimensões filtradas no próprio gráfico)":"ignorados"),chart.question.pageFilters!==false?"editable":"locked");
  show("O cubo responde a pergunta no servidor; o ECharts só desenha. Qualquer dimensão do cubo pode ser usada, inclusive as de muitos valores (contrato, empenho).","");
  return;
 }
 show("X: "+(E.AXES[chart.axes.x]||"?")+" · Y: "+(E.AXES[chart.axes.y]||"?"),"");
 show("Z (rótulo): "+({medida:"Nome da medida",valor:"Valor numérico",rotulo:"Categoria",nenhum:"Nenhum"}[E.zMode(chart)]||"?")+
      " · Cabeçalho: "+(E.DIMENSIONS[chart.axes.header]||{medida:"Medida",nenhum:"Nenhum"}[chart.axes.header]||"?"),"");
 show("Legenda: automática, independente dos eixos. As cores identificam cada série; o mapa de calor usa uma escala.","editable");
 for(const d of E.scopeDims()){
  show(E.fixedBadge(chart,d),chart.scope[d]?.mode==="filterable"?"editable":"locked");
 }
 show("Medidas permitidas: "+(chart.measures.map(m=>E.byKey[m]).filter(Boolean).join(", ")||"Nenhuma"),"locked");
 show("Seletor de medidas no produto: "+(chart.measureFilterable?"Permitido entre essas medidas":"Bloqueado"),chart.measureFilterable?"editable":"locked");
}
function renderPreview(){
 if(!editing)return;
 renderContract(editing);
 previewChart(editing);
 const issues=E.validate(editing);
 if(issues.length)status("Configuração incompleta: "+issues.join("; "),true);
 else status("Gráfico configurado. Escopos fixos não aceitam alterações pelos filtros do Editor Visual.");
}
function updateBinding(){
 if(!editing)return;
 editing.type=$("chart-type").value;
 if(E.isQuestion(editing)){
  editing.title=$("chart-title").value.trim()||"Gráfico sem nome";
  const obj=object(state.selected);if(obj&&obj.chart===editing)obj.title=editing.title;
  // não redesenha o painel aqui: mudar o nome não altera a pergunta, e redesenhar no meio de um clique o perderia
  renderPreview();return;
 }
 editing.axes.x=$("axis-x").value;
 editing.axes.y=$("axis-y").value;
 editing.axes.z=$("axis-z").value;
 editing.labelSchema=2;
 editing.axes.header=$("axis-header").value;
 editing.title=$("chart-title").value.trim()||"Gráfico sem nome";
 if(E.isLegacy()){
  editing.scope.ano.mode=$("year-mode").value;
  editing.scope.ano.fixed=Number($("year-fixed").value);
  editing.scope.bimestre.mode=$("period-mode").value;
  editing.scope.bimestre.fixed=Number($("period-fixed").value);
 }
 editing.measureFilterable=$("allow-measure-filter").checked&&editing.measures.length>1;
 editing.showLabels=false; // Z define os rótulos e a legenda é automática.
 editing.topN=Number($("top-n").value);
 const obj=object(state.selected);
 if(obj&&obj.chart===editing)obj.title=editing.title;
 updateScopeVisibility();renderPreview();
}
// Painel "Pergunta do gráfico": o que medir, por quais dimensões, séries, filtros, ordem e limite.
function renderQuestionUI(spec){
 const cube=!E.isLegacy();
 $("question-mode").hidden=!cube;
 for(const radio of document.querySelectorAll('input[name="chart-mode"]')){
  radio.checked=(radio.value==="question")===Boolean(spec.question);
  radio.onchange=()=>{if(!editing||!radio.checked)return;checkpoint();
   if(radio.value==="question"){editing.question=editing._question||E.newQuestion({measures:[{calc:"measure",key:editing.measures?.[0]||E.MEASURES[0]?.[0]}]});
    editing.axes.z=editing.axes.z||"nenhum";}
   else{editing._question=editing.question;delete editing.question}
   fillChartEditor(editing);renderPreview()};
 }
 $("classic-panel").hidden=cube&&Boolean(spec.question);
 $("question-panel").hidden=!(cube&&spec.question);
 $("question-hints").hidden=!(cube&&spec.question);$("classic-hints").hidden=cube&&Boolean(spec.question);
 const emPergunta=cube&&Boolean(spec.question);
 document.querySelector('label[for="chart-type"]').hidden=emPergunta;$("chart-type").hidden=emPergunta;
 if(cube&&spec.question)renderQuestionPanel(spec);
}
function questionDimOptions(extra=[]){
 const fmtN=n=>n==null?"":" ("+Number(n).toLocaleString("pt-BR")+")";
 return [...extra,...E.allDims().map(d=>[d.key,d.label+fmtN(d.cardinality)])];
}
const QSEL=(label,options,value,onchange,aria)=>{const wrap=node("label",label);const sel=node("select");sel.setAttribute("aria-label",aria||label);
 for(const [k,t] of options)sel.add(new Option(t,k));sel.value=value??"";sel.onchange=()=>onchange(sel.value);wrap.append(sel);return wrap};
function measureCode(m){if(!m)return "";if(m.calc==="count")return "count";if(m.calc==="distinct")return "distinct:"+(m.of?.[0]||"");
 return (m.share?"share":m.calc==="avg"?"avg":"measure")+":"+m.key}
function measureFromCode(code,prev){
 if(!code)return null;
 const [kind,key]=code.split(":");
 if(kind==="count")return {calc:"count"};
 if(kind==="distinct"){const keep=(prev?.calc==="distinct"?(prev.of||[]).slice(1):[]).filter(d=>d!==key);
  const yr=E.yearDim();const of=[key,...(keep.length?keep:(yr&&yr!==key&&!PERIODO_TEMPO.test(key)?[yr]:[]))];return {calc:"distinct",of}}
 return {calc:kind==="avg"?"avg":"measure",key,...(kind==="share"?{share:true}:{})};
}
function applyQuestionTemplate(spec,name){
 const q=spec.question,dims=E.allDims(),time=E.yearDim();
 const cat=(dims.find(d=>d.kind==="dimensao"&&d.part==="codigo"&&dims.some(x=>x.group===d.group&&x.part==="descricao"))||
  dims.find(d=>d.kind==="dimensao"&&d.part==="descricao")||dims.find(d=>!/^tempo$/.test(d.kind)))?.key;
 const set=(type,patch)=>{spec.type=type;Object.assign(q,{splitBy:null,filters:q.filters||{},sort:{by:"m0",desc:true},limit:{n:0,within:[],others:false}},patch)};
 if(name==="evolucao")set("BAR",{groupBy:[time||cat],sort:{by:null,desc:false}});
 if(name==="maiores")set("RANKING",{groupBy:[cat],limit:{n:10,desc:true,within:[],others:false},skipBlank:true});
 if(name==="maiores_dentro")set("TABLE",{groupBy:[time||cat,cat===time?dims[1]?.key:cat].filter(Boolean),limit:{n:5,desc:true,within:[time||cat],others:false},skipBlank:true});
 if(name==="composicao")set("BAR",{groupBy:[time||cat],splitBy:cat!==time?cat:null,sort:{by:null,desc:false},limit:{n:10,desc:true,within:[],others:true},stack:true});
 if(name==="indicador")set("KPI",{groupBy:[],sort:{by:null,desc:true}});
 configureOptions($("chart-type"),Object.entries(E.TYPES),spec.type);
}
// ---------------------------------------------------------------- Roteiro do gráfico
// 1 Que gráfico? (modelo) · 2 Quais valores? (vários) · 3 Eixo / séries (só o que o modelo pede) · 4 Tipo · Mais opções
const MODELOS=[
 ["evolucao","Valores ao longo do tempo","Ex.: empenhado, liquidado e pago por ano ou por mês"],
 ["anos","Comparar anos mês a mês","Ex.: empenhado de jan a dez, uma linha para cada ano"],
 ["categoria","Comparar valores por categoria","Ex.: empenhado × liquidado por UG, lado a lado"],
 ["ranking","Os maiores (ranking)","Ex.: os 10 maiores contratos"],
 ["composicao","Composição ao longo do tempo","Ex.: valor por ano dividido pelas 10 maiores UGs"],
 ["tabela","Tabela detalhada","Ex.: ano › UG › contrato com os valores"],
 ["indicador","Um número (indicador)","Ex.: total empenhado"],
];
const TIPOS_DO_MODELO={evolucao:[["LINE","Linhas"],["BAR","Colunas lado a lado"],["AREA","Área"]],anos:[["LINE","Linhas"],["BAR","Colunas"]],
 categoria:[["BAR","Colunas lado a lado"],["HORIZONTAL","Barras horizontais"]],ranking:[["RANKING","Barras horizontais"],["BAR","Colunas"]],
 composicao:[["BAR","Colunas empilhadas"],["AREA","Área empilhada"],["LINE","Linhas"]],tabela:[["TABLE","Tabela"]],indicador:[["KPI","Indicador"]]};
const PERIODO_TEMPO=/_(ano|semestre|quadrimestre|trimestre|bimestre|mes|semana)$/;
const dimsTempo=()=>E.allDims().filter(d=>d.kind==="tempo"&&!d.virtual&&PERIODO_TEMPO.test(d.key));
const dimsMesDoAno=()=>E.allDims().filter(d=>d.virtual&&/_mesdoano$/.test(d.key));
const dimsCategoria=()=>E.allDims().filter(d=>d.kind!=="tempo"&&d.part!=="descricao"||(d.part==="descricao"&&!E.allDims().some(x=>x.group===d.group&&x.part==="codigo")));
function aplicarModelo(spec,modelo){
 const q=spec.question,tempo=dimsTempo()[0]?.key||E.yearDim(),cat=dimsCategoria()[0]?.key,mesAno=dimsMesDoAno()[0]?.key;
 const meds=q.measures?.length?q.measures:[{calc:"measure",key:E.MEASURES[0]?.[0]}];
 const base={measures:meds,filters:q.filters||{},pageFilters:q.pageFilters!==false,skipBlank:false,splitBy:null,stack:true,
  sort:{by:null,desc:false},limit:{n:0,within:[],others:false}};
 const pick=(...xs)=>xs.find(x=>x&&E.allDims().some(d=>d.key===x));
 const conf={
  evolucao:{groupBy:[pick(q.groupBy?.[0]&&PERIODO_TEMPO.test(q.groupBy[0])?q.groupBy[0]:null,tempo)]},
  anos:{groupBy:[mesAno],splitBy:mesAno?mesAno.replace(/_mesdoano$/,"_ano"):null,stack:false},  // anos lado a lado
  categoria:{groupBy:[cat],sort:{by:"m0",desc:true},limit:{n:10,desc:true,within:[],others:false},skipBlank:true},
  ranking:{measures:meds.slice(0,1),groupBy:[cat],sort:{by:"m0",desc:true},limit:{n:10,desc:true,within:[],others:false},skipBlank:true},
  composicao:{measures:meds.slice(0,1),groupBy:[tempo],splitBy:cat,limit:{n:10,desc:true,within:[],others:true}},
  tabela:{groupBy:[tempo,cat].filter(Boolean),sort:{by:null,desc:false}},
  indicador:{measures:meds.slice(0,1),groupBy:[]},
 }[modelo];
 spec.question={...base,...conf,model:modelo};
 spec.type=TIPOS_DO_MODELO[modelo][0][0];
 configureOptions($("chart-type"),Object.entries(E.TYPES),spec.type);
}
function adivinharModelo(q,type){
 if(q.model)return q.model;
 const g=(q.groupBy||[]).filter(Boolean);
 if(type==="KPI")return "indicador";if(type==="TABLE")return "tabela";
 if(g.length===1&&/_mesdoano$/.test(g[0]))return "anos";
 if(g.length===1&&PERIODO_TEMPO.test(g[0]))return q.splitBy?"composicao":"evolucao";
 if(g.length===1)return type==="RANKING"?"ranking":"categoria";
 return "";
}
function renderQuestionPanel(spec){
 const root=$("question-panel"),q=spec.question;root.replaceChildren();
 const changed=()=>{renderQuestionPanel(spec);renderPreview()};
 const modelo=adivinharModelo(q,spec.type);
 // 1. modelo
 root.append(node("h3","1. Que gráfico você quer?"));
 const grid=node("div",undefined,"qmodels");
 for(const [k,t,ex] of MODELOS){const b=node("button",undefined,"qmodel"+(modelo===k?" on":""));b.type="button";b.setAttribute("aria-pressed",String(modelo===k));
  b.append(node("b",t),node("small",ex));b.onclick=()=>{checkpoint();aplicarModelo(spec,k);changed()};grid.append(b)}
 root.append(grid);
 if(!modelo)root.append(node("div","Este gráfico foi montado livremente; escolha um modelo acima ou ajuste em “Mais opções”.","hint"));
 // 2. valores (vários)
 const um=["ranking","composicao","indicador"].includes(modelo);
 root.append(node("h3",um?"2. Qual valor?":"2. Quais valores? (pode marcar vários)"));
 if(um&&q.measures.length>1)root.append(node("div","Este modelo mostra um valor; os demais foram ignorados.","hint"));
 const lista=node("div",undefined,"qvals");
 const calcDe=k=>q.measures.find(m=>m.key===k&&m.calc!=="count"&&m.calc!=="distinct");
 for(const [k,l] of E.MEASURES){
  const atual=calcDe(k),row=node("div",undefined,"qval");
  const c=node("input");c.type=um?"radio":"checkbox";c.name="qval";c.checked=Boolean(atual);c.setAttribute("aria-label","Valor "+l);
  c.onchange=()=>{checkpoint();if(um)q.measures=[{calc:"measure",key:k}];else if(c.checked)q.measures=[...q.measures,{calc:"measure",key:k}];
   else q.measures=q.measures.filter(m=>m!==atual);if(!q.measures.length)q.measures=[{calc:"measure",key:k}];changed()};
  const lab=node("label");lab.append(c,node("span",l));row.append(lab);
  if(atual&&E.somavel(k)){const sel=node("select");sel.setAttribute("aria-label","Cálculo de "+l);
   for(const [v,t] of [["soma","Soma"],["media","Média por lançamento"],["pct","% do total"]])sel.add(new Option(t,v));
   sel.value=atual.share?"pct":atual.calc==="avg"?"media":"soma";
   sel.onchange=()=>{atual.calc=sel.value==="media"?"avg":"measure";if(sel.value==="pct")atual.share=true;else delete atual.share;changed()};row.append(sel)}
  lista.append(row);
 }
 // contagens
 const contagens=q.measures.filter(m=>m.calc==="count"||m.calc==="distinct");
 for(const m of contagens){const row=node("div",undefined,"qval");
  row.append(node("span",m.calc==="count"?"Quantidade de lançamentos":"Nº de "+(m.of||[]).map(E.dimLabel).join(" + ")+" (distintos)"));
  const x=node("button","Remover","secondary");x.onclick=()=>{q.measures=q.measures.filter(y=>y!==m);if(!q.measures.length)q.measures=[{calc:"measure",key:E.MEASURES[0][0]}];changed()};row.append(x);lista.append(row)}
 root.append(lista);
 root.append(QSEL("Contar algo (quantidades)",[["","+ adicionar uma contagem…"],["count","Quantidade de lançamentos"],
  ...E.allDims().filter(d=>d.kind!=="tempo").map(d=>["distinct:"+d.key,"Nº de "+d.label+" (distintos)"])],"",v=>{if(!v)return;checkpoint();
  const m=measureFromCode(v);q.measures=um?[m]:[...q.measures,m];changed()},"Adicionar contagem"));
 for(const m of contagens.filter(m=>m.calc==="distinct")){
  const box=node("div",undefined,"qof");box.append(node("span","Nº de "+E.dimLabel(m.of[0])+": contar combinado com"));
  for(const d of E.allDims().filter(d=>d.key!==m.of[0]&&!d.virtual&&(d.kind!=="tempo"||/_ano$/.test(d.key)))){const l=node("label");const c=node("input");c.type="checkbox";c.checked=(m.of||[]).includes(d.key);
   c.onchange=()=>{m.of=[m.of[0],...E.allDims().filter(x=>x.key!==m.of[0]&&(x.key===d.key?c.checked:(m.of||[]).includes(x.key))).map(x=>x.key)];changed()};
   l.append(c,node("span",d.label));box.append(l)}
  root.append(box);
 }
 // 3. eixo e séries, conforme o modelo
 const opt=(list,extra=[])=>[...extra,...list.map(d=>[d.key,d.label])];
 if(modelo&&modelo!=="indicador")root.append(node("h3","3. Como organizar"));
 if(modelo==="evolucao"||modelo==="composicao")root.append(QSEL("Tempo no eixo X",opt(dimsTempo()),q.groupBy[0]||"",v=>{q.groupBy=[v];changed()},"Tempo no eixo X"));
 if(modelo==="anos"){
  root.append(QSEL("Meses (jan–dez) de qual data",opt(dimsMesDoAno()),q.groupBy[0]||"",v=>{q.groupBy=[v];q.splitBy=v.replace(/_mesdoano$/,"_ano");changed()},"Meses de qual data"));
  root.append(node("div","Cada ano vira uma linha (ou coluna). Com mais de um valor, cada valor tem uma linha por ano (ex.: “Empenhado · 2025”). Para comparar só alguns anos, use “Filtrar por” em Mais opções.","hint"));
 }
 if(modelo==="categoria"||modelo==="ranking")root.append(QSEL("Categoria no eixo",opt(dimsCategoria()),q.groupBy[0]||"",v=>{q.groupBy=[v];changed()},"Categoria no eixo"));
 if(modelo==="composicao")root.append(QSEL("Dividir em cores por",opt(dimsCategoria()),q.splitBy||"",v=>{q.splitBy=v;changed()},"Dividir em cores por"));
 if(modelo==="tabela"){
  const g=q.groupBy;for(const i of [0,1,2]){if(i>g.filter(Boolean).length)break;
   root.append(QSEL(i?"Depois por":"Linhas da tabela por",questionDimOptions([["",i?"—":"Escolha…"]]),g[i]||"",v=>{if(v)g[i]=v;else g.splice(i);q.groupBy=g.filter(Boolean);changed()},"Nível "+(i+1)+" da tabela"))}
 }
 if(["categoria","ranking","composicao"].includes(modelo)){
  const row=node("div",undefined,"qrow");const lim=q.limit||(q.limit={n:0});
  row.append(QSEL(modelo==="composicao"?"Quantas cores":"Quantos itens",[["5","5 maiores"],["10","10 maiores"],["15","15 maiores"],["20","20 maiores"],["0","Todos"]],String(lim.n||0),
   v=>{lim.n=Number(v);lim.desc=true;if(modelo!=="composicao")q.sort={by:Number(v)?"m0":null,desc:true};changed()},"Quantos itens"));
  root.append(row);
  if(lim.n>0){const l=node("label",undefined,"checkline");const c=node("input");c.type="checkbox";c.checked=Boolean(lim.others);c.onchange=()=>{lim.others=c.checked;changed()};
   l.append(c,node("span"," Juntar o restante em “Demais”"));root.append(l)}
 }
 // 4. tipo de gráfico compatível
 if(modelo&&TIPOS_DO_MODELO[modelo].length>1){
  root.append(node("h3","4. Como desenhar"));
  const tipos=node("div",undefined,"qtypes");
  for(const [t,l] of TIPOS_DO_MODELO[modelo]){const b=node("button",l,"qtype"+(spec.type===t&&(modelo!=="composicao"||(t==="LINE")===(q.stack===false)||t!=="LINE")?" on":""));b.type="button";
   b.onclick=()=>{spec.type=t;if(modelo==="composicao")q.stack=t!=="LINE";configureOptions($("chart-type"),Object.entries(E.TYPES),t);changed()};tipos.append(b)}
  root.append(tipos);
 }
 root.append(node("div","Em palavras: "+E.describeQuestion(q),"qwords"));
 // mais opções (ajuste livre, filtros, ordem, rótulos)
 const mais=node("details",undefined,"qmore");mais.append(node("summary","Mais opções: filtros, ordem, rótulos e ajuste livre"));
 mais.open=Boolean(spec._maisAberto);mais.ontoggle=()=>{spec._maisAberto=mais.open};
 renderQuestionFree(spec,mais,changed);
 root.append(mais);
}
function renderQuestionFree(spec,root,changed){
 const q=spec.question,dims=E.allDims();
 // filtros
 root.append(node("h3","Filtros deste gráfico"));
 q.filters=q.filters||{};
 const chips=node("div",undefined,"qchips");
 for(const [d,v] of Object.entries(q.filters)){const vals=E.filterValues(v);if(!vals.length)continue;
  const c=node("span",undefined,"qchip");c.append(node("span",E.dimLabel(d)+" = "+(vals.length>3?vals.slice(0,3).join(", ")+" +"+(vals.length-3):vals.join(", "))));
  const x=node("button","×");x.title="Remover filtro";x.onclick=()=>{delete q.filters[d];changed()};c.append(x);chips.append(c)}
 if(chips.childNodes.length)root.append(chips);else root.append(node("div","Nenhum filtro fixo.","hint"));
 root.append(QSEL("Filtrar por",questionDimOptions([["","Escolha a dimensão…"]]),"",v=>{if(v)openFilterValues(spec,v,root,changed)},"Adicionar filtro"));
 const pf=node("label",undefined,"checkline");const pc=node("input");pc.type="checkbox";pc.checked=q.pageFilters!==false;pc.onchange=()=>{q.pageFilters=pc.checked;changed()};
 pf.append(pc,node("span"," Obedecer aos filtros da página"));root.append(pf);
 const sb=node("label",undefined,"checkline");const sc=node("input");sc.type="checkbox";sc.checked=Boolean(q.skipBlank);sc.onchange=()=>{q.skipBlank=sc.checked;changed()};
 sb.append(sc,node("span"," Ignorar valores em branco (não informado)"));root.append(sb);
 // rótulo
 root.append(QSEL("Rótulo sobre os dados",[["nenhum","Nenhum"],["valor","Valor"],["rotulo","Nome da categoria"],["medida","Nome da série/valor"]],E.zMode(spec),v=>{spec.axes.z=v;spec.labelSchema=2;changed()},"Rótulo sobre os dados"));
 // ajuste livre
 root.append(node("h3","Ajuste livre das dimensões"));
 root.append(node("div","Mexer aqui transforma o gráfico em “livre” (sem modelo).","hint"));
 const livre=()=>{delete q.model};
 q.groupBy=q.groupBy||[];const g=q.groupBy;
 const lv=node("div",undefined,"qlevels");
 for(const i of [0,1,2]){if(i>g.filter(Boolean).length)break;
  lv.append(QSEL(i?"Depois por":"Eixo (agrupar por)",questionDimOptions([["",i?"—":(spec.type==="KPI"?"Nenhum (total)":"Escolha…")]]),g[i]||"",v=>{livre();
   if(v)g[i]=v;else g.splice(i);q.groupBy=g.filter(Boolean);if(q.limit?.within?.length)q.limit.within=q.limit.within.filter(d=>q.groupBy.includes(d));changed()},"Nível "+(i+1)+" do eixo"))}
 root.append(lv);
 root.append(QSEL("Séries / cor por",questionDimOptions([["","Nenhuma (uma cor por valor)"]]),q.splitBy||"",v=>{livre();q.splitBy=v||null;changed()},"Séries por"));
 if(q.splitBy){const l=node("label",undefined,"checkline");const c=node("input");c.type="checkbox";c.checked=q.stack!==false;c.onchange=()=>{q.stack=c.checked;changed()};
  l.append(c,node("span"," Empilhar as séries"));root.append(l)}
 q.limit=q.limit||{n:0,within:[],others:false};
 const lim=q.limit,menores=lim.desc!==undefined?lim.desc===false:Boolean(q.sort?.by&&q.sort.desc===false),show=lim.n>0?(menores?"bottom":"top"):"all";
 const row=node("div",undefined,"qrow");
 row.append(QSEL("Mostrar",[["all","Todos"],["top","Os N maiores"],["bottom","Os N menores"]],show,v=>{livre();
  if(v==="all"){lim.n=0}else{lim.n=lim.n||10;lim.desc=v==="top";if(!q.splitBy)q.sort={by:"m0",desc:v==="top"}}changed()},"Mostrar"));
 if(lim.n>0){const l=node("label","N");const n=node("input");n.type="number";n.min="1";n.max="100";n.value=String(lim.n);n.setAttribute("aria-label","Quantidade N");
  n.onchange=()=>{lim.n=Math.max(1,Math.min(100,Number(n.value)||10));changed()};l.append(n);row.append(l)}
 else row.append(QSEL("Ordem",[["natural","Natural do eixo (tempo, nome)"],["desc","Maior valor primeiro"],["asc","Menor valor primeiro"]],
  !q.sort?.by?"natural":q.sort.desc===false?"asc":"desc",v=>{q.sort=v==="natural"?{by:null,desc:false}:{by:"m0",desc:v==="desc"};changed()},"Ordem"));
 root.append(row);
 if(lim.n>0){
  const gb=q.groupBy.filter(Boolean),opts=[["total",q.splitBy?"nas séries: as N maiores "+E.dimLabel(q.splitBy):"no total"]];
  for(let i=1;i<gb.length;i++)opts.push(["w"+i,"dentro de cada "+gb.slice(0,i).map(E.dimLabel).join(" › ")]);
  root.append(QSEL("Onde contar o limite",opts,(lim.within||[]).length?"w"+lim.within.length:"total",v=>{livre();lim.within=v==="total"?[]:gb.slice(0,Number(v.slice(1)));changed()},"Onde contar o limite"));
  const l=node("label",undefined,"checkline");const c=node("input");c.type="checkbox";c.checked=Boolean(lim.others);c.onchange=()=>{lim.others=c.checked;changed()};
  l.append(c,node("span"," Juntar o restante em “Demais”"));root.append(l);
 }
 void dims;
}
function openFilterValues(spec,dim,root,changed){
 const q=spec.question,box=node("div",undefined,"qvalues");
 const search=node("input");search.type="search";search.placeholder="Procurar valor…";search.setAttribute("aria-label","Procurar valor de "+E.dimLabel(dim));
 const list=node("div");box.append(search,list);
 const ok=node("button","Aplicar filtro","primary");const cancel=node("button","Cancelar","secondary");
 const bar=node("div",undefined,"inline-actions");bar.append(ok,cancel);
 root.append(node("div",E.dimLabel(dim)+": marque os valores","small"),box,bar);
 const chosen=new Set(E.filterValues(q.filters[dim]));let values=[];
 const draw=()=>{list.replaceChildren();const t=search.value.trim().toLowerCase();
  for(const v of values.filter(v=>!t||v.label.toLowerCase().includes(t)).slice(0,300)){const l=node("label");const c=node("input");c.type="checkbox";
   c.checked=chosen.has(v.key);c.onchange=()=>{c.checked?chosen.add(v.key):chosen.delete(v.key)};l.append(c,node("span",v.label));list.append(l)}};
 search.oninput=draw;
 list.append(node("div","Carregando valores…","small muted"));
 askRaw({measures:[{calc:"count"}],groupBy:[dim],sort:{by:null,desc:false}}).then(res=>{
  const info=res.dimensions[0];
  values=res.rows.map(r=>({key:String(r[dim]??""),label:String(r[dim]??"")+(info?.desc&&r[info.desc]?" — "+r[info.desc]:"")}));
  if(PERIODO_TEMPO.test(dim))values.reverse();draw()}).catch(e=>{list.replaceChildren(node("div","Erro: "+e.message,"small"))});
 ok.onclick=()=>{checkpoint();if(chosen.size)q.filters[dim]=[...chosen];else delete q.filters[dim];changed()};
 cancel.onclick=()=>changed();
}
function exampleChart(title,type,measures,width,opts={}){
 const chart=E.createChart(newId(),{title,type,measures,width,
    axes:opts.axes||{x:"bimestre",y:"valor",z:"medida",header:"ano"},
    scope:{
      ano:{mode:opts.yearMode||"fixed",fixed:opts.year??2025},
      bimestre:{mode:opts.periodMode||"all",fixed:opts.period??1}
    },
    measureFilterable:Boolean(opts.measureFilterable),showLabels:Boolean(opts.showLabels),
    height:opts.height||4,topN:opts.topN||10
 });
 return {id:chart.id,type:"chart",title,width,height:chart.height,chart};
}
// Painel inicial a partir do cubo: KPIs das primeiras medidas, evolução e rankings.
function syncSourceTexts(){
 const legacy=E.isLegacy(),hide=(id,h)=>{const n=document.getElementById(id);if(n)n.hidden=h};
 hide("legacy-note",!legacy);hide("legacy-example-note",!legacy);hide("import-previous-lab",!legacy);
 const bt=document.getElementById("add-example");if(bt)bt.textContent=legacy?"Montar painel fiscal de exemplo":"Montar painel de exemplo com este cubo";
}
function buildCubeExample(){
 // Painel inicial com perguntas: indicador, evolução, composição por séries e rankings.
 const dims=E.allDims(),meds=E.MEASURES.map(x=>x[0]);
 const valor=meds.find(k=>k!=="lancamentos")||meds[0];
 const time=E.yearDim(),mes=dims.find(d=>/_mes$/.test(d.key))?.key;
 const acha=re=>dims.find(d=>d.part!=="descricao"&&(re.test(d.group||"")||re.test(d.label)))?.key;
 const cat=acha(/unidade|gestora|\bug\b|órgão|orgao|secretaria/i)||
   (dims.find(d=>d.kind==="dimensao"&&d.part==="codigo"&&dims.some(x=>x.group===d.group&&x.part==="descricao"))||dims.find(d=>d.kind==="dimensao"))?.key;
 const contrato=acha(/contrato/i),empenho=acha(/empenho/i);
 const V=[{calc:"measure",key:valor}];
 const mk=(title,type,width,question,height=4)=>{const c=E.createChart(newId(),{title,type,width,height,measures:[valor],question:E.newQuestion(question)});
   c.axes.z=type==="KPI"?"nenhum":"nenhum";return {id:c.id,type:"chart",title,width,height:c.height,chart:c}};
 const objs=[mk(E.byKey[valor],"KPI",4,{measures:V,groupBy:[]},2)];
 if(empenho)objs.push(mk("Quantidade de empenhos","KPI",4,{measures:[{calc:"distinct",of:[empenho,...(cat?[cat]:[]),...(time?[time]:[])]}],groupBy:[]},2));
 const valores=meds.filter(k=>k!=="lancamentos"&&k!=="saldo").slice(0,3);
 if(time&&valores.length>1)objs.push(mk(valores.map(k=>E.byKey[k]).join(" × ")+" por ano","BAR",12,
   {measures:valores.map(k=>({calc:"measure",key:k})),groupBy:[time],sort:{by:null,desc:false},model:"evolucao"},5));
 if(time)objs.push(mk("Evolução por "+E.dimLabel(mes||time).toLowerCase(),"LINE",mes?12:4,{measures:valores.length>1?valores.map(k=>({calc:"measure",key:k})):V,groupBy:[mes||time],sort:{by:null,desc:false},model:"evolucao"}));
 const mesAno=dimsMesDoAno()[0]?.key;
 if(mesAno)objs.push(mk("Comparar anos mês a mês — "+E.byKey[valor],"LINE",12,{measures:V,groupBy:[mesAno],splitBy:mesAno.replace(/_mesdoano$/,"_ano"),sort:{by:null,desc:false},model:"anos",stack:false},5));
 if(time&&cat)objs.push(mk("Valor por ano, por "+E.dimLabel(cat).replace(/ \(código\)$/,"")+" (10 maiores)","BAR",12,
   {measures:V,groupBy:[time],splitBy:cat,sort:{by:null,desc:false},limit:{n:10,desc:true,others:true},stack:true},5));
 if(contrato)objs.push(mk("Maiores contratos"+(time?" — último ano":""),"RANKING",6,{measures:V,groupBy:[contrato],limit:{n:10},skipBlank:true,
   filters:time?{[time]:[]}:{}},5));
 if(cat&&empenho)objs.push(mk(E.dimLabel(cat).replace(/ \(código\)$/,"")+" com mais empenhos","RANKING",6,
   {measures:[{calc:"distinct",of:[empenho,...(time?[time]:[])]}],groupBy:[cat],limit:{n:10},skipBlank:true},5));
 if(time&&cat&&contrato)objs.push(mk("Maior contrato de cada ano","TABLE",12,{measures:V,groupBy:[time,cat,contrato],limit:{n:1,within:[time]},skipBlank:true},4));
 state.objects=objs;
 state.objects.unshift({id:newId(),type:"filter_panel",title:"Filtros do painel",dimensions:E.scopeDims().slice(0,4),width:12,height:2});
 state.filters={};
 state.selected=state.objects.find(o=>o.type==="chart")?.id||null;
 showScreen("visual");
 // "último ano" do ranking de contratos: pergunta ao cubo quais anos existem
 const rk=objs.find(o=>o.chart?.question?.filters&&time in o.chart.question.filters);
 if(rk&&time)askRaw({measures:[{calc:"count"}],groupBy:[time],sort:{by:null,desc:false}}).then(r=>{
   const anos=r.rows.map(x=>String(x[time])).filter(a=>/^\d{4}$/.test(a));
   if(anos.length){rk.chart.question.filters[time]=[anos[anos.length-1]];rk.title=rk.chart.title="Maiores contratos — "+anos[anos.length-1];renderCanvas()}
 }).catch(()=>{});
 status("Painel inicial criado com perguntas ao cubo "+(activeCube?.name||"")+". Abra um gráfico no ECharts para ver e mudar a pergunta.");
}
async function importPreviousLab(){
 if(OFFICIAL_PREVIEW)return;
 if(!OFFICIAL_PRODUCT_ID){
  status("Salve primeiro o cadastro do novo produto para importar o painel experimental.",true);
  return;
 }
 if(state.objects.length&&!confirm(
  "Importar o painel de teste da antiga 8507 e substituir apenas o rascunho deste produto? "+
  "Os layouts anteriores e o rascunho experimental original permanecerão guardados."
 ))return;
 try{
  const imported=await requestJSON("/api/visual-8507/lab-draft");
  if(!draftValid(imported))throw Error("Rascunho experimental em formato incompatível");
  checkpoint();
  applyDraft(JSON.parse(JSON.stringify(imported)));
  cacheDraft(snapshotDraft(),false);
  showScreen("visual");
  status("Painel da antiga 8507 importado para esta ficha. Clique em Salvar produto para confirmar.");
 }catch(error){
  status("Não foi possível importar o painel experimental: "+error.message,true);
 }
}
function buildExample(){
 if(state.objects.length&&!confirm("Substituir o rascunho atual da 8507 pelo painel de exemplo? A versão 8506 não será modificada."))return;
 checkpoint();
 if(!E.isLegacy()){buildCubeExample();return}
 const a=E.MEASURES;
 const revenue=a[0][0],committed=a[1][0],liquidated=a[2][0],paid=a[3][0];
 state.objects=[
   exampleChart("Receita de 2025 · fixa","KPI",[revenue],4,{year:2025,periodMode:"all"}),
   exampleChart("Empenhado · 2025","KPI",[committed],4,{year:2025,periodMode:"all"}),
   exampleChart("Pago · 2025","KPI",[paid],4,{year:2025,periodMode:"all"}),
   exampleChart("Execução por bimestre","BAR",[committed,liquidated,paid],6,
     {yearMode:"filterable",periodMode:"all",measureFilterable:true,showLabels:false}),
   exampleChart("Ranking de bimestres (liquidado)","RANKING",[liquidated],6,
     {year:2025,periodMode:"all",showLabels:true,topN:6,height:5}),
   exampleChart("Evolução das despesas","LINE",[committed,liquidated,paid],12,
     {yearMode:"filterable",periodMode:"all",measureFilterable:true,showLabels:true}),
   exampleChart("Pontos por bimestre","POINTS",[committed,liquidated,paid],12,
     {yearMode:"filterable",periodMode:"all",measureFilterable:true,showLabels:true})
 ];
 state.objects.unshift({id:newId(),type:"filter",dimension:"ano",title:"Ano (somente gráficos filtráveis)",width:4,height:1});
 state.objects.unshift({id:newId(),type:"measure_filter",title:"Selecionar medida permitida",width:4,height:1});
 state.filters={};
 state.selected=state.objects.find(o=>o.type==="chart")?.id||null;
 showScreen("visual");
 status("Painel experimental criado. A Receita 2025 é fixa; os gráficos de execução e evolução permitem filtrar Ano.");
}
function officialDraftCacheKey(){
 return OFFICIAL_PRODUCT_ID?"bi-factory-seppe-oficial-8507-"+OFFICIAL_PRODUCT_ID:null;
}
function snapshotDraft(){
 const snap={version:1,objects:state.objects,filters:state.filters,selected:state.selected};
 if(activeCube)snap.cube={project_id:activeCube.project_id,id:activeCube.id};
 return snap;
}
function draftValid(payload){
 return payload?.version===1&&Array.isArray(payload.objects)&&
   payload.objects.length<=100&&payload.filters&&typeof payload.filters==="object";
}
function cacheDraft(payload,synced=false){
 if(!draftValid(payload))return false;
 try{
  const key=officialDraftCacheKey();
  if(!key||OFFICIAL_PREVIEW)return false;
  localStorage.setItem(key,JSON.stringify({
   payload,updatedAt:new Date().toISOString(),synced:Boolean(synced)
  }));
  return true;
 }catch(error){return false}
}
function recoverDraft(){
 try{
  const key=officialDraftCacheKey();
  if(!key||OFFICIAL_PREVIEW)return null;
  const entry=JSON.parse(localStorage.getItem(key)||"null");
  return entry&&draftValid(entry.payload)?entry:null;
 }catch(error){return null}
}
function applyDraft(saved){
 state={version:1,objects:saved.objects,filters:saved.filters||{},selected:saved.selected||null};
}
async function saveLab(){
 if(OFFICIAL_PREVIEW){status("Visualização somente leitura; retorne à ficha para editar.",true);return}
 const payload=snapshotDraft();
 if(!draftValid(payload)){status("Painel inválido para salvar.",true);return}
 const cached=cacheDraft(payload,false);
 if(window.parent!==window){
  // Cadastro de produto novo e gravação associada ao ID são responsabilidade
  // da ficha oficial, garantindo consistência entre metadados e objetos visuais.
  window.parent.postMessage({type:"bi-factory:official-save-request",
    product:OFFICIAL_PRODUCT_ID,layout:payload},location.origin);
  status("Salvando o produto no catálogo oficial…");
  return;
 }
 if(!OFFICIAL_PRODUCT_ID){status("Abra o editor pela ficha do produto para salvar.",true);return}
 try{
  const response=await fetch(officialEndpoint(),{
    method:"PUT",cache:"no-store",
    headers:{"Content-Type":"application/json","Accept":"application/json"},
    body:JSON.stringify(payload)
  });
  const info=await response.json().catch(()=>({}));
  if(!response.ok||!info.ok)throw Error(info.error||"HTTP "+response.status);
  cacheDraft(payload,true);
  status("Produto salvo com sucesso: "+info.objects+" objetos.");
 }catch(error){
  status(cached?"Falha no servidor. Cópia temporária neste navegador: "+error.message:
    "Falha ao salvar produto: "+error.message,true);
 }
}
window.addEventListener("message",event=>{
 if(event.origin!==location.origin||event.source!==window.parent)return;
 if(event.data?.type==="bi-factory:official-save-result"||
    event.data?.type==="bi-factory:save-result"){
  if(event.data.ok){
   if(event.data.product)OFFICIAL_PRODUCT_ID=event.data.product;
   cacheDraft(snapshotDraft(),true);
   status("Produto e Editor Visual salvos no catálogo oficial.");
  }else status("Erro ao salvar: "+(event.data.message||"Falha desconhecida"),true);
 }
});
async function loadOfficialState(){
 if(!OFFICIAL_PRODUCT_ID)return {version:1,objects:[],filters:{},selected:null};
 const stored=await requestJSON(officialEndpoint());
 if(draftValid(stored))return stored;
 if(stored!==null&&stored!==undefined){
  throw Error("Layout oficial do produto está em formato incompatível; não será substituído.");
 }
 const legacy=await requestJSON(OFFICIAL_SCOPE+
   encodeURIComponent(OFFICIAL_PRODUCT_ID)+"/layout");
 if(!legacy)return {version:1,objects:[],filters:{},selected:null};
 if(legacy.schema!=="bi-factory-editor-poc-v1"||
    !window.BI8507Migrate?.migrateLegacy)
  throw Error("Layout anterior encontrado; é necessário migrá-lo antes de editar.");
 const migrated=window.BI8507Migrate.migrateLegacy(legacy,E);
 if(migrated.warnings.length)window.__biOfficialMigrationWarnings=migrated.warnings;
 window.__biOfficialMigrated=true;
 return migrated.state;
}
async function requestJSON(path,retries=2){
 let lastError=null;
 for(let attempt=0;attempt<=retries;attempt++){
  try{
   const response=await fetch(path,{cache:"no-store",headers:{"Accept":"application/json"}});
   let payload;
   try{payload=await response.json()}catch(_){throw Error(path+" retornou uma resposta não JSON (HTTP "+response.status+")")}
   if(!response.ok){
    const message=payload?.error||"HTTP "+response.status;
    if([502,503,504].includes(response.status)&&attempt<retries){
     await new Promise(resolve=>setTimeout(resolve,450*(attempt+1)));
     continue;
    }
    throw Error(path+": "+message+" (HTTP "+response.status+")");
   }
   return payload;
  }catch(error){
   lastError=error;
   if(attempt<retries&&/network|fetch|502|503|504/i.test(String(error?.message||error))){
    await new Promise(resolve=>setTimeout(resolve,450*(attempt+1)));
    continue;
   }
   throw error;
  }
 }
 throw lastError||Error("Falha desconhecida na consulta "+path);
}
async function loadCubeRows(ref){
 const [pid,cid]=ref.split("/");
 const payload=await requestJSON("/api/projects/"+encodeURIComponent(pid)+"/cubes/"+encodeURIComponent(cid)+"/editor-rows");
 E.configure(payload.model);
 syncSourceTexts();
 activeCube={project_id:pid,id:cid,name:payload.cube?.name||cid};
 return E.normalizedRows(payload);
}
async function loadLab(){
 const storedFirst=await Promise.allSettled([loadOfficialState()]);
 const savedCube=storedFirst[0].status==="fulfilled"?storedFirst[0].value?.cube:null;
 const cubeRef=CUBE_REF||(savedCube?.project_id&&savedCube?.id?savedCube.project_id+"/"+savedCube.id:null);
 const [stored,fiscal]=[storedFirst[0],...(await Promise.allSettled([cubeRef?loadCubeRows(cubeRef):requestJSON("/api/fiscal")]))];
 let stateIssue="",fiscalIssue="";
 const cached=recoverDraft();
 if(stored.status==="fulfilled"){
  const saved=stored.value;
  if(draftValid(saved)){
   // Um rascunho alterado sem confirmação de gravação no servidor tem prioridade.
   if(cached&&!cached.synced)applyDraft(cached.payload);
   else{applyDraft(saved);cacheDraft(saved,true)}
  }else if(cached){
   applyDraft(cached.payload);
   stateIssue="Estado do servidor inválido; rascunho recuperado deste navegador";
  }else stateIssue="Rascunho remoto indisponível; você pode iniciar um novo painel";
 }else{
  if(cached){
   applyDraft(cached.payload);
   stateIssue="Servidor de rascunhos indisponível; rascunho recuperado deste navegador";
  }else{
   stateIssue="Servidor de rascunhos indisponível ("+
     String(stored.reason?.message||stored.reason)+"). Você pode montar um painel e salvar localmente.";
  }
 }
 if(cubeRef){
  if(fiscal.status==="fulfilled"){
   rows=fiscal.value;
   $("data-status").textContent="Cubo "+activeCube.name+" · "+rows.length.toLocaleString("pt-BR")+" combinações";
  }else{
   fiscalIssue="Cubo "+cubeRef+": "+String(fiscal.reason?.message||fiscal.reason);
   $("data-status").textContent="Cubo indisponível";
  }
 }else if(fiscal.status==="fulfilled"){
  if(Array.isArray(fiscal.value)){
   rows=E.normalizedRows(fiscal.value);
   const valid=new Set(rows.map(r=>r.ano+"-"+r.bimestre));
   $("data-status").textContent=valid.size+" períodos STN · produto oficial";
  }else{
   fiscalIssue="API fiscal não retornou uma lista";
   $("data-status").textContent="Fonte fiscal indisponível";
  }
 }else{
  fiscalIssue=String(fiscal.reason?.message||fiscal.reason);
  $("data-status").textContent="Fonte fiscal indisponível";
 }
 showScreen("visual");
 // Se houve conversão do modelo antigo, não marque como salvo antes
 // de o usuário revisar os atributos e salvar explicitamente no novo formato.
 if(stored.status==="fulfilled"&&draftValid(stored.value)&&!stateIssue&&
    !(cached&&!cached.synced)&&!window.__biOfficialMigrated)cacheDraft(stored.value,true);
 if(OFFICIAL_PREVIEW)setPanelPreview(true);
 if(window.__biOfficialMigrated){
  status("Layout antigo convertido para edição. Origem preservada; revise os gráficos e clique em Salvar produto."+
   (window.__biOfficialMigrationWarnings?.length?
    " Atenção: "+window.__biOfficialMigrationWarnings.slice(0,2).join(" | "):""),true);
 }else if(!stateIssue&&!fiscalIssue){
  status(activeCube?"Editor Visual oficial · cubo "+activeCube.name+": "+Object.keys(E.DIMENSIONS).length+" dimensões e "+E.MEASURES.length+" medidas.":
   "Editor Visual oficial · "+rows.length+" períodos fiscais disponíveis.");
 }else{
  const issues=[stateIssue?"Rascunho: "+stateIssue:"",fiscalIssue?"Dados fiscais: "+fiscalIssue:""].filter(Boolean);
  status("Laboratório parcialmente disponível. "+issues.join(" | "),true);
 }
}
function wire(){
 $("toggle-tools-drawer").onclick=()=>toggleEditorCurtain("tools");
 $("toggle-props-drawer").onclick=()=>toggleEditorCurtain("props");
 $("editor-open-echarts").onclick=()=>$("go-charts").click();
 $("editor-save").onclick=saveLab;
 $("editor-fullscreen").onclick=toggleEditorNativeFullscreen;
 $("editor-toolbar-hide").onclick=()=>collapseEditorToolbar(true);
 $("editor-toolbar-show").onclick=()=>collapseEditorToolbar(false);
 $("go-visual").onclick=()=>showScreen("visual");
 $("go-charts").onclick=()=>{
  const sel=object(state.selected);
  if(sel?.type==="chart")return openChart(sel.id);
  const first=state.objects.find(o=>o.type==="chart");
  if(first)return openChart(first.id);
  addObject("chart",{title:"Novo gráfico"},true);
 };
 $("add-text").onclick=()=>addObject("text",{title:"",text:"",width:6,height:2});
 $("add-title").onclick=()=>addObject("title",{title:"",text:"",width:8,height:1,size:28,bold:true});
 $("add-image").onclick=()=>addObject("image",{title:"Imagem",width:6});
 $("add-chart").onclick=()=>addObject("chart",{title:"Novo gráfico",width:6},true);
 for(const type of SHAPES){
   const btn=$("add-"+type);
   if(btn)btn.onclick=()=>addObject(type,{title:"",width:type==="line"?6:4,height:type==="line"?1:3,
    color:"#259ea6",bg:"transparent",borderColor:"transparent"});
 }
 $("add-filter-panel").onclick=()=>addObject("filter_panel",{
  title:"Filtros do painel",dimensions:E.scopeDims().slice(0,4),width:6,height:2
 });
 $("add-filter").onclick=()=>addObject("filter",{title:"Filtro de dimensão",dimension:defaultDim(),height:1});
 $("add-measure-filter").onclick=()=>addObject("measure_filter",{title:"Seletor de medidas",height:1});
 $("import-previous-lab").onclick=importPreviousLab;
 $("add-example").onclick=buildExample;
 $("visual-undo").onclick=undoVisual;
 $("visual-redo").onclick=redoVisual;
 $("save-lab").onclick=saveLab;
 $("visual-preview").onclick=enterPanelPreview;
 $("exit-panel-preview").onclick=exitPanelPreview;
 $("close-chart-zoom").onclick=closeExpandedChart;
 document.addEventListener("fullscreenchange",()=>{
  const active=document.fullscreenElement===$("visual-page");
  $("editor-fullscreen").setAttribute("aria-pressed",String(active));
  $("editor-fullscreen").textContent=active?"Sair da tela cheia":"Tela cheia";
  if(previewOnly&&!active&&(expandedChartId||zoomEscapeGuard)){
   zoomEscapeGuard=false;
   if(expandedChartId)closeExpandedChart();
   refreshPreviewCharts();
  }else if(previewOnly&&!active)exitPanelPreview();
  else refreshPreviewCharts();
 });
 document.addEventListener("pointerdown",event=>{
  if(!event.target.closest?.(".multi-select"))closeFilterMenus();
  if(currentScreen==="visual"&&!previewOnly){
   if(!event.target.closest?.("#visual-tools-drawer,#toggle-tools-drawer"))setEditorCurtain("tools",false);
   if(!event.target.closest?.("#visual-props-drawer,#toggle-props-drawer"))setEditorCurtain("props",false);
  }
 });
 $("back-to-visual").onclick=()=>{
  if(editing){
   const issues=E.validate(editing);
   if(issues.length){status("A configuração ainda tem pendências: "+issues.join("; "),true);return}
  }
  editing=null;showScreen("visual");
  status("Gráfico atualizado dentro do laboratório. Salve o rascunho para manter as alterações.");
 };
 for(const id of ["axis-x","axis-y","axis-z","axis-header","chart-title",
  "year-mode","year-fixed","period-mode","period-fixed","allow-measure-filter",
  "show-values","top-n"]){
  $(id).addEventListener("change",updateBinding);
 }
 $("chart-type").addEventListener("change",()=>{
   if(!editing)return;
   const type=$("chart-type").value;
   const d=Object.keys(E.DIMENSIONS);
   if(type==="RANKING"||type==="HORIZONTAL"){
     $("axis-x").value="valor";$("axis-y").value=E.isLegacy()?"bimestre":(E.DIMENSIONS[$("axis-y").value]?$("axis-y").value:d[0]);
   }else if(type==="HEATMAP"){
     $("axis-x").value=E.isLegacy()?"ano":d[0];$("axis-y").value=E.isLegacy()?"bimestre":(d[1]||d[0]);
   }else if(type==="SCATTER"){
     $("axis-x").value="valor";$("axis-y").value="valor";
     if(editing.measures.length<2){
       const additional=E.MEASURES.map(m=>m[0]).find(k=>!editing.measures.includes(k));
       if(additional)editing.measures.push(additional);
       for(const checkbox of $("measure-choices").querySelectorAll("input"))
         checkbox.checked=editing.measures.includes(checkbox.value);
     }
   }
   updateBinding();
 });
 $("chart-title").addEventListener("input",updateBinding);
 document.addEventListener("keydown",event=>{
  // Primeiro fecha somente o gráfico ampliado; Esc seguinte sai da visualização.
  if(event.key==="Escape"&&!$("chart-zoom-overlay").hidden){
   event.preventDefault();
   // O navegador pode sair do Fullscreen nativo com Esc; preservar a prévia.
   zoomEscapeGuard=true;
   closeExpandedChart();
   return;
  }
  if(event.key==="Escape"&&document.querySelector(".multi-select[open]")){
   event.preventDefault();
   closeFilterMenus();
   return;
  }
  if(event.key==="Escape"&&previewOnly){
   event.preventDefault();
   if(!OFFICIAL_PREVIEW)exitPanelPreview();
   return;
  }
  if(currentScreen!=="visual"||previewOnly)return;
  if(event.key==="Escape"&&(
    $("visual-tools-drawer").classList.contains("drawer-open")||
    $("visual-props-drawer").classList.contains("drawer-open")
  )){
   setEditorCurtain("tools",false);
   setEditorCurtain("props",false);
   event.preventDefault();
   return;
  }
  if(event.key==="Escape"){state.selected=null;renderCanvas();renderProperties();return}
  const target=event.target;
  if(target?.closest?.('input,textarea,select,[contenteditable="true"]'))return;
  if((event.key==="Delete"||event.key==="Backspace")&&state.selected){
   event.preventDefault();deleteObject(state.selected);
  }
  const arrows={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
  if(arrows[event.key]&&state.selected){
   const item=object(state.selected);
   if(item){
    event.preventDefault();
    checkpoint();
    const speed=event.shiftKey?10:1;
    item.x=bounded(item.x+arrows[event.key][0]*speed,-4000,15000,12);
    item.y=bounded(item.y+arrows[event.key][1]*speed,-4000,15000,12);
    renderCanvas();renderProperties();
    return;
   }
  }
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="z"){
   event.preventDefault();event.shiftKey?redoVisual():undoVisual();
  }
 });
 window.addEventListener("resize",()=>{
  updateCanvasHeight($("visual-canvas"));
  for(const chart of instances.values())try{chart.resize()}catch(_){}
  resizeExpandedChart();
 });
}
wire();loadLab();
})();
