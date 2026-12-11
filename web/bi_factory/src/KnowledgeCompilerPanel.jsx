import React,{useEffect,useState,useCallback} from "react";
import {DomainManager} from "./DomainWorkspace.jsx";

const labels={concept:"Conceitos",entity:"Entidades",relationship:"Relacionamentos",fact_to_review:"Fatos a revisar",fact:"Fatos",dimension:"Dimensões",measure:"Medidas",indicator:"Indicadores",rule:"Regras",document_reference:"Referências",incomplete_review:"Termos incompletos"};
const statuses={idle:"Nenhuma execução nesta sessão do servidor",queued:"Na fila",running:"Processando",paused:"Pausado / lote encerrado",completed:"Execução encerrada",completed_with_pending:"Execução encerrada com pendências",failed:"Interrompido por falha"};
const baseFor=id=>"/api/projects/"+encodeURIComponent(id)+"/compiler/";
async function api(id,path,body){
 const r=await fetch(baseFor(id)+path,{cache:"no-store",...(body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({project_id:id,...body})}:{})});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(d.error||"API do compilador indisponível");
 return d;
}
const panel={padding:18,margin:"14px 0",border:"1px solid #dce6ef",borderRadius:10,background:"#fff",display:"grid",gap:12};
const toolbar={display:"flex",flexWrap:"wrap",gap:8,alignItems:"center"};
const hint={fontSize:12,color:"#64748b"};
export function KnowledgeCompilerPanel({projectId}){
 const [status,setStatus]=useState(null),[groups,setGroups]=useState([]),[filter,setFilter]=useState(""),[search,setSearch]=useState("");
 const [error,setError]=useState(""),[busy,setBusy]=useState(false),[mode,setMode]=useState("quick"),[limit,setLimit]=useState(5),[page,setPage]=useState(0);
 const refresh=useCallback(async()=>{
  try{const s=await api(projectId,"status");setStatus(s);setError("")}
  catch(e){setError(e.message)}
 },[projectId]);
 useEffect(()=>{if(!projectId)return;refresh();const t=setInterval(refresh,5000);return()=>clearInterval(t)},[projectId,refresh]);
 useEffect(()=>{let alive=true;if(projectId)api(projectId,"catalog").then(c=>{if(alive)setGroups(c.groups||[])}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[projectId,status?.records,status?.approved,status?.groups,status?.job?.status]);
 const action=async(path,body)=>{setBusy(true);setError("");try{await api(projectId,path,body);await refresh();if(path==="review"){const c=await api(projectId,"catalog");setGroups(c.groups||[])}}catch(e){setError(e.message)}finally{setBusy(false)}};
 const [area,setArea]=useState("processar");
 const job=status?.job;
 const origins={manual:"Comando manual",upload:"Escolhido durante o envio",automatic:"Processamento automático"};
 const allScanned=!!status?.scan_total&&status.scanned===status.scan_total;
 const running=["running","queued"].includes(status?.job?.status);
 const filtered=groups.filter(g=>(!filter||g.categoria_sugerida===filter)&&(!search||g.nomes.join(" ").toLocaleLowerCase("pt-BR").includes(search.toLocaleLowerCase("pt-BR"))));
 return <section className="knowledgeAcquisition">
  <header className="knowledgePanel"><h2>Aquisição de conhecimento</h2><p className="hint">Organize os assuntos, processe o acervo e revise os resultados em etapas separadas.</p>
  <nav className="knowledgeSubnav" aria-label="Etapas de aquisição">{[["dominios","1. Domínios"],["processar","2. Processamento"],["resultados","3. Resultados"]].map(([id,title])=><button key={id} type="button" aria-pressed={area===id} className={area===id?"isActive":""} onClick={()=>setArea(id)}>{title}</button>)}</nav></header>
  {area==="dominios"&&<DomainManager projectId={projectId}/>}
  <section className="knowledgePanel" hidden={area!=="processar"}>
  <h3>Processamento do acervo</h3><p className="hint">A varredura lexical é rápida; a interpretação por IA é local e incremental. O processamento considera o acervo ativo do projeto.</p>
  {error&&<p role="alert" style={{color:"#a32a2a"}}>{error}</p>}
  <div className="knowledgeMetrics">
   {[["Documentos ativos",status?.documents],["Documentos indexados",status?.indexed],["Registros candidatos",status?.records],["Grupos",status?.groups],["Aprovados",status?.approved]].map(([n,v])=><div key={n} style={{padding:12,background:"#f4f8fb",borderRadius:8}}><strong style={{fontSize:23}}>{v??"—"}</strong><div style={hint}>{n}</div></div>)}
  </div>
  <p className="knowledgeJobStatus" role="status"><b>{statuses[status?.job?.status]||"Consultando…"}</b> {status?.job?.phase&&" · "+(labels[status.job.phase]||status.job.phase)} {status?.job?.page?" · página "+status.job.page:""} {job?.mode!=="quick"&&job?.status!=="idle"&&job?.processed!=null?" · "+job.processed+" tentativas IA neste lote":""} {job?.origin&&" · "+(origins[job.origin]||job.origin)} {job?.started_at&&" · "+new Date(job.started_at*1000).toLocaleString("pt-BR")} {status?.job?.failed?" · "+status.job.failed+" falhas":""}</p>
  {status?.job?.error&&<p role="alert">Motivo: {status.job.error}</p>}
  <p className="hint">Os indicadores abaixo mostram a cobertura acumulada do acervo, inclusive execuções anteriores. Não significam que um novo processamento foi iniciado ao abrir esta página.</p>
  <label>Varredura lexical acumulada (não é interpretação por IA): {status?.scanned??0} / {status?.scan_total??0} trechos <progress value={status?.scanned??0} max={Math.max(1,status?.scan_total??1)} style={{width:"100%"}}/></label>
  {job?.reprocess&&<label>Nova varredura: {job.scanned??0} / {job.scan_total??status?.scan_total??0} trechos <progress value={job.scanned??0} max={Math.max(1,job.scan_total??status?.scan_total??1)}/></label>}
  <label>Interpretação geral por IA: {status?.done??0} / {status?.planned??0} trechos <progress value={status?.done??0} max={Math.max(1,status?.planned??1)} style={{width:"100%"}}/></label>
  <div style={toolbar}>
   <label>Modo <select value={mode} onChange={e=>setMode(e.target.value)} disabled={running}><option value="quick">Aquisição rápida — varredura lexical</option><option value="focused">Aprofundar com IA — prioridade modelagem</option><option value="general">Aprofundar com IA — acervo geral</option></select></label>
   <label>Lote <select value={limit} onChange={e=>setLimit(Number(e.target.value))} disabled={running||mode==="quick"}><option value={5}>5 trechos IA</option><option value={20}>20 trechos</option><option value={100}>100 trechos</option><option value={0}>Todos os pendentes elegíveis</option></select></label>
   <button disabled={busy||running||!status?.documents} onClick={()=>action("start",{mode,limit:mode==="quick"?0:limit})}>{mode==="quick"?(allScanned?"Verificar pendências":"Mapear trechos pendentes"):"Interpretar com IA"}</button>
   {mode==="quick"&&<button type="button" disabled={busy||running||!status?.documents} onClick={()=>action("start",{mode:"quick",limit:0,reprocess:true})}>Refazer varredura completa</button>}
   <button disabled={!running||busy} onClick={()=>action("pause",{})}>Pausar após trecho atual</button>
   <label><input type="checkbox" checked={status?.auto===true} disabled={busy||!status} onChange={e=>action("settings",{auto:e.target.checked})}/> Processar automaticamente novos documentos</label>
  </div>
  <p style={hint}>A opção automática faz a varredura lexical após inclusão/indexação. A interpretação IA é opcional e incremental, uma fila por trecho. Resultados lexicais são hipóteses por vocabulário, não compreensão de fórmulas, vigência ou relações. Checkpoints persistem após interrupções. Refazer a varredura relê todos os trechos indexados sem apagar aprovações, rejeições ou duplicar candidatos idênticos. A IA mantém sua fila incremental independente. {status?.source}</p>
  </section>
  <section className="knowledgePanel" hidden={area!=="resultados"}>
  <h3>Dicionário semântico</h3>
  <div style={toolbar}><label>Categoria <select value={filter} onChange={e=>{setFilter(e.target.value);setPage(0)}}><option value="">Todas</option>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v} ({status?.categories?.[k]||0})</option>)}</select></label>
  <label>Pesquisar <input value={search} onChange={e=>{setSearch(e.target.value);setPage(0)}} placeholder="CAPAG, empenho…"/></label></div>
  <p style={hint}>{filtered.length} grupos · candidatos exigem revisão, inclusive classificação e vigência.</p>
  {filtered.slice(page*20,(page+1)*20).map(g=><details key={g.categoria_sugerida+"-"+g.chave} style={{border:"1px solid #e0e9ef",padding:12,borderRadius:8}}>
   <summary style={{cursor:"pointer"}}><strong>{g.nomes[0]}</strong> · {labels[g.categoria_sugerida]||g.categoria_sugerida} · {g.evidencias.length} evidência(s)</summary>
   {g.nomes.length>1&&<p style={hint}>Variações: {g.nomes.join(" · ")}</p>}
   {g.relacao&&<p>{g.relacao.source} — {g.relacao.predicate} — {g.relacao.target}</p>}
   {g.evidencias.map(e=><article key={e.id} style={{padding:12,borderTop:"1px solid #e0e9ef"}}>
    <b>{e.documento} · página/segmento {e.pagina}</b><p style={{whiteSpace:"pre-wrap"}}>{e.trecho}</p>
    <p style={hint}>Origem: {e.motor==="lexical-scan-v1"?"Varredura lexical (não IA)":"Extração IA"} · Classificação original: {labels[e.classificacao_original]||e.classificacao_original} · {e.status_original}</p>
    <a href={"/api/projects/"+encodeURIComponent(projectId)+"/documents/"+encodeURIComponent(e.document_id)+"/view"} target="_blank" rel="noreferrer">Conferir original</a>
    <div style={toolbar}>
     <button disabled={busy||e.status_original==="approved"} onClick={()=>{if(window.confirm("Aprovar o registro original após verificar a evidência?"))action("review",{id:e.id,decision:"approved",confirmed:true})}}>Aprovar registro original</button>
     <button disabled={busy} onClick={()=>{if(window.confirm("Rejeitar este registro?"))action("review",{id:e.id,decision:"rejected",confirmed:true})}}>Rejeitar</button>
    </div>
   </article>)}
  </details>)}
  <div style={toolbar}><button disabled={!page} onClick={()=>setPage(p=>p-1)}>Anterior</button><span>Página {page+1}</span><button disabled={(page+1)*20>=filtered.length} onClick={()=>setPage(p=>p+1)}>Próxima</button></div>
  </section>
 </section>;
}
export function KnowledgeModelProposal({projectId,fields=[],analysisId}){
 const [draft,setDraft]=useState(null),[mode,setMode]=useState("dimensional"),[busy,setBusy]=useState(false),[error,setError]=useState("");
 useEffect(()=>{let alive=true;setDraft(null);if(projectId)api(projectId,"draft").then(r=>{if(alive&&r.draft?.analysis_id===analysisId)setDraft(r.draft)}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[projectId,analysisId]);
 const generate=async()=>{setBusy(true);setError("");try{
  const profile=fields.map(f=>({original_name:f.original_name,sheet:f.sheet,detected_type:f.detected_type,semantic_role_candidate:f.semantic_role_candidate,is_candidate_key:f.is_candidate_key===true}));
  setDraft(await api(projectId,"model",{mode,fields:profile,analysis_id:analysisId}));
 }catch(e){setError(e.message)}finally{setBusy(false)}};
 return <section style={panel}>
  <h2>Gerar modelo com conhecimento do projeto</h2>
  <p>Combina o perfil amostral da fonte já importada com os conceitos do dicionário. Apresenta uma proposta persistida, sem alterar a fonte ou executar SQL.</p>
  <div style={toolbar}><label>Tipo <select value={mode} onChange={e=>setMode(e.target.value)}><option value="dimensional">Multidimensional</option><option value="relational">Relacional</option></select></label>
   <button disabled={busy||!fields.length} onClick={generate}>{busy?"Gerando…":"Gerar proposta de modelo"}</button></div>
  {error&&<p role="alert" style={{color:"#a32a2a"}}>{error}</p>}
  {draft&&<>
   <strong>Proposta {draft.mode==="relational"?"relacional":"multidimensional"} · revisão obrigatória</strong>
   <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:12}}>
    {draft.tables.map((t,i)=><article key={i} style={{border:"1px solid #a5bdcf",borderRadius:8,overflow:"hidden"}}><header style={{padding:10,background:t.kind==="fact_candidate"?"#dce9fa":"#e5f1ea",fontWeight:700}}>{t.name}</header>
     <div style={{padding:10}}><small>{t.kind} · grão: {t.grain}</small>
      <table style={{width:"100%",fontSize:12}}><thead><tr><th>Campo</th><th>Papel</th></tr></thead><tbody>{t.fields.map((f,j)=><tr key={j}><td>{f.name}{f.key_candidate?" (chave?)":""}</td><td>{f.role}{f.knowledge.length?" · fonte":""}</td></tr>)}</tbody></table>
      {!!t.measures?.length&&<p style={hint}>Medidas: {t.measures.join(", ")} · agregação não definida</p>}
      {!!t.fields.some(f=>f.knowledge.length)&&<details><summary>Evidências associadas</summary>{t.fields.flatMap(f=>f.knowledge.map((k,j)=><p key={f.name+j} style={hint}>{f.name}: {k.name} · {k.status} · {k.evidence.title}, p. {k.evidence.page}</p>))}</details>}
     </div></article>)}
   </div>
   <h3>Relacionamentos candidatos</h3>
   {!draft.relationships.length?<p>Nenhum vínculo identificado com os critérios atuais.</p>:draft.relationships.map((r,i)=><p key={i}>{r.from} → {r.to} · {r.field} <small>({r.status})</small></p>)}
   {draft.warnings.map((w,i)=><p key={i} style={hint}>{w}</p>)}
   <button onClick={()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(draft,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="modelo-candidato.json";a.click();URL.revokeObjectURL(url)}}>Exportar proposta JSON</button>
  </>}
 </section>;
}
