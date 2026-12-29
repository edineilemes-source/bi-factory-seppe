import {juntarTempo} from "./cubeSchema.js";
import React,{useCallback,useEffect,useState} from "react";

/* Cubo genérico do projeto: tabela -> papéis das colunas -> cubo -> aprovação -> Editor Visual.
 * Vale para qualquer assunto; o pacote de domínio só acrescenta conceitos e hierarquias.
 * Nada é publicado sem aprovação explícita (medidas e fórmulas são propostas). */
/* O usuário responde "o que é este campo?"; o papel técnico é derivado daqui. */
const TIPOS=[["valor","Valor a somar"],["data","Data → dimensão Tempo"],["codigo","Código de uma dimensão"],["descricao","Descrição de uma dimensão"],["documento","CPF/CNPJ (fica mascarado)"],["nao","Não usar"]];
const tipoDe=m=>m.papel==="medida"?"valor":m.papel==="tempo"?"data":m.papel==="chave"?"documento":m.papel==="ignorar"?"nao":m.parte==="codigo"?"codigo":"descricao";
const grupoPadrao=c=>{const t=String(c).replace(/[_\s]+/g," ").trim();const r=t.replace(/^(n[ºo°]?|nr|num|n[uú]mero|c[oó]d(igo)?|id|identificador|sigla|nome|nm|descri[cç][aã]o|desc|denomina[cç][aã]o)\.?\s+((de|do|da|dos|das)\s+)?/i,"");return r?r[0].toUpperCase()+r.slice(1):t};
function rotular(mapping){
 const desc={};for(const m of mapping)if(m.grupo&&m.parte==="descricao"&&(m.papel==="dimensao"||m.papel==="degenerada"))desc[m.grupo]=(desc[m.grupo]||0)+1;
 return mapping.map(m=>{
  if(m.papel==="tempo"||m.papel==="medida"||m.papel==="ignorar"||!m.grupo)return m;
  if(m.parte==="codigo")return {...m,label:m.grupo+(desc[m.grupo]?" (código)":"")};
  return {...m,label:desc[m.grupo]>1?m.grupo+" — "+m.coluna:m.grupo};
 });
}
function comTipo(m,t){
 const g=m.grupo&&m.papel!=="tempo"?m.grupo:grupoPadrao(m.coluna);
 if(t==="valor")return {...m,papel:"medida",grupo:null,parte:null,label:m.papel==="medida"?m.label:m.coluna.replace(/_/g," ")};
 if(t==="data")return {...m,papel:"tempo",grupo:"Tempo",parte:"data",label:m.coluna.replace(/_/g," "),editor:true};
 if(t==="documento")return {...m,papel:"chave",grupo:g,parte:"codigo"};
 if(t==="nao")return {...m,papel:"ignorar"};
 return {...m,papel:"dimensao",grupo:g,parte:t,editor:true};
}
const box={border:"1px solid #dce6ef",padding:16,borderRadius:9,margin:"14px 0",display:"grid",gap:10};
const row={display:"flex",gap:10,alignItems:"center",flexWrap:"wrap"};
const brl=v=>v==null?"":Math.abs(v)<=1&&v%1!==0?(v*100).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%":Number(v).toLocaleString("pt-BR",{maximumFractionDigits:2});

async function cubeApi(path,{method="GET",body,raw,query=""}={}){
 const res=await fetch(path+query,{cache:"no-store",method,
  headers:raw?{"Content-Type":"application/octet-stream"}:body?{"Content-Type":"application/json"}:undefined,
  body:raw||(body?JSON.stringify(body):undefined)});
 const data=await res.json().catch(()=>({}));
 if(!res.ok)throw Error(data.error||"Falha HTTP "+res.status);
 return data;
}

