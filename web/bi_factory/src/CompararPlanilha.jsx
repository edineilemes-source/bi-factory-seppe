import React,{useRef,useState} from "react";

/* Planilha de conferência × cubo: totais, meses e chave a chave. Nada é gravado. */
const fmt=n=>Number(n||0).toLocaleString("pt-BR");
const brl=n=>Number(n||0).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
const zero=n=>Math.abs(n)<.005;
const Dif=({v})=>zero(v)?<span className="chip ok">igual</span>:<b className="error-text">{v>0?"+":""}{brl(v)}</b>;

function Tabela({titulo,nota,linhas}){
 return <><h4>{titulo}</h4>{nota&&<p className="hint">Compara {nota}.</p>}<table className="atualizarTabela"><thead><tr><th></th><th>Linhas na planilha</th><th>Linhas no cubo</th><th>Planilha</th><th>Cubo</th><th>Diferença (cubo − planilha)</th></tr></thead>
  <tbody>{linhas.map(x=><tr key={x.nome}><td>{x.nome}</td><td>{fmt(x.n_arquivo)}</td><td>{fmt(x.n_cubo)}</td><td>{brl(x.arquivo)}</td><td>{brl(x.cubo)}</td><td><Dif v={x.dif}/></td></tr>)}</tbody></table></>;
}
function baixar(nome,n){
 const c=v=>typeof v==="number"?String(v).replace(".",","):'"'+String(v).replaceAll('"','""')+'"';
 const txt=[[n.nome,"Onde","Linhas na planilha","Linhas no cubo","Planilha","Cubo","Diferença"],...n.lista.map(x=>[x.nome,x.onde,x.n_arquivo,x.n_cubo,x.arquivo,x.cubo,x.dif])].map(l=>l.map(c).join(";")).join("\r\n");
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\ufeff"+txt],{type:"text/csv"}));a.download=("diferencas "+nome+" "+n.nome).replace(/[^\p{L}\d ._-]/gu," ").replace(/\s+/g," ")+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}

export default function CompararPlanilha({url,nome}){
 const [r,setR]=useState(null),[busy,setBusy]=useState(false),[err,setErr]=useState(""),[op,setOp]=useState({}),arq=useRef(null);
 const enviar=async(f,o)=>{if(!f)return;arq.current=f;setBusy(true);setErr("");setOp(o);
  try{const x=await fetch(url+"?"+new URLSearchParams({filename:f.name,op:JSON.stringify(o)}),{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:f});
   const d=await x.json().catch(()=>({}));if(!x.ok)throw Error(d.error||"Erro HTTP "+x.status);setR(d)}catch(e){setErr(e.message)}finally{setBusy(false)}};
 const muda=o=>enviar(arq.current,{...op,...o});
 return <section aria-label={"Comparar "+nome}>
  <p className="hint">Envie uma planilha de conferência. O sistema reconhece os números de empenho e liquidação, os valores e a data, e mostra onde está a diferença. Nada é gravado.</p>
  <input type="file" accept=".xlsx,.xlsm,.csv" aria-label="Planilha de conferência" disabled={busy} onChange={e=>{setR(null);enviar(e.target.files?.[0],{})}}/>
  {busy&&<p role="status" className="legacyNote">Comparando com o cubo… Planilhas grandes levam até 1 minuto.</p>}
  {err&&<p role="alert" className="error">{err}</p>}
  {r&&<>
   <div className="row">{r.dims_ano.length>0&&<label>Ano no cubo <input aria-label="Ano no cubo" size={6} defaultValue={r.ano} key={r.ano} placeholder="todos" onBlur={e=>e.target.value.trim()!==r.ano&&muda({ano:e.target.value.trim()})}/></label>}
    {r.dims_ano.length>1&&<label>pela data <select aria-label="Data usada no ano" value={r.dim_ano} onChange={e=>muda({dim_ano:e.target.value})}>{r.dims_ano.map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></label>}</div>
   <details className="teachMais" open={!!r.aviso}><summary>Como as colunas foram reconhecidas</summary><table><tbody>{r.colunas.map(c=><tr key={c}><td>{c}</td><td><select aria-label={"Campo do cubo para "+c} disabled={busy} value={r.papeis[c]} onChange={e=>muda({colunas:{...r.papeis,[c]:e.target.value}})}><option value="">(não comparar)</option>{r.campos.map(o=><option key={o.key} value={o.key}>{o.label}</option>)}</select></td></tr>)}</tbody></table></details>
   {r.aviso&&<p className="legacyNote">{r.aviso}</p>}
   {r.medidas.map(m=><div key={m.medida}>
    <h3>{m.coluna} × {m.medida}{r.ano&&" · "+r.ano}</h3>
    {m.declarado!=null&&!zero(m.declarado-m.total.arquivo)&&<div className="legacyNote"><b>A planilha não fecha com ela mesma.</b> A linha “Totais” diz {brl(m.declarado)}, mas as linhas somam {brl(m.total.arquivo)}: diferença de {brl(m.total.arquivo-m.declarado)}. O cubo é comparado com a soma das linhas; contra a linha “Totais”, a diferença é de {brl(m.total.cubo-m.declarado)}.</div>}
    <Tabela titulo="Totais" linhas={[m.total,...m.composicao]}/>
    {m.meses.length>0&&<Tabela titulo="Mês a mês" nota={m.meses_de} linhas={m.meses}/>}
    {m.niveis.map(n=><details key={n.nome} className="teachMais" open={n.lista.length>0&&n.lista.length<=30}><summary><b>Por {n.nome}</b>: {fmt(n.iguais)} iguais ({brl(n.valor_igual)}) · {fmt(n.diferentes)} com valor diferente · {fmt(n.so_planilha)} só na planilha · {fmt(n.so_cubo)} só no cubo</summary>
     {n.lista.length>0?<><button onClick={()=>baixar(nome,n)}>Baixar as diferenças (CSV)</button>{n.cortada&&<small> Só as 5.000 maiores.</small>}
      <table className="atualizarTabela"><thead><tr><th>{n.nome}</th><th>Onde</th><th>Planilha</th><th>Cubo</th><th>Diferença</th></tr></thead><tbody>{n.lista.slice(0,50).map(x=><tr key={x.nome}><td>{x.nome}</td><td>{x.onde}</td><td>{brl(x.arquivo)}</td><td>{brl(x.cubo)}</td><td><Dif v={x.dif}/></td></tr>)}</tbody></table>{n.lista.length>50&&<small>As 50 maiores diferenças. O CSV traz as demais.</small>}</>:<p>Todos iguais.</p>}</details>)}
   </div>)}</>}
 </section>;
}
