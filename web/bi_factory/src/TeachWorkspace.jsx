import React,{useCallback,useEffect,useMemo,useRef,useState} from "react";
import {sendDocument} from "./KnowledgeSourceSearch.jsx";
import CubeDiagram from "./CubeDiagram.jsx";
import AtualizarDados from "./AtualizarDados.jsx";
import ExcluirDialog from "./ExcluirDialog.jsx";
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
/* Rodada de perguntas ainda não incorporada ao catálogo (guardada ou aguardando o Claude). */
const emCurso=s=>{const r=(s?.rodadas||[]).at(-1);return r&&r.status!=="incorporada"?r:null};
const textoPergunta=r=>typeof r==="string"?r:r?.pergunta||r?.texto||r?.duvida||JSON.stringify(r);
const MAX_PLANILHA_MB=80;
const mb=n=>n<104858?Math.max(1,Math.round(n/1024))+" KB":(n/1048576).toLocaleString("pt-BR",{maximumFractionDigits:1})+" MB";
/* Planilha vai em binário (sem base64): aceita arquivos grandes, até 80 MB. */
async function enviarPlanilha(base,file,params){
 if(file.size>MAX_PLANILHA_MB*1048576)throw Error(`${file.name} tem ${mb(file.size)}; o limite é ${MAX_PLANILHA_MB} MB. Divida por período (um arquivo por ano) ou salve em CSV.`);
 const q=new URLSearchParams({filename:file.name,...Object.fromEntries(Object.entries(params).filter(([,v])=>v))});
 const r=await fetch(base+"/domains/intake-file?"+q,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/octet-stream"},body:file});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(d.error||`Não foi possível enviar ${file.name} (erro ${r.status}).`);
 return d;
}

/* Uma página só, de cima para baixo, com UM assunto. Etapa concluída recolhe no lugar dela;
 * a próxima aparece logo abaixo. subject: "novo" ou o id do ensino. */
export default function TeachWorkspace({project,subject,atualizar,onSubject,onExit,onProduct}){
 const pid=project?.id,base="/api/projects/"+encodeURIComponent(pid||"");
 const [info,setInfo]=useState(null),[reg,setReg]=useState({domains:[],sources:[]}),[docs,setDocs]=useState(null);
 const [s,setS]=useState(null),[view,setView]=useState("fontes"),[man,setMan]=useState(null);
 const [busy,setBusy]=useState(""),[msg,setMsg]=useState(""),[err,setErr]=useState(""),[excluir,setExcluir]=useState(null);
 const alvo=useRef(null);
 useEffect(()=>{if(!msg)return;const t=setTimeout(()=>setMsg(""),8000);return()=>clearTimeout(t)},[msg]);
 const refresh=useCallback(async()=>{
  if(!pid)return;
  const [i,r,l]=await Promise.all([call(base+"/ensino"),call(base+"/domains/list").catch(()=>({domains:[],sources:[]})),call(base+"/library").catch(()=>({documents:[]}))]);
  setInfo(i);setReg(r);setDocs((l.documents||[]).filter(d=>d.type==="document"&&!d.deleted_at));
 },[pid,base]);
 useEffect(()=>{refresh().catch(e=>setErr(e.message))},[refresh]);
 const run=async(label,fn)=>{setBusy(label);setErr("");setMsg("");try{await fn();return true}catch(e){setErr(e.message);return false}finally{setBusy("")}};
 // vai para uma etapa e rola até ela depois de desenhada
 const ir=k=>{alvo.current=k;setView(k)};
 useEffect(()=>{if(!alvo.current)return;const k=alvo.current;alvo.current=null;
  requestAnimationFrame(()=>document.getElementById("etapa-"+k)?.scrollIntoView({behavior:"smooth",block:"start"}))},[view,s?.id,man?.status]);
 useEffect(()=>{if(subject==="novo"||!subject||s?.id===subject)return;let vivo=true;
  run("Abrindo o assunto…",async()=>{const x=await call(base+"/ensino/"+subject);
   const m=x.cubo?.id?await call(base+"/cubes/"+x.cubo.id).catch(()=>null):null;
   if(!vivo)return;setS(x);setMan(m);if(atualizar&&m?.storage){setView("cubo");requestAnimationFrame(()=>document.getElementById("atualizar-dados")?.scrollIntoView({block:"center"}));return}
   ir(x.catalogo&&(x.catalogo.status!=="aprovado"||emCurso(x)?.status==="aguardando")?"catalogo":x.catalogo?"cubo":x.etapa||"traducao")});
  return()=>{vivo=false}},[subject,base]);// eslint-disable-line
 const save=(etapa,body,next)=>run("Salvando…",async()=>{const x=await call(base+"/ensino/"+s.id+"/"+etapa,{method:"POST",body});setS(x);ir(next)});
 const comecar=(ids,nome)=>run("Lendo as planilhas e preparando a tradução…",async()=>{
  const x=await call(base+"/ensino",{method:"POST",body:{analysis_ids:ids,nome}});setS(x);setMan(null);onSubject(x.id);ir("traducao");refresh().catch(()=>{})});
 const gerarCubo=async sid=>{setBusy("Gerando o cubo deste assunto… (tabelas grandes levam alguns minutos)");
  const m=await call(base+"/ensino/"+sid+"/cubo",{method:"POST",body:{}});setMan(m);setS(await call(base+"/ensino/"+sid));setMsg("Cubo gerado. Confira os campos e o desenho.")};
 if(!pid)return <div className="card">Selecione um projeto.</div>;
 const ordem=k=>ETAPAS.findIndex(([e])=>e===k);
 // correção numa etapa anterior não esconde o que já foi feito depois dela
 const chegou=!s?0:Math.max(ordem(s.etapa),ordem(view),s.catalogo?4:0,s.catalogo?.status==="aprovado"?5:0);
 const pronto={catalogo:s?.catalogo?.status==="aprovado"};
 const resumo=!s?{}:{
  fontes:`${s.origem.filter(o=>o.ativa!==false).map(o=>o.file).join(", ")} · ${fmt(s.linhas)} linhas`,
  traducao:`${fmt(s.colunas.length)} campos com nome claro`,
  limpeza:(n=>n?`${n} decisão(ões) de limpeza`:"dados mantidos como estão")(Object.keys(s.regras||{}).length),
  contexto:s.contexto?.narrativa||s.contexto?.grao||s.contexto?.origem||"sem narração",
  catalogo:s.catalogo?`${s.catalogo.assunto||""} · ${s.catalogo.status}`:"aguardando a resposta do Claude",
  cubo:man?`${man.name} · ${man.status}`:"ainda não gerado"};
 const corpo={
  fontes:()=><FontesDoAssunto {...{s,base,pid,run,busy,setBusy,setMsg,refresh}} onExcluir={id=>setExcluir({tipo:"planilha",id})}/>,
  traducao:()=><Traducao s={s} busy={busy} onSave={b=>save("traducao",b,"limpeza")}/>,
  limpeza:()=><Limpeza s={s} busy={busy} onSave={b=>save("limpeza",b,"contexto")}/>,
  contexto:()=>docs===null?<p>Carregando os documentos…</p>:<Contexto s={s} docs={docs} perguntas={info?.perguntas||[]} busy={busy} onSave={b=>save("contexto",b,"catalogo")}/>,
  catalogo:()=><Catalogo {...{s,base,busy,run,setS,setMsg}} onApproved={async x=>{setS(x);ir("cubo");await gerarCubo(x.id)}}/>,
  cubo:()=><Cubo {...{s,base,busy,run,setMsg,setS,man,setMan}} onAprovado={()=>ir("produto")}/>};
 return <div className="teach">
  <div className="teachTop"><button className="ghost small" onClick={onExit}>← Assuntos do projeto</button>
   <h2>{s?s.nome:subject==="novo"?"Novo assunto":"Abrindo…"}</h2>{s&&<button className="linkish perigo" disabled={!!busy} onClick={()=>setExcluir({tipo:"assunto",id:s.id})}>Excluir este assunto</button>}</div>
  {excluir&&<ExcluirDialog projectId={pid} alvo={excluir} onClose={()=>setExcluir(null)} onDone={()=>{setExcluir(null);if(s)onExit();else{refresh().catch(e=>setErr(e.message));setMsg("Planilha enviada para a lixeira.")}}}/>}
  {subject==="novo"&&!s&&<NovoAssunto {...{base,pid,info,reg,busy,run,refresh,setMsg,setBusy,project,comecar}} onExcluir={id=>setExcluir({tipo:"planilha",id})} onAbrir={onSubject}/>}
  {s&&man?.storage&&<AtualizarDados key={s.id} {...{base,s,man}} aberto={atualizar} onAtualizado={r=>{setS(r.sessao);setMan(r.cubo)}}/>}
  {s&&ETAPAS.slice(0,chegou+1).map(([k,l],i)=>{const aberta=view===k||(k==="cubo"&&view==="produto");return <section key={k} id={"etapa-"+k} className={"card teachStep"+(aberta?" on":"")}>
   <header><span className="num">{i<chegou||pronto[k]||(k==="cubo"&&man?.status==="aprovado")?"✓":i+1}</span><h3>{l}</h3>{!aberta&&<><small>{resumo[k]}</small><button className="ghost small" disabled={!!busy} onClick={()=>ir(k)}>{k==="cubo"?"Abrir":"Rever ou alterar"}</button></>}</header>
   {aberta&&corpo[k]()}
  </section>})}
  {s&&man?.status==="aprovado"&&<section id="etapa-produto" className="card teachStep on"><header><span className="num">7</span><h3>Produto</h3></header>
   <p>O cubo <b>{man.name}</b> está aprovado. Envie para produto para montar o painel, a página ou o PDF com ele.</p>
   <button className="primary" disabled={!!busy} onClick={()=>onProduct(man)}>Enviar para produto</button></section>}
  {(busy||err||msg)&&<div className={"teachStatus"+(err?" bad":"")} role={err?"alert":"status"}><span>{err||busy||msg}</span>{!busy&&<button className="fechar" aria-label="Fechar aviso" onClick={()=>{setErr("");setMsg("")}}>×</button>}</div>}
 </div>;
}

async function enviarDocumentos(base,pid,documentos){
 const lidos=[];
 for(const f of documentos){
  const d=await sendDocument(base,f,{project_id:pid,filename:f.name,title:f.name.replace(/\.[^.]+$/,""),document_kind:"outro"},()=>{});
  lidos.push(d.id||d.document?.id);
 }
 const ids=lidos.filter(Boolean);
 for(let i=0;i<ids.length;i+=6)await call(base+"/read-documents",{method:"POST",body:{project_id:pid,document_ids:ids.slice(i,i+6)}});
}

/* Assunto novo: só o nome e os arquivos dele. Nada dos assuntos anteriores aparece aqui. */
function NovoAssunto({base,pid,info,reg,busy,run,refresh,setMsg,setBusy,project,comecar,onAbrir,onExcluir}){
 const [files,setFiles]=useState([]),[tema,setTema]=useState(project?.theme||""),[assunto,setAssunto]=useState("");
 const [enviadas,setEnviadas]=useState([]);  // planilhas já recebidas: se algo falhar depois, não envia de novo
 const [antigas,setAntigas]=useState([]);
 const igual=(info?.sessoes||[]).find(x=>x.nome.trim().toLowerCase()===assunto.trim().toLowerCase());
 const planilhas=files.filter(f=>PLANILHA.test(f.name)),documentos=files.filter(f=>DOCUMENTO.test(f.name));
 const chave=f=>f.name+"|"+f.size+"|"+f.lastModified;
 const enviar=async()=>{
  let ids=[];
  const ok=await run("Enviando…",async()=>{
   if(!assunto.trim())throw Error("Dê um nome ao assunto (ex.: Pagamento).");
   if(planilhas.length&&!tema.trim())throw Error("Informe o tema.");
   const grande=planilhas.find(f=>f.size>MAX_PLANILHA_MB*1048576);
   if(grande)throw Error(`${grande.name} tem ${mb(grande.size)}; o limite é ${MAX_PLANILHA_MB} MB. Divida por período (um arquivo por ano) ou salve em CSV.`);
   let dominio=(reg.domains||[]).find(d=>(d.subject||d.name||"").toLowerCase()===assunto.trim().toLowerCase())?.id||enviadas[0]?.dominio||null;
   const feitas=[...enviadas];
   for(const [i,f] of planilhas.entries()){
    if(feitas.some(x=>x.chave===chave(f)))continue;
    setBusy(`Enviando e lendo ${f.name} (${mb(f.size)}) — planilha ${i+1} de ${planilhas.length}. Planilhas grandes levam de 1 a 2 minutos; não feche a página.`);
    const r=await enviarPlanilha(base,f,dominio?{mode:"existing",domain_id:dominio}:{mode:"new",theme:tema.trim(),subject:assunto.trim()});
    dominio=dominio||r.intake?.domain?.id;feitas.push({chave:chave(f),id:r.analysis_id,dominio});setEnviadas([...feitas]);
   }
   const docsNovos=documentos.filter(f=>!feitas.some(x=>x.chave===chave(f)));
   if(docsNovos.length){setBusy(`Enviando e lendo ${docsNovos.length} documento(s) de apoio…`);await enviarDocumentos(base,pid,docsNovos);
    feitas.push(...docsNovos.map(f=>({chave:chave(f),dominio})));setEnviadas([...feitas])}
   ids=[...planilhas.map(f=>feitas.find(x=>x.chave===chave(f))?.id).filter(Boolean),...antigas];
   await refresh();
  });
  if(ok)await comecar([...new Set(ids)],assunto.trim());
 };
 return <section className="card teachStep on" id="etapa-fontes"><header><span className="num">1</span><h3>Enviar os arquivos deste assunto</h3></header>
  <div className="row"><label>Nome do assunto<input value={assunto} onChange={e=>setAssunto(e.target.value)} placeholder="Ex.: Pagamento"/></label><label>Tema<input value={tema} onChange={e=>setTema(e.target.value)} placeholder="Ex.: Prestação de contas"/></label></div>
  {igual&&assunto.trim()&&<p className="legacyNote">Já existe um assunto com este nome. Para continuar nele, <button className="linkish" onClick={()=>onAbrir(igual.id)}>abra o assunto existente</button>. Se seguir aqui, será criado outro.</p>}
  <p className="hint">Mande junto as planilhas (Excel ou CSV, até {MAX_PLANILHA_MB} MB cada, com as mesmas colunas) e os documentos de apoio (PDF, Word).</p>
  <input type="file" multiple accept=".xlsx,.xlsm,.csv,.txt,.pdf,.docx,.json,.xml" aria-label="Planilhas e documentos" onChange={e=>setFiles(Array.from(e.target.files||[]))}/>
  {files.length>0&&<ul>{files.map(f=><li key={f.name}>{f.name} ({mb(f.size)}) — {PLANILHA.test(f.name)?(f.size>MAX_PLANILHA_MB*1048576?<b className="error">planilha acima de {MAX_PLANILHA_MB} MB: divida por período ou salve em CSV</b>:"planilha"):DOCUMENTO.test(f.name)?"documento de apoio":"formato não suportado"}{enviadas.some(x=>x.chave===chave(f))&&" · recebido"}</li>)}</ul>}
  {(reg.sources||[]).length>0&&<details className="teachMais"><summary>Usar uma planilha que já enviei a este projeto</summary>
   {reg.sources.map(x=><label key={x.analysis_id} className="check"><input type="checkbox" checked={antigas.includes(x.analysis_id)} onChange={e=>setAntigas(m=>e.target.checked?[...m,x.analysis_id]:m.filter(y=>y!==x.analysis_id))}/>{x.name}<button type="button" className="linkish perigo" aria-label={"Excluir a planilha "+x.name} onClick={()=>{setAntigas(m=>m.filter(y=>y!==x.analysis_id));onExcluir(x.analysis_id)}}>Excluir</button></label>)}</details>}
  <button className="primary" disabled={!!busy||!assunto.trim()||!(planilhas.length||antigas.length)} onClick={enviar}>Enviar e começar</button>
 </section>;
}

function FontesDoAssunto({s,base,pid,run,busy,setBusy,setMsg,refresh,onExcluir}){
 const [files,setFiles]=useState([]);
 return <><ul>{s.origem.filter(o=>o.ativa!==false).map(o=><li key={o.analysis_id}><b>{o.file}</b> · {fmt(o.rows)} linhas {!s.cargas&&<button className="linkish perigo" aria-label={"Excluir a planilha "+o.file} disabled={!!busy} onClick={()=>onExcluir(o.analysis_id)}>Excluir planilha</button>}</li>)}</ul>
  {s.cargas&&<p className="hint">Este assunto já recebeu dados novos. Para desfazer uma planilha, use o histórico em “Dados”, no alto da página; nenhuma é apagada.</p>}
  <label className="block">Acrescentar documentos de apoio (PDF, Word)<input key={files.length?"com":"vazio"} type="file" multiple accept=".pdf,.docx,.json,.xml" onChange={e=>setFiles(Array.from(e.target.files||[]))}/></label>
  <button disabled={!files.length||!!busy} onClick={()=>run("Enviando…",async()=>{setBusy(`Enviando e lendo ${files.length} documento(s)…`);await enviarDocumentos(base,pid,files);setFiles([]);await refresh();setMsg("Documentos recebidos. Marque-os em “Contar o contexto”.")})}>Enviar documentos</button></>;
}

function Traducao({s,busy,onSave}){
 const [nomes,setNomes]=useState(()=>Object.fromEntries(s.colunas.map(c=>[c.coluna,c.nome_claro])));
 const siglas=[...new Set(s.colunas.flatMap(c=>c.siglas))];
 const [gl,setGl]=useState({});
 return <div>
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
 return <div>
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
 return <div>
  <p className="hint">Conte, com suas palavras, o que é esta tabela — como numa ata de reunião. Quanto mais contexto, melhor o catálogo. As perguntas ajudam, mas são opcionais.</p>
  {perguntas.map(([k,p])=><label key={k} className="block">{p}<textarea rows={2} value={c[k]||""} onChange={e=>setC({...c,[k]:e.target.value})}/></label>)}
  <label className="block">Narração livre<textarea rows={8} value={c.narrativa||""} onChange={e=>setC({...c,narrativa:e.target.value})} placeholder="Ex.: Esta planilha sai do sistema de contabilidade da prefeitura. Cada linha é um empenho emitido por uma unidade gestora..."/></label>
  <details className="teachMais"><summary>Documentos de apoio que serão consultados: {(c.documentos||[]).length} (ver ou alterar)</summary>
   {!docs.length&&<p className="hint">Nenhum documento no projeto. Você pode enviar na etapa 1.</p>}
   {docs.map(d=><label key={d.id} className="check"><input type="checkbox" disabled={!d.read_at} checked={(c.documentos||[]).includes(d.id)} onChange={e=>setC({...c,documentos:e.target.checked?[...(c.documentos||[]),d.id]:(c.documentos||[]).filter(x=>x!==d.id)})}/>{d.title}{!d.read_at&&<small> (ainda não lido)</small>}</label>)}
  </details>
  <button className="primary" disabled={!!busy} onClick={()=>onSave(c)}>Salvar contexto e seguir</button>
 </div>;
}

/* Prompt pronto + caixa da resposta: usado na primeira vez e em cada nova rodada. */
function PacoteClaude({prompt,resp,setResp,busy,copiar,enviar,rodada}){
 return <>
  {prompt&&<div className="teachPrompt">
   <div className="row"><b>Prompt pronto{rodada?` (rodada ${rodada})`:""}</b><small>{fmt(prompt.caracteres)} caracteres · {prompt.colunas} campos · {prompt.trechos} trecho(s) de documentos</small><button onClick={copiar}>Copiar prompt</button></div>
   <textarea aria-label="Prompt para o Claude" readOnly rows={12} value={prompt.prompt} onFocus={e=>e.target.select()}/>
   <ol className="hint"><li>Copie o prompt e cole numa conversa nova no Claude.</li><li>Quando ele responder, copie a resposta inteira.</li><li>Cole abaixo e clique em Validar.</li></ol>
  </div>}
  <label className="block">Resposta do Claude{rodada?` (rodada ${rodada})`:""}<textarea aria-label="Resposta do Claude" rows={10} value={resp} onChange={e=>setResp(e.target.value)} placeholder="Cole aqui a resposta (o JSON)"/></label>
  <button className="primary" disabled={!resp.trim()||!!busy} onClick={enviar}>Validar resposta</button>
 </>;
}

/* Perguntas do Claude, uma caixa para cada, e o texto livre. O que é digitado fica salvo ao sair da caixa. */
function Perguntas({perguntas,r,muda,onBlur,aprovado}){
 return <div className="teachPerguntas">
  <h4>{perguntas.length?"Perguntas do Claude":"O Claude não tem mais perguntas"}</h4>
  <p className="hint">{perguntas.length?"Responda as que souber e deixe em branco as que quiser ignorar. As respostas geram um novo pacote, e o Claude completa o catálogo.":"Você já pode gerar o cubo. Se ainda quiser acrescentar algo, escreva abaixo e gere uma nova rodada."}{aprovado?" O cubo atual continua valendo até você aprovar o catálogo atualizado.":""}</p>
  {perguntas.map((q,i)=><label key={q} className="block"><span><b>{i+1}.</b> {q}</span><textarea rows={2} maxLength={4000} value={r.respostas[q]||""} placeholder="Sua resposta (opcional)" onBlur={onBlur} onChange={e=>muda({...r,respostas:{...r.respostas,[q]:e.target.value}})}/></label>)}
  <label className="block"><span><b>Complementar</b> (texto livre)</span><textarea rows={5} maxLength={20000} value={r.complemento} placeholder="Algo que as perguntas não cobriram, uma correção ou uma regra do negócio" onBlur={onBlur} onChange={e=>muda({...r,complemento:e.target.value})}/></label>
 </div>;
}

function Catalogo({s,base,busy,run,setS,setMsg,onApproved}){
 const [prompt,setPrompt]=useState(null),[resp,setResp]=useState(""),[aj,setAj]=useState({});
 const cat=s.catalogo,topo=useRef(null),url=base+"/ensino/"+s.id;
 const perguntas=(cat?.perguntas||[]).map(textoPergunta);
 const doRascunho=x=>{const e=emCurso(x);return{respostas:Object.fromEntries((e?.respostas||[]).map(y=>[y.pergunta,y.resposta])),complemento:e?.complemento||""}};
 const [r,setR]=useState(()=>doRascunho(s)),[mudou,setMudou]=useState(false);
 const aguardando=emCurso(s)?.status==="aguardando",rodada=(s.rodadas||[]).length+1;
 const passadas=(s.rodadas||[]).filter(x=>x.status==="incorporada");
 const temResposta=!!r.complemento.trim()||perguntas.some(q=>(r.respostas[q]||"").trim());
 const corpoRespostas=()=>({respostas:perguntas.map(q=>({pergunta:q,resposta:r.respostas[q]||""})),complemento:r.complemento});
 const mudaR=x=>{setR(x);setMudou(true)};
 const rascunho=()=>{if(mudou)call(url+"/respostas",{method:"POST",body:corpoRespostas()}).then(x=>setS(a=>a?.id===x.id?{...a,rodadas:x.rodadas}:a)).catch(()=>{})};
 // voltou à página com uma rodada aberta: o pacote já respondido reaparece
 useEffect(()=>{if(cat&&aguardando&&!prompt)call(url+"/prompt").then(setPrompt).catch(()=>{})},[]);// eslint-disable-line
 const complementar=()=>run("Montando o novo pacote para o Claude…",async()=>{
  const x=await call(url+"/complementar",{method:"POST",body:{...corpoRespostas(),campos:Object.values(aj)}});
  setS(x.sessao);setAj({});setPrompt(x.prompt);setMudou(false);setResp("");setMsg("Novo pacote pronto. Copie, cole no Claude e traga a resposta.")});
 const gerar=()=>run("Montando o pacote para o Claude…",async()=>setPrompt(await call(base+"/ensino/"+s.id+"/prompt")));
 const copiar=async()=>{try{await navigator.clipboard.writeText(prompt.prompt);setMsg("Prompt copiado. Cole no Claude.")}catch{setMsg("Não consegui copiar automaticamente: selecione o texto e copie (Ctrl+C).")}};
 const enviar=()=>run("Validando a resposta…",async()=>{const x=await call(base+"/ensino/"+s.id+"/resposta",{method:"POST",body:{texto:resp,origem:"manual"}});setS(x);setAj({});setResp("");setPrompt(null);setR(doRascunho(x));setMudou(false);
  setMsg(x.catalogo.perguntas.length?`Catálogo atualizado. O Claude trouxe ${x.catalogo.perguntas.length} pergunta(s).`:"Catálogo atualizado, sem novas perguntas. Você já pode gerar o cubo.");
  requestAnimationFrame(()=>topo.current?.scrollIntoView({behavior:"smooth",block:"start"}))});
 const campo=c=>({...c,...(aj[c.coluna]||{})});
 const muda=(col,p)=>setAj(a=>({...a,[col]:{...(a[col]||{}),coluna:col,...p}}));
 const aprovar=()=>run("Aprovando o catálogo…",async()=>onApproved(await call(base+"/ensino/"+s.id+"/aprovar",{method:"POST",body:{confirm:true,campos:Object.values(aj),...corpoRespostas()}})));
 return <div ref={topo} className="teachCat">
  {!cat&&<>
   <p className="hint">Enquanto a API do Claude não está ligada, você faz esse papel: gere o pacote, cole no Claude (claude.ai ou Claude no Google Cloud), e traga a resposta de volta. Vão apenas nomes, estatísticas e poucos exemplos mascarados — nunca a planilha.</p>
   <button className="primary" disabled={!!busy} onClick={gerar}>{prompt?"Gerar de novo":"Gerar pacote para o Claude"}</button>
   <PacoteClaude {...{prompt,resp,setResp,busy,copiar,enviar}}/>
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
   {passadas.length>0&&<details className="teachMais"><summary>O que você já respondeu ({passadas.length} rodada(s))</summary>
    {passadas.map(p=><div key={p.n}><b>Rodada {p.n}</b><ul>{p.respostas.filter(x=>x.resposta).map(x=><li key={x.pergunta}>{x.pergunta}<br/><b>{x.resposta}</b></li>)}{p.complemento&&<li>Complemento<br/><b>{p.complemento}</b></li>}</ul></div>)}</details>}
   <Perguntas {...{perguntas,r}} muda={mudaR} onBlur={rascunho} aprovado={cat.status==="aprovado"}/>
   <div className="row"><button className={temResposta&&(!aguardando||mudou)?"primary":""} disabled={!!busy||!temResposta} onClick={complementar}>{aguardando?"Gerar o pacote de novo":"Gerar novo pacote com as respostas"}</button>
    {cat.status!=="aprovado"&&<button className={temResposta?"":"primary"} disabled={!!busy} onClick={aprovar}>{temResposta?"Gerar o cubo sem nova rodada":"Aprovar catálogo e gerar o cubo"}</button>}
    {cat.status!=="aprovado"&&<button className="linkish" disabled={!!busy} onClick={()=>setS({...s,catalogo:null})}>Colar outra resposta</button>}</div>
   {aguardando&&mudou&&<p className="hint">Você mudou as respostas depois de gerar o pacote. Gere de novo antes de copiar.</p>}
   {aguardando&&!mudou&&<PacoteClaude {...{prompt,resp,setResp,busy,copiar,enviar,rodada}}/>}
   {cat.status==="aprovado"&&<p role="status">Catálogo aprovado {cat.aprovado_em?new Date(cat.aprovado_em).toLocaleString("pt-BR"):""}. Para mudar um campo, corrija na etapa Cubo. <button className="linkish" disabled={!!busy} onClick={()=>setS({...s,catalogo:null})}>Refazer com outra resposta do Claude</button></p>}
  </>}
 </div>;
}

function Cubo({s,base,busy,run,setMsg,setS,man,setMan,onAprovado}){
 const [tot,setTot]=useState(null),[aj,setAj]=useState({});
 const cbase=base+"/cubes",cat=s.catalogo||{campos:[]};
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
   setAj({});setMsg(pend?"Correções salvas e cubo reconstruído. Confira o desenho e aprove quando estiver certo.":"Cubo construído. Confira o desenho; se algo estiver errado, corrija os campos.")})};
 const aprovar=()=>run("Aprovando o cubo…",async()=>{const m=await call(cbase+"/"+man.id+"/approve",{method:"POST",body:{confirm:true,by:""}});onAprovado();setMan(m);setMsg("Cubo aprovado. Falta enviar para produto.")});
 const desc=x=>x?<>{x.nome}<br/><small>coluna {x.coluna}</small></>:"—";
 return <div>
  <p className="hint">{man?<>Cubo <b>{man.name}</b> · {fmt(man.source?.rows)} linhas · situação: <b>{man.status}</b>{s.cubo?.reconstrucoes?` · corrigido ${s.cubo.reconstrucoes} vez(es)`:""}</>
   :"O cubo ainda não foi construído. Este é o desenho que sai do catálogo aprovado; corrija o que estiver errado e gere o cubo."}</p>
  {man?.source?.cleaning?.length>0&&<p className="hint">Limpeza aplicada: {man.source.cleaning.join("; ")}.</p>}
  <h4>Campos deste cubo</h4>
  <p className="hint">Mude o que cada campo é e a que dimensão pertence. O desenho logo abaixo muda na hora; nada é gravado até você clicar em “Salvar correções e refazer o cubo”. Pode corrigir quantas vezes quiser: o mesmo cubo é reconstruído e o que você corrigir fica ensinado para as próximas planilhas.{man?.status==="aprovado"?" Se o cubo já estava aprovado, depois da correção ele volta para revisão e precisa ser aprovado de novo.":""}</p>
  <datalist id="teachDims">{nomesDim.map(n=><option key={n} value={n}/>)}</datalist>
  <div style={{overflowX:"auto"}}><table className="cubeMap"><thead><tr><th>Campo</th><th>O que é</th><th>Dimensão / nome</th><th>Fica no cubo como</th></tr></thead><tbody>
   {campos.map(c=>{const dim=["codigo","descricao","documento"].includes(c.tipo);return <tr key={c.coluna} className={aj[c.coluna]?"changed":""}>
    <td><b>{c.coluna}</b><br/><small>{c.nome_claro}</small></td>
    <td><select aria-label={"O que é "+c.coluna} value={c.tipo} onChange={e=>muda(c.coluna,{tipo:e.target.value})}>{TIPOS.map(([k,l])=><option key={k} value={k}>{l}</option>)}</select></td>
    <td>{dim?<input list="teachDims" aria-label={"Dimensão de "+c.coluna} value={c.dimensao||""} placeholder="Nome da dimensão" onChange={e=>muda(c.coluna,{dimensao:e.target.value})}/>
     :["valor","data"].includes(c.tipo)?<input aria-label={"Nome de "+c.coluna} value={c.nome_claro||""} onChange={e=>muda(c.coluna,{nome_claro:e.target.value})}/>:"—"}</td>
    <td><small>{destino(c)}</small></td></tr>})}
  </tbody></table></div>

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

  {tot&&!pend&&<div className="kpiRow">{man.measures.slice(0,4).map(m=><div key={m.key} className="kpi"><small>{m.label}</small><b>{brl(tot[m.key])}</b></div>)}</div>}

  <div className="row">
   <button className="primary" disabled={!!busy||(man&&!pend)} onClick={reconstruir}>{man?"Salvar correções e refazer o cubo":"Gerar o cubo"}</button>
   {pend>0&&<button disabled={!!busy} onClick={()=>setAj({})}>Descartar correções</button>}
   {man&&man.status!=="aprovado"&&<button className="primary" disabled={!!busy||pend>0} title={pend?"Salve as correções antes de aprovar":""} onClick={aprovar}>Aprovar o cubo</button>}
  </div>
  {pend>0&&man&&<p className="hint">Há correções não salvas: salve e reconstrua antes de aprovar.</p>}
 </div>;
}
