import React,{useCallback,useEffect,useState} from "react";
import {ConceptualGraph,IndicatorRequirements} from "./DomainConceptualGraph.jsx";

export async function domainApi(projectId,path,body){
 const res=await fetch("/api/projects/"+encodeURIComponent(projectId)+"/domains/"+path,{
  cache:"no-store",...(body?{method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({project_id:projectId,...body})}:{})});
 const data=await res.json().catch(()=>({}));
 if(!res.ok)throw Error(data.error||"Não foi possível acessar os domínios.");
 return data;
}
export function useDomainRegistry(projectId){
 const [registry,setRegistry]=useState({domains:[],documents:[],sources:[]}),[error,setError]=useState("");
 const refresh=useCallback(async()=>{if(!projectId)return;try{
  setRegistry(await domainApi(projectId,"list"));setError("");
 }catch(e){setError(e.message)}},[projectId]);
 useEffect(()=>{refresh()},[refresh]);
 return {registry,error,refresh};
}
const panel={border:"1px solid #dce6ef",padding:16,borderRadius:9,margin:"14px 0",display:"grid",gap:10};
const line={display:"flex",gap:10,alignItems:"center",flexWrap:"wrap"};
export function DomainManager({projectId,onChanged}){
 const {registry,error,refresh}=useDomainRegistry(projectId);
 const [name,setName]=useState(""),[selected,setSelected]=useState(""),[docs,setDocs]=useState([]),[busy,setBusy]=useState(false),[notice,setNotice]=useState(""),[failure,setFailure]=useState("");
 const d=registry.domains.find(x=>x.id===selected);
 const act=async(path,body)=>{setBusy(true);setFailure("");setNotice("");try{
  const result=await domainApi(projectId,path,body);
  if(path==="create"){setName("");setSelected(result.id);setDocs([])}
  setNotice(path==="create"?"Domínio cadastrado.":"Vínculos documentais salvos.");
  await refresh();onChanged?.(result);
 }catch(e){setFailure(e.message)}finally{setBusy(false)}};
 return <section className="knowledgePanel knowledgeDomainManager">
  <h3>Domínios de conhecimento</h3>
  <p>Organize o acervo por assunto. Um documento pode ser vinculado a vários domínios sem ser importado novamente.</p>
  {(error||failure)&&<p role="alert">{error||failure}</p>}{notice&&<p role="status">{notice}</p>}
  <div className="knowledgeDomainCreate"><label className="knowledgeField">Novo domínio <input value={name} onChange={e=>setName(e.target.value)} placeholder="Ex.: CAPAG, Folha de pagamento"/></label>
   <button disabled={busy||!name.trim()} onClick={()=>act("create",{name})}>Criar domínio</button></div>
  <label className="knowledgeField">Domínio para organizar <select value={selected} onChange={e=>{
   setSelected(e.target.value);setDocs(registry.domains.find(x=>x.id===e.target.value)?.documents||[]);
  }}><option value="">Selecione</option>{registry.domains.map(x=><option key={x.id} value={x.id}>{x.name} · {x.documents.filter(id=>registry.documents.some(doc=>doc.id===id)).length} documento(s)</option>)}</select></label>
  {d&&<>
   <div className="knowledgeDomainHeader"><strong>Documentos existentes neste projeto</strong><span>{docs.filter(id=>registry.documents.some(doc=>doc.id===id)).length} selecionados</span></div><div className="knowledgeDomainDocuments">
   {registry.documents.length?registry.documents.map(doc=><label key={doc.id} className="knowledgeDomainDoc"><input type="checkbox" checked={docs.includes(doc.id)} onChange={e=>setDocs(old=>e.target.checked?[...old,doc.id]:old.filter(x=>x!==doc.id))}/>{doc.title}</label>):<p>Nenhum documento disponível.</p>}</div>
   <button type="button" className="knowledgePrimaryButton" disabled={busy} onClick={()=>act("documents",{domain_id:d.id,documents:docs.filter(id=>registry.documents.some(doc=>doc.id===id))})}>Salvar vínculos</button>
  </>}
 </section>;
}

