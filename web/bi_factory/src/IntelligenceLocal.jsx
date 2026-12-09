import React,{useEffect,useRef,useState} from "react";
const labels={entity:"Entidade",attribute:"Atributo",event:"Evento",concept:"Conceito",fact:"Fato candidato",dimension:"Dimensão candidata",measure:"Medida",indicator:"Indicador",rule:"Regra"};
const pause=ms=>new Promise(r=>setTimeout(r,ms));
export default function IntelligenceLocal({projectId,revision=0}){
 const base="/api/projects/"+encodeURIComponent(projectId||"")+"/intelligence-local";
 const session="principal";
 const [question,setQuestion]=useState("");
 const [teaching,setTeaching]=useState("");
 const [messages,setMessages]=useState([]);
 const [sources,setSources]=useState([]);
 const [graph,setGraph]=useState(null);
 const [engine,setEngine]=useState("v6");
 const [model,setModel]=useState(null);
 const [busy,setBusy]=useState("");
 const [error,setError]=useState("");
 const [notice,setNotice]=useState("");
 const gen=useRef(0);
 async function call(url,body,signal){
  const res=await fetch(url,{cache:"no-store",signal,...(body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{})});
  const data=await res.json();
  if(!res.ok)throw Error(data.error||"HTTP "+res.status);
  return data;
 }
 useEffect(()=>{
  const n=++gen.current,controller=new AbortController();
  setMessages([]);setSources([]);setGraph(null);setError("");setNotice("");setModel(null);setBusy("");setQuestion("");setTeaching("");
  if(projectId){
   call(base,null,controller.signal).then(r=>{if(gen.current===n)setModel(r.model)}).catch(e=>{if(gen.current===n)setError(e.message)});
   call(base,{project_id:projectId,action:"history",session},controller.signal).then(r=>{if(gen.current===n)setMessages((r.turns||[]).map(x=>({role:x.role,text:x.body})))}).catch(()=>{});
  }
  return()=>{controller.abort();gen.current++};
 },[base,revision]);
 async function run(action,fields){
  if(busy||!projectId)return;
  const n=gen.current;
  setBusy(action);setError("");setNotice("");
  try{
   let result=await call(base,{project_id:projectId,action,session,...fields});
   if(result.job_id){
    const id=result.job_id;
    for(let i=0;i<160;i++){
     await pause(2000);
     if(n!==gen.current)return;
     const update=await call(base+"/"+id);
     if(update.status==="failed")throw Error(update.message||"Falha na IA");
     if(update.status==="completed"){result=update.result;break}
    }
    if(result.job_id)throw Error("A consulta excedeu o tempo de acompanhamento.");
   }
   if(n!==gen.current)return;
   if(action==="ask"){
    setMessages(m=>[...m,{role:"user",text:fields.question},{role:"assistant",text:result.answer,result}]);
    setQuestion("");
   }else if(action==="sources"){setSources(result.sources||[])}
   else if(action==="graph"){setGraph(result)}
   else if(action==="teach"){setTeaching("");setNotice("Ensinamento salvo na memória deste projeto. Não é uma norma aprovada.")}
  }catch(e){if(n===gen.current)setError(e.message)}
  finally{if(n===gen.current)setBusy("")}
 }
 const evidence=e=><details><summary>{e.title} · {e.kind==="user_teaching"?"Ensinamento":e.locator}</summary><p>{e.quote}</p><small>Revisão: {e.revision}</small></details>;
 return <section className="knowledgeChatPanel">
  <div className="knowledgeChatHead"><div><h2>Inteligência local — Qwen3 4B</h2><p>Motor de respostas com memória persistente e fontes do projeto. Propostas semânticas experimentais; não há aprovação automática.</p><small>{model?model.name+" · Ollama "+model.version+" · "+model.digest.slice(0,12):"Verificando modelo local…"}</small></div></div>
  {error&&<p role="alert" className="knowledgeAIWarning">{error}</p>}
  {notice&&<p role="status">{notice}</p>}
  <div className="knowledgeChatHistory" aria-live="polite">
   {messages.map((m,i)=><article className={"knowledgeChatMessage "+(m.role==="user"?"knowledgeChatUser":"knowledgeChatAssistant")} key={i}>
    <strong>{m.role==="user"?"Você":"Inteligência local"}</strong><p style={{whiteSpace:"pre-wrap"}}>{m.text}</p>
    {m.result&&<><small>{m.result.basis==="local_model_candidate"?"Interpretado pela IA — revisão necessária":"Sem inferência: evidência insuficiente"} · {m.result.elapsed_seconds}s</small>{(m.result.citations||[]).map((e,j)=><React.Fragment key={j}>{evidence(e)}</React.Fragment>)}</>}
   </article>)}
  </div>
  <form className="knowledgeChatComposer" onSubmit={e=>{e.preventDefault();run("ask",{question:question.trim()})}}>
   <label>Converse com a inteligência</label>
   <textarea rows={3} value={question} maxLength={1800} disabled={!!busy} onChange={e=>setQuestion(e.target.value)} placeholder="O que é CAPAG e quais são seus indicadores?"/>
   <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
    <button disabled={!!busy||!question.trim()||!model} type="submit">Perguntar à IA</button>
    <button disabled={!!busy||!question.trim()} type="button" onClick={()=>run("sources",{question:question.trim()})}>Localizar fontes para modelagem</button>
   </div>
  </form>
  {busy&&<p role="status">Processando {busy==="graph"?"entidades e relações":busy==="ask"?"resposta no Qwen3 4B":"consulta"}…</p>}
  <details open={sources.length>0||undefined}><summary>Extrair conhecimento e relações</summary>
   <label>Motor de extração <select value={engine} disabled={!!busy} onChange={e=>setEngine(e.target.value)}><option value="v6">V6 — referência mais rápida</option><option value="v7">V7 — relações agrupadas</option></select></label>
   <p>Digite um assunto e selecione “Localizar fontes para modelagem”. Escolha um trecho para análise.</p>
   {sources.map(s=><article key={s.id} style={{padding:10,borderBottom:"1px solid #8884"}}><strong>{s.title}</strong><small> · {s.locator}</small><p>{s.text}</p><button disabled={!!busy||!model} onClick={()=>run("graph",{source_id:s.id,engine})}>Extrair entidades e relações</button></article>)}
   {graph&&<div><h3>Proposta {graph.engine} · {graph.elapsed_seconds}s</h3><p>Rascunho não homologado. Confirme tipos, vínculos e granularidade.</p>
    <h4>Elementos</h4>{(graph.elements||[]).map((x,i)=><div key={i}><strong>{x.name}</strong> — {labels[x.kind]||x.kind}{x.owner_id?" · proprietário "+(graph.elements.find(y=>y.id===x.owner_id)?.name||x.owner_id):""}{evidence(x.evidence)}</div>)}
    <h4>Relacionamentos</h4>{[...(graph.relations||[]),...(graph.nonasserted||[])].map((x,i)=><div key={i}>{x.source} — {x.predicate} — {x.target} ({x.modality}){evidence(x.evidence)}</div>)}
    <small>ID da proposta salva: {graph.graph_id}</small>
   </div>}
  </details>
  <details><summary>Ensinar conhecimento ao projeto</summary><textarea rows={3} maxLength={2000} value={teaching} disabled={!!busy} onChange={e=>setTeaching(e.target.value)} placeholder="Informe um conceito ou regra do negócio, identificada como ensinamento do usuário."/><button disabled={!!busy||!teaching.trim()} onClick={()=>run("teach",{text:teaching.trim()})}>Salvar ensinamento</button></details>
 </section>
}
