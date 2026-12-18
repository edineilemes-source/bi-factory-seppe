import React,{useCallback,useEffect,useState} from "react";
import CubeMerge from "./CubeMerge.jsx";

/* Modelagem centrada no cubo: lista os cubos do projeto, diz de onde cada um veio
 * (Ensinar o assunto ou fluxo anterior) e permite aprovar para os produtos. */
const fmt=n=>Number(n||0).toLocaleString("pt-BR");

export default function ProjectCubes({projectId,onGo}){
 const base="/api/projects/"+encodeURIComponent(projectId||"")+"/cubes";
 const [cubes,setCubes]=useState(null),[busy,setBusy]=useState(""),[err,setErr]=useState(""),[msg,setMsg]=useState("");
 const refresh=useCallback(async()=>{
  if(!projectId)return;
  const r=await fetch(base,{cache:"no-store"});const d=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(d.error||"Erro HTTP "+r.status);
  setCubes(d.cubes||[]);
 },[projectId,base]);
 useEffect(()=>{refresh().catch(e=>{setErr(e.message);setCubes([])})},[refresh]);
 const aprovar=c=>{
  if(!window.confirm(`Aprovar o cubo "${c.name}" para os produtos?`))return;
  setBusy(c.id);setErr("");setMsg("");
  fetch(base+"/"+encodeURIComponent(c.id)+"/approve",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({confirm:true,by:""})})
   .then(async r=>{const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||"Erro HTTP "+r.status)})
   .then(()=>{setMsg(`Cubo "${c.name}" aprovado. Ele já aparece como fonte de dados em Produtos.`);return refresh()})
   .catch(e=>setErr(e.message)).finally(()=>setBusy(""));
 };
 if(cubes===null)return <p>Carregando os cubos do projeto…</p>;
 const ensinados=cubes.filter(c=>c.teach_session),integrados=cubes.filter(c=>c.integrado),antigos=cubes.filter(c=>!c.teach_session&&!c.integrado);
 const linha=c=><tr key={c.id}>
  <td><b>{c.name}</b><br/><small>{c.integrado?`Integrado: ${c.integracao?.principal?.name} + ${c.integracao?.ligado?.name}`:c.teach_session?"Ensinar o assunto":"Fluxo anterior (CSV direto)"}</small></td>
  <td>{fmt(c.rows)}</td><td>{c.dimensions}</td><td>{c.measures}</td>
  <td><span className={"chip "+(c.status==="aprovado"?"ok":"")}>{c.status||"rascunho"}</span></td>
  <td>{c.status!=="aprovado"&&<button disabled={!!busy} onClick={()=>aprovar(c)}>{busy===c.id?"Aprovando…":"Aprovar para produtos"}</button>}
   {c.status==="aprovado"&&<button onClick={()=>onGo?.("Produtos")}>Criar produto</button>}</td>
 </tr>;
 return <div className="catalogForm">
  <h3>Cubos do projeto</h3>
  {err&&<p role="alert" className="error">{err}</p>}{msg&&<p role="status">{msg}</p>}
  {!ensinados.length&&<div className="legacyNote">
   <p><b>Nenhum cubo feito a partir do “Ensinar o assunto”.</b> O caminho é: enviar a planilha e os documentos, traduzir, limpar, contar o contexto, aprovar o catálogo e construir o cubo (etapa 6).</p>
   <button className="primary" onClick={()=>onGo?.("Ensinar o assunto")}>Ir para Ensinar o assunto</button>
  </div>}
  {cubes.length>0&&<table><thead><tr><th>Cubo</th><th>Linhas</th><th>Dimensões</th><th>Medidas</th><th>Situação</th><th></th></tr></thead>
   <tbody>{ensinados.map(linha)}{integrados.map(linha)}{antigos.map(linha)}</tbody></table>}
  <CubeMerge projectId={projectId} onBuilt={()=>refresh().catch(()=>{})}/>
  {antigos.length>0&&<p className="hint">Cubos do fluxo anterior foram montados por CSV direto, sem tradução, limpeza, contexto nem catálogo. Para refazer um deles com o ensino, use “Ensinar o assunto” com a mesma planilha.</p>}
 </div>;
}
