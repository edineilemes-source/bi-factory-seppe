import React,{useEffect,useMemo,useState} from "react";

/* Juntar cubos: dois assuntos (datamarts) viram um cubo integrado, ligados por uma chave.
 * Ex.: Empenho (principal) + Liquidação (ligado) pelo número do empenho e pela UG.
 * Cada lançamento de origem entra uma vez; o ligado sem correspondente fica fora e é conciliado. */
const fmt=n=>Number(n||0).toLocaleString("pt-BR");
const brl=v=>Number(v||0).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
async function call(url,body){
 const r=await fetch(url,{method:body?"POST":"GET",cache:"no-store",headers:body?{"Content-Type":"application/json"}:undefined,body:body?JSON.stringify(body):undefined});
 const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||"Erro HTTP "+r.status);return d;
}
const curto=n=>String(n||"").replace(/\s*\(.*\)\s*$/,"").trim();
// nome do lançamento no singular: "Empenhos" → "Empenho", "Liquidações" → "Liquidação"
const singular=n=>{const t=curto(n);return /ções$/i.test(t)?t.replace(/ções$/i,"ção"):/ões$/i.test(t)?t.replace(/ões$/i,"ão"):t.replace(/s$/i,"")};

export default function CubeMerge({projectId,onBuilt}){
 const base="/api/projects/"+encodeURIComponent(projectId||"")+"/cubes";
 const [cubes,setCubes]=useState([]),[a,setA]=useState(""),[b,setB]=useState("");
 const [sug,setSug]=useState(null),[pares,setPares]=useState([]),[tipoA,setTipoA]=useState(""),[tipoB,setTipoB]=useState(""),[nome,setNome]=useState(""),[grao,setGrao]=useState("chave");
 const [diag,setDiag]=useState(null),[feito,setFeito]=useState(null),[busy,setBusy]=useState(""),[err,setErr]=useState("");
 useEffect(()=>{call(base).then(d=>{
  // aprovados primeiro, depois os maiores: a sugestão inicial pega o cubo "de verdade" de cada assunto
  const cs=(d.cubes||[]).filter(c=>!c.integrado).sort((x,y)=>(y.status==="aprovado")-(x.status==="aprovado")||(y.rows||0)-(x.rows||0));setCubes(cs);
  setA(x=>x||cs.find(c=>/empenh/i.test(c.name))?.id||"");setB(x=>x||cs.find(c=>/liquid/i.test(c.name))?.id||"")}).catch(e=>setErr(e.message))},[base]);
 useEffect(()=>{setSug(null);setDiag(null);setFeito(null);if(!a||!b||a===b)return;
  call(base+"/integrar/sugerir",{principal:a,ligado:b}).then(s=>{setSug(s);setPares(s.chave.map(p=>({a:p.a,b:p.b})));
   setTipoA(singular(s.principal.name));setTipoB(singular(s.ligado.name));setNome(curto(s.principal.name)+" × "+curto(s.ligado.name))}).catch(e=>setErr(e.message))},[a,b,base]);
 const spec=useMemo(()=>({principal:a,ligado:b,chave:pares.filter(p=>p.a&&p.b),tipo_a:tipoA,tipo_b:tipoB,name:nome,grao}),[a,b,pares,tipoA,tipoB,nome,grao]);
 const go=(label,fn)=>{setBusy(label);setErr("");fn().catch(e=>setErr(e.message)).finally(()=>setBusy(""))};
 const conferir=()=>go("Conferindo a ligação nos dois cubos…",async()=>{setFeito(null);setDiag(await call(base+"/integrar/diagnostico",spec))});
 const construir=()=>go("Construindo o cubo integrado… (cubos grandes levam alguns minutos)",async()=>{const m=await call(base+"/integrar/construir",spec);setFeito(m);onBuilt?.()});
 const dimsA=sug?.principal.dimensions.filter(d=>d.kind==="dimensao"||d.kind==="degenerada"||/_ano$/.test(d.key))||[];
 const dimsB=sug?.ligado.dimensions.filter(d=>d.kind==="dimensao"||d.kind==="degenerada"||/_ano$/.test(d.key))||[];
 const lbl=(list,k)=>list.find(d=>d.key===k)?.label||k;
 return <div className="catalogForm mergeBox">
  <h3>Juntar cubos (cubo integrado)</h3>
  <p className="hint">Junte dois assuntos do projeto numa fato só, ligados por uma chave. Ex.: <b>Empenho</b> (principal) + <b>Liquidação</b> (ligado) pelo número do empenho e pela UG. Liquidação sem empenho nunca entra: fica fora e aparece na conciliação.</p>
  {err&&<p role="alert" className="error">{err}</p>}{busy&&<p role="status">{busy}</p>}
  {cubes.length<2?<p className="hint">É preciso ter ao menos dois cubos construídos no projeto (um por assunto).</p>:<>
  <div className="row">
   <label>Cubo principal (ex.: Empenho)<select value={a} onChange={e=>setA(e.target.value)}><option value="">Escolha…</option>{cubes.map(c=><option key={c.id} value={c.id}>{c.name} · {fmt(c.rows)} linhas</option>)}</select></label>
   <label>Cubo que se liga a ele (ex.: Liquidação)<select value={b} onChange={e=>setB(e.target.value)}><option value="">Escolha…</option>{cubes.filter(c=>c.id!==a).map(c=><option key={c.id} value={c.id}>{c.name} · {fmt(c.rows)} linhas</option>)}</select></label>
  </div>
  {sug&&<>
   <h4>Chave de ligação</h4>
   <p className="hint">Campos que identificam o mesmo item nos dois cubos. Se o número do empenho recomeça a cada ano e a liquidação não traz o ano, a ligação usa o empenho do ano mais recente que não seja posterior à liquidação (e mostra quantas foram assim).</p>
   <table className="mergeKeys"><thead><tr><th>No cubo principal</th><th></th><th>No cubo ligado</th><th></th></tr></thead><tbody>
    {pares.map((p,i)=><tr key={i}>
     <td><select aria-label={"Chave no principal "+(i+1)} value={p.a} onChange={e=>setPares(ps=>ps.map((x,j)=>j===i?{...x,a:e.target.value}:x))}><option value="">—</option>{dimsA.map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></td>
     <td>=</td>
     <td><select aria-label={"Chave no ligado "+(i+1)} value={p.b} onChange={e=>setPares(ps=>ps.map((x,j)=>j===i?{...x,b:e.target.value}:x))}><option value="">—</option>{dimsB.map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></td>
     <td><button onClick={()=>setPares(ps=>ps.filter((_,j)=>j!==i))}>Remover</button></td></tr>)}
   </tbody></table>
   <button onClick={()=>setPares(ps=>[...ps,{a:"",b:""}])}>+ Campo na chave</button>
   <div className="row">
    <label>Nome dos lançamentos do principal<input value={tipoA} onChange={e=>setTipoA(e.target.value)} placeholder="Empenho"/></label>
    <label>Nome dos lançamentos do ligado<input value={tipoB} onChange={e=>setTipoB(e.target.value)} placeholder="Liquidação"/></label>
    <label>Nome do cubo integrado<input value={nome} onChange={e=>setNome(e.target.value)}/></label>
   </div>
   <h4>Como montar a fato</h4>
   <div className="mergeGrao"><input id="grao-chave" type="radio" name="grao" checked={grao==="chave"} onChange={()=>setGrao("chave")}/>
    <label htmlFor="grao-chave"><b>Uma linha por {tipoA.toLowerCase()||"chave"}</b> (recomendado): para cada chave, a soma de {tipoA.toLowerCase()||"principal"} e a soma de {tipoB.toLowerCase()||"ligado"} da mesma chave, lado a lado, com o saldo e a situação (não, parcialmente ou totalmente {tipoB.toLowerCase()==="liquidação"?"liquidado":"ligado"}).</label></div>
   <div className="mergeGrao"><input id="grao-lanc" type="radio" name="grao" checked={grao==="lancamento"} onChange={()=>setGrao("lancamento")}/>
    <label htmlFor="grao-lanc"><b>Uma linha por lançamento</b>: cada {tipoA.toLowerCase()||"lançamento"} e cada {tipoB.toLowerCase()||"lançamento"} separado, com “Tipo de lançamento”. Serve para ver quando cada fato aconteceu (mês a mês da {tipoB.toLowerCase()||"ligação"}).</label></div>
   <div className="row"><button className="primary" disabled={!!busy||!spec.chave.length} onClick={conferir}>Conferir a ligação</button></div>
  </>}
  {diag&&<div className="mergeDiag">
   <h4>Como os dois cubos se ligam</h4>
   <table><tbody>
    <tr><th>{diag.principal.name}</th><td>{fmt(diag.principal.rows)} lançamentos · {fmt(diag.principal.empenhos)} itens pela chave · {fmt(diag.principal.empenhos_sem_ligacao)} sem nenhuma {tipoB.toLowerCase()||"ligação"}</td>
     <td>{Object.values(diag.principal.totais).map((v,i)=><div key={i}><b>{brl(v)}</b></div>)}</td></tr>
    <tr><th>{diag.ligado.name}</th><td>{fmt(diag.ligado.rows)} lançamentos · <b>{fmt(diag.ligado.ligadas)} ligados ({diag.ligado.pct_ligadas.toLocaleString("pt-BR")}%)</b>{diag.ligado.por_aproximacao?` · ${fmt(diag.ligado.por_aproximacao)} pelo ano mais recente`:""}</td>
     <td>{Object.entries(diag.ligado.totais).map(([k,v])=><div key={k}><b>{brl(v)}</b> no total · {brl(diag.ligado.totais_ligados[k])} ligados</div>)}</td></tr>
    <tr className={diag.ligado.fora?"warn":""}><th>Fora do cubo</th><td>{diag.ligado.fora?<>{fmt(diag.ligado.fora)} {tipoB.toLowerCase()||"lançamento(s)"} sem {tipoA.toLowerCase()||"correspondente"} — não entram (regra: não pode existir sem o principal)</>:"Nenhum: todos se ligam."}</td>
     <td>{Object.values(diag.ligado.totais_fora).map((v,i)=><div key={i}><b>{brl(v)}</b></div>)}</td></tr>
   </tbody></table>
   {diag.avisos?.length>0&&<div className="legacyNote"><b>Atenção</b><ul>{diag.avisos.map((a,i)=><li key={i}>{a}</li>)}</ul></div>}
   {diag.ligado.exemplos_fora.length>0&&<p className="hint">Exemplos fora: {diag.ligado.exemplos_fora.map(x=>Object.values(x).join(" / ")).join(" · ")}. Confira a chave: se faltar um campo (ex.: a UG), a ligação falha.</p>}
   <p className="hint"><b>Dimensões em comum</b> (vêm do principal): {diag.dimensoes_comuns.join(", ")}. <b>Só do ligado</b>: {diag.dimensoes_do_ligado.join(", ")||"nenhuma"} — {grao==="chave"?<>em cada {tipoA.toLowerCase()}: o valor, se for único; “(vários)”, se variar; “(sem {tipoB.toLowerCase()})”, se não houver.</>:<>nos lançamentos do principal aparecem como “(não se aplica)”.</>}</p>
   <p className="hint"><b>Medidas</b>: {diag.medidas.join(", ")} e o saldo entre elas.</p>
   <div className="row"><button className="primary" disabled={!!busy} onClick={()=>{if(diag.avisos?.length&&!window.confirm("Há pontos de atenção na ligação. Construir mesmo assim?"))return;construir()}}>Construir cubo integrado</button></div>
  </div>}
  {feito&&<div className="mergeDiag ok">
   <h4>Cubo integrado “{feito.name}” construído — {fmt(feito.source.rows)} linhas</h4>
   <table><thead><tr><th>Medida</th><th>Total na origem</th><th>No cubo integrado</th><th>Fora da ligação</th><th>Confere</th></tr></thead><tbody>
    {feito.integracao.conciliacao.map(c=><tr key={c.medida}><td>{c.medida}</td><td>{brl(c.origem)}</td><td>{brl(c.no_cubo)}</td><td>{c.fora?brl(c.fora):"—"}</td><td>{c.ok?"✓":"✗"}</td></tr>)}</tbody></table>
   {feito.integracao.em_comum&&<p><b>Só as chaves que existem nos dois</b> ({fmt(feito.integracao.em_comum.chaves)} {tipoA.toLowerCase()||"itens"} com {tipoB.toLowerCase()||"ligação"}): {Object.entries(feito.integracao.em_comum.totais).map(([k,v])=><span key={k}>{k} <b>{brl(v)}</b> · </span>)}</p>}
   {feito.integracao.situacoes&&<p className="hint">Situação: {Object.entries(feito.integracao.situacoes).map(([k,v])=>`${k}: ${fmt(v)}`).join(" · ")}. Use a dimensão “Situação” para comparar só os que têm {tipoB.toLowerCase()||"ligação"}.</p>}
   <p className="hint">Ele aparece na lista de cubos acima como “proposta”. Aprove para usar em Produtos. {feito.integracao.grao==="chave"?<>Cada linha é um {tipoA.toLowerCase()}: “Ano ({tipoA.toLowerCase()})” dá o exercício; “Ano da última data ({tipoB.toLowerCase()})” mostra até quando foi {tipoB.toLowerCase()==="liquidação"?"liquidado":"ligado"}.</>:<>Use “Tipo de lançamento” para separar, “Ano ({tipoA.toLowerCase()})” para ver por exercício e “Ano do lançamento” para ver quando cada fato aconteceu.</>}</p>
  </div>}
  </>}
 </div>;
}
