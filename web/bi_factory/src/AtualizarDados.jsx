import React,{useRef,useState} from "react";

/* Dados novos no mesmo assunto: enviar → conferir a estrutura → prévia por mês → atualizar o mesmo cubo.
 * Nada é gravado antes de "Atualizar os dados"; toda planilha fica no histórico. */
const fmt=n=>Number(n||0).toLocaleString("pt-BR");
const brl=n=>Number(n||0).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2});
const quando=d=>d?new Date(d).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}):"";
const MODO={periodo:["Trocar os períodos que vieram","Os meses ou dias da planilha nova substituem os mesmos períodos já guardados. O resto fica como está."],
 tudo:["Trocar tudo","A planilha nova passa a ser a única em uso. As anteriores ficam só no histórico."],
 acrescentar:["Só acrescentar","As linhas novas são somadas às que já existem, sem tirar nada. Use apenas se a planilha não repete lançamentos."]};
const NIVEL={dia:"por dia",mes:"por mês",ano:"por ano"};

async function pedir(url,opts){
 const r=await fetch(url,{method:"POST",cache:"no-store",...opts}).catch(()=>{throw Error("A conexão com o servidor caiu. A operação pode ter terminado mesmo assim: recarregue a página e veja o Histórico de cargas antes de tentar de novo.")});const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Object.assign(Error(d.error||"Erro HTTP "+r.status),{estrutura:d.estrutura});return d;
}
const json=b=>({headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})});

function Diferenca({e}){
 const troca=e.parecidas||{};
 return <ul>{(e.faltam||[]).map(c=><li key={"f"+c}>Falta a coluna <b>{c}</b>{troca[c]&&<> (veio <b>{troca[c]}</b>; se for a mesma, volte o nome antigo na planilha)</>}</li>)}
  {(e.sobram||[]).filter(c=>!Object.values(troca).includes(c)).map(c=><li key={"s"+c}>Coluna que não existe neste assunto: <b>{c}</b></li>)}
  {(e.ilegiveis||[]).map(x=><li key={x}>{x}</li>)}</ul>;
}

