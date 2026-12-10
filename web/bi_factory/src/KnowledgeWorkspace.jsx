import React,{useCallback,useId,useState} from "react";
import KnowledgeChat from "./KnowledgeChat.jsx";
import KnowledgeSourceSearch from "./KnowledgeSourceSearch.jsx";
import KnowledgeLibraryOverview from "./KnowledgeLibraryOverview.jsx";
import "./knowledge-workspace.css";
import {KnowledgeCompilerPanel} from "./KnowledgeCompilerPanel.jsx";

const AREAS=[
 {id:"buscar",num:"1",heading:"Pesquisar e adicionar documentos",
  detail:"Enviar arquivos próprios ou localizar normas em fontes oficiais."},
 {id:"biblioteca",num:"2",heading:"Biblioteca de PDFs",
  detail:"Abrir, organizar, baixar e indexar os documentos guardados."},
 {id:"perguntar",num:"3",heading:"Conversar com o conhecimento",
  detail:"Fazer perguntas aos PDFs, com fonte e página. IA quando configurada."},
 {id:"compilar",num:"4",heading:"Aquisição de conhecimento",detail:"Processar documentos, revisar conceitos e construir o dicionário semântico."}
];
export default function KnowledgeWorkspace({project}){
 const [active,setActive]=useState("perguntar");
 const [revision,setRevision]=useState(0);
 const prefix=useId().replace(/:/g,"");
 const refresh=useCallback(()=>setRevision(n=>n+1),[]);
 const select=id=>{
  setActive(id);
  // Retoma os dados salvos depois de baixar/indexar na outra área.
  if(id==="biblioteca"||id==="perguntar")setRevision(n=>n+1);
 };
 if(!project?.id)return <p>Selecione um projeto para consultar seu conhecimento.</p>;
 return <div className="knowledgeWorkspace">
  <header className="knowledgeWorkspaceIntro">
   <p className="knowledgeKicker">BI FACTORY · CONHECIMENTO</p>
   <h1>Conhecimento do projeto</h1>
   <p>Uma biblioteca para descobrir documentos oficiais, guardar PDFs e consultar
    o que eles dizem. Escolha uma das áreas abaixo.</p>
  </header>
  <nav className="knowledgeWorkTabs" role="tablist" aria-label="Áreas de conhecimento">
   {AREAS.map(item=><button key={item.id} type="button"
    id={prefix+"-tab-"+item.id} role="tab"
    aria-controls={prefix+"-panel-"+item.id}
    aria-selected={active===item.id}
    tabIndex={active===item.id?0:-1}
    className={"knowledgeWorkTab"+(active===item.id?" isActive":"")}
    onClick={()=>select(item.id)}
    onKeyDown={e=>{
     if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
     e.preventDefault();
     const idx=AREAS.findIndex(x=>x.id===item.id);
     const next=e.key==="Home"?0:e.key==="End"?AREAS.length-1:
      (idx+(e.key==="ArrowRight"?1:AREAS.length-1))%AREAS.length;
     select(AREAS[next].id);
     e.currentTarget.parentElement?.querySelectorAll('[role="tab"]')?.[next]?.focus();
    }}>
    <span className="knowledgeTabNumber" aria-hidden="true">{item.num}</span>
    <span><strong>{item.heading}</strong><small>{item.detail}</small></span>
   </button>)}
  </nav>
  <section id={prefix+"-panel-buscar"} role="tabpanel"
   aria-labelledby={prefix+"-tab-buscar"} hidden={active!=="buscar"}
   className="knowledgeWorkPane">
   <KnowledgeSourceSearch key={project.id} project={project} onDocumentsChanged={refresh}/>
  </section>
  <section id={prefix+"-panel-biblioteca"} role="tabpanel"
   aria-labelledby={prefix+"-tab-biblioteca"} hidden={active!=="biblioteca"}
   className="knowledgeWorkPane">
   <div className="knowledgePaneIntro">
    <h2>Seus documentos armazenados</h2>
    <p>Aqui ficam os PDFs incorporados ao projeto. Você pode abrir os originais,
     indexar novos textos e consultar a situação da memória documental.</p>
    <button type="button" className="knowledgeQuietButton" onClick={()=>select("buscar")}>
     Pesquisar ou adicionar documentos
    </button>
   </div>
   <KnowledgeLibraryOverview project={project} revision={revision}
    onUpdated={refresh} onGoSearch={()=>select("buscar")}/>
  </section>
  <section id={prefix+"-panel-perguntar"} role="tabpanel"
   aria-labelledby={prefix+"-tab-perguntar"} hidden={active!=="perguntar"}
   className="knowledgeWorkPane">
   <KnowledgeChat projectId={project.id} revision={revision}
    onGoToLibrary={()=>select("biblioteca")}/>
  </section>
  <section id={prefix+"-panel-compilar"} role="tabpanel" aria-labelledby={prefix+"-tab-compilar"} hidden={active!=="compilar"} className="knowledgeWorkPane">
   {active==="compilar"&&<KnowledgeCompilerPanel key={project.id} projectId={project.id}/>}
  </section>
 </div>;
}
