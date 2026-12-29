import React,{useEffect,useMemo,useState} from "react";
import {LinkDiagram} from "./CubeDiagram.jsx";
import CuboDesenho from "./CuboDesenho.jsx";

/* Juntar cubos: N assuntos (datamarts) viram um cubo integrado, ligados por uma chave comum
 * e, se fizer sentido, também pelo tempo (mesmo dia, mês ou ano).
 * Ex.: Empenho + Liquidação + Pagamento pelo número do empenho e UG;
 *      Cadastro + Vantagens + Descontos pela matrícula e pelo mês.
 * Lançamento de um cubo ligado sem correspondente no principal fica fora e é conciliado. */
const fmt=n=>Number(n||0).toLocaleString("pt-BR");
const brl=v=>Number(v||0).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
async function call(url,body){
 const r=await fetch(url,{method:body?"POST":"GET",cache:"no-store",headers:body?{"Content-Type":"application/json"}:undefined,body:body?JSON.stringify(body):undefined}).catch(()=>{throw Object.assign(Error("A conexão com o servidor caiu."),{caiu:true})});
 const d=await r.json().catch(()=>({}));if(!r.ok)throw Object.assign(Error(d.error||"Erro HTTP "+r.status),{caiu:!d.error});return d;
}
const curto=n=>String(n||"").replace(/\s*[—–-]\s*\d+\s+(fontes|planilhas)\s*$/i,"").replace(/\s*\(.*\)\s*$/,"").trim();
// nome do lançamento no singular: "Empenhos" → "Empenho", "Liquidações" → "Liquidação", "Vantagens" → "Vantagem"
const singular=n=>{const t=curto(n);return /ções$/i.test(t)?t.replace(/ções$/i,"ção"):/ões$/i.test(t)?t.replace(/ões$/i,"ão"):/ns$/i.test(t)?t.replace(/ns$/i,"m"):t.replace(/s$/i,"")};
const NIVEIS=[["mes","Mês"],["ano","Ano"],["dia","Dia"]];