export function DomainModel({projectId,registry,analysisId}){
 const [origin,setOrigin]=useState("knowledge"),[mode,setMode]=useState("dimensional"),[did,setDid]=useState(""),[draft,setDraft]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const source=registry.sources.find(s=>s.analysis_id===analysisId);
 const domainId=origin==="data"?source?.domain_id:did;
 const provisional=registry.domains.find(d=>d.id===domainId)?.provisional;
 useEffect(()=>{setDraft(null);setError("")},[origin,mode,domainId,analysisId]);
 async function generate(){
  setBusy(true);setError("");try{setDraft(await domainApi(projectId,"model",{origin,mode,domain_id:domainId,analysis_id:analysisId}))}
  catch(e){setError(e.message)}finally{setBusy(false)}
 }
 return <section style={panel}>
  <h3>Modelagem por domínio</h3>
  <p>Use os documentos já vinculados ou uma fonte tabular cadastrada. Não é necessário importar novamente o acervo.</p>
  <label>Origem <select aria-label="Origem da modelagem" value={origin} disabled={busy} onChange={e=>setOrigin(e.target.value)}><option value="knowledge">Conhecimento documental — modelo conceitual candidato</option><option value="data">Dados + conhecimento do domínio</option></select></label>
  {origin==="knowledge"?<label>Domínio <select value={did} disabled={busy} onChange={e=>setDid(e.target.value)}><option value="">Selecione</option>{registry.domains.filter(d=>!d.provisional).map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>:<p>Fonte selecionada: {source?.name||"Escolha uma fonte cadastrada abaixo."} · {registry.domains.find(d=>d.id===domainId)?.name||"sem domínio"}</p>}
  <label>Tipo <select value={mode} disabled={busy} onChange={e=>setMode(e.target.value)}><option value="dimensional">Multidimensional</option><option value="relational">Relacional</option></select></label>
  {provisional&&<p>Confirme o assunto da fonte em Entrada de dados.</p>}
  <button disabled={busy||!domainId||provisional} onClick={generate}>{busy?"Gerando…":origin==="knowledge"?"Gerar modelo conceitual":"Gerar proposta de modelo"}</button>
  {error&&<p role="alert">{error}</p>}
  {draft&&<>
   <strong>{draft.items?"Elementos conceituais candidatos":"Proposta de modelo — revisão obrigatória"}</strong>
   {draft.graph&&<ConceptualGraph graph={draft.graph}/>}
   {(draft.graph||draft.indicator_requirements)&&<IndicatorRequirements items={draft.graph?.indicator_requirements||draft.indicator_requirements}/>}
   {!!draft.reviewed_visual_sources?.length&&<details open><summary>Diagramas revisados vinculados ao domínio ({draft.reviewed_visual_sources.length})</summary>{draft.reviewed_visual_sources.map(v=><section key={v.id}><h4>{v.title} · {v.graph.kind}</h4><p>Interpretação visual revisada; não é esquema físico aprovado.</p>{v.graph.nodes.map(n=><p key={n.id}>{n.label} — {n.type}: {n.details}</p>)}{v.graph.edges.map((e,i)=><p key={i}>{v.graph.nodes.find(n=>n.id===e.from)?.label} → {v.graph.nodes.find(n=>n.id===e.to)?.label}: {e.label} ({e.cardinality})</p>)}</section>)}</details>}
   {draft.items&&<details><summary>Inventário documental — {draft.items.length} elementos candidatos</summary>
   {(!draft.items.length?<p>Nenhuma evidência classificada no domínio. Vincule documentos em Conhecimento.</p>:draft.items.map((item,i)=><details key={i}><summary>{item.name} · {item.kind}</summary>{item.relationship&&<p>{item.relationship.source} → {item.relationship.predicate} → {item.relationship.target}</p>}{item.evidence.map(e=><p key={e.id}>{e.documento} · p. {e.pagina}: {e.trecho}</p>)}</details>))}
   </details>}
   {draft.tables?.map((t,i)=><article key={i} style={panel}><b>{t.name}</b><p>{t.kind} · grão: {t.grain}</p><table><thead><tr><th>Campo</th><th>Papel candidato</th><th>Evidências</th></tr></thead><tbody>{t.fields.map((f,j)=><tr key={j}><td>{f.name}</td><td>{f.role}{f.domain_semantics&&<div><b>Memória validada:</b> {f.domain_semantics.meaning}</div>}</td><td>{f.knowledge.map((k,z)=><div key={z}>{k.name} · {k.evidence.title}, p. {k.evidence.page} · {k.status}</div>)}</td></tr>)}</tbody></table></article>)}
   {draft.relationships?.map((r,i)=><p key={i}>{r.from} → {r.to}: {r.field} · {r.status}</p>)}
   {draft.warnings?.map((w,i)=><p key={i} className="hint">{w}</p>)}
   <button onClick={()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(draft,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="proposta-dominio.json";a.click();URL.revokeObjectURL(url)}}>Exportar JSON</button>
  </>}
 </section>;
}
