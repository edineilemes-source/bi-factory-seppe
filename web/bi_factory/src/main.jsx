import React,{useEffect,useState,useRef} from "react";
import{createRoot}from"react-dom/client";
import{FolderKanban,Database,BookOpen,Network,PanelsTopLeft,Send,Folder,FileBarChart,ExternalLink,RefreshCw,GraduationCap,House}from"lucide-react";
import TeachWorkspace from "./TeachWorkspace.jsx";
import SubjectList from "./SubjectList.jsx";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/space-grotesk/500.css";
import "@fontsource/space-grotesk/600.css";
import "@fontsource/space-grotesk/700.css";
import "./style.css";
import ProductEditor from "./ProductEditor";
import FreeCanvasExperiment from "./FreeCanvasExperiment";
import DataWorkspace from "./DataWorkspace";
import ProjectHome from "./ProjectHome";
import ProjectOverview,{useProjectStatus} from "./ProjectOverview.jsx";
import KnowledgeWorkspace from "./KnowledgeWorkspace";
import FiscalSourcePicker from "./FiscalSourcePicker";
/* Jornada única: Ensinar o assunto (dados + conhecimento) → Modelagem (cubo) → Produtos → Publicações.
 * Conhecimento e Entrada de dados são o fluxo anterior: continuam acessíveis, fora da jornada. */
const sections=[["Ensinar o assunto",GraduationCap],["Modelagem",Network],["Produtos",PanelsTopLeft],["Publicações",Send]];
const legacySections=[["Conhecimento",BookOpen],["Entrada de dados",Database]];
function App(){
const [section,setSection]=useState("Projetos"),[data,setData]=useState(null),[error,setError]=useState("");
const [creation,setCreation]=useState(""),[draft,setDraft]=useState({}),[notice,setNotice]=useState("");
const [creatingProduct,setCreatingProduct]=useState(false);
const [newVisualDraft,setNewVisualDraft]=useState(null),[metadataEditing,setMetadataEditing]=useState(false);
const pendingNewProductId=useRef(null),savingVisual=useRef(false);
const creationPending=useRef(false);
const [newFolderOpen,setNewFolderOpen]=useState(false),[newFolderName,setNewFolderName]=useState(""),[newFolderParent,setNewFolderParent]=useState("");
const [cubes,setCubes]=useState([]);
// assunto aberto ("novo" ou id do ensino) e cubo que veio direto do ensino para o novo produto
useEffect(()=>{window.scrollTo(0,0)},[section]);
const [subject,setSubject]=useState(null),[subjectKey,setSubjectKey]=useState(0),[cubeOnly,setCubeOnly]=useState(null),[statusVersion,setStatusVersion]=useState(0);
useEffect(()=>{fetch("/api/cubes?approved=1").then(r=>r.ok?r.json():{cubes:[]}).then(d=>setCubes(Array.isArray(d.cubes)?d.cubes:[])).catch(()=>setCubes([]))},[section]);
const [selectedProduct,setSelectedProduct]=useState(null),[productDraft,setProductDraft]=useState({}),[productSaving,setProductSaving]=useState(false);
const [visualMode,setVisualMode]=useState(null),[visualRevision,setVisualRevision]=useState(0),[visualHasLayout,setVisualHasLayout]=useState(false);
function openProduct(p){setMetadataEditing(false);setSelectedProduct(p);setProductDraft({...p});setCreation("");setPreview(null);setNotice("");setNewFolderOpen(false);setVisualHasLayout(false);setVisualRevision(n=>n+1)}
useEffect(()=>{
 if(!selectedProduct?.id)return;
 let active=true;
 const id=encodeURIComponent(selectedProduct.id);
 Promise.all([
  fetch("/api/products/"+id+"/visual-8507").then(r=>r.ok?r.json():null),
  fetch("/api/products/"+id+"/layout").then(r=>r.ok?r.json():null)
 ]).then(([newVisual,legacy])=>{
  if(active)setVisualHasLayout(Boolean(
    newVisual?.objects?.length||legacy?.layout?.length||
    Object.keys(legacy?.objects||{}).length
  ));
 }).catch(()=>{});
 return()=>{active=false}
},[selectedProduct?.id,visualRevision]);
useEffect(()=>{if(!visualMode)return;const onKey=e=>{if(e.key==="Escape"){setVisualMode(null);if(newVisualDraft)setNotice("Rascunho não salvo; continue no formulário.")}};const onMessage=e=>{if(e.origin!==window.location.origin||(!newVisualDraft&&e.data?.product!==selectedProduct?.id))return;if(e.data.type==="bi-factory:close-editor"){setVisualMode(null);return}if(e.data.type==="bi-factory:save-request"){saveVisualFromEditor(e.data.layout);return}if(e.data.type==="bi-factory:layout-saved"){setVisualRevision(n=>n+1);setVisualMode(null);refreshCatalog().catch(()=>{});setNotice("Layout visual salvo com sucesso.")}};window.addEventListener("keydown",onKey);window.addEventListener("message",onMessage);return()=>{window.removeEventListener("keydown",onKey);window.removeEventListener("message",onMessage)}},[visualMode,selectedProduct?.id,newVisualDraft]);
/* BI_FACTORY_OFFICIAL_8507_COMPAT */
useEffect(()=>{const officialSave=e=>{
 if(e.origin!==window.location.origin||e.source!==document.querySelector(".visualOverlay iframe")?.contentWindow)return;
 if(e.data?.type==="bi-factory:official-save-request")saveVisualFromEditor(e.data.layout);
};window.addEventListener("message",officialSave);return()=>window.removeEventListener("message",officialSave)},[visualMode,selectedProduct?.id,newVisualDraft]);
function visualUrl(mode){const cube=(newVisualDraft?newVisualDraft.cube_ref:selectedProduct?.cube_ref)||"";return "/visual-editor/official-8507/index.html?"+(newVisualDraft?"draft=1&":"product="+encodeURIComponent(selectedProduct.id)+"&")+(cube?"cube="+encodeURIComponent(cube)+"&":"")+"mode="+mode+"&rev="+visualRevision}
async function saveVisualFromEditor(layout){
 if(savingVisual.current)return;
 savingVisual.current=true;
 const iframe=document.querySelector(".visualOverlay iframe");
 const reply=(ok,message)=>iframe?.contentWindow?.postMessage({type:"bi-factory:official-save-result",ok,message},window.location.origin);
 let product=selectedProduct;
 try{
  if(newVisualDraft){
   if(!String(newVisualDraft.name||"").trim())throw Error("Informe o nome do produto.");
   if(!pendingNewProductId.current){product=await apiPost("product",newVisualDraft);pendingNewProductId.current=product.id}
   else product={...newVisualDraft,id:pendingNewProductId.current};
  }
  if(!product?.id)throw Error("Produto não identificado.");
  const response=await fetch("/api/products/"+encodeURIComponent(product.id)+"/visual-8507",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(layout)});
  if(!response.ok)throw Error((await response.json().catch(()=>({}))).error||"Falha ao salvar layout");
  reply(true,"Produto salvo.");
  setNewVisualDraft(null);pendingNewProductId.current=null;setDraft({});setCreation("");
  setSelectedProduct(product);setProductDraft(product);setMetadataEditing(false);
  setVisualMode(null);setVisualRevision(n=>n+1);setVisualHasLayout(Boolean(layout?.layout?.length||Object.keys(layout?.objects||{}).length));setOpenProducts([product.id]);
  try{await refreshCatalog()}catch{setData(old=>({...old,products:[...(old?.products||[]).filter(p=>p.id!==product.id),product]}))}
  setNotice("Produto e metadados salvos com sucesso.");
 }catch(error){reply(false,error.message);setNotice("Erro ao salvar produto: "+error.message)}
 finally{savingVisual.current=false}
}
function startNewProductEditor(){if(!String(draft.name||"").trim()){setNotice("Informe o nome do produto.");return}setNewVisualDraft({...draft});setVisualMode("edit");setNotice("")}
async function confirmVisual(){if(!selectedProduct)return;if(!visualHasLayout){setNotice("Crie e salve o layout no editor antes de confirmar.");return}try{const r=await fetch("/api/products/"+encodeURIComponent(selectedProduct.id),{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:"Concluído"})});const p=await r.json();if(!r.ok)throw Error(p.error||"Não foi possível confirmar");setSelectedProduct(p);setProductDraft(p);await refreshCatalog();setVisualMode(null);setNotice("Produto confirmado e salvo como Concluído. A publicação permanece separada.")}catch(e){setNotice("Erro ao confirmar produto: "+e.message)}}

