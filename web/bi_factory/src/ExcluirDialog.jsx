import React,{useEffect,useState} from "react";

/* Excluir planilha, assunto ou cubo: mostra a cadeia inteira antes e só então exclui (vai para a lixeira). */
async function call(url,body){
 const r=await fetch(url,{method:body?"POST":"GET",cache:"no-store",headers:body?{"Content-Type":"application/json"}:undefined,body:body?JSON.stringify(body):undefined});
 const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||"Erro HTTP "+r.status);return d;
}
const fmt=n=>Number(n||0).toLocaleString("pt-BR");
const TITULO={assunto:"Excluir o assunto",planilha:"Excluir a planilha",cubo:"Excluir o cubo"};

export default function ExcluirDialog({projectId,alvo,onClose,onDone}){
 const base="/api/projects/"+encodeURIComponent(projectId);
 const [p,setP]=useState(null),[op,setOp]=useState({cubos:true,dicionario:true,documentos:[]}),[busy,setBusy]=useState(false),[err,setErr]=useState("");
 useEffect(()=>{call(base+"/exclusao?"+new URLSearchParams({tipo:alvo.tipo,id:alvo.id})).then(setP).catch(e=>setErr(e.message))},[base,alvo.tipo,alvo.id]);
 useEffect(()=>{const f=e=>{if(e.key==="Escape"&&!busy)onClose()};window.addEventListener("keydown",f);return()=>window.removeEventListener("keydown",f)},[busy,onClose]);
 const excluir=async()=>{setBusy(true);setErr("");try{const r=await call(base+"/exclusao",{tipo:alvo.tipo,id:alvo.id,assinatura:p.assinatura,confirm:true,...op});onDone(r)}catch(e){setErr(e.message);setBusy(false)}};
 const cubos=p?[...p.cubos,...p.integrados]:[];
 return <div className="dlgFundo" role="dialog" aria-modal="true" aria-label={TITULO[alvo.tipo]}><div className="dlg">
  <h3>{TITULO[alvo.tipo]}{p?` “${p.nome}”`:""}</h3>
  {err&&<p role="alert" className="error">{err}</p>}
  {!p&&!err&&<p>Verificando o que está ligado…</p>}
  {p&&<>
   {alvo.tipo!=="cubo"&&<><p><b>Será excluído:</b></p><ul>
    {p.planilhas.map(x=><li key={x.id}>Planilha <b>{x.nome}</b></li>)}
    {p.assuntos.map(x=><li key={x.id}>Assunto <b>{x.nome}</b>: tradução, limpeza, contexto e catálogo</li>)}</ul></>}
   {p.planilhas_mantidas.length>0&&<p className="legacyNote">Fica no projeto: {p.planilhas_mantidas.map(x=>`${x.nome} (${x.motivo})`).join("; ")}.</p>}
   {cubos.length>0&&<div className="dlgOpcao">{alvo.tipo==="cubo"?<b>Será excluído:</b>:<label className="check"><input type="checkbox" checked={op.cubos} onChange={e=>setOp({...op,cubos:e.target.checked})}/><b>Excluir também os cubos</b></label>}
    <ul>{p.cubos.map(c=><li key={c.id}>{c.nome} · {fmt(c.linhas)} linhas · {c.status}</li>)}
     {p.integrados.map(c=><li key={c.id}>{c.nome} · {fmt(c.linhas)} linhas · {c.status} <small>(cubo integrado que depende dele)</small></li>)}</ul></div>}
   {p.dicionario.length>0&&<div className="dlgOpcao"><label className="check"><input type="checkbox" checked={op.dicionario} onChange={e=>setOp({...op,dicionario:e.target.checked})}/><b>Excluir também o dicionário de dados aprendido</b> ({p.dicionario.length} campos)</label>
    <small>{op.dicionario?"Os nomes e significados destes campos serão esquecidos.":"A próxima planilha com os mesmos campos já vem com os nomes preenchidos."}</small></div>}
   {p.documentos.length>0&&<div className="dlgOpcao"><b>Excluir da biblioteca</b> <small>documentos usados só neste assunto; marque os que quer excluir</small>
    {p.documentos.map(d=><label key={d.id} className="check"><input type="checkbox" checked={op.documentos.includes(d.id)} onChange={e=>setOp({...op,documentos:e.target.checked?[...op.documentos,d.id]:op.documentos.filter(x=>x!==d.id)})}/>{d.nome}</label>)}</div>}
   {p.produtos.length>0&&(op.cubos||alvo.tipo==="cubo")&&<p className="legacyNote"><b>Produtos que ficam sem fonte de dados:</b> {p.produtos.map(x=>x.nome).join(", ")}. Eles não são apagados; escolha outro cubo na ficha de cada um.</p>}
   <p className="muted">Vai para a lixeira do projeto. De lá você pode restaurar ou apagar de vez.</p></>}
  <div className="row"><button className="ghost" disabled={busy} onClick={onClose}>Cancelar</button>{p&&<button className="danger" disabled={busy} onClick={excluir}>{busy?"Excluindo…":"Excluir tudo o que está marcado"}</button>}</div>
 </div></div>;
}

export function Lixeira({projectId,versao,onChange}){
 const base="/api/projects/"+encodeURIComponent(projectId)+"/lixeira";
 const [itens,setItens]=useState([]),[busy,setBusy]=useState(""),[err,setErr]=useState("");
 useEffect(()=>{call(base).then(d=>setItens(d.itens)).catch(()=>setItens([]))},[base,versao]);
 const agir=(i,acao)=>{if(acao==="apagar"&&!window.confirm(`Apagar “${i.nome}” de vez? Isto não pode ser desfeito.`))return;
  setBusy(i.id);setErr("");call(base+"/"+i.id+"/"+acao,{confirm:true}).then(()=>call(base)).then(d=>{setItens(d.itens);onChange()}).catch(e=>setErr(e.message)).finally(()=>setBusy(""))};
 if(!itens.length)return null;
 return <details className="teachMais lixeira"><summary>Lixeira ({itens.length})</summary>{err&&<p role="alert" className="error">{err}</p>}
  {itens.map(i=><div key={i.id} className="lixeiraItem"><span><b>{i.nome}</b> <small>{i.tipo} · {new Date(i.excluido_em).toLocaleString("pt-BR")} · {i.planilhas} planilha(s), {i.cubos} cubo(s)</small></span>
   <span className="row"><button className="ghost small" disabled={!!busy} onClick={()=>agir(i,"restaurar")}>Restaurar</button><button className="ghost small perigo" disabled={!!busy} onClick={()=>agir(i,"apagar")}>Apagar de vez</button></span></div>)}</details>;
}
