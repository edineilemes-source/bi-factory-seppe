import React,{useEffect,useState} from "react";
import {domainApi} from "./DomainWorkspace.jsx";
const maxBytes=8*1024*1024;
const toBase64=async f=>{const bytes=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(s)};
const domainLabel=d=>d?.theme?d.theme+" / "+d.subject:d?.name||"Assunto não localizado";

function SubjectPicker({registry,mode,setMode,theme,setTheme,subject,setSubject,did,setDid,disabled,auto=true}){
 const themes=[...new Set(registry.domains.filter(d=>d.theme&&!d.provisional).map(d=>d.theme))];
 return <>
  <label>Organização da fonte<select value={mode} onChange={e=>setMode(e.target.value)} disabled={disabled}>
   <option value="new">Iniciar um novo assunto</option><option value="existing">Vincular a um assunto existente</option>{auto&&<option value="auto">Analisar primeiro — classificar depois</option>}
  </select></label>
  {mode==="new"&&<><label>Tema<input list="data-intake-themes" value={theme} maxLength={80} onChange={e=>setTheme(e.target.value)} disabled={disabled} placeholder="Ex.: Contabilidade Pública"/></label>
   <datalist id="data-intake-themes">{themes.map(t=><option key={t} value={t}/>)}</datalist>
   <label>Assunto<input value={subject} maxLength={80} onChange={e=>setSubject(e.target.value)} disabled={disabled} placeholder="Ex.: Execução da despesa"/></label>
   <p className="hint">O assunto é criado durante a análise do primeiro arquivo válido. Não é preciso cadastrar documentos.</p></>}
  {mode==="existing"&&<label>Assunto existente<select value={did} onChange={e=>setDid(e.target.value)} disabled={disabled}><option value="">Selecione</option>{registry.domains.filter(d=>!d.provisional).map(d=><option key={d.id} value={d.id}>{domainLabel(d)}</option>)}</select></label>}
  {mode==="auto"&&<p className="hint">A fonte fica provisória e isolada. O motor propõe assuntos por semelhança estrutural quando houver fontes comparáveis; você confirma ou cria o assunto após a análise.</p>}
 </>
}
const ready=(mode,theme,subject,did)=>mode==="auto"||(mode==="new"?theme.trim()&&subject.trim():did);
export function DataIntake({projectId,projectName,registry,onImported,onChanged}){
 const [mode,setMode]=useState("auto"),[theme,setTheme]=useState(""),[subject,setSubject]=useState(""),[did,setDid]=useState("");
 const [label,setLabel]=useState(""),[period,setPeriod]=useState(""),[purpose,setPurpose]=useState(""),[files,setFiles]=useState([]),[busy,setBusy]=useState(false),[results,setResults]=useState([]),[inputKey,setInputKey]=useState(0);
 const run=async()=>{
  if(busy||!ready(mode,theme,subject,did)||!files.length||files.length>20)return;
  setBusy(true);setResults([]);const failed=[];let last=null;
  try{
   for(const f of files){
    try{
     if(f.size>maxBytes)throw Error("Arquivo maior que 8 MB.");
     const r=await domainApi(projectId,"intake",{mode,theme,subject,domain_id:did,source_label:label,period_hint:period,purpose,filename:f.name,base64:await toBase64(f)});
     last=r;setResults(old=>[...old,{name:f.name,ok:true,subject:r.intake.domain.name}]);
    }catch(e){failed.push(f);setResults(old=>[...old,{name:f.name,ok:false,error:e.message}])}
   }
   if(last){onImported(last);try{await onChanged()}catch(e){setResults(old=>[...old,{name:"Atualização do catálogo",ok:false,error:e.message}])}}
   setFiles(failed);setInputKey(n=>n+1);
  }finally{setBusy(false)}
 };
 return <section className="catalogForm">
  <h3>Importar e analisar fonte tabular</h3>
  <p><b>Projeto:</b> {projectName||"Projeto atual"}</p>
  <p>Selecione sua planilha e clique em Analisar arquivos. Por padrão, o assunto será classificado depois da leitura, sem IA.</p>
  <SubjectPicker {...{registry,mode,setMode,theme,setTheme,subject,setSubject,did,setDid,disabled:busy}}/>
  <label>Nome do conjunto de dados (opcional)<input value={label} maxLength={100} disabled={busy} onChange={e=>setLabel(e.target.value)} placeholder="Ex.: Empenhos"/></label>
  <label>Período informado (opcional)<input value={period} maxLength={60} disabled={busy} onChange={e=>setPeriod(e.target.value)} placeholder="Ex.: 2025; janeiro a dezembro"/></label>
  <label>Objetivo da análise (opcional)<textarea value={purpose} maxLength={500} disabled={busy} onChange={e=>setPurpose(e.target.value)} placeholder="O que você pretende analisar?"/></label>
  <label>Adicionar planilhas<input key={inputKey} type="file" multiple accept=".csv,.xlsx,.xlsm" disabled={busy} onChange={e=>{setFiles([...e.target.files]);setResults([])}}/></label>
  {!!files.length&&<p>{files.length} arquivo(s) na fila: {files.map(f=>f.name).join(", ")}</p>}
  {!ready(mode,theme,subject,did)&&<p role="status">Preencha o tema e assunto, selecione um assunto existente ou escolha Analisar primeiro — classificar depois.</p>}
  <div className="actions"><button type="button" disabled={busy||!ready(mode,theme,subject,did)||!files.length||files.length>20} onClick={run}>{busy?"Analisando arquivos…":"Analisar arquivos"}</button></div>
  <p className="hint">Até 20 arquivos por seleção, 8 MB cada; análise individual, sem consolidar automaticamente. Datas e chaves são hipóteses do perfil técnico. Dados permanecem no ambiente do Codespaces; nenhuma pesquisa externa é disparada.</p>
  {results.length>0&&<div role="status">{results.map((r,i)=><p key={i}>{r.name}: {r.ok?"Importado — "+r.subject:r.error}</p>)}</div>}
  {files.length>20&&<p role="alert">Selecione até 20 arquivos por vez.</p>}
 </section>
}
export function SourceCatalog({registry,selected,onSelect}){
 const [filter,setFilter]=useState("");
 const groups=new Map();
 for(const s of registry.sources){
  const d=registry.domains.find(d=>d.id===s.domain_id);
  const t=d?.theme||"Assuntos existentes (sem tema)";
  const name=s.source_label||s.name;
  if(filter&&!([t,domainLabel(d),name,s.name,s.period_hint||""].join(" ").toLowerCase().includes(filter.toLowerCase())))continue;
  if(!groups.has(t))groups.set(t,[]);
  groups.get(t).push({s,d});
 }
 return <section className="catalogForm">
  <h3>Acervo de fontes do projeto</h3>
  <p>{registry.sources.length} arquivo(s) já enviado(s) e analisado(s), agrupados por tema. Cada linha é um arquivo: use <b>Ver análise</b> para exibir abaixo os campos, o dicionário semântico e a modelagem daquele arquivo. O original nunca é alterado.</p>
  <label>Filtrar fontes<input value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Tema, assunto, arquivo ou período"/></label>
  {[...groups].map(([theme,rows])=><details key={theme} open><summary><b>{theme}</b> · {rows.length} fonte(s)</summary><div className="table-scroll"><table><thead><tr><th>Assunto</th><th>Fonte / arquivo</th><th>Período (informado no envio)</th><th>Campos de data no arquivo</th><th>Exibir</th></tr></thead><tbody>{rows.map(({s,d})=><tr key={s.analysis_id}><td>{d?.provisional?"A classificar":d?.subject||d?.name}</td><td>{s.source_label&&<b>{s.source_label}<br/></b>}{s.name}</td><td>{s.period_hint||"Não informado"}</td><td>{s.date_fields?.map(f=>f.field).join(", ")||"Não identificado / não analisado"}</td><td><button disabled={selected===s.analysis_id} onClick={()=>onSelect(s.analysis_id)}>{selected===s.analysis_id?"Em exibição":"Ver análise"}</button></td></tr>)}</tbody></table></div></details>)}
  {!groups.size&&<p>Nenhuma fonte encontrada.</p>}
 </section>
}
export function IntakeReview({projectId,analysisId,registry,onChanged}){
 const [report,setReport]=useState(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const [mode,setMode]=useState("new"),[theme,setTheme]=useState(""),[subject,setSubject]=useState(""),[did,setDid]=useState("");
 const refresh=async()=>{setBusy(true);setError("");try{setReport(await domainApi(projectId,"intake-review",{analysis_id:analysisId}))}catch(e){setError(e.message)}finally{setBusy(false)}};
 useEffect(()=>{refresh()},[projectId,analysisId]);
 const classify=async()=>{if(!window.confirm("Confirma o assunto desta fonte? As decisões semânticas anteriores não serão transferidas automaticamente."))return;setBusy(true);try{await domainApi(projectId,"classify-source",{analysis_id:analysisId,mode,theme,subject,domain_id:did,confirmed:true});await onChanged();await refresh()}catch(e){setError(e.message)}finally{setBusy(false)}};
 return <section className="catalogForm">
  <h3>Conhecimento a adquirir</h3>
  {error&&<p role="alert">{error}</p>}
  {report&&<>
   <p>Assunto: {domainLabel(report.domain)} · {report.fields_total} campos · {report.gaps.length} sem correspondência documental ou decisão confirmada.</p>
   {report.domain.provisional&&<><h4>Confirmar classificação da fonte</h4><SubjectPicker {...{registry,mode,setMode,theme,setTheme,subject,setSubject,did,setDid,disabled:busy,auto:false}}/><button disabled={busy||!ready(mode,theme,subject,did)} onClick={classify}>Confirmar assunto</button></>}
   <details><summary>Lacunas de conhecimento ({report.gaps.length})</summary><p>{report.note}</p>{report.gaps.map(g=><p key={g.field_id}>{g.sheet} / <b>{g.name}</b> — {g.technical_role}</p>)}<p>Revise os campos abaixo ou pesquise os conceitos em Conhecimento. Pesquisa automática em fontes externas ainda não está habilitada.</p></details>
   <details><summary>Possíveis fontes semelhantes ({report.suggestions.length})</summary>{report.suggestions.map(s=><p key={s.analysis_id}>{s.name} — {s.subject} — {s.similarity}% de semelhança entre nomes e tipos de campos</p>)}<p>Semelhança estrutural não comprova vínculo de negócio, chave nem continuidade temporal.</p></details>
  </>}
  <button disabled={busy} onClick={refresh}>{busy?"Consultando…":"Atualizar lacunas"}</button>
 </section>
}