async function moveProduct(productId,folderId){try{const response=await fetch("/api/products/"+encodeURIComponent(productId),{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({folder_id:folderId})});const result=await response.json();if(!response.ok)throw Error(result.error||"Falha ao mover produto");await refreshCatalog();if(selectedProduct?.id===productId){setSelectedProduct(result);setProductDraft(result)}setNotice("Produto movido para "+(folderId?folderPath(folderId):"Sem pasta")+".")}catch(error){setNotice("Erro ao mover produto: "+error.message)}}
function dropProduct(event,folder){event.preventDefault();const id=event.dataTransfer.getData("text/bi-factory-product-id");if(id)moveProduct(id,folder)}
async function createFolderInline(){if(!newFolderName.trim()){setNotice("Informe o nome da nova pasta.");return}try{const created=await apiPost("folder",{name:newFolderName.trim(),parent_id:newFolderParent||null});await refreshCatalog();if(creation==="product")setDraft(old=>({...old,folder_id:created.id}));else setProductDraft(old=>({...old,folder_id:created.id}));setNewFolderOpen(false);setNewFolderName("");setNotice("Pasta criada e selecionada.")}catch(error){setNotice("Erro ao criar pasta: "+error.message)}}
async function saveProductMetadata(){if(!selectedProduct)return;setProductSaving(true);try{const payload={name:productDraft.name,description:productDraft.description,folder_id:productDraft.folder_id||null,visibility:productDraft.visibility||"Interno",refresh_policy:productDraft.refresh_policy||"Manual",destination:productDraft.destination||"",owner:productDraft.owner||"",technical_owner:productDraft.technical_owner||"",audience:productDraft.audience||"",project:productDraft.project||"",notes:productDraft.notes||"",cube_ref:productDraft.cube_ref||""};const response=await fetch("/api/products/"+encodeURIComponent(selectedProduct.id),{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});const result=await response.json();if(!response.ok)throw Error(result.error||"Falha ao salvar metadados");setSelectedProduct(result);setProductDraft(result);await refreshCatalog();setNotice("Metadados salvos com sucesso.")}catch(error){setNotice("Erro ao salvar metadados: "+error.message)}finally{setProductSaving(false)}}
const [editing,setEditing]=useState(null),[preview,setPreview]=useState(null),[productEditor,setProductEditor]=useState(null),[universalProduct,setUniversalProduct]=useState(null),[productReadOnly,setProductReadOnly]=useState(false);
function editChart(item){setEditing(item);setNotice("")}
useEffect(()=>{
 if(!editing)return;
 const listener=event=>{
   if(event.origin!==window.location.origin||event.source!==document.getElementById("studioFrame")?.contentWindow)return;
   if(event.data?.type==="bi-factory:studio-ready"){
     event.source.postMessage({type:"bi-factory:load-component",component:editing},event.origin);
   }
   if(event.data?.type==="bi-factory:save-component"){
     const components=event.data.components;
     if(!Array.isArray(components)){setNotice("Erro: dados inválidos");return}
     fetch("/api/create/update-component",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:editing.id,content:{studio_items:components}})})
       .then(async response=>{const result=await response.json();if(!response.ok)throw Error(result.error||"Falha ao salvar");return fetch("/api/overview")})
       .then(async response=>{if(!response.ok)throw Error("Falha ao atualizar catálogo");return response.json()})
       .then(next=>{setData(next);setEditing(null);setNotice("Componente salvo com sucesso. Editor fechado; publicações preservadas.")})
       .catch(error=>setNotice("Erro: "+error.message));
   }
 };
 window.addEventListener("message",listener);
 return ()=>window.removeEventListener("message",listener);
},[editing]);
useEffect(()=>{
 if(!preview)return;
 const listener=event=>{
  if(event.origin!==window.location.origin||event.source!==document.getElementById("previewFrame")?.contentWindow||event.data?.type!=="bi-factory:studio-ready")return;
  event.source.postMessage({type:"bi-factory:preview",items:preview.items},event.origin);
 };
 window.addEventListener("message",listener);
 return ()=>window.removeEventListener("message",listener);
},[preview]);
function previewComponent(item){
 const items=item.content?.studio_items;
 setPreview({title:item.name,items:Array.isArray(items)?items:[],description:Array.isArray(items)&&items.length?"":"Este componente ainda não possui visualização salva."});
}
function previewProduct(product){
 const refs=components[product.id]||[];
 const own=data?.product_canvases?.[product.id];
 if(Array.isArray(own)&&own.length){setPreview({title:product.name,items:own,description:""});return}
 const items=refs.flatMap(ref=>{
  const library=(data?.shared_components||[]).find(x=>x.id===ref.library_component_id);
  return Array.isArray(library?.content?.studio_items)?library.content.studio_items:[];
 });
 setPreview({title:product.name,items,description:items.length?"":"Este produto ainda não possui componentes gráficos reutilizáveis com visualização salva. Os demais componentes continuam listados na ficha."});
}
useEffect(()=>{
 if(!productEditor)return;
 const listener=event=>{
  if(event.origin!==window.location.origin||event.source!==document.getElementById("productStudioFrame")?.contentWindow)return;
  if(event.data?.type==="bi-factory:studio-ready"){
   event.source.postMessage({type:"bi-factory:load-product",items:data?.product_canvases?.[productEditor.id]||[]},event.origin);
  }
  if(event.data?.type==="bi-factory:save-product"){
   apiPost("save-canvas",{product_id:productEditor.id,items:event.data.components})
    .then(()=>refreshCatalog()).then(()=>{setProductEditor(null);setNotice("Produto salvo como rascunho. Editor fechado.")})
    .catch(error=>setNotice("Erro ao salvar produto: "+error.message));
  }
 };
 window.addEventListener("message",listener);
 return ()=>window.removeEventListener("message",listener);
},[productEditor,data]);
async function apiPost(operation,payload){
 const response=await fetch("/api/create/"+operation,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
 const raw=await response.text();let result;try{result=JSON.parse(raw)}catch{throw Error("A API não retornou JSON válido (HTTP "+response.status+"). Reinicie o backend na porta 8505; resposta: "+raw.slice(0,140))}
 if(!response.ok)throw Error(result.error||"Falha ao salvar (HTTP "+response.status+")");
 if(operation==="delete-product"){if(result?.item?.deleted!==true||result.item.product_id!==payload.product_id)throw Error("A API não confirmou a exclusão.");return result.item;}
 if(!result?.item?.id)throw Error("A API não confirmou o cadastro. Verifique a porta 8505.");
 return result.item;
}
async function refreshCatalog(){
 const response=await fetch("/api/overview");
 if(!response.ok)throw Error("Falha ao atualizar catálogo");
 setData(await response.json());
}
async function attachToProduct(productId,componentId){
 try{
  await apiPost("attach",{product_id:productId,component_id:componentId});
  await refreshCatalog();
  setOpenProducts(old=>[...new Set([...old,productId])]);
  setNotice("Componente da biblioteca vinculado ao produto com sucesso.");
 }catch(error){setNotice("Erro ao vincular componente: "+error.message)}
}
async function save(){
 if(creationPending.current)return;
 const operation=creation;
 if(!operation)return;
 if(operation==="product"&&!String(draft.name||"").trim()){setNotice("Informe o nome do produto.");return}
 creationPending.current=true;
 setCreatingProduct(true);
 try{
  const payload={...draft};
  delete payload.component_id;
  delete payload.component_type;
  const created=await apiPost(operation,payload);
  // POST has committed. A failed catalog refresh must not leave a retryable draft.
  setCreation("");setDraft({});
  let refreshWarning="";
  try{await refreshCatalog()}catch(error){
   setData(old=>({...old,products:[...(old?.products||[]).filter(p=>p.id!==created.id),created]}));
   refreshWarning=" O catálogo não pôde ser atualizado; o cadastro já está salvo.";
  }
  if(operation==="component"&&created.type==="Gráfico")setEditing(created);
  if(operation==="product"){setOpenProducts([created.id]);setProductReadOnly(false);openProduct(created);setVisualMode("edit")}
  setCreation("");setDraft({});
  setNotice((operation==="product"?"Produto salvo. Editor aberto.":"Cadastro salvo com sucesso.")+refreshWarning);
 }catch(error){setNotice("Erro: "+error.message)}finally{creationPending.current=false;setCreatingProduct(false)}
}
const [openProducts,setOpenProducts]=useState([]),[expanded,setExpanded]=useState([]),[folderId,setFolderId]=useState("__all__"),[search,setSearch]=useState(""),[fiscal,setFiscal]=useState(null);
useEffect(()=>{fetch("/api/overview").then(async r=>{if(!r.ok)throw Error("API HTTP "+r.status);return r.json()}).then(setData).catch(e=>setError(e.message))},[]);
useEffect(()=>{if(section==="Entrada de dados"&&!fiscal)fetch("/api/fiscal-preview").then(r=>r.json()).then(setFiscal).catch(e=>setError(e.message))},[section,fiscal]);
const [activeProject,setActiveProject]=useState(null);
const [subjectUpdate,setSubjectUpdate]=useState(false);
const [allProjects,setAllProjects]=useState([]);
const [loadingProjects,setLoadingProjects]=useState(false);
async function refreshProjects(){
 setLoadingProjects(true);
 try{
  const response=await fetch("/api/projects");
  const result=await response.json();
  if(!response.ok)throw Error(result.error||"Falha ao buscar projetos");
  setAllProjects(result.projects||[]);
  const previous=window.localStorage.getItem("bi-factory-active-project");
  if(previous)setActiveProject(old=>old||result.projects?.find(p=>p.id===previous)||null);
 }catch(e){setError(e.message)}
 finally{setLoadingProjects(false)}
}
useEffect(()=>{refreshProjects()},[]);
function openBusinessProject(businessProject,target="Visão geral"){setSubject(null);setActiveProject(businessProject);window.localStorage.setItem("bi-factory-active-project",businessProject.id);setSection(target);setError("")}
function updateBusinessProject(businessProject){setActiveProject(businessProject);setAllProjects(old=>old.map(item=>item.id===businessProject.id?businessProject:item))}

const project=activeProject||data?.project;
const isLegacyProject=activeProject?.id==="pmcg-financas-publicas";
const folders=isLegacyProject?data?.folders||[]:[];
const products=isLegacyProject?(data?.products||[]):(data?.products||[]).filter(p=>activeProject&&p.project===activeProject.name);
const components=data?.components_by_product||{};
const descendants=new Set();function collect(id){if(descendants.has(id))return;descendants.add(id);folders.filter(f=>f.parent_id===id).forEach(f=>collect(f.id))}if(folderId!=="__all__")collect(folderId);
const visible=products.filter(p=>(folderId==="__all__"?true:folderId==="__none__"?!p.folder_id:descendants.has(p.folder_id))&&[p.name,p.code,p.type].join(" ").toLowerCase().includes(search.toLowerCase()));
const folderPath=id=>{if(!id)return "Sem pasta";const names=[],seen=new Set();while(id&&!seen.has(id)){seen.add(id);const f=folders.find(x=>x.id===id);if(!f)break;names.unshift(f.name);id=f.parent_id}return names.join(" / ")||"Sem pasta"};
const projectStatus=useProjectStatus(activeProject?.id,products.length,section,statusVersion);
function openSubject(id,atualizar=false){setSubject(id);setSubjectUpdate(atualizar===true);setSubjectKey(k=>k+1);setNotice("");setSection("Ensinar o assunto")}
function sendToProduct(cube){goSection("Produtos");pendingNewProductId.current=null;setNewVisualDraft(null);setVisualMode(null);setMetadataEditing(false);setPreview(null);setVisualHasLayout(false);setCubeOnly(cube);
 setDraft({folder_id:null,type:"Painel",name:cube.name,project:activeProject?.name||"",cube_ref:cube.project_id+"/"+cube.id});setCreation("product")}
function goSection(name){setCubeOnly(null);if(!activeProject){setSection("Projetos");setNotice("Abra ou crie um projeto para acessar os módulos.");return;}setSection(name);if(name==="Produtos"){setCreation("");setNewFolderOpen(false);setSelectedProduct(null);setNotice("")}}
const fmt=n=>typeof n==="number"?new Intl.NumberFormat("pt-BR",{style:"currency",currency:"BRL",maximumFractionDigits:0}).format(n):"—";
return <>{universalProduct&&<FreeCanvasExperiment key={universalProduct.id} product={universalProduct} readOnly={productReadOnly} initialCanvas={data?.free_canvases?.[universalProduct.id]} onClose={()=>setUniversalProduct(null)} onSave={async payload=>{await apiPost("save-free-canvas",{product_id:universalProduct.id,...payload});await refreshCatalog();}}/>} {productEditor&&<ProductEditor key={productEditor.id} product={productEditor} readOnly={Boolean(productEditor.__preview)} initialItems={data?.product_canvases?.[productEditor.id]||[]} onClose={()=>setProductEditor(null)} onSave={async items=>{await apiPost("save-canvas",{product_id:productEditor.id,items});await refreshCatalog();setProductEditor(null);setNotice("Produto salvo com sucesso. Editor fechado.")}}/>}{visualMode&&(selectedProduct||newVisualDraft)&&<div className="visualOverlay" role="dialog" aria-modal="true"><div className="visualOverlayBar"><strong>{visualMode==="edit"?"Editor visual":"Visualização do produto"} — {newVisualDraft?.name||selectedProduct?.name}</strong><span>Salvar no editor grava metadados e layout.</span><button type="button" onClick={()=>setVisualMode(null)}>Fechar</button></div><iframe key={newVisualDraft?"novo-produto":selectedProduct.id} title="Editor e visualização do produto" src={visualUrl(visualMode).replace(/&rev=\d+$/,"")}/></div>}<div className="app"><div className="topbar"><div className="topbarInner"><button className="brandBtn" onClick={()=>setSection("Projetos")} aria-label="SEPPE — início">SEPPE<span>.</span></button><span className="brandSub">BI Factory</span><button className="projectChip" title={activeProject?"Página inicial do projeto":undefined} onClick={()=>activeProject?setSection("Visão geral"):setSection("Projetos")}><FolderKanban size={15}/>{activeProject?.name||"Selecione um projeto"}</button><div className="topbarSpacer"/><nav className="topLinks" aria-label="Início"><button className={section==="Projetos"?"active":""} onClick={()=>setSection("Projetos")}>Projetos</button></nav></div></div>{activeProject&&section!=="Projetos"&&<nav className="journey" aria-label="Jornada do projeto"><div className="journeyInner"><button aria-label="Página inicial" aria-current={section==="Visão geral"?"page":undefined} className={"step home"+(section==="Visão geral"?" active":"")} onClick={()=>goSection("Visão geral")}><span className="stepTop"><House size={18}/>Página inicial</span><span className="stepDetail">Resumo, assuntos e cubos</span></button>{sections.map(([name,Icon],i)=>{const st=projectStatus.steps.find(x=>x.name===name)||{};const state=section===name?"active":st.done?"done":"";return <button key={name} aria-label={name} className={"step "+state} onClick={()=>goSection(name)}><span className="stepTop"><span className="stepDot">{st.done?"✓":i+1}</span>{name}</span><span className="stepDetail">{st.detail}</span></button>})}</div><div className="legacyNav"><span>Fluxo anterior:</span>{legacySections.map(([name,Icon])=><button key={name} aria-label={name} className={section===name?"active":""} onClick={()=>goSection(name)}><Icon size={13}/>{name}</button>)}</div></nav>}<main className="content">{section!=="Visão geral"&&<header className="pageHead"><div><div className="eyebrow">{activeProject&&section!=="Projetos"?activeProject.name.toUpperCase()+" / ":"BI FACTORY / "}{section.toUpperCase()}</div><h1>{section==="Visão geral"?"Painel do projeto":section}</h1></div></header>}{error&&<div className="error">Não foi possível conectar à API Python: {error}. Inicie a porta 8505.</div>}{activeProject&&legacySections.some(([n])=>n===section)&&<div className="legacyNote" role="note"><b>Fluxo anterior.</b> Planilhas e documentos enviados aqui ficam no mesmo projeto e aparecem em “Ensinar o assunto”, mas tradução, limpeza, contexto e catálogo agora são feitos lá. <button className="ghost small" onClick={()=>goSection("Ensinar o assunto")}>Ir para Ensinar o assunto</button></div>}
{section==="Visão geral"&&activeProject?<ProjectOverview project={activeProject} status={projectStatus} products={products} onGo={goSection} onSubject={openSubject} onChange={()=>setStatusVersion(v=>v+1)}/>:
section==="Projetos"?<ProjectHome projects={allProjects} loading={loadingProjects} onRefresh={refreshProjects} onOpen={openBusinessProject}/>:
section==="Ensinar o assunto"&&activeProject?(subject?<TeachWorkspace key={activeProject.id+subjectKey} project={activeProject} subject={subject} atualizar={subjectUpdate} onSubject={setSubject} onExit={()=>{setSubject(null);setSection("Visão geral")}} onProduct={sendToProduct}/>
 :<SubjectList projectId={activeProject.id} onChange={()=>setStatusVersion(v=>v+1)} subjects={projectStatus.pid===activeProject.id?projectStatus.teach:null} cubes={projectStatus.cubes} onOpen={openSubject} onNew={()=>openSubject("novo")} onCubes={()=>goSection("Modelagem")}/>):
section==="Conhecimento"&&activeProject?<KnowledgeWorkspace key={activeProject.id} project={activeProject} onProjectChanged={updateBusinessProject}/>:
["Entrada de dados","Modelagem"].includes(section)?<DataWorkspace key={activeProject?.id+section} area={section} onGo={goSection} onSubject={openSubject} onProduct={sendToProduct} projectId={activeProject?.id} projectName={activeProject?.name||"Projeto não selecionado"}/>:
section==="Entrada de dados"?<div className="card"><h2>Fontes fiscais disponíveis</h2><p>Inventário local da STN/SICONFI. Ausência de arquivos não significa ausência de publicação na STN.</p><table><thead><tr><th>Exercício</th><th>Arquivos RREO</th><th>Situação local</th></tr></thead><tbody>{(data?.fiscal?.years||[]).map(y=><tr key={y.year}><td>{y.year}</td><td>{y.files}</td><td>{y.files?"Disponível para análise":"Importação pendente"}</td></tr>)}</tbody></table><h2>Prévia de execução orçamentária</h2><p>Dados acumulados por bimestre; não somar bimestres. A prévia mostra apenas os exercícios normalizados disponíveis.</p>{fiscal?.rows?.length?<div className="table-scroll"><table><thead><tr><th>Ano</th><th>Bimestre</th><th>Empenhado</th><th>Liquidado</th><th>Pago</th></tr></thead><tbody>{fiscal.rows.map((row,i)=><tr key={i}><td>{row.ano}</td><td>{row.bimestre}</td><td>{fmt(row.despesa_empenhada_acumulada)}</td><td>{fmt(row.despesa_liquidada_acumulada)}</td><td>{fmt(row.despesa_paga_acumulada)}</td></tr>)}</tbody></table></div>:<p>Não há relatório normalizado disponível.</p>}</div>:
section==="Produtos"?<><div className="card" style={{marginBottom:16}}><h2>Gerenciar catálogo</h2><div className="actions"><button onClick={()=>{if(creatingProduct)return;setCubeOnly(null);setNewVisualDraft(null);pendingNewProductId.current=null;setMetadataEditing(false);setSelectedProduct(null);setProductDraft({});setVisualMode(null);setPreview(null);setEditing(null);setProductEditor(null);setUniversalProduct(null);setVisualHasLayout(false);setOpenProducts([]);setCreation("product");setDraft({folder_id:folderId==="__all__"||folderId==="__none__"?null:folderId,type:"Painel",project:activeProject?.name||"",cube_ref:(()=>{const c=cubes.find(c=>c.project_id===activeProject?.id);return c?c.project_id+"/"+c.id:""})()});setNotice("");setNewFolderOpen(false);setNewFolderName("");}}>Novo produto</button>{selectedProduct&&!creation&&<button onClick={()=>document.getElementById("product-details")?.scrollIntoView({behavior:"smooth"})}>Editar produto selecionado</button>}</div>{creation&&<div className="catalogForm"><h3>{creation==="folder"?"Cadastro de pasta":creation==="product"?"Novo produto":"Componente reutilizável"}</h3><label>Nome<input value={draft.name||""} onChange={e=>setDraft({...draft,name:e.target.value})}/></label>{creation==="product"&&<>{!draft.cube_ref&&<FiscalSourcePicker year={draft.fiscal_ano} bimester={draft.fiscal_bimestre} onChange={patch=>setDraft(old=>({...old,...patch}))}/>}<label>Tipo<select value={draft.type||"Painel"} onChange={e=>setDraft({...draft,type:e.target.value})}>{["Painel","Relatório","PDF","Site","Portal","Outro"].map(t=><option key={t}>{t}</option>)}</select></label>{cubeOnly?<p className="hint">Fonte de dados: cubo <b>{cubeOnly.name}</b>. <button type="button" className="linkish" onClick={()=>setCubeOnly(null)}>Usar outro cubo</button></p>:<label>Fonte de dados (cubo aprovado)<select value={draft.cube_ref||""} onChange={e=>setDraft({...draft,cube_ref:e.target.value})}><option value="">RREO · STN/SICONFI (padrão)</option>{cubes.map(c=><option key={c.project_id+"/"+c.id} value={c.project_id+"/"+c.id}>{c.name} · {(c.rows||0).toLocaleString("pt-BR")} linhas · {c.pack}</option>)}</select></label>}<label>Pasta<select value={draft.folder_id||""} onChange={e=>{if(e.target.value==="__new__"){setNewFolderParent(draft.folder_id||"");setNewFolderOpen(true)}else{setDraft({...draft,folder_id:e.target.value||null});setNewFolderOpen(false)}}}><option value="">Sem pasta</option><option value="__new__">+ Nova pasta...</option>{folders.map(f=><option key={f.id} value={f.id}>{folderPath(f.id)}</option>)}</select></label>{newFolderOpen&&<div className="catalogForm"><label>Nome da nova pasta<input value={newFolderName} onChange={e=>setNewFolderName(e.target.value)}/></label><label>Pasta pai<select value={newFolderParent} onChange={e=>setNewFolderParent(e.target.value)}><option value="">Raiz (pasta principal)</option>{folders.map(f=><option key={f.id} value={f.id}>{folderPath(f.id)}</option>)}</select></label><div className="actions"><button type="button" onClick={createFolderInline}>Criar e selecionar pasta</button><button type="button" onClick={()=>{setNewFolderOpen(false);setNewFolderName("")}}>Cancelar</button></div></div>}<label>Responsável técnico<input value={draft.technical_owner||""} onChange={e=>setDraft({...draft,technical_owner:e.target.value})}/></label><label>Projeto<input value={draft.project??project?.name??""} onChange={e=>setDraft({...draft,project:e.target.value})}/></label><p className="hint">Código do produto gerado automaticamente.</p><label>Descrição<textarea value={draft.description||""} onChange={e=>setDraft({...draft,description:e.target.value})}/></label></>}{creation==="component"&&<label>Tipo<select value={draft.type||"Gráfico"} onChange={e=>setDraft({...draft,type:e.target.value})}>{["Gráfico","Tabela","Texto","Imagem","Indicador","Mapa","Outro"].map(t=><option key={t}>{t}</option>)}</select></label>}<div className="actions"><button disabled={creatingProduct} onClick={creation==="product"?startNewProductEditor:save}>{creatingProduct?"Salvando...":creation==="product"?"Abrir Editor Visual":"Salvar"}</button><button disabled={creatingProduct} onClick={()=>{setCreation("");setDraft({});setNewFolderOpen(false)}}>Cancelar</button></div></div>}{selectedProduct&&!creation&&<div className="catalogForm" id="product-details"><div className="studioHeader"><h3>Ficha do produto — {selectedProduct.name}</h3><button onClick={()=>setSelectedProduct(null)}>Fechar ficha</button></div><p className="productContext"><b>Projeto:</b> {project?.name||"PMCG — Finanças Públicas"} &nbsp; / &nbsp; <b>Pasta:</b> {folderPath(productDraft.folder_id)}</p><div className="productMetadata"><label>Nome<input disabled={!metadataEditing} value={productDraft.name||""} onChange={e=>setProductDraft({...productDraft,name:e.target.value})}/></label><label>Tipo<input value={productDraft.type||""} disabled/></label><label>Fonte de dados (cubo aprovado)<select value={productDraft.cube_ref||""} disabled={!metadataEditing} onChange={e=>setProductDraft({...productDraft,cube_ref:e.target.value})}>{productDraft.cube_ref&&!cubes.some(c=>c.project_id+"/"+c.id===productDraft.cube_ref)&&<option value={productDraft.cube_ref}>Cubo excluído ou não aprovado — escolha outro</option>}<option value="">RREO · STN/SICONFI (padrão)</option>{cubes.map(c=><option key={c.project_id+"/"+c.id} value={c.project_id+"/"+c.id}>{c.name} · {(c.rows||0).toLocaleString("pt-BR")} linhas · {c.pack}</option>)}</select></label><label>Pasta<select disabled={!metadataEditing} value={productDraft.folder_id||""} onChange={e=>{if(e.target.value==="__new__"){setNewFolderParent(productDraft.folder_id||"");setNewFolderOpen(true)}else{setProductDraft({...productDraft,folder_id:e.target.value||null});setNewFolderOpen(false)}}}><option value="">Sem pasta</option><option value="__new__">+ Nova pasta...</option>{folders.map(f=><option key={f.id} value={f.id}>{folderPath(f.id)}</option>)}</select></label>{newFolderOpen&&<div className="catalogForm"><label>Nome da nova pasta<input value={newFolderName} onChange={e=>setNewFolderName(e.target.value)}/></label><label>Pasta pai<select value={newFolderParent} onChange={e=>setNewFolderParent(e.target.value)}><option value="">Raiz</option>{folders.map(f=><option key={f.id} value={f.id}>{folderPath(f.id)}</option>)}</select></label><div className="actions"><button type="button" onClick={createFolderInline}>Criar e selecionar pasta</button><button type="button" onClick={()=>{setNewFolderOpen(false);setNewFolderName("")}}>Cancelar</button></div></div>}<label>Visibilidade<select disabled={!metadataEditing} value={productDraft.visibility||"Interno"} onChange={e=>setProductDraft({...productDraft,visibility:e.target.value})}>{["Interno","Restrito","Público"].map(v=><option key={v}>{v}</option>)}</select></label><label>Descrição<textarea disabled={!metadataEditing} value={productDraft.description||""} onChange={e=>setProductDraft({...productDraft,description:e.target.value})}/></label><label>Responsável<input disabled={!metadataEditing} value={productDraft.owner||""} onChange={e=>setProductDraft({...productDraft,owner:e.target.value})}/></label><label>Responsável técnico<input disabled={!metadataEditing} value={productDraft.technical_owner||""} onChange={e=>setProductDraft({...productDraft,technical_owner:e.target.value})}/></label><label>Projeto<input disabled={!metadataEditing} value={productDraft.project||""} onChange={e=>setProductDraft({...productDraft,project:e.target.value})}/></label></div><div className="actions"><button onClick={()=>setMetadataEditing(v=>!v)}>{metadataEditing?"Cancelar edição":"Editar metadados"}</button>{metadataEditing&&<button disabled={productSaving} onClick={saveProductMetadata}>{productSaving?"Salvando...":"Salvar alterações"}</button>}<button onClick={()=>setVisualMode("edit")}>Editar visual</button><button onClick={()=>setVisualMode("preview")}>Visualizar produto</button></div>{visualHasLayout&&<><h3>Prévia do produto salvo</h3><p>Exibição do layout salvo no GridStack + ECharts, sem ferramentas de edição.</p><iframe key={selectedProduct.id+"-preview-"+visualRevision} title={"Prévia de "+selectedProduct.name} src={visualUrl("preview")} className="productPreviewFrame"/></>}</div>}{notice&&<p>{notice}</p>}<p className="hint">Os objetos são criados e editados dentro do produto. Os painéis publicados não são alterados.</p></div><div className="columns"><div className="card"><h2><Folder size={19}/> Pastas</h2><button className={folderId==="__all__"?"folder selected":"folder"} onClick={()=>setFolderId("__all__")}><Folder size={16}/> Todos os produtos</button><button className={folderId==="__none__"?"folder selected":"folder"} onClick={()=>setFolderId("__none__")} onDragOver={e=>e.preventDefault()} onDrop={e=>dropProduct(e,null)}><Folder size={16}/> Sem pasta</button>{(()=>{const byParent=new Map();folders.forEach(f=>{const parent=folders.some(p=>p.id===f.parent_id)?f.parent_id:null;byParent.set(parent,[...(byParent.get(parent)||[]),f])});const render=(parent,depth=0,seen=new Set())=>(byParent.get(parent)||[]).map(f=>{if(seen.has(f.id))return null;const children=byParent.get(f.id)||[];const open=expanded.includes(f.id);return <React.Fragment key={f.id}><div className="treeRow" style={{paddingLeft:10+depth*20}}>{children.length?<button className="treeToggle" onClick={()=>setExpanded(old=>open?old.filter(id=>id!==f.id):[...old,f.id])}>{open?"▾":"▸"}</button>:<span className="treeToggle"/>}<button className={folderId===f.id?"folder selected":"folder"} onClick={()=>{setFolderId(f.id);setExpanded(old=>[...new Set([...old,f.id])])}} onDragOver={e=>e.preventDefault()} onDrop={e=>dropProduct(e,f.id)}><Folder size={16}/>{f.name}</button></div>{open&&render(f.id,depth+1,new Set([...seen,f.id]))}</React.Fragment>});return render(null)})()}</div><div className="card"><h2><FileBarChart size={19}/> Produtos</h2><input className="search" placeholder="Pesquisar objetos e produtos..." value={search} onChange={e=>setSearch(e.target.value)}/><p>{visible.length} produto(s) nesta seleção</p>{visible.length?(visible.map(p=><div className="productPanel" key={p.id} draggable={p.id!=="legacy-published"&&p.code!=="SEM CADASTRO"} onDragStart={e=>e.dataTransfer.setData("text/bi-factory-product-id",p.id)}><button className="productHeading" onClick={()=>openProduct(p)}><span><b>{p.name}</b><small>{p.type} · {p.code||"Sem código"} · {folderPath(p.folder_id)}</small></span><span className="productStatus">{p.status||"Cadastrado"}</span></button><button onClick={()=>openProduct(p)}>Editar</button><button onClick={()=>{openProduct(p);setVisualMode("preview")}}>Visualizar</button><button disabled={p.id==="legacy-published"||!products.some(x=>x.id===p.id&&x.code!=="SEM CADASTRO")} onClick={async()=>{if(!window.confirm(`Apagar definitivamente o produto "${p.name}"? Esta ação não pode ser desfeita.`))return;try{await apiPost("delete-product",{product_id:p.id,confirm:p.id});setData(old=>({...old,products:(old?.products||[]).filter(item=>item.id!==p.id)}));if(selectedProduct?.id===p.id){setSelectedProduct(null);setProductDraft({});setVisualMode(null)}setOpenProducts(old=>old.filter(id=>id!==p.id));let warning="";try{await refreshCatalog()}catch{warning=" O catálogo não pôde ser atualizado; a exclusão já foi concluída."}setNotice(`Produto "${p.name}" apagado.`+warning)}catch(error){setNotice("Erro ao apagar produto: "+error.message)}}}>Apagar</button></div>)):<p>Nenhum produto cadastrado no catálogo local.</p>}{preview&&<div className="catalogForm"><div className="studioHeader"><h3>Pré-visualização — {preview.title}</h3><button onClick={()=>setPreview(null)}>Fechar prévia</button></div>{preview.description&&<p>{preview.description}</p>}{preview.items.length>0&&<iframe key={preview.title} id="previewFrame" title={"Prévia de "+preview.title} src="/studio-component.html?preview=1" style={{width:"100%",height:760,border:"1px solid #dce6f0",borderRadius:10}}/>}</div>}{editing&&<div className="catalogForm"><div className="studioHeader"><h3>Estúdio Visual — {editing.name}</h3><button onClick={()=>setEditing(null)}>Fechar editor</button></div><p>Editor original ECharts da 8502, adaptado para componentes. As alterações são salvas como rascunho.</p><iframe key={editing.id} id="studioFrame" title="Estúdio Visual de componentes" src="/studio-component.html" style={{width:"100%",height:1050,border:"1px solid #dce6f0",borderRadius:10}}/></div>}</div></div></>:
section==="Publicações"?<div className="card"><h2>Sala de Situação</h2><p>Os produtos publicados continuam disponíveis na porta 8503. Esta interface não modifica publicações existentes.</p><a href={window.location.protocol+"//"+window.location.host.replace("-8504.","-8503.")} target="_blank" rel="noreferrer">Abrir Sala de Situação <ExternalLink size={15}/></a></div>:
<div className="card"><h2>{section}</h2><p>Módulo previsto na arquitetura. A implantação completa será realizada após a entrega dos painéis financeiros.</p><p className="hint">O cadastro do projeto, as fontes fiscais e o catálogo de objetos são as prioridades da versão inicial.</p></div>}
<footer>BI Factory SEPPE · Ensinar o assunto → Modelagem → Produtos → Publicação</footer></main></div></>}
createRoot(document.getElementById("root")).render(<App/>);
