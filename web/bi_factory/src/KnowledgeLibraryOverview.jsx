import React,{useEffect,useRef,useState} from "react";
import KnowledgeLibrary from "./KnowledgeLibrary.jsx";

const get=async(url,opts)=>{
 const response=await fetch(url,{cache:"no-store",...opts});
 const data=await response.json().catch(()=>({}));
 if(!response.ok)throw Error(data.error||"Erro HTTP "+response.status+" ao acessar o acervo");
 return data;
};
const size=n=>n?(n/1024/1024).toLocaleString("pt-BR",{maximumFractionDigits:2})+" MB":"Tamanho não informado";

export default function KnowledgeLibraryOverview({project,revision=0,onGoSearch,onUpdated,compact=false,blocked=false}){
 const base="/api/projects/"+encodeURIComponent(project?.id||"");
 const [documents,setDocuments]=useState([]);
 const [memory,setMemory]=useState(null);
 const [error,setError]=useState("");
 const [notice,setNotice]=useState("");
 const [busy,setBusy]=useState(false);
 const [advanced,setAdvanced]=useState(false);
 const [query,setQuery]=useState("");
 const [confirmDelete,setConfirmDelete]=useState(null);
 const confirmation=useRef(null);
 useEffect(()=>{if(confirmDelete&&confirmation.current&&!confirmation.current.open)confirmation.current.showModal()},[confirmDelete]);
 const [preview,setPreview]=useState(null);
 const [showTrash,setShowTrash]=useState(false);
 const [counter,setCounter]=useState(0);
 useEffect(()=>{
  if(!project?.id)return;
  let active=true;
  get(base+"/library").then(l=>{if(active){setDocuments(l.documents||[]);setError("")}}).catch(e=>{if(active)setError(e.message)});
  if(!compact)get(base+"/knowledge-memory").then(m=>{if(active)setMemory(m)}).catch(e=>{if(active)setError(e.message)});
  return()=>{active=false};
 },[project?.id,base,revision,counter,compact]);
 const live=documents.filter(x=>!x.deleted_at);
 const pdfs=live.filter(x=>x.type==="document"&&x.sha256&&x.file_available);
 const references=live.filter(x=>!(x.type==="document"&&x.sha256&&x.file_available));
 const deleted=documents.filter(x=>x.deleted_at);
 const visible=live.filter(x=>!query||[x.title,x.filename,x.source,x.reference].filter(Boolean).join(" ").toLocaleLowerCase("pt-BR").includes(query.toLocaleLowerCase("pt-BR")));
 async function mutate(doc,restore=false){
  if(busy||blocked)return;
  setBusy(true);setError("");setNotice("");
  try{
   const endpoint=base+"/documents/"+encodeURIComponent(doc.id);
   const result=await get(endpoint+(restore?"/restore":"/delete"),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({project_id:project.id,confirmed:true})});
   if(result.ok!==true||result.document_id!==doc.id)throw Error("O servidor não confirmou a alteração. Atualize a aplicação.");
   const library=await get(base+"/library");
   if(!Array.isArray(library.documents))throw Error("Não foi possível verificar a lista do servidor.");
   const row=library.documents.find(x=>x.id===doc.id);
   if(!row||Boolean(row.deleted_at)===restore)throw Error("A alteração não foi confirmada no acervo. Tente novamente.");
   setDocuments(library.documents);
   setPreview(null);setConfirmDelete(null);setCounter(n=>n+1);onUpdated?.();
   setNotice(restore?"Documento restaurado.":"Documento excluído do acervo ativo. Você pode recuperá-lo na lixeira.");
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function indexPending(){
  if(busy||blocked||!memory?.pending_documents)return;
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
  {!compact&&<div className="knowledgeLibrarySummary">
   <div><strong>{pdfs.length}</strong><span>Arquivos guardados</span></div>
   <div><strong>{memory?.indexed_documents??"—"}</strong><span>Arquivos indexados</span></div>
   <div><strong>{memory?.indexed_pages??"—"}</strong><span>Páginas/segmentos consultáveis</span></div>
  </div>}
  <div className="knowledgeLibraryToolbar">
   <div><h3>Documentos do projeto ({live.length})</h3><p>Acervo permanente. Os arquivos continuam nesta lista após novos envios.</p></div>
   {onGoSearch&&<button type="button" className="knowledgeQuietButton" onClick={onGoSearch}>Adicionar documentos</button>}
  </div>
  <label className="knowledgeField">Localizar documento<input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Nome, assunto ou órgão"/></label>
  {visible.length?<div className="knowledgeLibraryRows">
   {visible.map(doc=><article key={doc.id}>
    <span className="knowledgePdfIcon" aria-hidden="true">{doc.type==="document"?(doc.filename||"PDF").split(".").pop().toUpperCase().slice(0,4):"REF"}</span>
    <div className="knowledgeDocMain">
     <strong>{doc.title||doc.filename}</strong>
     <p>{[doc.source,doc.size_bytes?size(doc.size_bytes):null,doc.read_status||doc.status].filter(Boolean).join(" · ")}</p>
     <div className="knowledgePdfLinks">
      {doc.type==="document"&&doc.file_available&&<><button type="button" className="knowledgeQuietButton" onClick={()=>setPreview(doc)}>Visualizar</button><a className="knowledgeQuietButton" href={base+"/documents/"+encodeURIComponent(doc.id)+"/download"}>Baixar</a></>}
      {doc.type==="official_reference"&&doc.source_url&&<a href={doc.source_url} target="_blank" rel="noopener noreferrer">Abrir referência</a>}
      <button type="button" className="knowledgeDangerButton" disabled={busy||blocked} onClick={()=>{setError("");setConfirmDelete(doc)}}>Excluir</button>
     </div>
    </div>
   </article>)}
  </div>:<div className="knowledgeNoPdfs">{query?"Nenhum documento corresponde ao filtro.":"Nenhum arquivo no acervo ativo."}</div>}
  {preview&&<section className="knowledgePanel" aria-label="Visualização do documento">
   <div className="knowledgeLibraryToolbar"><h3>{preview.title}</h3><button type="button" className="knowledgeQuietButton" onClick={()=>setPreview(null)}>Fechar</button></div>
   {/\.(pdf|png|jpe?g|webp|txt)$/i.test(preview.filename||".pdf")?<iframe title={preview.title} src={base+"/documents/"+encodeURIComponent(preview.id)+"/view"} style={{width:"100%",height:480,border:"1px solid #dce6ef"}}/>:<p>Use o download para abrir esse formato no aplicativo correspondente.</p>}
   <div className="knowledgePdfLinks"><a href={base+"/documents/"+encodeURIComponent(preview.id)+"/download"} className="knowledgeQuietButton">Baixar original</a><button type="button" className="knowledgeDangerButton" disabled={busy||blocked} onClick={()=>{setError("");setConfirmDelete(preview)}}>Excluir documento</button></div>
  </section>}
  {confirmDelete&&<dialog ref={confirmation} className="knowledgeConfirm knowledgeDeleteDialog" aria-label="Confirmar exclusão" onCancel={e=>{e.preventDefault();if(!busy)setConfirmDelete(null)}}>
   <strong>Excluir {confirmDelete.title}?</strong>{error&&<p role="alert" className="knowledgeError">{error}</p>}<p>O arquivo sairá do acervo ativo, da memória consultável e das fontes de modelagem. A cópia permanece recuperável na lixeira.</p>
   <div className="knowledgePdfLinks"><button type="button" disabled={busy||blocked} className="knowledgeDangerButton" onClick={()=>mutate(confirmDelete)}>{busy?"Excluindo…":"Confirmar exclusão"}</button><button type="button" className="knowledgeQuietButton" disabled={busy} onClick={()=>setConfirmDelete(null)}>Cancelar</button></div>
  </dialog>}
  <details className="knowledgeLibraryAdvanced" open={showTrash} onToggle={e=>setShowTrash(e.currentTarget.open)}>
   <summary>Lixeira ({deleted.length})</summary>
   {deleted.map(doc=><div className="knowledgeQueueRow" key={doc.id}><span>{doc.title}</span><button type="button" className="knowledgeQuietButton" disabled={busy||blocked} onClick={()=>mutate(doc,true)}>Restaurar</button></div>)}
  </details>
  {!compact&&!!memory?.pending_documents&&<div className="knowledgeIndexPrompt">
   <div><strong>{memory.pending_documents} documento(s) aguardando leitura</strong>
    <p>Indexe os arquivos para que suas páginas apareçam nas respostas documentais.</p></div>
   <button type="button" disabled={busy} onClick={indexPending}>
    {busy?"Lendo documentos…":"Indexar documentos pendentes"}</button>
  </div>}
  {!compact&&!!memory?.indexed_documents&&<p className="knowledgeLibraryReady">
   Os textos indexados já podem ser consultados na aba Conversar com o conhecimento.
   Indexar documentos não é treinar um modelo de IA; as respostas com IA dependem de um modelo conectado.
  </p>}
  {!compact&&<details className="knowledgeLibraryAdvanced" onToggle={e=>setAdvanced(e.currentTarget.open)}>
   <summary>Gerenciar biblioteca e configurações avançadas</summary>
   <p>Leitura detalhada, dicionário semântico, conceitos para Modelagem, exclusão,
    recuperação da lixeira e referências sem PDF.</p>
   <p className="knowledgeLibraryExtra">Referências sem arquivo: {references.length} · Itens na lixeira: {deleted.length}</p>
   {advanced&&<KnowledgeLibrary project={project} revision={revision+counter}
    onDocumentDeleted={()=>{setCounter(n=>n+1);onUpdated?.()}}/>}
  </details>}
 </div>;
}
