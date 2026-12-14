import React,{useEffect,useState} from "react";
import {domainApi} from "./DomainWorkspace.jsx";

const labels={not_started:"Não iniciado",stale:"Requer nova preparação",prepared:"Dataset preparado",grain_candidate:"Grão candidato",grain_confirmed:"Grão confirmado",dimensional_candidate:"Descoberta dimensional",star_candidate:"Contrato lógico candidato"};
export default function DomainPipeline({projectId,analysisId}){
 const [state,setState]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [candidate,setCandidate]=useState(""),[description,setDescription]=useState(""),[grainReviewed,setGrainReviewed]=useState(false),[dimReviewed,setDimReviewed]=useState(false);
 const refresh=async()=>setState(await domainApi(projectId,"pipeline-status",{analysis_id:analysisId}));
 useEffect(()=>{let live=true;domainApi(projectId,"pipeline-status",{analysis_id:analysisId}).then(r=>{if(live)setState(r)}).catch(e=>{if(live)setError(e.message)});return()=>{live=false}},[projectId,analysisId]);
 const run=async(action,body={})=>{
  setBusy(true);setError("");
  try{const r=await domainApi(projectId,action,{analysis_id:analysisId,...body});setState(r);setGrainReviewed(false);setDimReviewed(false);if(action==="grain"){setCandidate("");setDescription("")}}
  catch(e){setError(e.message)}finally{setBusy(false)}
 };
 const grain=state?.grain,dim=state?.dimensional,star=state?.star;
 const eligible=grain?.grain_candidates?.filter(g=>g.distinct_count===grain.dataset_row_count&&g.complete_row_count===grain.dataset_row_count&&grain.dataset_row_count>0)||[];
 const prepared=state?.prepared;
 const status=state?.status;
 const blocked=prepared?.status==="BLOCKED";
 const prepareAndDiscover=async()=>{
  setBusy(true);setError("");setGrainReviewed(false);setDimReviewed(false);setCandidate("");setDescription("");
  try{const r=await domainApi(projectId,"prepare",{analysis_id:analysisId});setState(r);if(r.prepared?.status!=="BLOCKED"){const g=await domainApi(projectId,"grain",{analysis_id:analysisId});setState(g);const eligible=g.grain?.grain_candidates?.filter(x=>x.distinct_count===g.grain.dataset_row_count&&x.complete_row_count===g.grain.dataset_row_count&&g.grain.dataset_row_count>0)||[];if(eligible.length===1)setCandidate(eligible[0].candidate_id)}}catch(e){setError(e.message)}finally{setBusy(false)}
 };
 const download=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(star,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="contrato-estrela-candidato.json";a.click();URL.revokeObjectURL(url)};
 return <section className="catalogForm">
  <h3>Modelagem analítica — motores originais</h3>
  <p>Preparação da fonte completa, descoberta de grão, descoberta dimensional e contrato lógico. O domínio fornece as decisões de campo confirmadas; nenhuma tabela de produção é criada.</p>
  <p className="hint">Piloto: uma aba, até 50 mil linhas, 100 campos e 1 milhão de células. O original deve estar preservado no projeto. Operações podem demorar em fontes maiores.</p>
  <p><b>Etapa:</b> {labels[status]||"Consultando…"}</p>
  {error&&<p role="alert">{error}</p>}
  {state?.message&&<p>{state.message}</p>}
  <div className="actions"><button disabled={busy||!state} onClick={()=>{if(!prepared||window.confirm("Criar nova versão de preparação? As anteriores serão preservadas."))prepareAndDiscover()}}>{busy?"Processando…":"Preparar dados e descobrir grão"}</button><button disabled={busy} onClick={()=>refresh().catch(e=>setError(e.message))}>Atualizar estado</button></div>
  {prepared&&<><p>{prepared.rows} linhas · {prepared.fields} campos · versão {prepared.version} · {prepared.domain_decisions} decisões do domínio · qualidade amostral: {prepared.status} ({prepared.quality_issue_count} ocorrências)</p>
   {blocked?<p role="alert">Quality Gate bloqueado. Não é permitido avançar.</p>:<button disabled={busy||status!=="prepared"} onClick={()=>run("grain")}>Descobrir grão analítico</button>}
  </>}
  {grain&&<><h4>Candidatos a granularidade</h4><p className="hint">{state.grain_warning}</p><p>{grain.grain_classification} · {grain.dataset_row_count} linhas avaliadas · {grain.candidate_count} candidatos</p>
   <div className="table-scroll"><table><thead><tr><th>Campos</th><th>Unicidade</th><th>Cobertura</th><th>Duplicados</th></tr></thead><tbody>{grain.grain_candidates.map(g=><tr key={g.candidate_id}><td>{g.candidate_fields.join(" + ")}</td><td>{(100*g.uniqueness_ratio).toFixed(2)}%</td><td>{g.coverage_ratio==null?"—":(100*g.coverage_ratio).toFixed(2)+"%"}</td><td>{g.duplicate_count}</td></tr>)}</tbody></table></div>
   {status==="grain_candidate"&&<>
    {eligible.length&&grain.grain_classification!=="MULTI_GRAIN"?<><label>Chave candidata completa e única<select aria-label="Chave candidata" value={candidate} disabled={busy} onChange={e=>{setCandidate(e.target.value);setGrainReviewed(false)}}><option value="">Selecione</option>{eligible.map(g=><option key={g.candidate_id} value={g.candidate_id}>{g.candidate_fields.join(" + ")}</option>)}</select></label>
    <label>O que uma linha representa?<input value={description} maxLength={300} onChange={e=>{setDescription(e.target.value);setGrainReviewed(false)}}/></label>
    <label><input type="checkbox" checked={grainReviewed} onChange={e=>setGrainReviewed(e.target.checked)}/> Confirmo a granularidade de negócio, não apenas a unicidade.</label>
    <button disabled={busy||!candidate||!description.trim()||!grainReviewed} onClick={()=>run("confirm-grain",{report_id:grain.grain_discovery_report_id,candidate_id:candidate,description,confirmed:true})}>Confirmar grão</button></>:<p>Não é possível confirmar o grão neste piloto: exige grão único com cobertura e unicidade de 100%.</p>}
   </>}
   {state.grain_definition&&<p><b>Grão confirmado:</b> {state.grain_definition.user_grain_description||state.grain_definition.description}</p>}
   {status==="grain_confirmed"&&<button disabled={busy} onClick={()=>run("dimensional")}>Descobrir fatos e dimensões</button>}
  </>}
  {dim&&<><h4>Proposta dimensional dos motores originais</h4>
   <p>{dim.fact_candidates.length} fatos · {dim.dimension_candidates.length} dimensões · {dim.measure_candidates.length} medidas</p>
   <div className="table-scroll"><table><thead><tr><th>Campo</th><th>Semântica efetiva</th><th>Papel de modelagem</th></tr></thead><tbody>{dim.field_decisions.map(f=><tr key={f.source_field_id}><td>{f.source_field_id}</td><td>{f.effective_semantic_role}</td><td>{f.effective_modeling_role}</td></tr>)}</tbody></table></div>
   {dim.fact_candidates.map(f=><details key={f.fact_candidate_id}><summary>Fato: {f.human_readable_name}</summary><p>Grão: {f.grain_description}</p><p>Medidas: {f.measure_candidates.join(", ")}</p><p>Riscos: {f.aggregation_risks.map(r=>r.description).join("; ")||"Nenhum listado; avaliação de riscos ainda incompleta"}</p></details>)}
   {dim.dimension_candidates.map((d,i)=><details key={i}><summary>Dimensão: {d.human_readable_name||d.name}</summary><pre style={{whiteSpace:"pre-wrap"}}>{JSON.stringify(d,null,2)}</pre></details>)}
   {!!dim.unresolved_fields.length&&<p role="alert">Campos não resolvidos: {dim.unresolved_fields.join(", ")}. Revise a semântica em Entrada de dados.</p>}
   {status==="dimensional_candidate"&&<><label><input type="checkbox" checked={dimReviewed} disabled={!!dim.unresolved_fields.length||busy} onChange={e=>setDimReviewed(e.target.checked)}/> Revisei fatos, dimensões, medidas e riscos da proposta dimensional.</label>
    <button disabled={busy||!dimReviewed||!!dim.unresolved_fields.length} onClick={()=>run("star",{report_id:dim.report_id,confirmed:true})}>Gerar contrato lógico estrela</button></>}
  </>}
  {star&&<><h4>Contrato lógico estrela — candidato</h4><p>Não homologado fisicamente. Nenhum DDL ou ETL executado.</p>
   {star.contract.fact_tables.map(f=><details key={f.fact_id}><summary>{f.logical_name} · fato</summary><p>{f.grain_description}</p>{f.measures.map(m=><p key={m.source_field_id}>{m.logical_name} · {m.aggregation_type} · {m.validation_status}</p>)}</details>)}
   {star.contract.dimension_tables.map(d=><details key={d.dimension_id}><summary>{d.logical_name} · dimensão</summary><p>Chave de negócio: {d.business_key_fields.fields.join(", ")}</p><p>Atributos: {d.attributes.join(", ")}</p><p>SCD: {d.scd_strategy.strategy}</p></details>)}
   {star.contract.relationships.map(r=><p key={r.relationship_id}>{r.source_table} → {r.target_table} · {r.cardinality} · {r.validation_status}</p>)}
   {star.warnings?.map(w=><p key={w.warning_id} className="hint">{w.severity}: {w.message}</p>)}
   <button onClick={download}>Exportar contrato lógico JSON</button></>}
 </section>;
}
