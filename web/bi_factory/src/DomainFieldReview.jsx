import React,{useEffect,useState} from "react";
import {domainApi} from "./DomainWorkspace.jsx";

const roleNames={identifier:"Identificador",code:"Código",measure:"Medida",date:"Data",time_component:"Período",category:"Categoria",description:"Descrição",boolean:"Booleano",unknown:"Indefinido"};

export default function DomainFieldReview({projectId,analysisId}){
 const [data,setData]=useState(null),[selected,setSelected]=useState(""),[role,setRole]=useState("unknown"),[meaning,setMeaning]=useState(""),[rid,setRid]=useState(""),[busy,setBusy]=useState(false),[docEv,setDocEv]=useState(null),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const field=data?.fields.find(x=>x.field_id===selected);
 const populate=f=>{setDocEv(f?.decision?.document_evidence?{document_id:f.decision.document_evidence.document_id,page:f.decision.document_evidence.page}:null);setSelected(f?.field_id||"");setRole(f?.decision?.role||f?.technical_role||"unknown");setMeaning(f?.decision?.meaning||"");setRid(f?.decision?.record_id||"")};
 const refresh=async()=>{const r=await domainApi(projectId,"fields",{analysis_id:analysisId});setData(r);populate(r.fields.find(f=>f.field_id===selected)||r.fields[0])};
 useEffect(()=>{let live=true;setData(null);setError("");setNotice("");if(analysisId)domainApi(projectId,"fields",{analysis_id:analysisId}).then(r=>{if(live){setData(r);populate(r.fields[0])}}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[projectId,analysisId]);
 const action=async path=>{setBusy(true);setError("");setNotice("");try{
  if(path==="interpret-field"){
   const r=await domainApi(projectId,path,{analysis_id:analysisId,field_id:selected});
   setRole(r.role);setMeaning(r.meaning);setRid(r.record_id||"");
   setNotice("Sugestão da IA local recebida. Revise antes de confirmar.");
  }else{
   await domainApi(projectId,path,{analysis_id:analysisId,field_id:selected,role,meaning,record_id:rid||null,document_evidence:docEv,confirmed:true});
   await refresh();setNotice("Decisão armazenada na memória do domínio.");
  }
 }catch(e){setError(e.message)}finally{setBusy(false)}};
 return <section className="catalogForm">
  <h3>Dicionário semântico da fonte</h3>
  <p>O perfil técnico é reaproveitado automaticamente. O conhecimento documental é filtrado pelo domínio; a interpretação por IA local é feita apenas no campo escolhido.</p>
  {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
  {data?.library&&data.library.read<data.library.documents&&<p role="status" className="hint">{data.library.documents-data.library.read} de {data.library.documents} documento(s) do projeto ainda não foram lidos. Em Conhecimento, use "Ler documentos" para que o texto deles entre no cruzamento com os campos.</p>}
  {data?.library&&data.library.documents===0&&<p role="status" className="hint">Este projeto ainda não tem documentos. Envie legislação e manuais em Conhecimento para cruzar com os campos.</p>}
  {data&&<><p><b>Domínio:</b> {data.domain} · {data.fields.length} campos · {data.fields.filter(f=>f.decision).length} decisões reutilizáveis</p>
  <label>Campo para revisão<select disabled={busy} value={selected} onChange={e=>populate(data.fields.find(f=>f.field_id===e.target.value))}>{data.fields.map(f=><option key={f.field_id} value={f.field_id}>{f.sheet} / {f.name} · {f.decision?"validado":(f.document_hits?.length?f.document_hits.length+" trecho(s) nos documentos":"sem trechos nos documentos")}</option>)}</select></label>
  {field&&<>
   <p>Tipo observado: <b>{field.type}</b> · papel técnico: <b>{roleNames[field.technical_role]||field.technical_role}</b> · distintos: {field.distinct_count??"—"} · nulos: {field.null_percentage??"—"}%{field.key_candidate?" · possível chave":""}</p>
   {field.document_hits?.length>0&&<div className="docHits"><h4>Encontrado nos documentos do projeto</h4>
    {field.document_hits.map(h=>{const on=docEv?.document_id===h.document_id&&docEv?.page===h.page;return <div key={h.document_id+"-"+h.page} className={"docHit"+(on?" on":"")}>
     <div className="docHitHead"><b>{h.title}</b><span>p. {h.page} · termos: {h.terms.join(", ")}</span></div>
     {h.suggestion?<p className="docDef">“{h.suggestion}”</p>:<p className="docExcerpt">{h.excerpt}</p>}
     <button disabled={busy} className={on?"":"ghost small"} onClick={()=>{setDocEv(on?null:{document_id:h.document_id,page:h.page});if(!on&&h.suggestion&&!meaning.trim())setMeaning(h.suggestion)}}>{on?"Trecho associado ✓":"Associar este trecho ao campo"}</button>
    </div>})}
   </div>}
   {field.matches.length?<details open><summary>Evidências documentais candidatas</summary>{field.matches.map(m=><div key={m.id} style={{borderBottom:"1px solid #dce6ef",padding:"8px 0"}}><b>{m.name}</b> · {m.evidence.title}, p. {m.evidence.page}<p>{m.quote}</p><small>{m.status==="approved"?"Registro documental aprovado":"Registro documental candidato"}</small></div>)}</details>:<p>{field.document_hits?.length?"Nenhum conceito registrado no domínio para este campo; use os trechos acima.":"Não há correspondência no texto dos documentos lidos nem nos conceitos do domínio. A análise técnica permanece válida como hipótese."}</p>}
   <button disabled={busy} onClick={()=>action("interpret-field")}>{busy?"Processando…":"Interpretar campo com IA local"}</button>
   <label>Papel confirmado<select value={role} disabled={busy} onChange={e=>setRole(e.target.value)}>{field.roles.map(r=><option key={r} value={r}>{roleNames[r]}</option>)}</select></label>
   <label>Significado do campo<textarea value={meaning} maxLength={600} disabled={busy} onChange={e=>setMeaning(e.target.value)} placeholder="Confirme ou escreva o significado de negócio."/></label>
   {docEv&&(()=>{const h=field.document_hits?.find(x=>x.document_id===docEv.document_id&&x.page===docEv.page);return <p className="hint"><b>Evidência documental:</b> {h?.title||"documento"}, p. {docEv.page}</p>})()}
   {field.matches.length>0&&   <label>Conceito do domínio<select value={rid} disabled={busy} onChange={e=>setRid(e.target.value)}><option value="">Nenhum conceito do domínio</option>{field.matches.map(m=><option key={m.id} value={m.id}>{m.name} · p. {m.evidence.page}</option>)}{field.decision?.record_id&&!field.matches.some(m=>m.id===field.decision.record_id)&&<option value={field.decision.record_id} disabled>Vínculo anterior — escolha uma evidência atual</option>}</select></label>}
   <button disabled={busy||!meaning.trim()||!field.roles.includes(role)||!!rid&&!field.matches.some(m=>m.id===rid)} onClick={()=>action("decide-field")}>Confirmar e memorizar associação</button>
   <p className="hint">A decisão é reutilizada somente no mesmo domínio e com assinatura de campo compatível. Não confirma cardinalidade, granularidade ou agregação.</p>
  </>}
  </>}
 </section>;
}
