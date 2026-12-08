import React,{useEffect,useState} from "react";
import {DomainModel,domainApi,useDomainRegistry} from "./DomainWorkspace.jsx";
import DomainFieldReview from "./DomainFieldReview.jsx";
import DomainPipeline from "./DomainPipeline.jsx";
import {DataIntake,SourceCatalog,IntakeReview} from "./DataIntake.jsx";

/* React presentation only. All interpretation, persistence and tests live in core/*. */
const KEY="bi-factory-last-analysis-id";
const PIPELINE=[
  ["Profiling",null],
  ["Semântica","semantic"],
  ["Qualidade","quality"],
  ["Prepared Dataset","prepared_dataset_status"],
  ["Grão","grain_status"],
  ["Dimensional","dimensional_status"],
  ["Esquema estrela","star_schema_status"],
  ["DDL","ddl_status"],
  ["ETL","etl_plan_status"],
  ["Transformação","transformation_status"],
  ["Dry Run","database_dry_run_status"],
];
const pending=q=>q.status==="PENDING";
async function api(path,body){
  const response=await fetch("/api/analytics/"+path,{
    method:body?"POST":"GET",
    headers:body?{"Content-Type":"application/json"}:undefined,
    body:body?JSON.stringify(body):undefined,
  });
  const result=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(result.error||"Falha de comunicação com a API analítica");
  return result;
}
const statusLabel=value=>{
  if(!value||value==="not_started")return "Não iniciado";
  if(value==="READY"||value==="COMPLETED")return "Concluído";
  if(value==="IN_PROGRESS")return "Em andamento";
  return String(value).replaceAll("_"," ");
};

