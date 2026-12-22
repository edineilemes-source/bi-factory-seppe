import React,{useCallback,useEffect,useMemo,useState} from "react";
import {sendDocument} from "./KnowledgeSourceSearch.jsx";
import CubeDiagram from "./CubeDiagram.jsx";
import {esquema,destino} from "./cubeSchema.js";

/* Ensinar o assunto: dados + conhecimento num só fluxo.
 * 1 Enviar · 2 Traduzir · 3 Limpar · 4 Contar o contexto · 5 Catálogo (Claude) · 6 Cubo
 * Modo manual do Claude: o sistema gera o prompt; o usuário executa no Claude e cola a resposta. */
const ETAPAS=[["fontes","Enviar"],["traducao","Traduzir"],["limpeza","Limpar"],["contexto","Contar o contexto"],["catalogo","Catálogo"],["cubo","Cubo"]];
const TIPOS=[["valor","Valor a somar"],["data","Data → dimensão Tempo"],["codigo","Código de uma dimensão"],["descricao","Descrição de uma dimensão"],["documento","CPF/CNPJ (mascarado)"],["nao_usar","Não usar"]];
const PLANILHA=/\.(xlsx|xlsm|csv|txt)$/i, DOCUMENTO=/\.(pdf|docx|json|xml)$/i;
const fmt=n=>Number(n||0).toLocaleString("pt-BR");
const brl=v=>v==null?"":Number(v).toLocaleString("pt-BR",{minimumFractionDigits:Number.isInteger(Number(v))?0:2,maximumFractionDigits:2});

