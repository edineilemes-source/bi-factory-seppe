import React,{useEffect,useMemo,useState} from "react";

/* Modelagem só recebe evidências documentais do mesmo projeto.
 * A correspondência de um campo nunca altera medidas, fórmulas ou etapas
 * do pipeline sem revisão explícita de regras e de dados.
 */
export default function ModelKnowledgeContext({projectId,fields=[]}){
 const [term,setTerm]=useState("");
 const [matches,setMatches]=useState({});
 const [selected,setSelected]=useState(null);
 const [error,setError]=useState("");
 const [interpretation,setInterpretation]=useState(null);
 const [busy,setBusy]=useState(false);
 const [memoryStatus,setMemoryStatus]=useState(null);
 const candidates=useMemo(()=>[...new Map((fields||[]).map(f=>{
  const name=String(f.original_name||f.technical_name||"").trim();
  return [name.toLowerCase(),name];
 }).filter(([key,value])=>key&&value)).values()].slice(0,30),[fields]);
 const base="/api/projects/"+encodeURIComponent(projectId||"");
 const search=async(value,quiet=false)=>{
  if(!projectId||!value?.trim())return;
  if(!quiet)setBusy(true);
  setError("");
  try{
   const res=await fetch(base+"/knowledge-context",{
    method:"POST",headers:{"Content-Type":"application/json"},cache:"no-store",
    body:JSON.stringify({project_id:projectId,terms:[value.trim()]})
   });
   const data=await res.json().catch(()=>({}));
   if(!res.ok)throw Error(data.error||"Não foi possível consultar a memória do projeto");
   setMatches(old=>({...old,[value]:data.terms?.[0]||{matches:[]}}));
   setMemoryStatus({indexed_documents:data.indexed_documents,indexed_pages:data.indexed_pages});
   if(!quiet){setSelected(value);setInterpretation(null)}
  }catch(e){setError(e.message)}
  finally{if(!quiet)setBusy(false)}
 };
 useEffect(()=>{
  if(!projectId)return;
  let active=true;
  setMatches({});
  setSelected(null);
  const terms=candidates.filter(Boolean);
  fetch(base+"/knowledge-context",{
   method:"POST",headers:{"Content-Type":"application/json"},cache:"no-store",
   body:JSON.stringify({project_id:projectId,terms})
  }).then(async r=>{
   const data=await r.json().catch(()=>({}));
   if(!r.ok)throw Error(data.error||"Memória documental indisponível");
   return data;
  }).then(data=>{if(active){
   setMatches(Object.fromEntries(data.terms.map(x=>[x.field,x])));
   setMemoryStatus({indexed_documents:data.indexed_documents,
                    indexed_pages:data.indexed_pages});
  }}).catch(err=>{if(active)setError(err.message)});
  return()=>{active=false};
 },[projectId,candidates.join("|")]);
 if(!projectId)return <p>Selecione um projeto para consultar o Conhecimento na modelagem.</p>;
 const current=selected?matches[selected]:null;
 const known=candidates.filter(n=>(matches[n]?.matches||[]).length);
 return <section className="card" style={{padding:16,margin:"16px 0",display:"grid",gap:10}}>
  <h3 style={{margin:0}}>Conhecimento normativo aplicado à Modelagem</h3>
  <p className="hint">Esta etapa consulta automaticamente a memória documental do projeto,
   inclusive em novas sessões. Colunas como Despesa empenhada, Despesa liquidada e CAPAG
   são relacionadas a trechos e páginas dos PDFs indexados. Não é necessário redigitar conceitos
   nem explicar seu significado. Fórmulas e classificações continuam sujeitas à validação.</p>
  {memoryStatus&&<p className="hint">{memoryStatus.indexed_documents} PDF(s)
   com {memoryStatus.indexed_pages} página(s) na memória persistente do projeto.
   {!memoryStatus.indexed_documents?" Vá a Conhecimento e use 'Ler PDFs e incorporar conhecimento'.":""}
  </p>}
  {error&&<p role="alert" style={{color:"#b22"}}>{error}</p>}
  {candidates.length>0&&<div>
   <strong>Campos da fonte em análise</strong>
   <div style={{display:"flex",gap:7,flexWrap:"wrap",marginTop:8}}>
    {candidates.map(name=><button key={name} type="button" disabled={busy}
     onClick={()=>search(name)} style={{padding:"6px 8px",fontSize:12}}>
     {name}{matches[name]?.matches?.length?" · "+matches[name].matches.length+" evidência(s)":""}
    </button>)}
   </div>
   <p className="hint">{known.length} de {candidates.length} campo(s)
    com evidências recuperadas automaticamente. Clique em um campo para conferir as fontes.</p>
   {candidates.some(n=>matches[n]?.semantic_suggestion?.role_suggestion!=="indefinido"&&matches[n]?.semantic_suggestion)&&
    <details>
     <summary>Hipóteses de modelagem identificadas pelos nomes dos campos (revisão necessária)</summary>
     <div style={{display:"grid",gap:9,marginTop:10}}>
      {candidates.filter(n=>matches[n]?.semantic_suggestion?.role_suggestion!=="indefinido"&&matches[n]?.semantic_suggestion)
       .map(name=>{
        const card=matches[name].semantic_suggestion;
        return <div key={name} style={{border:"1px solid #dce5ef",padding:12,borderRadius:8}}>
         <strong>{name}</strong>
         <p style={{margin:"5px 0"}}>Papel sugerido: {card.role_suggestion.replaceAll("_"," ")}
          {" · "}Agregação: {card.aggregation}</p>
         <p style={{margin:"5px 0"}}>{card.recommendation}</p>
         {!!card.relationships_to_check?.length&&<p className="hint">
          Relações a verificar: {card.relationships_to_check.join(" ")}</p>}
         <small>Hipótese técnica pelo nome do campo; não é definição extraída da norma
          nem classificação aprovada.</small>
        </div>;
       })}
     </div>
    </details>}
   {known.length>0&&<details>
    <summary>Contexto automático disponível para {known.length} campo(s)</summary>
    <div style={{display:"grid",gap:8,marginTop:10}}>
     {known.map(name=>{
      const first=matches[name].matches[0];
      return <div key={name} style={{borderLeft:"3px solid #6e9bb1",padding:"6px 10px"}}>
       <strong>{name}</strong>
       <p style={{margin:"5px 0"}}>{first.excerpt}</p>
       <small>{first.title} · página {first.page} · trecho sujeito à validação</small>
      </div>;
     })}
    </div>
   </details>}
  </div>}
  <div className="catalogForm" style={{display:"flex",gap:8,alignItems:"end",flexWrap:"wrap"}}>
   <label style={{flex:"1 1 240px"}}>Pesquisar conceito ou medida
    <input value={term} onChange={e=>setTerm(e.target.value)}
     onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();search(term)}}}
     placeholder="Empenho, CAPAG, poupança corrente, receita…"/>
   </label>
   <button onClick={()=>search(term)} disabled={busy||!term.trim()}>
    {busy?"Consultando…":"Consultar conhecimento do projeto"}</button>
  </div>
  {current&&<div style={{display:"grid",gap:8}}>
   <strong>{selected}: {current.matches?.length||0} evidência(s)
    {current.business_concept?" · conceito aprovado":""}</strong>
   {current.business_concept&&
    <div style={{border:"1px solid #bfd9c7",padding:13,borderRadius:8}}>
     <strong>Conceito validado no dicionário do projeto · {current.business_concept.title}</strong>
     <p>{current.business_concept.definition}</p>
     <p className="hint">Origem: {current.business_concept.evidence?.map(x=>
      x.title+", página "+x.page).join("; ")}</p>
     <p className="hint">A aprovação do conceito não determina automaticamente
      o grão, a cardinalidade nem a fórmula de agregação da sua fonte de dados.</p>
    </div>}
   {current.semantic_suggestion?.role_suggestion!=="indefinido"&&current.semantic_suggestion&&
    <div style={{border:"1px solid #cfdae5",padding:12,borderRadius:8}}>
     <strong>Hipótese semântica de modelagem — não homologada</strong>
     <p>{current.semantic_suggestion.role_suggestion.replaceAll("_"," ")}
      {" · "}{current.semantic_suggestion.aggregation}</p>
     <p>{current.semantic_suggestion.recommendation}</p>
    </div>}
   {!!current.matches?.length&&<div className="actions">
    <button disabled={busy} onClick={async()=>{
     setBusy(true);setError("");setInterpretation(null);
     try{
      const r=await fetch(base+"/interpret",{method:"POST",
       headers:{"Content-Type":"application/json"},cache:"no-store",
       body:JSON.stringify({project_id:projectId,
        question:(current.search_terms?.[0]||selected)})});
      const data=await r.json().catch(()=>({}));
      if(!r.ok)throw Error(data.error||"Interpretação indisponível");
      setInterpretation(data);
     }catch(e){setError(e.message)}finally{setBusy(false)}
    }}>Pedir interpretação à IA local (opcional)</button>
   </div>}
   {interpretation&&<div style={{padding:12,border:"1px solid #cfdae5",borderRadius:8}}>
    <strong>{interpretation.status}</strong>
    {interpretation.interpretation&&<>
     <p>{interpretation.interpretation.explicacao}</p>
     <p className="hint">Classificação sugerida: {interpretation.interpretation.tipo_sugerido}</p>
     {interpretation.interpretation.formula_sugerida&&<p>Fórmula sugerida, não aprovada: <code>{interpretation.interpretation.formula_sugerida}</code></p>}
     <p className="hint">Lacunas: {interpretation.interpretation.lacunas||"a conferir"}</p>
    </>}
   </div>}
   {!current.matches?.length?<p>Não existe trecho indexado para este campo. Em Conhecimento, use a ação 'Ler PDFs e incorporar conhecimento'.</p>:
    current.matches.map((m,i)=><div key={m.document_id+"-"+m.page+"-"+i}
     style={{borderLeft:"3px solid #6e9bb1",padding:"8px 12px",background:"#f6f8fa"}}>
     <p style={{margin:"0 0 5px"}}>{m.excerpt}</p>
     <small>{m.title} · página {m.page} · referência documental para conferência
      {m.validity_note?" · "+m.validity_note:""}</small>
     <div style={{marginTop:6}}>
      <a href={base+"/documents/"+encodeURIComponent(m.document_id)+"/view"}
       target="_blank" rel="noopener noreferrer">Conferir página no PDF original</a>
     </div>
    </div>)}
   <p className="hint">A classificação como dimensão, medida, fórmula e período de vigência depende da revisão do responsável. Evidência textual não prova, por si, a regra de cálculo.</p>
  </div>}
 </section>;
}
