import React,{useCallback,useEffect,useState} from "react";
import CubeMerge from "./CubeMerge.jsx";
import CompararPlanilha from "./CompararPlanilha.jsx";
import CuboDesenho from "./CuboDesenho.jsx";
import ExcluirDialog from "./ExcluirDialog.jsx";

/* Modelagem centrada no cubo: lista os cubos do projeto, diz de onde cada um veio
 * (Ensinar o assunto ou fluxo anterior) e permite aprovar para os produtos. */
const fmt=n=>Number(n||0).toLocaleString("pt-BR");

export default function ProjectCubes({projectId,onGo,onSubject,onProduct}){
 const base="/api/projects/"+encodeURIComponent(projectId||"")+"/cubes";
 const [cubes,setCubes]=useState(null),[busy,setBusy]=useState(""),[err,setErr]=useState(""),[msg,setMsg]=useState("");
 const [marcados,setMarcados]=useState([]),[juntar,setJuntar]=useState(null),[excluir,setExcluir]=useState(null),[ver,setVer]=useState(null),[comp,setComp]=useState(null);
 const desenho=c=>{if(ver?.id===c.id)return setVer(null);setErr("");fetch(base+"/"+encodeURIComponent(c.id),{cache:"no-store"}).then(async r=>{const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||"Erro HTTP "+r.status);setVer(d)}).catch(e=>setErr(e.message))};
 const marcar=(id,on)=>{setJuntar(null);setMarcados(m=>on?[...m,id]:m.filter(x=>x!==id))};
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
 const linha=c=><React.Fragment key={c.id}><tr>
  <td className="cubePick">{!c.integrado&&c.dimensions>0&&<input type="checkbox" aria-label={"Juntar "+c.name} checked={marcados.includes(c.id)} onChange={e=>marcar(c.id,e.target.checked)}/>}</td>
  <td><b>{c.name}</b> <small className="muted">{c.id}</small><br/><small>{c.integrado?`Integrado: ${c.integracao?.principal?.name} + ${c.integracao?.ligado?.name}`:c.teach_session?"Ensinar o assunto":"Fluxo anterior (CSV direto)"}</small></td>
  <td>{fmt(c.rows)}</td><td>{c.dimensions}</td><td>{c.measures}</td>
  <td><span className={"chip "+(c.status==="aprovado"?"ok":"")}>{c.status||"rascunho"}</span>{c.desatualizado&&<><br/><small className="error-text" title={c.desatualizado.motivo}>Desatualizado: um dos cubos recebeu dados novos. Junte de novo.</small></>}</td>
  <td><div className="cubeActions">{c.dimensions>0&&<button aria-label={"Ver o desenho de "+c.name} aria-expanded={ver?.id===c.id} onClick={()=>desenho(c)}>{ver?.id===c.id?"Fechar desenho":"Ver desenho"}</button>}{c.dimensions>0&&<button aria-label={"Comparar "+c.name+" com planilha"} aria-expanded={comp===c.id} onClick={()=>setComp(comp===c.id?null:c.id)}>{comp===c.id?"Fechar comparação":"Comparar com planilha"}</button>}{c.status!=="aprovado"&&<button disabled={!!busy} onClick={()=>aprovar(c)}>{busy===c.id?"Aprovando…":"Aprovar para produtos"}</button>}
   {c.status==="aprovado"&&<button onClick={()=>onProduct({...c,project_id:projectId})}>Enviar para produto</button>}
   {c.teach_session&&<button onClick={()=>onSubject(c.teach_session)}>Abrir o assunto</button>}
   <button className="perigo" aria-label={"Excluir o cubo "+c.name} onClick={()=>setExcluir(c.id)}>Excluir</button></div></td>
 </tr>{ver?.id===c.id&&<tr><td colSpan={7}><CuboDesenho man={ver}/></td></tr>}{comp===c.id&&<tr><td colSpan={7}><CompararPlanilha url={base+"/"+encodeURIComponent(c.id)+"/comparar"} nome={c.name}/></td></tr>}</React.Fragment>;
 return <div className="catalogForm">
  <h3>Cubos do projeto</h3>
  {excluir&&<ExcluirDialog projectId={projectId} alvo={{tipo:"cubo",id:excluir}} onClose={()=>setExcluir(null)} onDone={r=>{setExcluir(null);setJuntar(null);setMarcados([]);setMsg(`Cubo “${r.nome}” foi para a lixeira (na lista de assuntos do projeto).`);refresh().catch(e=>setErr(e.message))}}/>}
  <p className="hint">Todos os cubos já feitos neste projeto. Para juntar, marque dois ou mais: cada um vira um datamart de uma tabela fato só, ligada pelas chaves em comum. O primeiro que você marcar é o principal.</p>
  {err&&<p role="alert" className="error">{err}</p>}{msg&&<p role="status">{msg}</p>}
  {!cubes.length&&<p>Nenhum cubo ainda. <button className="linkish" onClick={()=>onSubject("novo")}>Comece um novo assunto</button>.</p>}
  {cubes.length>0&&<table><thead><tr><th>Juntar</th><th>Cubo</th><th>Linhas</th><th>Dimensões</th><th>Medidas</th><th>Situação</th><th></th></tr></thead>
   <tbody>{ensinados.map(linha)}{integrados.map(linha)}{antigos.map(linha)}</tbody></table>}
  {cubes.length>1&&<div className="row"><button className="primary" disabled={marcados.length<2||marcados.length>10} onClick={()=>setJuntar([...marcados])}>{marcados.length<2?"Marque os cubos que quer juntar":`Juntar os ${marcados.length} cubos marcados`}</button></div>}
  {juntar&&<CubeMerge key={juntar.join()} projectId={projectId} selecionados={juntar} onBuilt={()=>refresh().catch(()=>{})} onProduct={onProduct}/>}
  {antigos.length>0&&<p className="hint">Cubos do fluxo anterior foram montados por CSV direto, sem tradução, limpeza, contexto nem catálogo. Para refazer um deles com o ensino, use “Ensinar o assunto” com a mesma planilha.</p>}
 </div>;
}