export default function DataWorkspace({area,projectName,projectId}){
  const [cap,setCap]=useState(null),[snapshot,setSnapshot]=useState(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[message,setMessage]=useState("");
  const [answers,setAnswers]=useState({});
  const [structure,setStructure]=useState(null),[structError,setStructError]=useState("");
  const key=KEY+"-"+(projectId||"legacy");
  const [analysisId,setAnalysisId]=useState("");
  const {registry,error:registryError,refresh:refreshRegistry}=useDomainRegistry(projectId);
  useEffect(()=>{if(!analysisId&&registry.sources.length){const prior=localStorage.getItem(key);setAnalysisId(registry.sources.some(s=>s.analysis_id===prior)?prior:registry.sources[registry.sources.length-1].analysis_id)}},[registry.sources,analysisId,key]);

  useEffect(()=>{
    api("capabilities").then(setCap).catch(e=>setError(e.message));
  },[]);
  useEffect(()=>{
    setSnapshot(null);
    if(!analysisId||!registry.sources.some(s=>s.analysis_id===analysisId))return;
    let active=true;
    domainApi(projectId,"snapshot",{analysis_id:analysisId}).then(result=>{
      if(active)setSnapshot(result);
    }).catch(e=>{if(active)setError("Análise anterior: "+e.message)});
    return ()=>{active=false};
  },[analysisId,projectId,registry.sources]);

  const selectSource=aid=>{setAnalysisId(aid);setSnapshot(null);localStorage.setItem(key,aid)};
  const onImported=result=>{setAnalysisId(result.analysis_id);setSnapshot(result);localStorage.setItem(key,result.analysis_id);setMessage("Análise persistida. O arquivo original não foi alterado.")};
  const reply=async q=>{
    const choice=answers[q.question_id]?.answer||q.options[0];
    const detail=answers[q.question_id]?.custom_answer||"";
    setBusy(true);setError("");setMessage("");
    try{
      const result=await domainApi(projectId,"answer",{
        analysis_id:snapshot.analysis_id,question_id:q.question_id,
        answer:choice,custom_answer:detail,
      });
      setSnapshot(result);setMessage("Resposta salva no catálogo semântico.");
    }catch(e){setError(e.message)}
    finally{setBusy(false)}
  };
  const restore=async()=>{
    setBusy(true);setError("");
    try{
      const result=await domainApi(projectId,"snapshot",{analysis_id:analysisId});
      setSnapshot(result);localStorage.setItem(key,result.analysis_id);
      setMessage("Análise recuperada do SQLite.");
    }catch(e){setError(e.message)}finally{setBusy(false)}
  };

  const [oldSource,setOldSource]=useState(""),[oldDomain,setOldDomain]=useState("");
  const adopt=async()=>{setBusy(true);setError("");try{
    if(!window.confirm("Confirma que a análise antiga pertence a este projeto e ao domínio selecionado?"))return;
    const s=await domainApi(projectId,"adopt",{analysis_id:oldSource,domain_id:oldDomain,confirmed:true});
    await refreshRegistry();setAnalysisId(s.analysis_id);localStorage.setItem(key,s.analysis_id);setOldSource("");
    setMessage("Fonte anterior vinculada sem nova importação.");
  }catch(e){setError(e.message)}finally{setBusy(false)}};
  const questions=snapshot?.semantic?.questions||[];
  const fields=snapshot?.profile?.sheets?.flatMap(sheet=>sheet.fields.map(f=>({...f,sheet:sheet.name})))||[];
  const unresolved=questions.filter(pending);
  const p=snapshot?.pipeline||{};
  const selectedDomain=registry.domains.find(d=>d.id===registry.sources.find(s=>s.analysis_id===analysisId)?.domain_id);
  const selectedSource=registry.sources.find(s=>s.analysis_id===analysisId);
  const checkStructure=!!snapshot&&/\.xls[xm]$/i.test(snapshot.profile.original_name)&&!selectedSource?.structural_parent;
  useEffect(()=>{
    let active=true;setStructure(null);setStructError("");
    if(checkStructure&&area==="Entrada de dados")domainApi(projectId,"structure-preview",{analysis_id:analysisId}).then(r=>{if(active)setStructure({...r,analysis_id:analysisId})}).catch(e=>{if(active)setStructError(e.message)});
    return ()=>{active=false};
  },[projectId,analysisId,checkStructure,area]);
  const currentStructure=structure?.analysis_id===analysisId?structure:null;
  const structurePending=checkStructure&&(!currentStructure||currentStructure.status!=="not_applicable");
  const normalize=async()=>{
    if(!currentStructure||currentStructure.status!=="candidate")return;
    if(!window.confirm("Criar versão analítica separada, excluindo somente totais reconciliados? O original será preservado."))return;
    setBusy(true);setStructError("");
    try{
      const result=await domainApi(projectId,"structure-normalize",{analysis_id:analysisId,review_token:currentStructure.review_token,confirmed:true});
      await refreshRegistry();onImported(result);setMessage("Versão normalizada criada ou recuperada. O original continua no acervo.");
    }catch(e){setStructError(e.message)}finally{setBusy(false)}
  };

  return <div className="card" style={{padding:20}}>
    <h2>{area==="Conhecimento"?"Conhecimento do negócio":area==="Modelagem"?"Modelagem e contratos":"Entrada de dados"}</h2>
    <p>Ambiente único React + motores analíticos Python existentes. Análises persistidas no SQLite, sem abrir o Streamlit.</p>
    {(error||registryError)&&<p role="alert" style={{color:"#a52a2a"}}>{error||registryError}</p>}
    {message&&<p role="status">{message}</p>}
    {area==="Entrada de dados"&&<>
      <DataIntake projectId={projectId} projectName={projectName} registry={registry} onChanged={refreshRegistry} onImported={onImported}/>
      <SourceCatalog registry={registry} selected={analysisId} onSelect={selectSource}/>
    </>}
    <div className="catalogForm">
      <h3>Fontes de dados cadastradas no projeto</h3>
      <label>Fonte<select value={analysisId} onChange={e=>{setAnalysisId(e.target.value);setSnapshot(null);localStorage.setItem(key,e.target.value)}}><option value="">Selecione</option>{registry.sources.map(s=><option key={s.analysis_id} value={s.analysis_id}>{s.name} · {registry.domains.find(d=>d.id===s.domain_id)?.name}</option>)}</select></label>
      <div className="actions"><button disabled={!analysisId||busy} onClick={restore}>Recuperar análise</button></div>
      {!!registry.legacy_candidates?.length&&<details><summary>Reutilizar análises anteriores sem importar novamente</summary>
       <p>Possíveis fontes identificadas pelo nome antigo do projeto. Confirme o vínculo correto.</p>
       <label>Análise anterior<select value={oldSource} onChange={e=>setOldSource(e.target.value)}><option value="">Selecione</option>{registry.legacy_candidates.map(s=><option key={s.analysis_id} value={s.analysis_id}>{s.name} · {s.previous_domain||"sem domínio"}</option>)}</select></label>
       <label>Vincular ao domínio<select value={oldDomain} onChange={e=>setOldDomain(e.target.value)}><option value="">Selecione</option>{registry.domains.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>
       <button disabled={busy||!oldSource||!oldDomain} onClick={adopt}>Vincular fonte existente</button></details>}
      {!snapshot&&<p>Nenhuma fonte selecionada. Importe novos dados em Entrada de dados; documentos permanecem disponíveis para modelagem conceitual.</p>}
    </div>
    {area==="Modelagem"&&<DomainModel projectId={projectId} registry={registry} analysisId={analysisId}/>}
    {snapshot&&<div>
      <h3>{snapshot.profile.original_name}</h3>
      <p><b>Etapa atual:</b> {statusLabel(p.current_stage)} · <b>Questões pendentes:</b> {unresolved.length} · <b>Campos:</b> {fields.length}</p>
      {area==="Entrada de dados"&&<>
        <h3>Diagnóstico das abas</h3>
        <table><thead><tr><th>Aba</th><th>Linhas aproximadas</th><th>Campos</th><th>Avisos</th></tr></thead><tbody>
          {snapshot.profile.sheets.map(s=><tr key={s.name}><td>{s.name}</td><td>{s.approximate_row_count}</td><td>{s.column_count}</td><td>{s.warnings.length}</td></tr>)}
        </tbody></table>
        {selectedSource?.structural_parent&&<section className="catalogForm">
          <h3>Fonte normalizada — Ano e Mês {selectedSource.structural_report?.version==="year-month-unpivot-v2"?"· V2":"· V1"}</h3><p>Derivada de uma matriz temporal; original preservado. Não somar as diferentes versões desta fonte.</p>
          {selectedSource.structural_report?.version==="year-month-unpivot-v1"&&<p>Esta é a versão anterior. Abra a fonte original e confirme a normalização V2 para obter identidade do item, nível de detalhe e revisão do grão.</p>}
          {selectedSource.structural_report?.version==="year-month-unpivot-v2"&&<p>{selectedSource.structural_report.item_count} itens de origem · {selectedSource.structural_report.group_only_rows} registros em grupos sem detalhe · {selectedSource.structural_report.code_conflict_groups} combinações grupo/código com descritores distintos. Identidade de item não é código oficial.</p>}
          <p>{selectedSource.structural_report?.output_rows} registros · {selectedSource.structural_report?.missing_cells} valores ausentes · {selectedSource.structural_report?.duplicate_descriptor_groups} grupos de descritores repetidos. Grão e significado do valor ainda precisam de confirmação.</p>
          <button onClick={()=>selectSource(selectedSource.structural_parent)}>Abrir fonte original</button>
        </section>}
        {checkStructure&&<section className="catalogForm">
          <h3>Interpretação estrutural</h3>
          {structError&&<p role="alert">{structError}</p>}
          {!currentStructure&&!structError&&<p>Verificando cabeçalhos e períodos…</p>}
          {currentStructure?.status==="not_applicable"&&<p>Nenhuma matriz Ano/Mês reconhecida neste piloto.</p>}
          {currentStructure?.status==="blocked"&&<p role="alert">{currentStructure.reason} O original foi preservado.</p>}
          {currentStructure?.status==="candidate"&&<>
            <p><b>Matriz Ano/Mês identificada</b> · {currentStructure.first_period} a {currentStructure.last_period} · {currentStructure.period_count} períodos</p>
            <p>{currentStructure.original_rows} linhas originais · {currentStructure.detail_rows} linhas de detalhe · {currentStructure.excluded.length} totais/subtotais reconciliados · {currentStructure.output_rows} registros na versão analítica.</p>
            <p>Campos propostos: {currentStructure.fields.join(" · ")}</p>
            {currentStructure.item_count!=null&&<p>{currentStructure.item_count} itens distintos · {currentStructure.distinct_grain} combinações Item/Ano/Mês · {currentStructure.duplicate_grain_rows} repetições dessa combinação · {currentStructure.group_only_rows} registros de grupos sem detalhe · {currentStructure.code_conflict_groups} combinações grupo/código com descritores distintos.</p>}
            <p>{currentStructure.numeric_cells} valores numéricos · {currentStructure.missing_cells} posições ausentes (não convertidas em zero) · {currentStructure.duplicate_descriptor_groups} grupos de descritores repetidos.</p>
            <details><summary>Linhas de totalização a excluir da versão analítica</summary>{currentStructure.excluded.map(x=><p key={x.line}>Linha {x.line} — {x.kind==="grand_total_reconciled"?"Total geral":"Subtotal"} reconciliado</p>)}</details>
            <p>{currentStructure.note}</p>
            <button disabled={busy||selectedDomain?.provisional} onClick={normalize}>{busy?"Processando…":currentStructure.derived_analysis_id?"Abrir versão normalizada V2":"Confirmar e normalizar fonte V2"}</button>
            {selectedDomain?.provisional&&<p>Confirme o assunto antes de normalizar.</p>}
          </>}
        </section>}
        {structurePending?<p>Revise a estrutura antes de interpretar os campos mensais como medidas independentes.</p>:<>
        <h3>Campos detectados</h3>
        <div className="table-scroll"><table><thead><tr><th>Campo</th><th>Tipo</th><th>Hipótese</th><th>Confiança</th></tr></thead><tbody>
          {fields.map(f=><tr key={f.sheet+f.technical_name}><td>{f.original_name}</td><td>{f.detected_type}</td><td>{f.technical_lineage?"Linhagem técnica":f.semantic_role_candidate}</td><td>{f.structural_role?"Estrutural":Math.round(f.semantic_role_confidence*100)+"%"}</td></tr>)}
        </tbody></table></div>
        </>}
        {(!structurePending||selectedDomain?.provisional)&&<IntakeReview key={snapshot.analysis_id} projectId={projectId} analysisId={snapshot.analysis_id} registry={registry} onChanged={refreshRegistry}/>}
        {!structurePending&&!selectedDomain?.provisional&&<DomainFieldReview key={snapshot.analysis_id+selectedDomain?.id} projectId={projectId} analysisId={snapshot.analysis_id}/>}
        <h3>Qualidade preliminar</h3>
        {snapshot.quality?<p>Relatório gerado com os motores existentes. Situação: {statusLabel(snapshot.quality.status)}. A avaliação depende de confirmação das regras de negócio.</p>:<p>Ainda não existe relatório de qualidade.</p>}
      </>}
      {area==="Conhecimento"&&<>
        <h3>Questionário semântico</h3>
        <p>O motor usa o conhecimento histórico compatível com esta fonte e abre dúvidas quando as evidências são insuficientes.</p>
        {questions.length===0?<p>Nenhuma pergunta obrigatória para esta análise.</p>:questions.map(q=><div key={q.question_id} className="catalogForm">
          <h4>{q.title} — {statusLabel(q.status)}</h4>
          <p>{q.question_text}</p>
          <p className="hint">Aba {q.sheet_name} · Tipo {q.detected_type} · Confiança {Math.round(q.confidence*100)}%</p>
          {pending(q)?<>
            <label>Classificação<select value={answers[q.question_id]?.answer||q.options[0]} onChange={e=>setAnswers(old=>({...old,[q.question_id]:{...old[q.question_id],answer:e.target.value}}))}>
              {q.options.map(o=><option key={o} value={o}>{o}</option>)}
            </select></label>
            <label>Explicação adicional<textarea value={answers[q.question_id]?.custom_answer||""} onChange={e=>setAnswers(old=>({...old,[q.question_id]:{...old[q.question_id],custom_answer:e.target.value}}))}/></label>
            <button onClick={()=>reply(q)} disabled={busy}>Salvar resposta</button>
          </>:<p>Decisão registrada: {statusLabel(q.status)}</p>}
        </div>)}
        <h3>Pesquisa e documentos normativos</h3>
        <p>O módulo Conhecimento do projeto disponibiliza biblioteca de PDFs oficiais e consulta de trechos por página. Na Modelagem, as evidências documentais são apresentadas com fonte para revisão antes de criar medidas.</p>
      </>}
      {area==="Modelagem"&&<>
        {selectedDomain?.provisional?<p>Confirme o assunto da fonte em Entrada de dados antes da modelagem.</p>:<DomainPipeline key={snapshot.analysis_id} projectId={projectId} analysisId={snapshot.analysis_id}/>}
        <h3>Pipeline de modelagem recuperado</h3>
        <table><thead><tr><th>Etapa</th><th>Estado desta análise</th></tr></thead><tbody>
          {PIPELINE.map(([label,key])=><tr key={label}><td>{label}</td><td>{key===null?"Perfil disponível":key==="semantic"?unresolved.length?"Perguntas pendentes":"Análise semântica registrada":key==="quality"?snapshot.quality?"Relatório preliminar disponível":"Não iniciado":statusLabel(p[key])}</td></tr>)}
        </tbody></table>
        <p className="hint">O fluxo acima executa os motores originais até o contrato lógico candidato. DDL, ETL, transformação e Dry Run ainda não estão habilitados nesta interface. Use Atualizar estado e Recuperar análise para consultar os registros persistidos.</p>
      </>}
    </div>}
  </div>;
}
