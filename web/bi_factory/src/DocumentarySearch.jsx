import React,{useEffect,useState} from "react";
export default function DocumentarySearch({project}){
 const base="/api/projects/"+encodeURIComponent(project.id);
 const [docs,setDocs]=useState([]),[doc,setDoc]=useState(""),[question,setQuestion]=useState(""),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
 useEffect(()=>{const ctl=new AbortController();fetch(base+"/library",{signal:ctl.signal}).then(async r=>{if(!r.ok)throw Error("Não foi possível abrir biblioteca");return r.json()}).then(x=>setDocs((x.documents||[]).filter(d=>d.type==="document"&&!d.deleted_at&&d.file_available))).catch(e=>{if(e.name!=="AbortError")setError(e.message)});return()=>ctl.abort()},[base]);
 async function ask(e){e.preventDefault();if(busy||question.trim().length<3)return;setBusy(true);setError("");setResult(null);
 try{const r=await fetch(base+"/ask-knowledge",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({project_id:project.id,question,document_id:doc||null,mode:"documentary"})});const x=await r.json();if(!r.ok)throw Error(x.error||"Falha na pesquisa");setResult(x);setQuestion("")}catch(e){setError(e.message)}finally{setBusy(false)}}
 return <section className="knowledgePanel" style={{display:"grid",gap:14}}>
 <h2>Pesquisar nos documentos</h2><p>Digite uma palavra, expressão ou pergunta. Os resultados são trechos originais, não respostas geradas.</p>
 {result&&<section aria-live="polite"><h3>{result.question}</h3><p>{result.message}</p>{result.evidence?.map((hit,i)=><article className="knowledgePanel" key={hit.document_id+"-"+hit.page+"-"+i}><strong>{hit.title} · {hit.locator_kind||"página"} {hit.page}</strong><p style={{whiteSpace:"pre-wrap"}}>{hit.excerpt}</p><a href={base+"/documents/"+encodeURIComponent(hit.document_id)+"/view"} target="_blank" rel="noopener noreferrer">Abrir original</a></article>)}</section>}
 {error&&<p role="alert">{error}</p>}
 <form className="catalogForm" onSubmit={ask}><label>Documento<select value={doc} onChange={e=>{setDoc(e.target.value);setResult(null)}} disabled={busy}><option value="">Todos os documentos do projeto</option>{docs.map(d=><option key={d.id} value={d.id}>{d.title||d.filename}</option>)}</select></label><label>Pesquisa<input value={question} onChange={e=>setQuestion(e.target.value)} maxLength={240} placeholder="O que deseja localizar?" disabled={busy}/></label><button disabled={busy||question.trim().length<3}>{busy?"Pesquisando…":"Pesquisar"}</button></form>
 </section>;
}
