import React,{useEffect,useState} from "react";
const image=d=>/\.(png|jpe?g|webp)$/i.test(d.filename||"")&&d.file_available&&!d.deleted_at;
async function api(url,body){
 const r=await fetch(url,{cache:"no-store",...(body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{})});
 const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(data.error||"Erro HTTP "+r.status);return data;
}
export default function KnowledgeVisual({projectId,revision=0}){
 const base="/api/projects/"+encodeURIComponent(projectId);
 const [docs,setDocs]=useState([]),[list,setList]=useState([]),[model,setModel]=useState("qwen2.5vl:3b"),[selected,setSelected]=useState(""),[busy,setBusy]=useState(false),[error,setError]=useState(""),[current,setCurrent]=useState(null),[edit,setEdit]=useState("");
 const refresh=async()=>{const [l,v]=await Promise.all([api(base+"/library"),api(base+"/visual-knowledge/list")]);setDocs(l.documents.filter(image));setList(v.candidates);setModel(v.model)};
 useEffect(()=>{refresh().catch(e=>setError(e.message))},[projectId,revision]);
 const show=row=>{setCurrent(row);setEdit(JSON.stringify(row.graph,null,2));setError("")};
 const analyze=async()=>{setBusy(true);setError("");try{const row=await api(base+"/visual-knowledge/analyze",{project_id:projectId,document_id:selected});show(row);await refresh()}catch(e){setError(e.message)}finally{setBusy(false)}};
 const review=async decision=>{setBusy(true);setError("");try{const row=await api(base+"/visual-knowledge/review",{project_id:projectId,id:current.id,decision,confirmed:true,graph:JSON.parse(edit)});show(row);await refresh()}catch(e){setError(e.message)}finally{setBusy(false)}};
 const doc=docs.find(d=>d.id===(current?.document_id||selected));
 return <section className="card" style={{padding:18,display:"grid",gap:12}}>
  <h2>Interpretação visual de imagens e diagramas</h2>
  <p>Motor visual local: {model}. Reconhece elementos, possíveis conexões e ambiguidades. O OCR sozinho não reconhece relacionamentos. Confira a imagem antes de aprovar.</p>
  {error&&<p role="alert" style={{color:"#a32a2a"}}>{error}</p>}
  {!docs.length&&<p>Adicione uma imagem na entrada de conhecimento.</p>}
  <label>Imagem<select value={selected} disabled={busy} onChange={e=>{setSelected(e.target.value);setCurrent(null)}}><option value="">Selecione</option>{docs.map(d=><option key={d.id} value={d.id}>{d.title}</option>)}</select></label>
  <button type="button" disabled={busy||!selected} onClick={analyze}>{busy?"Processando localmente…":"Interpretar diagrama com IA visual"}</button>
  {!!list.length&&<label>Análises armazenadas<select disabled={busy} value={current?.id||""} onChange={e=>{const row=list.find(x=>x.id===e.target.value);if(row)show(row);else setCurrent(null)}}><option value="">Selecione</option>{list.map(r=><option key={r.id} value={r.id}>{r.title} · {r.status}</option>)}</select></label>}
  {doc&&<img src={base+"/documents/"+encodeURIComponent(doc.id)+"/view"} alt={doc.title} style={{maxWidth:"100%",maxHeight:480,objectFit:"contain"}}/>}
  {current&&<>
   <h3>{current.graph.kind} · {current.status==="approved"?"Revisado":current.status==="rejected"?"Rejeitado":"Proposta a revisar"}</h3>
   <ul>{current.graph.nodes.map(n=><li key={n.id}>{n.label} — {n.type}: {n.details}</li>)}</ul>
   <ul>{current.graph.edges.map((e,i)=><li key={i}>{current.graph.nodes.find(n=>n.id===e.from)?.label} → {current.graph.nodes.find(n=>n.id===e.to)?.label}: {e.label} ({e.cardinality})</li>)}</ul>
   {current.graph.uncertainties.map((u,i)=><p key={i}>Dúvida: {u}</p>)}
   <label>Corrigir a proposta estruturada antes de revisar<textarea rows={12} disabled={busy} value={edit} onChange={e=>setEdit(e.target.value)}/></label>
   <p>Ao aprovar, a interpretação fica disponível na proposta de modelagem dos domínios vinculados à imagem. Não cria tabelas nem chaves automaticamente.</p>
   <div className="actions"><button type="button" disabled={busy} onClick={()=>review("approved")}>Confirmar revisão e aprovar</button><button type="button" disabled={busy} onClick={()=>review("rejected")}>Rejeitar proposta</button></div>
  </>}
 </section>
}