export default function CubeWorkspace({projectId,registry,analysisId}){
 const base="/api/projects/"+encodeURIComponent(projectId||"")+"/cubes";
 const [cubes,setCubes]=useState([]),[packs,setPacks]=useState([]),[pack,setPack]=useState("generico");
 const [name,setName]=useState(""),[file,setFile]=useState(null),[man,setMan]=useState(null);
 const [busy,setBusy]=useState(""),[notice,setNotice]=useState(""),[failure,setFailure]=useState("");
 const [q,setQ]=useState({dim:"",measure:""}),[result,setResult]=useState(null);
 const refresh=useCallback(async()=>{if(!projectId)return;try{setCubes((await cubeApi(base)).cubes||[])}catch(e){setFailure(e.message)}},[projectId,base]);
 useEffect(()=>{refresh();cubeApi("/api/cube-packs").then(d=>setPacks(d.packs||[])).catch(()=>{})},[refresh]);
 const sources=registry?.sources||[];
 const [src,setSrc]=useState("");
 const groups=[...sources.reduce((g,s)=>g.set(s.domain_id,[...(g.get(s.domain_id)||[]),s]),new Map())];
 useEffect(()=>{if(src||!sources.length)return;const cur=sources.find(s=>s.analysis_id===analysisId)||sources[sources.length-1];
  setSrc(sources.filter(s=>s.domain_id===cur.domain_id).length>1?"dom:"+cur.domain_id:cur.analysis_id)},[sources,analysisId,src]);
 const run=async(label,fn)=>{setBusy(label);setFailure("");setNotice("");try{await fn()}catch(e){setFailure(e.message)}finally{setBusy("")}};
 if(!projectId)return <section style={box}><h3>Cubo do projeto</h3><p>Selecione um projeto.</p></section>;

 const propose=()=>run("Lendo e perfilando a tabela…",async()=>{
  const raw=await file.arrayBuffer();
  const m=await cubeApi(base,{method:"POST",raw,query:"?"+new URLSearchParams({name:name||file.name.replace(/\.[^.]+$/,""),pack,file:file.name})});
  setMan(m);setResult(null);await refresh();
  setNotice(`${m.source.rows.toLocaleString("pt-BR")} linhas e ${m.source.columns} colunas perfiladas. Revise os papéis e construa o cubo.`);
 });
 const fromSource=()=>run("Lendo a fonte cadastrada e propondo o cubo…",async()=>{
  const ids=src.startsWith("dom:")?sources.filter(s=>s.domain_id===src.slice(4)).map(s=>s.analysis_id):[src];
  const m=await cubeApi(base+"/from-source",{method:"POST",body:{analysis_ids:ids,name,pack}});
  setMan(m);setResult(null);await refresh();
  setNotice(`${m.source.rows.toLocaleString("pt-BR")} linhas e ${m.source.columns} colunas${(m.source.origin?.length||0)>1?" de "+m.source.origin.length+" arquivos":""}${m.source.sheet?" (aba "+m.source.sheet+")":""}.${m.dictionary_decisions?" "+m.dictionary_decisions+" coluna(s) já vieram com o papel confirmado no dicionário semântico.":""} Revise os papéis e construa o cubo.`);
 });
 const open=id=>run("Abrindo cubo…",async()=>{setMan(await cubeApi(base+"/"+id));setResult(null)});
 const edit=(i,patch)=>setMan(old=>({...old,mapping:rotular(old.mapping.map((m,j)=>j===i?(typeof patch==="function"?patch(m):{...m,...patch}):m))}));
 const build=()=>run("Construindo o cubo…",async()=>{
  const m=await cubeApi(base+"/"+man.id+"/build",{method:"POST",body:{mapping:man.mapping}});
  setMan(m);await refresh();
  setNotice(`Cubo construído: ${m.dimensions.length} dimensões, ${m.measures.length} medidas. Revise e aprove para liberar aos produtos.`);
 });
 const approve=()=>{
  if(!window.confirm("Aprovar este cubo? Suas dimensões, medidas e fórmulas passarão a ser oferecidas no Editor Visual dos produtos."))return;
  run("Aprovando…",async()=>{const by=window.prompt("Responsável pela aprovação:")||"";
   setMan(await cubeApi(base+"/"+man.id+"/approve",{method:"POST",body:{confirm:true,by}}));await refresh();
   setNotice("Cubo aprovado. Em Produtos, escolha-o em \"Fonte de dados (cubo aprovado)\" e abra o Editor Visual.")});
 };
 const query=()=>run("Consultando…",async()=>{
  setResult(await cubeApi(base+"/"+man.id+"/query",{method:"POST",body:{dimensions:q.dim?[q.dim]:[],measures:[q.measure||man.editor.default_measure],limit:15}}));
 });
 const built=man&&man.dimensions?.length>0;
 const sample=c=>(man.profile||[]).find(p=>p.coluna===c)?.amostras?.slice(0,3).map(a=>String(a).length>40?String(a).slice(0,40)+"…":a).join(" · ")||"";

 return <section style={box} className="cubeWorkspace">
  <h3>Cubo do projeto (dimensões, medidas e Editor Visual)</h3>
  <p className="hint">Transforma uma fonte do projeto em cubo: dimensões (por onde cortar), medidas (o que somar) e tempo. O sistema propõe o papel de cada coluna sem IA, em segundos, aproveitando o que você já confirmou no dicionário semântico; você revisa, constrói e aprova. Só cubos aprovados aparecem nos produtos.</p>
  {failure&&<p role="alert">{failure}</p>}{notice&&<p role="status">{notice}</p>}{busy&&<p role="status">{busy}</p>}
  {cubes.length>0&&<table><thead><tr><th>Cubo</th><th>Situação</th><th>Linhas</th><th>Dimensões</th><th>Medidas</th><th></th></tr></thead><tbody>
   {cubes.map(c=><tr key={c.id}><td>{c.name}<br/><small>{c.pack}</small></td><td>{c.status}</td><td>{(c.rows||0).toLocaleString("pt-BR")}</td><td>{c.dimensions}</td><td>{c.measures}</td>
    <td><button disabled={!!busy} onClick={()=>open(c.id)}>Abrir</button></td></tr>)}</tbody></table>}
  <div style={row}>
   <label>Nome do cubo <input value={name} onChange={e=>setName(e.target.value)} placeholder="Ex.: Execução da despesa 2025-2026"/></label>
   <label>Pacote de domínio <select value={pack} onChange={e=>setPack(e.target.value)}>{(packs.length?packs:[{id:"generico",nome:"Genérico"}]).map(p=><option key={p.id} value={p.id}>{p.nome}</option>)}</select></label>
  </div>
  {sources.length>0&&<div style={row}>
   <label>Fonte já cadastrada <select value={src} onChange={e=>setSrc(e.target.value)}>{groups.map(([did,list])=><optgroup key={did} label={registry.domains?.find(d=>d.id===did)?.name||"Fontes"}>
     {list.length>1&&<option value={"dom:"+did}>Todas as {list.length} fontes deste assunto (empilhadas)</option>}
     {list.map(s=><option key={s.analysis_id} value={s.analysis_id}>{s.name}{s.period_hint?" · "+s.period_hint:""}</option>)}</optgroup>)}</select></label>
   <button disabled={!src||!!busy} onClick={fromSource}>Criar cubo desta fonte</button>
  </div>}
  <details><summary>Ou enviar outro arquivo (CSV ou Excel)</summary><div style={row}>
   <input type="file" accept=".csv,.txt,.xlsx,.xlsm" aria-label="Tabela CSV ou Excel" onChange={e=>setFile(e.target.files?.[0]||null)}/>
   <button disabled={!file||!!busy} onClick={propose}>Perfilar e propor</button>
  </div></details>
  {man&&<>
   <h4>{man.name} · {man.status}{man.approved_at?" em "+new Date(man.approved_at).toLocaleString("pt-BR"):""}</h4>
   <p className="hint">Para cada campo da planilha, diga <b>o que ele é</b>. Campos que descrevem a mesma coisa (por exemplo, código e nome da unidade gestora) ficam na <b>mesma dimensão</b>. Datas formam uma única dimensão <b>Tempo</b> (do dia ao ano, com bimestre, trimestre, quadrimestre e semestre). Valores são somados nos gráficos.</p>
   <datalist id="cube-groups">{[...new Set(man.mapping.filter(m=>m.grupo&&m.papel!=="tempo").map(m=>m.grupo))].map(g=><option key={g} value={g}/>)}</datalist>
   <div style={{overflowX:"auto"}}><table className="cubeMap"><thead><tr><th>Campo da planilha</th><th>Exemplos</th><th>O que é este campo?</th><th>Dimensão / nome no painel</th><th>Sugestão</th></tr></thead><tbody>
    {man.mapping.map((m,i)=>{const t=tipoDe(m);return <tr key={m.coluna}>
     <td><b>{m.coluna}</b></td><td><small>{sample(m.coluna)}</small></td>
     <td><select aria-label={"O que é "+m.coluna} value={t} onChange={e=>edit(i,x=>comTipo(x,e.target.value))}>{TIPOS.map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></td>
     <td>{t==="valor"?<label className="inline">Nome <input aria-label={"Nome no painel de "+m.coluna} value={m.label} size={20} onChange={e=>edit(i,{label:e.target.value})}/></label>
      :t==="data"?<span>Tempo <small>(ano, mês e data)</small></span>
      :t==="nao"?<small>—</small>
      :<input aria-label={"Dimensão de "+m.coluna} list="cube-groups" value={m.grupo||""} size={20} onChange={e=>edit(i,{grupo:e.target.value})}/>}</td>
     <td><small>{m.motivo||""}</small></td></tr>})}
   </tbody></table></div>
   <CubePreview mapping={man.mapping}/>
   <details><summary>Detalhes técnicos (opcional)</summary>
    <p className="hint">Identificador interno de cada campo, usado em fórmulas e integrações. Só altere se souber o que está fazendo.</p>
    <table><thead><tr><th>Campo</th><th>Identificador</th><th>Rótulo exibido</th></tr></thead><tbody>
     {man.mapping.filter(m=>m.papel!=="ignorar").map(m=>{const i=man.mapping.indexOf(m);return <tr key={m.coluna}><td>{m.coluna}</td>
      <td><input value={m.key} size={22} onChange={e=>edit(i,{key:e.target.value.toLowerCase().replace(/[^a-z0-9_]/g,"_")})}/></td><td>{m.label}</td></tr>})}
    </tbody></table></details>
   <div className="actions"><button disabled={!!busy} onClick={build}>{built?"Reconstruir cubo":"Construir cubo"}</button>
    {built&&<button disabled={!!busy||man.status==="aprovado"} onClick={approve}>{man.status==="aprovado"?"Aprovado":"Aprovar para produtos"}</button>}</div>
   {built&&<>
    {man.warnings?.length>0&&<div className="teachFinding" role="alert"><b>Pontos de atenção</b><ul>{man.warnings.map((a,i)=><li key={i}>{a}</li>)}</ul></div>}
    <h4>Dimensões</h4>
    <table><thead><tr><th>Dimensão</th><th>Campo da planilha</th><th>Valores diferentes</th><th>Nos filtros e eixos dos gráficos</th></tr></thead><tbody>
     {man.dimensions.map(d=><tr key={d.key}><td>{d.kind==="tempo"?"Tempo › ":""}{d.label}</td><td>{d.kind==="derivada"?"calculada a partir de "+d.source:d.source}</td><td>{(d.cardinality||0).toLocaleString("pt-BR")}</td>
      <td>{d.editor?"sim":d.kind==="chave"?"não (dado pessoal mascarado)":(d.cardinality||0)>400?"não — muitos valores; usado em tabelas de detalhe":"não"}</td></tr>)}</tbody></table>
    {man.hierarchies?.length>0&&<><h4>Hierarquias</h4><ul>{man.hierarchies.map(h=><li key={h.key}><b>{h.label}:</b> {h.levels.join(" › ")}</li>)}</ul></>}
    <h4>Medidas</h4>
    <table><thead><tr><th>Medida</th><th>Fórmula</th></tr></thead><tbody>
     {man.measures.map(m=><tr key={m.key}><td>{m.label}</td><td><code>{m.agg==="sum"?`SOMA(${m.column})`:m.agg==="count"?"CONTAGEM(*)":m.agg==="ratio"?`SOMA(${m.num}) ÷ SOMA(${m.den})`:`SOMA(${(m.expr||[]).join(" ")})`}</code></td></tr>)}</tbody></table>
    <h4>Consulta rápida</h4>
    <div style={row}><select value={q.dim} onChange={e=>setQ({...q,dim:e.target.value})}><option value="">(total)</option>{man.dimensions.map(d=><option key={d.key} value={d.key}>{d.label}</option>)}</select>
     <select value={q.measure} onChange={e=>setQ({...q,measure:e.target.value})}><option value="">{man.measures.find(m=>m.key===man.editor.default_measure)?.label}</option>{man.measures.map(m=><option key={m.key} value={m.key}>{m.label}</option>)}</select>
     <button disabled={!!busy} onClick={query}>Consultar</button></div>
    {result&&<table><tbody>{result.rows.map((r,i)=><tr key={i}>{result.dimensions.map(d=><td key={d}>{r[d]}</td>)}{result.measures.map(m=><td key={m} style={{textAlign:"right"}}>{brl(r[m])}</td>)}</tr>)}</tbody></table>}
   </>}
  </>}
 </section>;
}

function CubePreview({mapping}){
 const dims=new Map();const datas=[],valores=[],docs=[];
 for(const m of mapping){
  if(m.papel==="medida")valores.push(m);
  else if(m.papel==="tempo")datas.push({coluna:m.coluna,nome:m.label||m.coluna});
  else if(m.papel==="chave")docs.push(m);
  else if(m.papel==="dimensao"||m.papel==="degenerada"){const g=m.grupo||m.coluna;dims.set(g,[...(dims.get(g)||[]),m])}
 }
 const tempo=juntarTempo(datas);
 return <div className="cubePreview" aria-label="Como o cubo vai ficar">
  <h4>Como o cubo vai ficar</h4>
  <div className="cubePreviewGrid">
   <div><b>Dimensões</b> <small>(por onde filtrar e agrupar)</small><ul>
    {tempo.map(m=><li key={m.coluna}><b>Tempo</b> — {m.coluna} <small>→ dia, semana, mês, bimestre, trimestre, quadrimestre, semestre e ano (até o grão da planilha)</small></li>)}
    {[...dims].map(([g,ms])=><li key={g}><b>{g}</b> — {ms.map(m=>(m.parte==="codigo"?"código: ":"descrição: ")+m.coluna).join(" · ")}</li>)}
    {docs.map(m=><li key={m.coluna}><b>{m.grupo||m.coluna}</b> — {m.coluna} <small>(CPF/CNPJ mascarado; tipo de pessoa calculado)</small></li>)}
    {!tempo.length&&!dims.size&&!docs.length&&<li>Nenhuma dimensão definida.</li>}
   </ul></div>
   <div><b>Valores</b> <small>(o que os gráficos somam)</small><ul>
    {valores.map(m=><li key={m.coluna}><b>{m.label}</b> — soma de {m.coluna}</li>)}
    <li><b>Lançamentos</b> — quantidade de linhas <small>(automático)</small></li>
    {!valores.length&&<li role="alert">Escolha ao menos um campo como “Valor a somar”.</li>}
   </ul></div>
  </div>
 </div>;
}
