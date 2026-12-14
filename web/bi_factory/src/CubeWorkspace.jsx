import React,{useCallback,useEffect,useState} from "react";

/* Cubo genérico do projeto: tabela -> papéis das colunas -> cubo -> aprovação -> Editor Visual.
 * Vale para qualquer assunto; o pacote de domínio só acrescenta conceitos e hierarquias.
 * Nada é publicado sem aprovação explícita (medidas e fórmulas são propostas). */
const PAPEIS=[["dimensao","Dimensão"],["tempo","Tempo (data)"],["medida","Medida (soma)"],["chave","Documento/chave (mascarado)"],["degenerada","Atributo de detalhe"],["ignorar","Ignorar"]];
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
 const run=async(label,fn)=>{setBusy(label);setFailure("");setNotice("");try{await fn()}catch(e){setFailure(e.message)}finally{setBusy("")}};
 if(!projectId)return <section style={box}><h3>Cubo do projeto</h3><p>Selecione um projeto.</p></section>;

 const propose=()=>run("Lendo e perfilando a tabela…",async()=>{
  const raw=await file.arrayBuffer();
  const m=await cubeApi(base,{method:"POST",raw,query:"?"+new URLSearchParams({name:name||file.name.replace(/\.[^.]+$/,""),pack,file:file.name})});
  setMan(m);setResult(null);await refresh();
  setNotice(`${m.source.rows.toLocaleString("pt-BR")} linhas e ${m.source.columns} colunas perfiladas. Revise os papéis e construa o cubo.`);
 });
 const sources=registry?.sources||[];
 const [src,setSrc]=useState("");
 const groups=[...sources.reduce((g,s)=>g.set(s.domain_id,[...(g.get(s.domain_id)||[]),s]),new Map())];
 useEffect(()=>{if(src||!sources.length)return;const cur=sources.find(s=>s.analysis_id===analysisId)||sources[sources.length-1];
  setSrc(sources.filter(s=>s.domain_id===cur.domain_id).length>1?"dom:"+cur.domain_id:cur.analysis_id)},[sources,analysisId,src]);
 const fromSource=()=>run("Lendo a fonte cadastrada e propondo o cubo…",async()=>{
  const ids=src.startsWith("dom:")?sources.filter(s=>s.domain_id===src.slice(4)).map(s=>s.analysis_id):[src];
  const m=await cubeApi(base+"/from-source",{method:"POST",body:{analysis_ids:ids,name,pack}});
  setMan(m);setResult(null);await refresh();
  setNotice(`${m.source.rows.toLocaleString("pt-BR")} linhas e ${m.source.columns} colunas${(m.source.origin?.length||0)>1?" de "+m.source.origin.length+" arquivos":""}${m.source.sheet?" (aba "+m.source.sheet+")":""}.${m.dictionary_decisions?" "+m.dictionary_decisions+" coluna(s) já vieram com o papel confirmado no dicionário semântico.":""} Revise os papéis e construa o cubo.`);
 });
 const open=id=>run("Abrindo cubo…",async()=>{setMan(await cubeApi(base+"/"+id));setResult(null)});
 const edit=(i,patch)=>setMan(old=>({...old,mapping:old.mapping.map((m,j)=>j===i?{...m,...patch}:m)}));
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
   <div style={{overflowX:"auto"}}><table><thead><tr><th>Coluna</th><th>Amostras</th><th>Papel</th><th>Chave</th><th>Rótulo</th><th>No editor</th><th>Por quê</th></tr></thead><tbody>
    {man.mapping.map((m,i)=><tr key={m.coluna}>
     <td><b>{m.coluna}</b></td><td><small>{sample(m.coluna)}</small></td>
     <td><select value={m.papel} onChange={e=>edit(i,{papel:e.target.value})}>{PAPEIS.map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></td>
     <td><input value={m.key} size={16} onChange={e=>edit(i,{key:e.target.value.toLowerCase().replace(/[^a-z0-9_]/g,"_")})}/></td>
     <td><input value={m.label} size={18} onChange={e=>edit(i,{label:e.target.value})}/></td>
     <td><input type="checkbox" checked={!!m.editor} disabled={m.papel!=="dimensao"} onChange={e=>edit(i,{editor:e.target.checked})}/></td>
     <td><small>{m.confianca!=null?m.confianca+"% · ":""}{m.motivo||""}</small></td></tr>)}
   </tbody></table></div>
   <div className="actions"><button disabled={!!busy} onClick={build}>{built?"Reconstruir cubo":"Construir cubo"}</button>
    {built&&<button disabled={!!busy||man.status==="aprovado"} onClick={approve}>{man.status==="aprovado"?"Aprovado":"Aprovar para produtos"}</button>}</div>
   {built&&<>
    <h4>Dimensões</h4>
    <table><thead><tr><th>Dimensão</th><th>Origem</th><th>Membros</th><th>No editor</th></tr></thead><tbody>
     {man.dimensions.map(d=><tr key={d.key}><td>{d.label} <small>({d.key})</small></td><td>{d.kind} · {d.source}</td><td>{(d.cardinality||0).toLocaleString("pt-BR")}</td><td>{d.editor?"sim":"não"}</td></tr>)}</tbody></table>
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