async function call(url,{method="GET",body}={}){
 const r=await fetch(url,{method,cache:"no-store",headers:body?{"Content-Type":"application/json"}:undefined,body:body?JSON.stringify(body):undefined});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(d.error||"Erro HTTP "+r.status);
 return d;
}
const MAX_PLANILHA_MB=80;
const mb=n=>(n/1048576).toLocaleString("pt-BR",{maximumFractionDigits:1})+" MB";
/* Planilha vai em binário (sem base64): aceita arquivos grandes, até 80 MB. */
async function enviarPlanilha(base,file,params){
 if(file.size>MAX_PLANILHA_MB*1048576)throw Error(`${file.name} tem ${mb(file.size)}; o limite é ${MAX_PLANILHA_MB} MB. Divida por período (um arquivo por ano) ou salve em CSV.`);
 const q=new URLSearchParams({filename:file.name,...Object.fromEntries(Object.entries(params).filter(([,v])=>v))});
 const r=await fetch(base+"/domains/intake-file?"+q,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/octet-stream"},body:file});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(d.error||`Não foi possível enviar ${file.name} (erro ${r.status}).`);
 return d;
}

export default function TeachWorkspace({project,onGo}){
 const pid=project?.id,base="/api/projects/"+encodeURIComponent(pid||"");
 const [info,setInfo]=useState(null),[reg,setReg]=useState({domains:[],sources:[]}),[docs,setDocs]=useState([]);
 const [s,setS]=useState(null),[view,setView]=useState("fontes");
 const [busy,setBusy]=useState(""),[msg,setMsg]=useState(""),[err,setErr]=useState("");
 const refresh=useCallback(async()=>{
  if(!pid)return;
  const [i,r,l]=await Promise.all([call(base+"/ensino"),call(base+"/domains/list").catch(()=>({domains:[],sources:[]})),call(base+"/library").catch(()=>({documents:[]}))]);
  setInfo(i);setReg(r);setDocs((l.documents||[]).filter(d=>d.type==="document"&&!d.deleted_at));
 },[pid,base]);
 useEffect(()=>{refresh().catch(e=>setErr(e.message))},[refresh]);
 const chaveUltima="bi-teach-ultima:"+pid;
 const [retomado,setRetomado]=useState(false),[novo,setNovo]=useState(false);
 // outro assunto no mesmo projeto: fecha o assunto aberto e começa do zero (o que já foi ensinado fica guardado)
 const novoAssunto=()=>{setS(null);setView("fontes");setNovo(true);setErr("");setMsg("");try{localStorage.removeItem(chaveUltima)}catch{}};
 const run=async(label,fn)=>{setBusy(label);setErr("");setMsg("");try{await fn()}catch(e){setErr(e.message)}finally{setBusy("")}};
 const open=sid=>run("Abrindo…",async()=>{const x=await call(base+"/ensino/"+sid);setS(x);setNovo(false);setView(x.etapa||"traducao");try{localStorage.setItem(chaveUltima,sid)}catch{}});
 // ao voltar para o Ensinar, reabre o último ensino na etapa em que parou (não volta para a etapa 1)
 useEffect(()=>{if(retomado||!info)return;setRetomado(true);const ses=info.sessoes||[];if(s||!ses.length)return;
  let ult=null;try{ult=localStorage.getItem(chaveUltima)}catch{}
  const alvo=ses.find(x=>x.id===ult)||[...ses].sort((a,b)=>String(b.atualizado_em||"").localeCompare(String(a.atualizado_em||"")))[0];
  if(alvo)open(alvo.id)},[info]);// eslint-disable-line
 const save=(etapa,body,next)=>run("Salvando…",async()=>{const x=await call(base+"/ensino/"+s.id+"/"+etapa,{method:"POST",body});setS(x);if(next)setView(next)});
 if(!pid)return <div className="card">Selecione um projeto.</div>;
 const idx=ETAPAS.findIndex(([k])=>k===view);
 const alcancada=k=>!s?k==="fontes":ETAPAS.findIndex(([e])=>e===k)<=Math.max(ETAPAS.findIndex(([e])=>e===s.etapa),k==="cubo"&&s.catalogo?.status==="aprovado"?5:0);
 return <div className="teach">
  <div className="card teachIntro">
   <p>Envie as planilhas e os documentos do assunto. O sistema traduz os nomes, aponta o que precisa de limpeza, ouve o contexto contado por você e prepara tudo para o Claude montar o catálogo. Do catálogo aprovado sai o cubo para os painéis. O que você ensinar fica guardado para as próximas planilhas.</p>
   <ol className="teachSteps">{ETAPAS.map(([k,l],i)=><li key={k} className={(view===k?"on ":"")+(alcancada(k)?"ok":"")}><button disabled={!alcancada(k)} onClick={()=>setView(k)}><span>{i+1}</span>{l}</button></li>)}</ol>
   <div className="teachAssunto">
    {s?<span>Assunto aberto: <b>{s.nome}</b> · {fmt(s.linhas)} linhas · {s.origem.map(o=>o.file).join(", ")}</span>
     :<span>{novo?<b>Novo assunto</b>:"Nenhum assunto aberto"} — envie as planilhas ou escolha um assunto já ensinado.</span>}
    <span className="row">
     {s&&<button disabled={!!busy} onClick={()=>{setS(null);setView("fontes");setNovo(false)}}>Trocar de assunto</button>}
     <button className="primary" disabled={!!busy} onClick={novoAssunto}>＋ Novo assunto</button>
    </span>
   </div>
  </div>
  {err&&<p role="alert" className="error">{err}</p>}{msg&&<p role="status">{msg}</p>}{busy&&<p role="status">{busy}</p>}
  {view==="fontes"&&<Fontes key={novo?"novo":"fontes"} {...{base,pid,info,reg,docs,busy,run,refresh,setMsg,setBusy,open,project,novo}} onStart={(ids,nome)=>run("Lendo as planilhas e preparando a tradução…",async()=>{const x=await call(base+"/ensino",{method:"POST",body:{analysis_ids:ids,nome}});setS(x);setNovo(false);setView("traducao");try{localStorage.setItem(chaveUltima,x.id)}catch{};await refresh()})}/>}
  {s&&view==="traducao"&&<Traducao s={s} gloss={info?.glossario||{}} busy={busy} onSave={b=>save("traducao",b,"limpeza")}/>}
  {s&&view==="limpeza"&&<Limpeza s={s} busy={busy} onSave={b=>save("limpeza",b,"contexto")}/>}
  {s&&view==="contexto"&&<Contexto s={s} docs={docs} perguntas={info?.perguntas||[]} busy={busy} onSave={b=>save("contexto",b,"catalogo")}/>}
  {s&&view==="catalogo"&&<Catalogo {...{s,base,busy,run,setS,setMsg}} onApproved={x=>{setS(x);setView("cubo");refresh()}}/>}
  {s&&view==="cubo"&&<Cubo {...{s,base,busy,run,setMsg,setS,onGo}}/>}
  {s&&idx>0&&<p className="hint">Tudo o que você preenche fica salvo na sessão; pode sair e voltar depois.</p>}
 </div>;
}

function Fontes({base,pid,info,reg,docs,busy,run,refresh,setMsg,setBusy,open,project,onStart,novo}){
 const [files,setFiles]=useState([]),[tema,setTema]=useState(project?.theme||""),[assunto,setAssunto]=useState("");
 const [marcadas,setMarcadas]=useState([]),[nome,setNome]=useState(""),[recemAssunto,setRecemAssunto]=useState(null);
 const grupos=useMemo(()=>[...(reg.sources||[]).reduce((g,x)=>g.set(x.domain_id,[...(g.get(x.domain_id)||[]),x]),new Map())],[reg]);
 // em "Novo assunto" nada vem marcado: o usuário envia/escolhe as planilhas do assunto novo
 useEffect(()=>{if(!novo&&!marcadas.length&&grupos.length)setMarcadas(grupos[grupos.length-1][1].map(x=>x.analysis_id))},[grupos]);// eslint-disable-line
 const enviar=()=>run("Enviando…",async()=>{
  const planilhas=files.filter(f=>PLANILHA.test(f.name)),documentos=files.filter(f=>DOCUMENTO.test(f.name));
  if(planilhas.length&&(!tema.trim()||!assunto.trim()))throw Error("Informe o tema e o nome do assunto das planilhas (ex.: Liquidação).");
  const grande=planilhas.find(f=>f.size>MAX_PLANILHA_MB*1048576);
  if(grande)throw Error(`${grande.name} tem ${mb(grande.size)}; o limite é ${MAX_PLANILHA_MB} MB. Divida por período (um arquivo por ano) ou salve em CSV.`);
  let dominio=(reg.domains||[]).find(d=>(d.subject||d.name||"").toLowerCase()===assunto.trim().toLowerCase())?.id||null;
  const novas=[],lidos=[];
  for(const [i,f] of planilhas.entries()){
   const t0=Date.now();
   setBusy(`Enviando e lendo ${f.name} (${mb(f.size)}) — planilha ${i+1} de ${planilhas.length}. Planilhas grandes levam de 1 a 2 minutos; não feche a página.`);
   const r=await enviarPlanilha(base,f,dominio?{mode:"existing",domain_id:dominio}:{mode:"new",theme:tema.trim(),subject:assunto.trim()});
   dominio=dominio||r.intake?.domain?.id;novas.push(r.analysis_id);
   setMsg(`${f.name} recebida em ${Math.round((Date.now()-t0)/1000)} s.`);
  }
  if(planilhas.length){setRecemAssunto(dominio);if(!nome)setNome(assunto.trim())}
  if(documentos.length)setBusy(`Enviando ${documentos.length} documento(s) de apoio…`);
  for(const f of documentos){
   const d=await sendDocument(base,f,{project_id:pid,filename:f.name,title:f.name.replace(/\.[^.]+$/,""),document_kind:"outro"},()=>{});
   lidos.push(d.id||d.document?.id);
  }
  for(let i=0;i<lidos.filter(Boolean).length;i+=6)await call(base+"/read-documents",{method:"POST",body:{project_id:pid,document_ids:lidos.filter(Boolean).slice(i,i+6)}});
  setFiles([]);await refresh();
  if(novas.length)setMarcadas(novas);
  setMsg(`${planilhas.length} planilha(s) e ${documentos.length} documento(s) recebidos${documentos.length?" e lidos":""}.${novas.length?" Agora clique em “Começar a ensinar”.":""}`);
 });
 const nSessoes=(info?.sessoes||[]).length,nPlan=(reg.sources||[]).length;
 const sessoesCard=<>
  {nSessoes>0&&<div className="card"><h3>Assuntos já ensinados neste projeto</h3><p className="hint">Cada assunto (Empenho, Liquidação, Pagamento…) tem o seu ensino e o seu cubo. Para continuar um deles, clique em Abrir. Para um assunto novo, use o quadro abaixo.</p><table><thead><tr><th>Assunto</th><th>Planilhas</th><th>Etapa</th><th>Catálogo</th><th></th></tr></thead><tbody>
   {info.sessoes.map(x=><tr key={x.id}><td><b>{x.nome}</b></td><td>{x.fontes.join(", ")}</td><td>{ETAPAS.find(([k])=>k===x.etapa)?.[1]||x.etapa}</td><td>{x.catalogo||"—"}</td><td><button disabled={!!busy} onClick={()=>open(x.id)}>Abrir</button></td></tr>)}</tbody></table></div>}
  </>;
 return <>
  {!nSessoes&&<div className="card legacyNote" role="note">
   <b>Nenhum ensino iniciado neste projeto.</b>{" "}
   {nPlan||docs.length?<>O projeto já tem {fmt(nPlan)} planilha(s) e {fmt(docs.length)} documento(s) de apoio, enviados aqui ou no fluxo anterior (Conhecimento / Entrada de dados). Eles estão disponíveis abaixo: marque a planilha e comece a ensinar.</>
    :<>Este projeto ainda não tem planilhas nem documentos. Comece enviando a planilha e os documentos de apoio.</>}
   {" "}Cubos montados direto na Modelagem (por CSV) não passam pelo ensino e não aparecem aqui.
  </div>}
  {!novo&&sessoesCard}
  <div className={"card"+(novo?" teachNovo":"")}><h3>{novo?"Novo assunto: enviar planilhas e documentos":"1. Enviar planilhas e documentos"}</h3>
   <p className="hint">Dê um nome ao assunto (ex.: Liquidação) e envie as planilhas dele. Planilhas (Excel ou CSV, até {MAX_PLANILHA_MB} MB cada) são os dados; PDFs e Word são o apoio (leis, manuais, regras). Pode mandar tudo junto. Se o nome do assunto já existir no projeto, as planilhas entram nele.</p>
   <div className="row"><label>Assunto da planilha<input value={assunto} onChange={e=>setAssunto(e.target.value)} placeholder="Ex.: Liquidação"/></label><label>Tema<input value={tema} onChange={e=>setTema(e.target.value)} placeholder="Ex.: Prestação de contas"/></label></div>
   <input key={files.length?"com":"vazio"} type="file" multiple accept=".xlsx,.xlsm,.csv,.txt,.pdf,.docx,.json,.xml" aria-label="Planilhas e documentos" onChange={e=>setFiles(Array.from(e.target.files||[]))}/>
   {files.length>0&&<ul>{files.map(f=><li key={f.name}>{f.name} ({mb(f.size)}) — {PLANILHA.test(f.name)?(f.size>MAX_PLANILHA_MB*1048576?<b className="error">planilha acima de {MAX_PLANILHA_MB} MB: divida por período ou salve em CSV</b>:"planilha"):DOCUMENTO.test(f.name)?"documento de apoio":"formato não suportado"}</li>)}</ul>}
   <button disabled={!files.length||!!busy} onClick={enviar}>Enviar</button>
  </div>
  <div className="card"><h3>{novo?"Escolher as planilhas do novo assunto":"Escolher a tabela que vai ensinar"}</h3>
   {!grupos.length?<p>Nenhuma planilha no projeto ainda.</p>:<>
    <p className="hint">Marque as planilhas da mesma tabela (mesmas colunas, períodos diferentes). Elas são ensinadas juntas.</p>
    {grupos.map(([did,list])=><fieldset key={did} className={did===recemAssunto?"teachRecem":""}><legend>Assunto: {reg.domains.find(d=>d.id===did)?.subject||reg.domains.find(d=>d.id===did)?.name||"Fontes"}{did===recemAssunto?" (acabou de enviar)":""}</legend>
     {list.map(x=><label key={x.analysis_id} className="check"><input type="checkbox" checked={marcadas.includes(x.analysis_id)} onChange={e=>setMarcadas(m=>e.target.checked?[...m,x.analysis_id]:m.filter(y=>y!==x.analysis_id))}/>{x.name}</label>)}</fieldset>)}
    <label>Nome do assunto neste ensino<input value={nome} onChange={e=>setNome(e.target.value)} placeholder="Ex.: Liquidação 2022–2026"/></label>
    <button className="primary" disabled={!marcadas.length||!!busy} onClick={()=>onStart(marcadas,nome)}>Começar a ensinar com {marcadas.length} planilha(s)</button>
   </>}
   <p className="hint">Documentos de apoio no projeto: {docs.length} ({docs.filter(d=>d.read_at).length} lidos).</p>
  </div>
  {novo&&sessoesCard}
 </>;
}

function Traducao({s,busy,onSave}){
 const [nomes,setNomes]=useState(()=>Object.fromEntries(s.colunas.map(c=>[c.coluna,c.nome_claro])));
 const siglas=[...new Set(s.colunas.flatMap(c=>c.siglas))];
 const [gl,setGl]=useState({});
 return <div className="card"><h3>2. Traduzir os nomes</h3>
  <p className="hint">Confira o nome claro de cada campo. Siglas conhecidas já foram traduzidas; as que o sistema não conhece aparecem abaixo. O que você explicar vale para as próximas planilhas.</p>
  {siglas.length>0&&<div className="teachAsk"><h4>O que significam estas siglas?</h4>
   {siglas.map(x=><label key={x}><b>{x}</b> significa <input aria-label={"Significado de "+x} value={gl[x]||""} onChange={e=>setGl({...gl,[x]:e.target.value})} placeholder="ex.: empenho"/></label>)}</div>}
  <table><thead><tr><th>Campo na planilha</th><th>Exemplos</th><th>Nome claro</th></tr></thead><tbody>
   {s.colunas.map(c=><tr key={c.coluna}><td><b>{c.coluna}</b>{c.aprendido&&<small className="chip ok"> já aprendido</small>}</td><td><small>{c.exemplos.join(" · ")}</small></td>
    <td><input aria-label={"Nome claro de "+c.coluna} value={nomes[c.coluna]||""} size={34} onChange={e=>setNomes({...nomes,[c.coluna]:e.target.value})}/></td></tr>)}</tbody></table>
  <button className="primary" disabled={!!busy} onClick={()=>onSave({nomes,glossario:gl})}>Salvar tradução e seguir</button>
 </div>;
}

function Limpeza({s,busy,onSave}){
 const [dec,setDec]=useState(()=>Object.fromEntries(s.achados.map(a=>[a.id,a.decisao||a.padrao||"manter"])));
 const rot={manter:"Manter como está",excluir:"Excluir do cubo",padronizar:"Padronizar"};
 return <div className="card"><h3>3. Limpar</h3>
  <p className="hint">O que o sistema encontrou nos {fmt(s.linhas)} registros. Nada é apagado do arquivo original: as decisões valem só para o cubo e ficam registradas.</p>
  {!s.achados.length&&<p>Nenhum problema encontrado.</p>}
  {s.achados.map(a=><div key={a.id} className={"teachFinding"+(a.informativo?" info":"")}>
   <b>{a.titulo}</b><p>{a.detalhe}</p>
   {!a.informativo&&<div className="row" role="radiogroup" aria-label={a.titulo}>{a.opcoes.map(o=><label key={o} className="check"><input type="radio" name={a.id} checked={dec[a.id]===o} onChange={()=>setDec({...dec,[a.id]:o})}/>{rot[o]||o}</label>)}</div>}
  </div>)}
  <button className="primary" disabled={!!busy} onClick={()=>onSave({decisoes:dec})}>Salvar decisões e seguir</button>
 </div>;
}

function Contexto({s,docs,perguntas,busy,onSave}){
 const [c,setC]=useState(()=>({...s.contexto,documentos:s.contexto?.documentos||docs.filter(d=>d.read_at).map(d=>d.id)}));
 return <div className="card"><h3>4. Contar o contexto</h3>
  <p className="hint">Conte, com suas palavras, o que é esta tabela — como numa ata de reunião. Quanto mais contexto, melhor o catálogo. As perguntas ajudam, mas são opcionais.</p>
  {perguntas.map(([k,p])=><label key={k} className="block">{p}<textarea rows={2} value={c[k]||""} onChange={e=>setC({...c,[k]:e.target.value})}/></label>)}
  <label className="block">Narração livre<textarea rows={8} value={c.narrativa||""} onChange={e=>setC({...c,narrativa:e.target.value})} placeholder="Ex.: Esta planilha sai do sistema de contabilidade da prefeitura. Cada linha é um empenho emitido por uma unidade gestora..."/></label>
  <fieldset><legend>Documentos de apoio a consultar</legend>
   {!docs.length&&<p className="hint">Nenhum documento no projeto. Você pode enviar na etapa 1.</p>}
   {docs.map(d=><label key={d.id} className="check"><input type="checkbox" disabled={!d.read_at} checked={(c.documentos||[]).includes(d.id)} onChange={e=>setC({...c,documentos:e.target.checked?[...(c.documentos||[]),d.id]:(c.documentos||[]).filter(x=>x!==d.id)})}/>{d.title}{!d.read_at&&<small> (ainda não lido)</small>}</label>)}
  </fieldset>
  <button className="primary" disabled={!!busy} onClick={()=>onSave(c)}>Salvar contexto e seguir</button>
 </div>;
}

function Catalogo({s,base,busy,run,setS,setMsg,onApproved}){
 const [prompt,setPrompt]=useState(null),[resp,setResp]=useState(""),[aj,setAj]=useState({});
 const cat=s.catalogo;
 const gerar=()=>run("Montando o pacote para o Claude…",async()=>setPrompt(await call(base+"/ensino/"+s.id+"/prompt")));
 const copiar=async()=>{try{await navigator.clipboard.writeText(prompt.prompt);setMsg("Prompt copiado. Cole no Claude.")}catch{setMsg("Não consegui copiar automaticamente: selecione o texto e copie (Ctrl+C).")}};
 const enviar=()=>run("Validando a resposta…",async()=>{const x=await call(base+"/ensino/"+s.id+"/resposta",{method:"POST",body:{texto:resp,origem:"manual"}});setS(x);setAj({});setResp("")});
 const campo=c=>({...c,...(aj[c.coluna]||{})});
 const muda=(col,p)=>setAj(a=>({...a,[col]:{...(a[col]||{}),coluna:col,...p}}));
 const aprovar=()=>{if(!window.confirm("Aprovar este catálogo? Ele passa a ensinar o projeto e será usado para montar o cubo."))return;
  run("Aprovando…",async()=>onApproved(await call(base+"/ensino/"+s.id+"/aprovar",{method:"POST",body:{confirm:true,campos:Object.values(aj)}})))};
 return <div className="card"><h3>5. Catálogo</h3>
  {!cat&&<>
   <p className="hint">Enquanto a API do Claude não está ligada, você faz esse papel: gere o pacote, cole no Claude (claude.ai ou Claude no Google Cloud), e traga a resposta de volta. Vão apenas nomes, estatísticas e poucos exemplos mascarados — nunca a planilha.</p>
   <button className="primary" disabled={!!busy} onClick={gerar}>{prompt?"Gerar de novo":"Gerar pacote para o Claude"}</button>
   {prompt&&<div className="teachPrompt">
    <div className="row"><b>Prompt pronto</b><small>{fmt(prompt.caracteres)} caracteres · {prompt.colunas} campos · {prompt.trechos} trecho(s) de documentos</small><button onClick={copiar}>Copiar prompt</button></div>
    <textarea aria-label="Prompt para o Claude" readOnly rows={12} value={prompt.prompt} onFocus={e=>e.target.select()}/>
    <ol className="hint"><li>Copie o prompt e cole numa conversa nova no Claude.</li><li>Quando ele responder, copie a resposta inteira.</li><li>Cole abaixo e clique em Validar.</li></ol>
   </div>}
   <label className="block">Resposta do Claude<textarea aria-label="Resposta do Claude" rows={10} value={resp} onChange={e=>setResp(e.target.value)} placeholder="Cole aqui a resposta (o JSON)"/></label>
   <button className="primary" disabled={!resp.trim()||!!busy} onClick={enviar}>Validar resposta</button>
  </>}
  {cat&&<>
   <p><b>{cat.assunto}</b> — {cat.resumo}</p>
   {cat.grao&&<p><b>Cada linha é:</b> {cat.grao}</p>}
   {cat.avisos?.length>0&&<div className="teachFinding"><b>Pontos para revisar</b><ul>{cat.avisos.map((a,i)=><li key={i}>{a}</li>)}</ul></div>}
   <div style={{overflowX:"auto"}}><table className="cubeMap"><thead><tr><th>Campo</th><th>Entendimento</th><th>O que é</th><th>Dimensão / nome</th><th>Confiança</th></tr></thead><tbody>
    {cat.campos.map(c0=>{const c=campo(c0);const dim=["codigo","descricao","documento"].includes(c.tipo);return <tr key={c.coluna}>
     <td><b>{c.coluna}</b><br/><small>{c.nome_claro}</small></td>
     <td><small><b>{c.conceito}</b>{c.conceito&&c.definicao?": ":""}{c.definicao}{c.evidencia&&<i> [{c.evidencia}]</i>}</small></td>
     <td><select disabled={cat.status==="aprovado"} aria-label={"O que é "+c.coluna} value={c.tipo} onChange={e=>muda(c.coluna,{tipo:e.target.value})}>{TIPOS.map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></td>
     <td>{dim?<input disabled={cat.status==="aprovado"} aria-label={"Dimensão de "+c.coluna} value={c.dimensao||""} onChange={e=>muda(c.coluna,{dimensao:e.target.value})}/>
      :c.tipo==="valor"?<input disabled={cat.status==="aprovado"} aria-label={"Nome de "+c.coluna} value={c.nome_claro} onChange={e=>muda(c.coluna,{nome_claro:e.target.value})}/>:c.tipo==="data"?"Tempo":"—"}</td>
     <td><span className={"chip "+(c.confianca>=80?"ok":c.confianca>=50?"":"warn")}>{c.confianca}%</span></td></tr>})}
   </tbody></table></div>
   {cat.medidas_sugeridas?.length>0&&<><h4>Medidas sugeridas</h4><ul>{cat.medidas_sugeridas.map((m,i)=><li key={i}>{typeof m==="string"?m:<><b>{m.nome}</b> = {m.formula} <small>{m.por_que}</small></>}</li>)}</ul><p className="hint">Medidas calculadas ainda são propostas: entram no cubo numa próxima etapa.</p></>}
   {cat.hierarquias?.length>0&&<><h4>Hierarquias</h4><ul>{cat.hierarquias.map((h,i)=><li key={i}>{typeof h==="string"?h:<><b>{h.nome}:</b> {(h.niveis||[]).join(" › ")}</>}</li>)}</ul></>}
   {cat.regras_de_negocio?.length>0&&<><h4>Regras de negócio</h4><ul>{cat.regras_de_negocio.map((r,i)=><li key={i}>{typeof r==="string"?r:JSON.stringify(r)}</li>)}</ul></>}
   {cat.perguntas?.length>0&&<><h4>Perguntas do Claude</h4><ul>{cat.perguntas.map((r,i)=><li key={i}>{typeof r==="string"?r:JSON.stringify(r)}</li>)}</ul><p className="hint">Se quiser responder, volte em “Contar o contexto”, acrescente as respostas e gere o pacote de novo.</p></>}
   {cat.status==="aprovado"?<p role="status">Catálogo aprovado {cat.aprovado_em?new Date(cat.aprovado_em).toLocaleString("pt-BR"):""}.</p>:
    <div className="row"><button className="primary" disabled={!!busy} onClick={aprovar}>Aprovar catálogo</button><button disabled={!!busy} onClick={()=>setS({...s,catalogo:null})}>Colar outra resposta</button></div>}
  </>}
 </div>;
}

function Cubo({s,base,busy,run,setMsg,setS,onGo}){
 const [man,setMan]=useState(null),[tot,setTot]=useState(null),[aj,setAj]=useState({});
 const cbase=base+"/cubes",cat=s.catalogo||{campos:[]};
 useEffect(()=>{if(s.cubo?.id)call(cbase+"/"+s.cubo.id).then(setMan).catch(()=>{})},[s.cubo?.id,s.cubo?.atualizado_em,cbase]);
 useEffect(()=>{setTot(null);if(man?.measures?.length)call(cbase+"/"+man.id+"/query",{method:"POST",body:{dimensions:[],measures:man.measures.map(m=>m.key).slice(0,4)}}).then(r=>setTot(r.rows?.[0]||null)).catch(()=>{})},[man,cbase]);
 const campos=useMemo(()=>cat.campos.map(c=>({...c,...(aj[c.coluna]||{})})),[cat.campos,aj]);
 const esq=useMemo(()=>esquema(campos,man),[campos,man]);
 const nomesDim=[...new Set(campos.map(c=>c.dimensao).filter(Boolean))];
 const pend=Object.keys(aj).length;
 const muda=(col,p)=>setAj(a=>{const c0=cat.campos.find(c=>c.coluna===col);const n={...(a[col]||{}),...p};
  if(p.tipo&&!["codigo","descricao","documento"].includes(p.tipo))n.dimensao="";
  const igual=Object.entries(n).every(([k,v])=>(c0[k]||"")===(v||""));const r={...a};if(igual)delete r[col];else r[col]={...n,coluna:col};return r});
 const faltaDim=campos.find(c=>["codigo","descricao","documento"].includes(c.tipo)&&!(c.dimensao||"").trim());
 const reconstruir=()=>{
  if(faltaDim)return setMsg(`Informe a dimensão de ${faltaDim.coluna}.`);
  if(!esq.ok)return setMsg("O cubo precisa de ao menos um campo como valor a somar.");
  run(man?"Salvando as correções e reconstruindo o cubo…":"Construindo o cubo a partir do catálogo…",async()=>{
   if(pend){const r=await call(base+"/ensino/"+s.id+"/corrigir",{method:"POST",body:{campos:Object.values(aj)}});setS(r.sessao);setMan(r.cubo)}
   else{setMan(await call(base+"/ensino/"+s.id+"/cubo",{method:"POST",body:{}}));setS(await call(base+"/ensino/"+s.id))}
   setAj({});setMsg(pend?"Correções salvas e cubo reconstruído. Confira o desenho e aprove quando estiver certo.":"Cubo construído. Confira o desenho; se algo estiver errado, corrija abaixo.")})};
 const aprovar=()=>{if(!window.confirm("Aprovar este cubo para os produtos?"))return;run("Aprovando…",async()=>{setMan(await call(cbase+"/"+man.id+"/approve",{method:"POST",body:{confirm:true,by:""}}));setMsg("Cubo aprovado. Em Produtos ele já aparece como fonte de dados.")})};
 const desc=x=>x?<>{x.nome}<br/><small>coluna {x.coluna}</small></>:"—";
 return <div className="card"><h3>6. Cubo</h3>
  <p className="hint">{man?<>Cubo <b>{man.name}</b> · {fmt(man.source?.rows)} linhas · situação: <b>{man.status}</b>{s.cubo?.reconstrucoes?` · corrigido ${s.cubo.reconstrucoes} vez(es)`:""}</>
   :"O cubo ainda não foi construído. Este é o desenho que sai do catálogo aprovado; corrija abaixo o que estiver errado e construa."}</p>
  {man?.source?.cleaning?.length>0&&<p className="hint">Limpeza aplicada: {man.source.cleaning.join("; ")}.</p>}
  {tot&&!pend&&<div className="kpiRow">{man.measures.slice(0,4).map(m=><div key={m.key} className="kpi"><small>{m.label}</small><b>{brl(tot[m.key])}</b></div>)}</div>}

  <h4>Desenho do cubo{pend?<span className="chip warn"> prévia com {pend} correção(ões) ainda não salva(s)</span>:""}</h4>
  <div className="cubeLegend"><span className="lg fato">Tabela fato</span> chaves que ligam às dimensões + medidas (valores somados) · <span className="lg dim">Dimensão</span> chave + descrição · <span className="lg tempo">Tempo</span> uma tabela só; a fato guarda a chave do menor período{esq.dimensoes.some(d=>d.tipo==="documento")&&<> · <span className="lg doc">CPF/CNPJ</span> mascarado</>}</div>
  <div className="cubeDiagram"><CubeDiagram esq={esq} titulo={cat.assunto||s.nome}/></div>
  {cat.grao&&<p className="hint"><b>Grão da tabela fato (cada linha é):</b> {cat.grao}</p>}
  {esq.avisos.length>0&&<div className="teachFinding"><b>Pontos de atenção</b><ul>{esq.avisos.map((a,i)=><li key={i}>{a}</li>)}</ul></div>}

  <div className="cubeTables">
   <div><h4>Tabela fato</h4><table><thead><tr><th>Chave da fato</th><th>Liga à dimensão</th></tr></thead><tbody>
    {esq.fato.chaves.map(k=><tr key={k.dimensao+k.coluna}><td>{desc(k)}</td><td>{k.dimensao}</td></tr>)}</tbody></table>
    <table><thead><tr><th>Medida</th><th>Cálculo</th></tr></thead><tbody>
    {esq.fato.medidas.map(m=><tr key={m.nome}><td>{m.coluna?desc(m):m.nome}</td><td>{m.agg==="soma"?"Soma":"Contagem de linhas"}</td></tr>)}</tbody></table></div>
   <div><h4>Dimensões</h4><table><thead><tr><th>Dimensão</th><th>Chave</th><th>Descrição</th><th>Valores</th></tr></thead><tbody>
    {esq.dimensoes.map(d=><tr key={d.nome}><td><b>{d.nome}</b>{d.niveis&&<><br/><small>{d.niveis.join(" › ")}</small></>}</td><td>{(d.chaves||[d.chave]).map((k,i)=><div key={i}>{desc(k)}</div>)}</td>
     <td>{d.descricoes.length?d.descricoes.map(x=><div key={x.coluna}>{desc(x)}</div>):d.atributos?.length?<small>{d.atributos.join(", ")}</small>:"—"}</td><td>{d.valores!=null?fmt(d.valores):"—"}</td></tr>)}</tbody></table>
    {esq.fora.length>0&&<p className="hint">Fora do cubo: {esq.fora.map(f=>f.coluna).join(", ")}.</p>}</div>
  </div>

  <h4>Corrigir o cubo</h4>
  <p className="hint">Mude o que cada campo é e a que dimensão pertence. O desenho acima muda na hora; nada é gravado até você clicar em “Salvar correções e reconstruir”. Pode corrigir quantas vezes quiser: o mesmo cubo é reconstruído e o que você corrigir fica ensinado para as próximas planilhas.{man?.status==="aprovado"?" Se o cubo já estava aprovado, depois da correção ele volta para revisão e precisa ser aprovado de novo.":""}</p>
  <datalist id="teachDims">{nomesDim.map(n=><option key={n} value={n}/>)}</datalist>
  <div style={{overflowX:"auto"}}><table className="cubeMap"><thead><tr><th>Campo</th><th>O que é</th><th>Dimensão / nome</th><th>Fica no cubo como</th></tr></thead><tbody>
   {campos.map(c=>{const dim=["codigo","descricao","documento"].includes(c.tipo);return <tr key={c.coluna} className={aj[c.coluna]?"changed":""}>
    <td><b>{c.coluna}</b><br/><small>{c.nome_claro}</small></td>
    <td><select aria-label={"O que é "+c.coluna} value={c.tipo} onChange={e=>muda(c.coluna,{tipo:e.target.value})}>{TIPOS.map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></td>
    <td>{dim?<input list="teachDims" aria-label={"Dimensão de "+c.coluna} value={c.dimensao||""} placeholder="Nome da dimensão" onChange={e=>muda(c.coluna,{dimensao:e.target.value})}/>
     :["valor","data"].includes(c.tipo)?<input aria-label={"Nome de "+c.coluna} value={c.nome_claro||""} onChange={e=>muda(c.coluna,{nome_claro:e.target.value})}/>:"—"}</td>
    <td><small>{destino(c)}</small></td></tr>})}
  </tbody></table></div>

  <div className="row">
   <button className="primary" disabled={!!busy||(man&&!pend)} onClick={reconstruir}>{man?"Salvar correções e reconstruir":"Construir o cubo"}</button>
   {pend>0&&<button disabled={!!busy} onClick={()=>setAj({})}>Descartar correções</button>}
   {man&&man.status!=="aprovado"&&<button className="primary" disabled={!!busy||pend>0} title={pend?"Salve as correções antes de aprovar":""} onClick={aprovar}>Aprovar para produtos</button>}
   {man&&<button onClick={()=>onGo?.(man.status==="aprovado"?"Produtos":"Modelagem")}>{man.status==="aprovado"?"Ir para Produtos":"Ver na Modelagem"}</button>}
  </div>
  {pend>0&&man&&<p className="hint">Há correções não salvas: salve e reconstrua antes de aprovar.</p>}
 </div>;
}
