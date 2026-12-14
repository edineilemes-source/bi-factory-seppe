import React,{useState} from "react";
import KnowledgeSourceSearch from "./KnowledgeSourceSearch.jsx";
import KnowledgeLibraryOverview from "./KnowledgeLibraryOverview.jsx";
import DocumentarySearch from "./DocumentarySearch.jsx";
import "./knowledge-workspace.css";
export default function KnowledgeWorkspace({project}){
 const [active,setActive]=useState("upload"),[revision,setRevision]=useState(0);
 if(!project?.id)return null;
 const refresh=()=>setRevision(n=>n+1);
 return <div className="knowledgeWorkspace">
 <header className="knowledgeWorkspaceIntro"><p className="knowledgeKicker">BI FACTORY · CONHECIMENTO</p><h1>{project.name}</h1><p>Acervo documental deste projeto. Envie arquivos, organize e pesquise os textos originais.</p></header>
 <nav className="knowledgeWorkTabs" aria-label="Conhecimento">
 { [["upload","1","Enviar documentos"],["library","2","Biblioteca"],["search","3","Pesquisar conteúdo"]].map(([id,num,label])=><button key={id} type="button" aria-pressed={active===id} className={"knowledgeWorkTab"+(active===id?" isActive":"")} onClick={()=>setActive(id)}><span className="knowledgeTabNumber">{num}</span><strong>{label}</strong></button>)}
 </nav>
 {active==="upload"&&<KnowledgeSourceSearch project={project} revision={revision} onDocumentsChanged={refresh} onGoLibrary={()=>setActive("library")}/>}
 {active==="library"&&<KnowledgeLibraryOverview project={project} revision={revision} onUpdated={refresh} onGoSearch={()=>setActive("upload")}/>}
 {active==="search"&&<DocumentarySearch project={project}/>}
 </div>;
}
