import React,{useEffect,useState} from "react";

/* Perguntas ao acervo do projeto. Mostra a origem de cada resposta.
 * Sem modelo local, o primeiro resultado é literalmente trecho do PDF.
 */
const EXAMPLES=["O que é CAPAG?","O que é despesa?","O que é empenho?",
 "Como funciona a liquidação da despesa?"];
export default function KnowledgeQuestions({projectId}){
 const [question,setQuestion]=useState("");
 const [response,setResponse]=useState(null);
 const [error,setError]=useState("");
 const [busy,setBusy]=useState(false);
 const [memory,setMemory]=useState(null);
 const base="/api/projects/"+encodeURIComponent(projectId||"");
 useEffect(()=>{
  if(!projectId)return;
  let active=true;
  setResponse(null);setError("");setQuestion("");
  fetch(base+"/knowledge-memory",{cache:"no-store"})
   .then(async r=>{
    const data=await r.json().catch(()=>({}));
    if(!r.ok)throw Error(data.error||"Não foi possível consultar a memória");
    return data;
   })
   .then(data=>{if(active)setMemory(data)})
   .catch(e=>{if(active)setError(e.message)});
  return()=>{active=false};
 },[projectId,base]);
 const ask=async value=>{
  const text=String(value||"").trim();
  if(!projectId||text.length<3||busy)return;
  setQuestion(text);setError("");setBusy(true);setResponse(null);
  try{
   const res=await fetch(base+"/ask-knowledge",{
    method:"POST",headers:{"Content-Type":"application/json"},cache:"no-store",
    body:JSON.stringify({project_id:projectId,question:text})
   });
   const data=await res.json().catch(()=>({}));
   if(!res.ok)throw Error(data.error||"Falha ao pesquisar nos PDFs");
   setResponse(data);
  }catch(e){setError(e.message)}
  finally{setBusy(false)}
 };
 if(!projectId)return null;
 return <section className="card" style={{padding:18,display:"grid",gap:12}}>
  <div>
   <h2 style={{margin:"0 0 6px"}}>Pergunte aos PDFs do projeto</h2>
   <p className="hint" style={{margin:0}}>Pergunte em linguagem natural. A busca consulta
    somente o conhecimento documental deste projeto e apresenta a fonte e a página.
    Se houver IA local configurada, ela poderá interpretar os trechos encontrados.</p>
  </div>
  {memory&&<div className="hint" role="status">
   {memory.indexed_documents} PDF(s) com texto indexado · {memory.indexed_pages} página(s)
   {memory.pending_documents>0?" · "+memory.pending_documents+" aguardando leitura":""}
  </div>}
  <form className="catalogForm" style={{display:"flex",gap:9,flexWrap:"wrap",alignItems:"end"}}
   onSubmit={e=>{e.preventDefault();ask(question)}}>
   <label style={{flex:"1 1 250px"}}>Sua pergunta
    <input value={question} maxLength={240} disabled={busy}
     onChange={e=>setQuestion(e.target.value)}
     placeholder="Ex.: O que é capacidade de pagamento (CAPAG)?"/>
   </label>
   <button type="submit" disabled={busy||question.trim().length<3}>
    {busy?"Consultando documentos…":"Perguntar ao conhecimento"}
   </button>
  </form>
  <div style={{display:"flex",flexWrap:"wrap",gap:7}}>
   {EXAMPLES.map(example=><button key={example} type="button" disabled={busy}
    onClick={()=>ask(example)} style={{fontSize:12,padding:"6px 9px"}}>
    {example}</button>)}
  </div>
  {error&&<p role="alert" style={{color:"#a32a2a"}}>{error}</p>}
  {response&&<div style={{display:"grid",gap:11,borderTop:"1px solid #dce5ef",paddingTop:12}}
   aria-live="polite">
   <h3 style={{margin:0}}>Resultado da consulta</h3>
   {response.suggestion&&<p style={{margin:0}}>{response.suggestion}</p>}
   <div className="hint">{response.answer_type==="approved_concept"
    ?"Conceito semântico aprovado no projeto — fonte documentada":
    response.answer_type==="ai_local"?"Interpretação pela IA local, sujeita à revisão":
    response.answer_type==="excerpt"?"Trecho documental recuperado, sem interpretação por IA":
    "Sem resposta documentada"}</div>
   {response.answer?<blockquote style={{margin:0,padding:"10px 14px",
    borderLeft:"3px solid #6e9bb1",background:"#f6f8fa",whiteSpace:"pre-wrap"}}>
    {response.answer}</blockquote>:
    <p>{response.message}</p>}
   {response.evidence?.length>0&&<details>
    <summary>Conferir documentos e páginas ({response.evidence.length})</summary>
    <div style={{display:"grid",gap:10,paddingTop:10}}>
     {response.evidence.map((item,i)=><div key={item.document_id+"-"+item.page+"-"+i}
      style={{border:"1px solid #dce5ef",padding:12,borderRadius:8}}>
      <strong>{item.title} · página {item.page}</strong>
      <p style={{margin:"7px 0",whiteSpace:"pre-wrap"}}>{item.excerpt}</p>
      <div className="actions">
       <a href={base+"/documents/"+encodeURIComponent(item.document_id)+"/view"}
        target="_blank" rel="noopener noreferrer">Abrir PDF original</a>
       {item.source_url&&<a href={item.source_url} target="_blank"
        rel="noopener noreferrer">Consultar órgão emissor</a>}
      </div>
      <small>SHA-256: {item.sha256?.slice(0,16)}… · Referência para conferência</small>
     </div>)}
    </div>
   </details>}
   {response.answer&&<p className="hint" style={{margin:0}}>
    {response.message} O sistema não valida automaticamente vigência normativa,
    conceitos ou fórmulas. Confira as fontes antes de usar regras de cálculo.</p>}
  </div>}
 </section>;
}