export default function AtualizarDados({base,s,man,aberto,onAtualizado}){
 const url=base+"/ensino/"+s.id+"/atualizacao-";
 const [abrir,setAbrir]=useState(!!aberto),[p,setP]=useState(null),[ciente,setCiente]=useState(false),[busy,setBusy]=useState(""),[err,setErr]=useState(null),[feito,setFeito]=useState(null);
 const campo=useRef(null);
 const hist=s.cargas||[{id:"inicial",tipo:"inicial",em:s.criado_em,arquivos:s.origem,linhas:s.linhas}];
 const atual=hist.at(-1),nome=c=>c.tipo==="retorno"?"Voltou para: "+nome(hist.find(x=>x.id===c.para)):(c.arquivos||[]).map(a=>a.file).join(", ");
 const run=async(txt,fn)=>{setBusy(txt);setErr(null);try{await fn()}catch(e){setErr(e)}finally{setBusy("")}};
 const limpar=()=>{setP(null);setCiente(false);if(campo.current)campo.current.value=""};
 const enviar=f=>{if(!f)return;setFeito(null);limpar();
  if(f.size>80*1048576)return setErr(Error("A planilha passa de 80 MB. Mande só os períodos novos ou salve em CSV."));
  run("Conferindo a estrutura de "+f.name+"… Planilhas grandes levam até 1 minuto.",async()=>setP(await pedir(url+"arquivo?"+new URLSearchParams({filename:f.name}),{headers:{"Content-Type":"application/octet-stream"},body:f})))};
 const opcao=o=>run("Refazendo a prévia…",async()=>{setP(await pedir(url+"previa",json({...p.opcoes,...o})));setCiente(false)});
 const pronto=(r,txt)=>{setFeito({...r,txt});limpar();onAtualizado(r)};
 const confirmar=()=>run("Atualizando os dados e conferindo os totais… Não feche a página.",async()=>pronto(await pedir(url+"confirmar",json({...p.opcoes,assinatura:p.assinatura,ciente})),"Dados atualizados com "+p.arquivo+"."));
 const cancelar=()=>{pedir(url+"cancelar",json()).catch(()=>{});limpar();setErr(null)};
 const voltar=c=>{if(!window.confirm(`Voltar os dados para a carga de ${quando(c.em)} (${nome(c)})? As planilhas mais novas continuam no histórico.`))return;
  setFeito(null);limpar();run("Voltando os dados e conferindo os totais…",async()=>pronto(await pedir(url+"retornar",json({carga:c.id,confirm:true})),"Os dados voltaram para a carga de "+quando(c.em)+"."))};
 const mesma=(a,b)=>JSON.stringify(a.camadas||["inicial"])===JSON.stringify(b.camadas||["inicial"]);
 return <section className="card teachStep atualizar" id="atualizar-dados" aria-label="Dados do assunto">
  <header><h3>Dados</h3><small>{fmt(man?.source?.rows??s.linhas)} linhas · atualizados em {quando(atual.em)}</small>
   {!abrir&&<button className="primary" onClick={()=>setAbrir(true)}>Atualizar dados</button>}{abrir&&!busy&&<button className="ghost small" onClick={()=>{if(p)cancelar();setAbrir(false);setErr(null)}}>Fechar</button>}</header>
  {abrir&&<>
   {!p&&<><p className="hint">Envie a planilha nova deste assunto. O sistema confere se a estrutura é a mesma e mostra o que muda antes de gravar. Você não refaz tradução, contexto nem catálogo.</p>
    <input ref={campo} type="file" accept=".xlsx,.xlsm,.csv" aria-label="Planilha nova" disabled={!!busy} onChange={e=>enviar(e.target.files?.[0])}/></>}
   {busy&&<p role="status" className="legacyNote">{busy}</p>}
   {err&&<div role="alert" className="error"><b>{err.message}</b>{err.estrutura&&<Diferenca e={err.estrutura}/>}</div>}
   {feito&&<div role="status" className="atualizarOk"><b>✓ {feito.txt}</b> O cubo tem agora {fmt(feito.cubo.source.rows)} linhas e {feito.cubo.status==="aprovado"?"continua aprovado; ao recarregar, os painéis mostram estes dados.":"ainda precisa ser aprovado na etapa Cubo."}
    {feito.integrados.length>0&&<ul>{feito.integrados.map(i=><li key={i.id}>Cubo integrado <b>{i.nome}</b>: {i.ok?"atualizado também.":<>continua com os dados antigos ({i.motivo}). Junte os cubos de novo em “Usar cubos anteriores”.</>}</li>)}</ul>}
    {feito.novos_achados.length>0&&<p>A planilha trouxe algo novo para decidir na etapa Limpar: {feito.novos_achados.join("; ")}.</p>}</div>}
   {p&&<>
    <p><b>✓ Mesma estrutura</b> ({p.colunas} colunas) — {p.arquivo}, {fmt(p.linhas_arquivo)} linhas{p.de&&<>, de <b>{p.de}</b> a <b>{p.ate}</b></>}.</p>
    <div className="row atualizarOp" role="radiogroup" aria-label="Como a planilha nova entra">{p.modos.map(m=><label key={m} className="check"><input type="radio" name="modo" disabled={!!busy} checked={p.opcoes.modo===m} onChange={()=>opcao({modo:m,nivel:null})}/>{MODO[m][0]}</label>)}
     {p.niveis.length>1&&<select aria-label="Tamanho do período" disabled={!!busy} value={p.opcoes.nivel} onChange={e=>opcao({nivel:e.target.value})}>{p.niveis.map(n=><option key={n} value={n}>{NIVEL[n]}</option>)}</select>}
     {p.datas.length>1&&p.opcoes.modo==="periodo"&&<select aria-label="Data usada" disabled={!!busy} value={p.opcoes.data} onChange={e=>opcao({data:e.target.value,nivel:null})}>{p.datas.map(d=><option key={d.id} value={d.id}>{d.rotulo}</option>)}</select>}</div>
    <p className="hint">{MODO[p.opcoes.modo][1]}</p>
    <div style={{overflowX:"auto"}}><table className="atualizarTabela"><thead><tr><th>Período</th><th>Linhas</th>{p.medidas.map(m=><th key={m}>{m}</th>)}</tr></thead><tbody>
     {p.periodos.map(x=><tr key={x.periodo}><td><b>{x.periodo}</b></td>{x.depois.map((d,i)=>{const f=i?brl:fmt,a=x.antes[i];return <td key={i}>{Math.abs(a-d)<.005?f(d):<><small>{f(a)} →</small> <b>{f(d)}</b></>}</td>})}</tr>)}
     {p.mudam>p.periodos.length&&<tr><td colSpan={2+p.medidas.length}><small>e mais {p.mudam-p.periodos.length} período(s) com mudança</small></td></tr>}
     {p.iguais>0&&<tr><td colSpan={2+p.medidas.length}><small>{p.iguais} período(s) sem mudança nos totais</small></td></tr>}
     <tr className="total"><td><b>Total</b></td>{p.depois.map((d,i)=>{const f=i?brl:fmt;return <td key={i}><small>{f(p.antes[i])} →</small> <b>{f(d)}</b></td>})}</tr></tbody></table></div>
    {p.avisos.length>0&&<ul>{p.avisos.map(a=><li key={a}>{a}</li>)}</ul>}
    {p.conferir.length>0&&<div className="teachAsk"><b>Confira antes de atualizar</b><ul>{p.conferir.map(a=><li key={a}>{a}</li>)}</ul><label className="check"><input type="checkbox" checked={ciente} onChange={e=>setCiente(e.target.checked)}/>Conferi e quero atualizar assim</label></div>}
    <div className="row"><button className="primary" disabled={!!busy||(p.conferir.length>0&&!ciente)} onClick={confirmar}>Atualizar os dados</button><button disabled={!!busy} onClick={cancelar}>Cancelar</button></div></>}
   <details className="teachMais"><summary>Histórico de cargas ({hist.length})</summary><table><thead><tr><th>Entrada</th><th>Planilha</th><th>Linhas no cubo</th><th></th></tr></thead><tbody>
    {[...hist].reverse().map(c=><tr key={c.id}><td>{quando(c.em)}</td><td>{nome(c)}{c.tipo==="inicial"&&<small> (carga inicial)</small>}</td><td>{fmt(c.linhas)}</td>
     <td>{mesma(c,atual)?<span className="chip ok">em uso</span>:c.tipo!=="retorno"&&<button className="ghost small" disabled={!!busy} onClick={()=>voltar(c)}>Voltar para esta</button>}</td></tr>)}</tbody></table></details>
  </>}
 </section>;
}