export default function CubeMerge({projectId,selecionados,onBuilt,onProduct}){
 const base="/api/projects/"+encodeURIComponent(projectId||"")+"/cubes";
 const [cubes,setCubes]=useState([]),[pri,setPri]=useState(""),[ligs,setLigs]=useState([]);
 const [sug,setSug]=useState(null),[chave,setChave]=useState([]),[tipoA,setTipoA]=useState(""),[nome,setNome]=useState(""),[nomeManual,setNomeManual]=useState(false);
 const [tempoOn,setTempoOn]=useState(false),[tempoDim,setTempoDim]=useState(""),[nivel,setNivel]=useState("mes");
 const [grao,setGrao]=useState("fato"),[diag,setDiag]=useState(null),[feito,setFeito]=useState(null),[busy,setBusy]=useState(""),[err,setErr]=useState("");
 useEffect(()=>{call(base).then(d=>{
  const cs=(d.cubes||[]).filter(c=>!c.integrado).sort((x,y)=>(y.status==="aprovado")-(x.status==="aprovado")||(y.rows||0)-(x.rows||0));setCubes(cs);
  const [p,...resto]=selecionados.map(id=>cs.find(c=>c.id===id)).filter(Boolean);
  if(p){setPri(p.id);setLigs(resto.map(l=>({cubo:l.id,tipo:singular(l.name),mapa:{},tempo:"",comparar:resto.length===1})))}
 }).catch(e=>setErr(e.message))},[base]);
 // fato geral: só entram na chave os campos cujos valores existem nos dois cubos
 const sugMapa=(x,g)=>g==="fato"?Object.fromEntries(Object.entries(x.mapa).filter(([k])=>x.coincide[k]>=50)):x.mapa;
 const mudaGrao=g=>{setGrao(g);setDiag(null);if(!sug)return;setChave(g==="fato"?sug.chave_fato:sug.chave_principal);
  const ids=ligs.map(l=>l.cubo).filter(Boolean);setLigs(ls=>ls.map(l=>{const x=sug.ligados[ids.indexOf(l.cubo)];return x?{...l,mapa:sugMapa(x,g)}:l}))};
 const idsLig=ligs.map(l=>l.cubo).filter(Boolean).join(",");
 useEffect(()=>{setSug(null);setDiag(null);setFeito(null);const ids=idsLig?idsLig.split(","):[];if(!pri||!ids.length)return;
  call(base+"/integrar/sugerir",{principal:pri,ligados:ids}).then(s=>{setSug(s);setChave(grao==="fato"?s.chave_fato:s.chave_principal);
   setLigs(ls=>ls.map(l=>{const i=ids.indexOf(l.cubo);const x=s.ligados[i];return x?{...l,mapa:sugMapa(x,grao),tempo:l.tempo||x.datas[0]?.key||""}:l}));
   setTipoA(t=>t||singular(s.principal.name));setTempoDim(d=>d||s.principal.datas[0]?.key||"");
   if(!nomeManual)setNome([s.principal.name,...s.ligados.map(x=>x.cubo.name)].map(curto).join(" × "))}).catch(e=>setErr(e.message))},[pri,idsLig,base]);// eslint-disable-line
 const spec=useMemo(()=>({principal:pri,chave:chave.filter(Boolean),tipo_a:tipoA,name:nome,grao,
  tempo:tempoOn&&tempoDim?{dim:tempoDim,nivel}:null,
  ligados:ligs.filter(l=>l.cubo).map(l=>({cubo:l.cubo,tipo:l.tipo,chave:Object.fromEntries(chave.filter(k=>k&&(grao!=="fato"||l.mapa[k])).map(k=>[k,l.mapa[k]])),tempo:l.tempo||null,
   comparar:ligs.length===1&&l.comparar}))}),[pri,chave,tipoA,nome,grao,tempoOn,tempoDim,nivel,ligs]);
 const go=(label,fn)=>{setBusy(label);setErr("");fn().catch(e=>setErr(e.message)).finally(()=>setBusy(""))};
 const conferir=()=>go("Conferindo a ligação em cada cubo…",async()=>{setFeito(null);setDiag(await call(base+"/integrar/diagnostico",spec))});
 // Montar 1 milhão de lançamentos leva alguns minutos; se o navegador perder a conexão, o servidor continua.
 const construir=()=>go("Construindo a tabela fato… Com centenas de milhares de lançamentos leva de 2 a 5 minutos. Não feche a página.",async()=>{
  const antes=new Set(((await call(base)).cubes||[]).map(c=>c.id));let m;
  try{m=await call(base+"/integrar/construir",spec)}catch(e){
   if(!e.caiu)throw e;
   setBusy("A conexão caiu, mas o servidor continua construindo. Acompanhando…");
   for(let i=0;i<60&&!m;i++){await new Promise(r=>setTimeout(r,8000));const c=((await call(base).catch(()=>({}))).cubes||[]).find(x=>!antes.has(x.id)&&x.integracao);if(c)m=await call(base+"/"+c.id).catch(()=>null)}
   if(!m)throw Error("O servidor não terminou a construção. Confira se ele está ligado e tente de novo.");
  }
  setFeito(m);onBuilt?.()});
 const aprovar=()=>go("Aprovando…",async()=>{setFeito(await call(base+"/"+feito.id+"/approve",{confirm:true,by:""}));onBuilt?.()});
 const setLig=(i,p)=>{setDiag(null);setLigs(ls=>ls.map((l,j)=>j===i?{...l,...p}:l))};
 const dimsChave=d=>d.kind==="dimensao"||d.kind==="degenerada";
 const dimsPri=sug?.principal.dimensions.filter(dimsChave)||[];
 const cuboLig=i=>sug?.ligados[ligs.slice(0,i+1).filter(l=>l.cubo).length-1];
 const tipoB=ligs[0]?.tipo||"";
 const ok=spec.chave.length&&spec.ligados.length&&spec.ligados.every(l=>grao==="fato"?Object.keys(l.chave).length:spec.chave.every(k=>l.chave[k]))&&(!spec.tempo||spec.ligados.every(l=>l.tempo));
 return <div className="catalogForm mergeBox">
  <h3>Juntar cubos (cubo integrado)</h3>
  <p className="hint">Os cubos escolhidos são datamarts: eles não mudam. O sistema cria uma <b>tabela fato nova</b>, que recebe as chaves e as medidas de cada um. O principal decide o que entra: com <b>Pago</b> como principal, só vem o empenhado e o liquidado que tiveram pagamento. O resto fica fora e aparece na conciliação.</p>
  {err&&<p role="alert" className="error">{err}</p>}{busy&&<p role="status">{busy}</p>}
  {cubes.length<2?<p className="hint">É preciso ter ao menos dois cubos construídos no projeto (um por assunto).</p>:<>
  <h4>1. Cubo principal</h4>
  <div className="row">
   <label>Cubo principal (define os itens)<select value={pri} onChange={e=>{setPri(e.target.value);setTipoA("");setTempoDim("");setChave([]);setLigs([{cubo:"",tipo:"",mapa:{},tempo:"",comparar:true}])}}><option value="">Escolha…</option>{cubes.map(c=><option key={c.id} value={c.id}>{c.name} · {fmt(c.rows)} linhas</option>)}</select></label>
   <label>Nome dos lançamentos do principal<input value={tipoA} onChange={e=>setTipoA(e.target.value)} placeholder="Ex.: Empenho, Servidor"/></label>
  </div>
  <h4>2. Cubos que se ligam a ele</h4>
  {ligs.map((l,i)=><div className="row mergeLig" key={i}>
   <label>Cubo ligado {i+1}<select aria-label={"Cubo ligado "+(i+1)} value={l.cubo} onChange={e=>{const c=cubes.find(x=>x.id===e.target.value);setLig(i,{cubo:e.target.value,tipo:singular(c?.name),mapa:{},tempo:""})}}>
    <option value="">Escolha…</option>{cubes.filter(c=>c.id!==pri&&(c.id===l.cubo||!ligs.some(x=>x.cubo===c.id))).map(c=><option key={c.id} value={c.id}>{c.name} · {fmt(c.rows)} linhas</option>)}</select></label>
   <label>Nome dos lançamentos<input value={l.tipo} onChange={e=>setLig(i,{tipo:e.target.value})} placeholder="Ex.: Liquidação, Vantagem"/></label>
   <button onClick={()=>{setDiag(null);setLigs(ls=>ls.filter((_,j)=>j!==i))}}>Remover</button>
  </div>)}
  {ligs.length<9&&<button onClick={()=>setLigs(ls=>[...ls,{cubo:"",tipo:"",mapa:{},tempo:"",comparar:false}])}>+ Ligar outro cubo</button>}
  {sug&&<>
   <h4>3. Chave de ligação</h4>
   <p className="hint">{grao==="fato"?<>Cada datamart tem a sua própria chave com o principal. Ex.: o empenho pelo número + unidade gestora; a liquidação pelo número da liquidação + empenho. Deixe “—” onde o campo não existe ou não serve.</>:<>Campos que identificam o mesmo item em todos os cubos (ex.: matrícula; número do empenho + UG).</>}</p>
   <div style={{overflowX:"auto"}}><table className="mergeKeys"><thead><tr><th>No principal ({sug.principal.name})</th>{ligs.filter(l=>l.cubo).map((l,i)=><th key={i}>Em {cuboLig(ligs.indexOf(l))?.cubo.name||l.tipo}</th>)}<th></th></tr></thead><tbody>
    {chave.map((k,r)=><tr key={r}>
     <td><select aria-label={"Chave "+(r+1)+" no principal"} value={k} onChange={e=>{setDiag(null);setChave(c=>c.map((x,j)=>j===r?e.target.value:x))}}><option value="">—</option>{dimsPri.map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></td>
     {ligs.map((l,i)=>l.cubo&&<td key={i}><select aria-label={"Chave "+(r+1)+" em "+l.tipo} value={l.mapa[k]||""} onChange={e=>setLig(i,{mapa:{...l.mapa,[k]:e.target.value}})}><option value="">—</option>{(cuboLig(i)?.cubo.dimensions||[]).filter(dimsChave).map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></td>)}
     <td><button onClick={()=>{setDiag(null);setChave(c=>c.filter((_,j)=>j!==r))}}>Remover</button></td></tr>)}
    {tempoOn&&<tr className="mergeTempo">
     <td><select aria-label="Data do principal" value={tempoDim} onChange={e=>setTempoDim(e.target.value)}><option value="">Data…</option>{sug.principal.datas.map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></td>
     {ligs.map((l,i)=>l.cubo&&<td key={i}><select aria-label={"Data em "+l.tipo} value={l.tempo} onChange={e=>setLig(i,{tempo:e.target.value})}><option value="">Data…</option>{(cuboLig(i)?.datas||[]).map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select></td>)}
     <td><small>mesmo {NIVEIS.find(n=>n[0]===nivel)[1].toLowerCase()}</small></td></tr>}
   </tbody></table></div>
   {grao==="fato"&&sug.ligados.flatMap(x=>Object.entries(x.coincide).filter(([,p])=>p<50).map(([k,p])=><p key={x.cubo.id+k} className="hint"><b>{dimsPri.find(d=>d.key===k)?.label||k}</b> também existe em {x.cubo.name}, mas só {p}% dos valores são iguais nos dois; por isso ficou fora da chave.</p>))}
   <button onClick={()=>setChave(c=>[...c,""])}>+ Campo na chave</button>
   <div className="mergeGrao"><input id="tempo-on" type="checkbox" checked={tempoOn} onChange={e=>{setTempoOn(e.target.checked);setDiag(null)}}/>
    <label htmlFor="tempo-on"><b>Juntar também pelo tempo</b>: só liga lançamentos do mesmo período (ex.: a vantagem de março ao cadastro de março).
     {tempoOn&&<> Período: <select aria-label="Nível do tempo" value={nivel} onChange={e=>setNivel(e.target.value)} style={{width:"auto",display:"inline-block"}}>{NIVEIS.map(([k,t])=><option key={k} value={k}>{t}</option>)}</select></>}
     {!tempoOn&&<> Deixe desmarcado para empenho, liquidação e pagamento, que acontecem em datas diferentes: cada valor já entra na fato com a sua própria data.</>}</label></div>
   {grao!=="fato"&&ligs.filter(l=>l.cubo).length===1&&<div className="mergeGrao"><input id="comparar" type="checkbox" checked={!!ligs[0].comparar} onChange={e=>setLig(0,{comparar:e.target.checked})}/>
    <label htmlFor="comparar"><b>Comparar os valores</b> do {tipoB.toLowerCase()||"ligado"} com os do {tipoA.toLowerCase()||"principal"} (saldo e situação: não, parcialmente ou totalmente). Ex.: liquidado × empenhado.</label></div>}
   <h4>4. Como montar a fato</h4>
   <div className="mergeGrao"><input id="grao-fato" type="radio" name="grao" checked={grao==="fato"} onChange={()=>mudaGrao("fato")}/>
    <label htmlFor="grao-fato"><b>Fato geral</b> (recomendado): cada lançamento entra uma vez, com a sua data, a chave de cada datamart e as dimensões em comum. Compara {[tipoA,...ligs.map(l=>l.tipo)].filter(Boolean).join(", ").toLowerCase()} do mesmo item sem repetir valores.</label></div>
   <details className="teachMais" open={grao!=="fato"}><summary>Outras formas de montar (mesma chave para todos os cubos)</summary>
   <div className="mergeGrao"><input id="grao-chave" type="radio" name="grao" checked={grao==="chave"} onChange={()=>mudaGrao("chave")}/>
    <label htmlFor="grao-chave"><b>Uma linha por {tipoA.toLowerCase()||"item"}{tempoOn?` e ${NIVEIS.find(n=>n[0]===nivel)[1].toLowerCase()}`:""}</b>: para cada chave, a soma de cada cubo lado a lado.</label></div>
   <div className="mergeGrao"><input id="grao-lanc" type="radio" name="grao" checked={grao==="lancamento"} onChange={()=>mudaGrao("lancamento")}/>
    <label htmlFor="grao-lanc"><b>Uma linha por lançamento</b>: cada lançamento de cada cubo separado, com “Tipo de lançamento”, herdando as dimensões do principal. Serve para ver o detalhe (cada vantagem, cada liquidação) e quando aconteceu.</label></div></details>
   <div className="row"><label>Nome do cubo integrado<input value={nome} onChange={e=>{setNome(e.target.value);setNomeManual(true)}}/></label></div>
   <div className="row"><button className="primary" disabled={!!busy||!ok} title={ok?"":"Complete a chave (e as datas) de todos os cubos"} onClick={conferir}>Conferir a ligação</button></div>
  </>}
  {diag&&<div className="mergeDiag">
   <h4>Dos datamarts para a fato</h4>
   {diag.desenho&&!feito&&<div className="cubeDiagram"><LinkDiagram lig={diag.desenho} nome={nome}/></div>}
   {diag.avisos?.length>0&&<div className="legacyNote"><b>Atenção</b><ul>{diag.avisos.map((a,i)=><li key={i}>{a}</li>)}</ul></div>}
   <table><thead><tr><th>Cubo</th><th>Lançamentos</th><th>Ligação</th><th>Valores</th></tr></thead><tbody>
    <tr><th>{diag.principal.name}<br/><small>principal · {diag.principal.tipo}</small></th><td>{fmt(diag.principal.rows)}</td>
     <td>{fmt(diag.principal.itens)} itens pela chave{diag.tempo?` e ${NIVEIS.find(n=>n[0]===diag.tempo.nivel)[1].toLowerCase()}`:""}</td>
     <td>{Object.values(diag.principal.totais).map((v,i)=><div key={i}><b>{brl(v)}</b> <small>{diag.principal.medidas[i]}</small></div>)}</td></tr>
    {diag.ligados.map(l=><React.Fragment key={l.tipo}>
     <tr><th>{l.name}<br/><small>{l.tipo}</small></th><td>{fmt(l.rows)}</td>
      <td><b>{fmt(l.ligadas)} ligados ({l.pct_ligadas.toLocaleString("pt-BR")}%)</b>{l.por_aproximacao?` · ${fmt(l.por_aproximacao)} pelo ano mais recente`:""}<br/><small>{fmt(l.itens_sem_ligacao)} itens do principal sem {l.tipo.toLowerCase()}</small></td>
      <td>{Object.keys(l.totais).map((k,i)=><div key={k}><b>{brl(l.totais[k])}</b> <small>{l.medidas[i]}</small> · {brl(l.totais_ligados[k])} ligados</div>)}</td></tr>
     {l.fora>0&&<tr className="warn"><th>Fora do cubo</th><td>{fmt(l.fora)}</td><td>{l.tipo.toLowerCase()} sem {tipoA.toLowerCase()||"correspondente no principal"}: não entram. Ex.: {l.exemplos_fora.slice(0,5).map(x=>Object.values(x).join(" / ")).join(" · ")}</td>
      <td>{Object.values(l.totais_fora).map((v,i)=><div key={i}><b>{brl(v)}</b></div>)}</td></tr>}
    </React.Fragment>)}
   </tbody></table>
   <p className="hint"><b>Dimensões em comum</b> (vêm do principal): {diag.dimensoes_comuns.join(", ")}.{diag.ligados.map(l=><span key={l.tipo}> <b>Só de {l.tipo.toLowerCase()}</b>: {l.dimensoes.join(", ")||"nenhuma"}.</span>)} {grao==="chave"?"Na fato por item, a dimensão de um cubo ligado mostra o valor se for único no item, “(vários)” se variar e “(sem …)” se não houver.":grao==="fato"?"Cada lançamento leva também as dimensões dos datamarts a que se liga.":"Na fato por lançamento, ela aparece como “(não se aplica)” nos lançamentos dos outros cubos."}</p>
   <div className="row"><button className="primary" disabled={!!busy} onClick={()=>{if(diag.avisos?.length&&!window.confirm("Há pontos de atenção na ligação. Construir mesmo assim?"))return;construir()}}>Construir cubo integrado</button></div>
  </div>}
  {feito&&<div className="mergeDiag ok">
   <h4>Cubo integrado “{feito.name}” construído — {fmt(feito.source.rows)} {feito.integracao.grao==="fato"?"lançamentos na fato geral":"linhas"}</h4>
   <table><thead><tr><th>Cubo</th><th>Medida</th><th>Total na origem</th><th>No cubo integrado</th><th>Fora da ligação</th><th>Confere</th></tr></thead><tbody>
    {feito.integracao.conciliacao.map(c=><tr key={c.cubo+c.medida}><td>{c.cubo}</td><td>{c.medida}</td><td>{brl(c.origem)}</td><td>{brl(c.no_cubo)}</td><td>{c.fora?brl(c.fora):"—"}</td><td>{c.ok?"✓":"✗"}</td></tr>)}</tbody></table>
   {Array.isArray(feito.integracao.em_comum)&&feito.integracao.em_comum.map(x=><p key={x.tipo}><b>Itens com {x.tipo.toLowerCase()}</b> ({fmt(x.chaves)}): {Object.entries(x.totais).map(([k,v])=><span key={k}>{k} <b>{brl(v)}</b> · </span>)}</p>)}
   {feito.integracao.em_comum&&!Array.isArray(feito.integracao.em_comum)&&<p><b>Só as chaves que existem nos dois</b> ({fmt(feito.integracao.em_comum.chaves)}): {Object.entries(feito.integracao.em_comum.totais).map(([k,v])=><span key={k}>{k} <b>{brl(v)}</b> · </span>)}</p>}
   {feito.integracao.situacoes&&<p className="hint">Situação: {Object.entries(feito.integracao.situacoes).map(([k,v])=>`${k}: ${fmt(v)}`).join(" · ")}. Use a dimensão “Situação” para comparar só os que têm {tipoB.toLowerCase()||"ligação"}.</p>}
   <p className="hint">{feito.integracao.grao==="chave"?<>Cada linha é um {tipoA.toLowerCase()||"item"}{feito.integracao.tempo?" em um período (“Data de referência”: Ano e Mês de referência)":""}; use “Tem …?” ou “Situação” para separar quem tem cada lançamento.</>:<>Entra só o que o principal alcança pela chave. Use “Tipo de lançamento” para separar e “Ano/Mês do lançamento” para ver quando cada fato aconteceu.</>}</p>
   <CuboDesenho man={feito}/>
   <div className="row">{feito.status==="aprovado"?<button className="primary" onClick={()=>onProduct(feito)}>Enviar para produto</button>:<button className="primary" disabled={!!busy} onClick={aprovar}>Aprovar o cubo integrado</button>}</div>
  </div>}
  </>}
 </div>;
}
