import React,{useEffect,useState} from "react";
import KnowledgeLibrary from "./KnowledgeLibrary.jsx";

const get=async(url,opts)=>{
 const response=await fetch(url,{cache:"no-store",...opts});
 const data=await response.json().catch(()=>({}));
 if(!response.ok)throw Error(data.error||"Não foi possível acessar o acervo");
 return data;
};
const size=n=>n?(n/1024/1024).toLocaleString("pt-BR",{maximumFractionDigits:2})+" MB":"Tamanho não informado";

export default function KnowledgeLibraryOverview({project,revision=0,onGoSearch,onUpdated}){
 const base="/api/projects/"+encodeURIComponent(project?.id||"");
 const [documents,setDocuments]=useState([]);
 const [memory,setMemory]=useState(null);
 const [error,setError]=useState("");
 const [notice,setNotice]=useState("");
 const [busy,setBusy]=useState(false);
 const [advanced,setAdvanced]=useState(false);
 const [counter,setCounter]=useState(0);
 useEffect(()=>{
  if(!project?.id)return;
  let active=true;
  Promise.all([get(base+"/library"),get(base+"/knowledge-memory")])
   .then(([l,m])=>{if(active){setDocuments(l.documents||[]);setMemory(m);setError("")}})
   .catch(e=>{if(active)setError(e.message)});
  return()=>{active=false};
 },[project?.id,base,revision,counter]);
 const live=documents.filter(x=>!x.deleted_at);
 const pdfs=live.filter(x=>x.type==="document"&&x.sha256&&x.file_available);
 const references=live.filter(x=>!(x.type==="document"&&x.sha256&&x.file_available));
 const deleted=documents.filter(x=>x.deleted_at);
 async function indexPending(){
  if(busy||!memory?.pending_documents)return;
  setBusy(true);setError("");setNotice("");
  try{
   const data=await get(base+"/index-knowledge",{
    method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({project_id:project.id,max_files:30})
   });
   setCounter(n=>n+1);
   onUpdated?.();
   setNotice("Leitura concluída: "+data.indexed_documents+" arquivo(s) indexados, "+
    data.indexed_pages+" páginas/segmentos pesquisáveis."+
    (data.remaining?" Restam "+data.remaining+" arquivos para indexar.":""));
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 return <div className="knowledgeLibraryOverview">
  {error&&<p className="knowledgeError" role="alert">{error}</p>}
  {notice&&<p className="knowledgeNotice" role="status">{notice}</p>}
  <div className="knowledgeLibrarySummary">
   <div><strong>{pdfs.length}</strong><span>Arquivos guardados</span></div>
   <div><strong>{memory?.indexed_documents??"—"}</strong><span>Arquivos indexados</span></div>
   <div><strong>{memory?.indexed_pages??"—"}</strong><span>Páginas/segmentos consultáveis</span></div>
  </div>
  <div className="knowledgeLibraryToolbar">
   <div>
    <h3>Documentos do projeto</h3>
    <p>Arquivos baixados ou enviados que serão consultados na área de perguntas.</p>
   </div>
   <button type="button" className="knowledgeQuietButton" onClick={onGoSearch}>
    Adicionar documentos
   </button>
  </div>
  {pdfs.length>0?<div className="knowledgeLibraryRows">
   {pdfs.map(doc=><article key={doc.id}>
    <span className="knowledgePdfIcon" aria-hidden="true">{(doc.filename||"PDF").split(".").pop().toUpperCase().slice(0,4)}</span>
    <div>
     <strong>{doc.title}</strong>
     <p>{[doc.source,size(doc.size_bytes)].filter(Boolean).join(" · ")}</p>
     <div className="knowledgePdfLinks">
      <a href={base+"/documents/"+encodeURIComponent(doc.id)+"/view"}
       target="_blank" rel="noopener noreferrer">Abrir documento</a>
      <a href={base+"/documents/"+encodeURIComponent(doc.id)+"/download"}>
       Baixar cópia</a>
     </div>
    </div>
   </article>)}
  </div>:<div className="knowledgeNoPdfs">
   Nenhum arquivo disponível. Adicione documentos ao projeto.
  </div>}
  {!!memory?.pending_documents&&<div className="knowledgeIndexPrompt">
   <div><strong>{memory.pending_documents} documento(s) aguardando leitura</strong>
    <p>Indexe os arquivos para que suas páginas apareçam nas respostas documentais.</p></div>
   <button type="button" disabled={busy} onClick={indexPending}>
    {busy?"Lendo documentos…":"Indexar documentos pendentes"}</button>
  </div>}
  {!!memory?.indexed_documents&&<p className="knowledgeLibraryReady">
   Os textos indexados já podem ser consultados na aba Conversar com o conhecimento.
   Indexar documentos não é treinar um modelo de IA; as respostas com IA dependem de um modelo conectado.
  </p>}
  <details className="knowledgeLibraryAdvanced" onToggle={e=>setAdvanced(e.currentTarget.open)}>
   <summary>Gerenciar biblioteca e configurações avançadas</summary>
   <p>Leitura detalhada, dicionário semântico, conceitos para Modelagem, exclusão,
    recuperação da lixeira e referências sem PDF.</p>
   <p className="knowledgeLibraryExtra">Referências sem arquivo: {references.length} · Itens na lixeira: {deleted.length}</p>
   {advanced&&<KnowledgeLibrary project={project} revision={revision+counter}
    onDocumentDeleted={()=>{setCounter(n=>n+1);onUpdated?.()}}/>}
  </details>
 </div>;
}
