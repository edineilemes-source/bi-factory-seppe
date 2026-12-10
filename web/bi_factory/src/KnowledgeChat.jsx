// BI_INTELLIGENCE_APPLICATION_V1
import IntelligenceLocal from "./IntelligenceLocal";
import React,{useEffect,useRef,useState} from "react";

const SUGGESTIONS=[
 "O que é CAPAG e como ela é calculada?",
 "Qual é a diferença entre despesa empenhada, liquidada e paga?",
 "Que condições são exigidas para a garantia da União?",
 "O que os documentos explicam sobre liquidação da despesa?"
];
const kind={
 ai_local:"Resposta elaborada pela IA local",
 approved_concept:"Definição aprovada no projeto",
 excerpt:"Trechos dos PDFs — IA não produziu síntese",
 not_found:"Sem evidência suficiente",
 not_indexed:"Documentos ainda não indexados"
};
const apiCall=async(url,options)=>{
 const resp=await fetch(url,{cache:"no-store",...options});
 const contentType=resp.headers.get("content-type")||"";
 const data=contentType.includes("application/json")
  ?await resp.json().catch(()=>({})):null;
 if(!resp.ok){
  const hint=data?.error||data?.message||
   (resp.status===502||resp.status===504
    ?"O servidor intermediário encerrou a conexão antes da resposta."
    :"Verifique se a API do conhecimento está disponível.");
  throw Error("HTTP "+resp.status+": "+hint);
 }
 if(!data)throw Error("Resposta não JSON da API (HTTP "+resp.status+").");
 return data;
};
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function Sources({items=[],base}){
 if(!items.length)return null;
 return <details className="knowledgeChatSources">
  <summary>Ver fontes e páginas ({items.length})</summary>
  <div className="knowledgeSourceRows">
   {items.map((item,i)=><article key={item.document_id+"-"+item.page+"-"+i}>
    <div className="knowledgeSourceTitle">
     <strong>{item.title}</strong><span>Página {item.page}</span>
    </div>
    <p>{item.excerpt}</p>
    <div className="knowledgeSourceActions">
     <a target="_blank" rel="noopener noreferrer"
      href={base+"/documents/"+encodeURIComponent(item.document_id)+"/view"}>
      Abrir PDF na fonte citada
     </a>
     {item.source_url&&<a target="_blank" rel="noopener noreferrer" href={item.source_url}>
      Consultar órgão emissor</a>}
    </div>
   </article>)}
  </div>
 </details>;
}
function KnowledgeChat({projectId,revision=0,onGoToLibrary}){
 const base="/api/projects/"+encodeURIComponent(projectId||"");
 const [memory,setMemory]=useState(null);
 const [memoryError,setMemoryError]=useState("");
 const [messages,setMessages]=useState([]);
 const [text,setText]=useState("");
 const [busy,setBusy]=useState(false);
 const [progress,setProgress]=useState("");
 const [requestError,setRequestError]=useState("");
 // BI_KNOWLEDGE_FOLLOWUP_V1: editor junto à última resposta.
 const historyRef=useRef(null);
 const inputRef=useRef(null);
 const answerCache=useRef(new Map());
 useEffect(()=>{
  setMessages([]);setText("");setRequestError("");answerCache.current.clear();
 },[projectId,revision]);
 useEffect(()=>{
  if(!projectId)return;
  let active=true;
  apiCall(base+"/knowledge-memory").then(x=>{if(active){setMemory(x);setMemoryError("")}})
   .catch(e=>{if(active)setMemoryError(e.message)});
  return()=>{active=false};
 },[base,projectId,revision]);
 useEffect(()=>{if(historyRef.current)historyRef.current.scrollTop=historyRef.current.scrollHeight},[messages,busy]);
 useEffect(()=>{
  if(!busy&&messages.length&&messages[messages.length-1].role!=="user")
   inputRef.current?.focus({preventScroll:true});
 },[busy,messages]);
 async function ask(value){
  const question=String(value||"").trim();
  if(busy||!projectId||question.length<3)return;
  const key=question.toLocaleLowerCase("pt-BR").replace(/\s+/g," ");
  const cached=answerCache.current.get(key);
  if(cached){
   setMessages(old=>[...old,{role:"user",text:question},
    {role:"assistant",result:cached,elapsedMs:0,fromCache:true}]);
   setText("");setRequestError("");
   return;
  }
  const startedAt=Date.now();
  setMessages(old=>[...old,{role:"user",text:question}]);
  setText("");setRequestError("");setBusy(true);
  setProgress("Localizando páginas nos PDFs…");
  try{
   const ticket=await apiCall(base+"/ask-knowledge-jobs",{
    method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({project_id:projectId,question})
   });
   if(!/^[0-9a-f]{32}$/.test(ticket.job_id||""))
    throw Error("A API não retornou um identificador válido da consulta.");
   let result=null;
   for(let attempt=0;attempt<180;attempt++){
    await sleep(2000);
    const update=await apiCall(base+"/ask-knowledge-jobs/"+ticket.job_id);
    if(update.status==="completed"){result=update.result;break}
    if(update.status==="failed"||update.status==="expired")
     throw Error(update.message||"A consulta não foi concluída.");
    if(update.status!=="processing"&&update.status!=="queued")
     throw Error("Status inesperado da consulta: "+String(update.status));
    setProgress("Consultando a IA local e organizando as fontes…");
   }
   if(!result)throw Error("A consulta excedeu o tempo de acompanhamento. Tente novamente.");
   answerCache.current.set(key,result);
   if(answerCache.current.size>20)
    answerCache.current.delete(answerCache.current.keys().next().value);
   setMessages(old=>[...old,{role:"assistant",result,elapsedMs:Date.now()-startedAt}]);
  }catch(e){
   setMessages(old=>[...old,{role:"failure",text:e.message}]);
   setRequestError(e.message);
  }finally{setBusy(false);setProgress("")}
 }
 const latest=[...messages].reverse().find(x=>x.role==="assistant");
 const aiMode=latest?.result?.answer_type==="ai_local";
 return <section className="knowledgeChatPanel" aria-label="Conversar com o conhecimento">
  <div className="knowledgeChatHead">
   <div>
    <p className="knowledgeKicker">CONSULTA AO CONHECIMENTO DO PROJETO</p>
    <h2>Faça perguntas sobre os PDFs</h2>
    <p>Escreva como se estivesse conversando com um especialista. As respostas ficam
     limitadas aos documentos deste projeto e mostram as páginas consultadas.</p>
   </div>
   {messages.length>0&&<button type="button" className="knowledgeQuietButton"
    onClick={()=>{setMessages([]);setRequestError("")}}>Nova conversa</button>}
  </div>
  <div className="knowledgeMemoryStatus" role="status">
   <span className="knowledgeStatusMark" aria-hidden="true"/>
   {memoryError?<>Não foi possível consultar a memória: {memoryError}</>:
    memory?<><strong>{memory.indexed_documents} PDFs indexados</strong>
     <span>· {memory.indexed_pages} páginas pesquisáveis</span>
     {!!memory.pending_documents&&<span>· {memory.pending_documents} aguardando leitura</span>}</>:
     "Consultando biblioteca do projeto…"}
   {onGoToLibrary&&<button type="button" className="knowledgeTextButton"
    onClick={onGoToLibrary}>Gerenciar PDFs</button>}
  </div>
  <div className="knowledgeChatHistory" ref={historyRef} aria-live="polite" aria-relevant="additions text">
   {!messages.length&&<div className="knowledgeChatEmpty">
    <div className="knowledgeChatMark" aria-hidden="true">✦</div>
    <h3>O que você quer saber?</h3>
    <p>Por exemplo, pergunte sobre CAPAG, empenho ou regras presentes nos PDFs.</p>
    <div className="knowledgeChatSuggestions">
     {SUGGESTIONS.map(s=><button key={s} type="button"
      disabled={busy||!memory?.indexed_documents} onClick={()=>ask(s)}>{s}</button>)}
    </div>
   </div>}
   {messages.map((msg,index)=>msg.role==="user"?
    <div className="knowledgeChatMessage knowledgeChatUser" key={index}>
     <span className="knowledgeChatWho">Você</span>
     <p>{msg.text}</p>
    </div>:msg.role==="failure"?
    <div className="knowledgeChatMessage knowledgeChatFailed" key={index} role="alert">
     Não foi possível consultar: {msg.text}
    </div>:
    <div className="knowledgeChatMessage knowledgeChatAssistant" key={index}>
     <span className="knowledgeChatWho">Conhecimento do projeto</span>
     <p className="knowledgeChatAnswerType">{kind[msg.result?.answer_type]||"Resultado documental"}</p>
     {msg.result?.suggestion&&<p>{msg.result.suggestion}</p>}
     {msg.result?.answer?<p className="knowledgeChatAnswer">{msg.result.answer}</p>:
      <p>{msg.result?.message||"Não foi possível encontrar uma resposta nos arquivos."}</p>}
     <Sources items={msg.result?.evidence} base={base}/>
     {msg.elapsedMs!=null&&<p className="knowledgeChatDuration">
      {msg.fromCache?"Resposta já consultada nesta conversa (sem nova geração).":
       "Tempo de processamento: "+(msg.elapsedMs/1000).toFixed(1)+" s"}
     </p>}
     {msg.result?.answer_type==="excerpt"&&<p className="knowledgeAIWarning">
      Isto é um trecho literal localizado pelo sistema, não uma resposta interpretada.
      A IA pode estar ausente, indisponível ou não ter concluído a interpretação desta pergunta.</p>}
     {msg.result?.answer_type==="ai_local"&&<p className="knowledgeAIWarning">
      Resposta gerada por IA, ainda sujeita à conferência das fontes e da vigência normativa.</p>}
     {msg.result?.review_required&&msg.result?.answer_type!=="excerpt"&&
      msg.result?.answer_type!=="ai_local"&&<p className="knowledgeAIWarning">
       Verifique a fonte antes de aplicar conceitos e regras de cálculo.</p>}
    </div>)}
   {busy&&<div className="knowledgeChatMessage knowledgeChatAssistant" role="status">
    {progress||"Consultando conhecimento…"}
   </div>}

  </div>

  <form className="knowledgeChatComposer" onSubmit={e=>{e.preventDefault();ask(text)}}>
   <label htmlFor="knowledge-chat-input">Sua pergunta aos documentos</label>
   <div className="knowledgeChatInputRow">
    <textarea ref={inputRef} id="knowledge-chat-input" rows={2} value={text} maxLength={240}
     disabled={busy||!memory?.indexed_documents}
     onChange={e=>setText(e.target.value)}
     onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();ask(text)}}}
     placeholder="Pergunte algo sobre o conteúdo dos PDFs indexados…" />
    <button type="submit" disabled={busy||text.trim().length<3||!memory?.indexed_documents}>
     {busy?"Consultando…":"Perguntar"}
    </button>
   </div>
   <p className="knowledgeChatFootnote">
    {aiMode?"IA local conectada para a última resposta. ":"O sistema consultará primeiro os textos dos PDFs. "}
    Sem modelo de IA local conectado, exibirá passagens documentais com fonte e página,
    sem inventar uma síntese. O histórico desta conversa não é salvo.
   </p>
  </form>
 </section>;
}


// BI_QUICK_CHAT_COMPAT_V3
import * as BIQuickReact from "react";
const BIQuickDocumentaryComponent=(()=>{
 const React=BIQuickReact;
 const {useEffect,useRef,useState}=BIQuickReact;


const SUGGESTIONS=[
 "O que é CAPAG e como ela é calculada?",
 "Qual é a diferença entre despesa empenhada, liquidada e paga?",
 "Que condições são exigidas para a garantia da União?",
 "O que os documentos explicam sobre liquidação da despesa?"
];
const kind={
 ai_local:"Resposta elaborada pela IA local",
 approved_concept:"Definição aprovada no projeto",
 excerpt:"Trechos dos PDFs — IA não produziu síntese",
 not_found:"Sem evidência suficiente",
 not_indexed:"Documentos ainda não indexados"
};
const apiCall=async(url,options)=>{
 const resp=await fetch(url,{cache:"no-store",...options});
 const contentType=resp.headers.get("content-type")||"";
 const data=contentType.includes("application/json")
  ?await resp.json().catch(()=>({})):null;
 if(!resp.ok){
  const hint=data?.error||data?.message||
   (resp.status===502||resp.status===504
    ?"O servidor intermediário encerrou a conexão antes da resposta."
    :"Verifique se a API do conhecimento está disponível.");
  throw Error("HTTP "+resp.status+": "+hint);
 }
 if(!data)throw Error("Resposta não JSON da API (HTTP "+resp.status+").");
 return data;
};
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function Sources({items=[],base}){
 if(!items.length)return null;
 return <details className="knowledgeChatSources">
  <summary>Ver fontes e páginas ({items.length})</summary>
  <div className="knowledgeSourceRows">
   {items.map((item,i)=><article key={item.document_id+"-"+item.page+"-"+i}>
    <div className="knowledgeSourceTitle">
     <strong>{item.title}</strong><span>Página {item.page}</span>
    </div>
    <p>{item.excerpt}</p>
    <div className="knowledgeSourceActions">
     <a target="_blank" rel="noopener noreferrer"
      href={base+"/documents/"+encodeURIComponent(item.document_id)+"/view"}>
      Abrir PDF na fonte citada
     </a>
     {item.source_url&&<a target="_blank" rel="noopener noreferrer" href={item.source_url}>
      Consultar órgão emissor</a>}
    </div>
   </article>)}
  </div>
 </details>;
}
function QuickChat({projectId,revision=0,onGoToLibrary}){
 const base="/api/projects/"+encodeURIComponent(projectId||"");
 const [memory,setMemory]=useState(null);
 const [memoryError,setMemoryError]=useState("");
 const [messages,setMessages]=useState([]);
 const [text,setText]=useState("");
 const mode="documentary";
 const requestGeneration=useRef(0);
 const [busy,setBusy]=useState(false);
 const [progress,setProgress]=useState("");
 const [requestError,setRequestError]=useState("");
 // BI_KNOWLEDGE_FOLLOWUP_V1: editor junto à última resposta.
 const historyRef=useRef(null);
 const inputRef=useRef(null);
 const answerCache=useRef(new Map());
 useEffect(()=>{
  requestGeneration.current++;
  setMessages([]);setText("");setRequestError("");setBusy(false);setProgress("");answerCache.current.clear();
 },[projectId,revision]);
 useEffect(()=>{
  if(!projectId)return;
  let active=true;
  apiCall(base+"/knowledge-memory").then(x=>{if(active){setMemory(x);setMemoryError("")}})
   .catch(e=>{if(active)setMemoryError(e.message)});
  return()=>{active=false};
 },[base,projectId,revision]);
 useEffect(()=>{if(historyRef.current)historyRef.current.scrollTop=historyRef.current.scrollHeight},[messages,busy]);
 useEffect(()=>{
  if(!busy&&messages.length&&messages[messages.length-1].role!=="user")
   inputRef.current?.focus({preventScroll:true});
 },[busy,messages]);
 async function ask(value){
  const question=String(value||"").trim();
  if(busy||!projectId||question.length<3)return;
  const generation=++requestGeneration.current;
  const key=mode+":"+question.toLocaleLowerCase("pt-BR").replace(/\s+/g," ");
  const cached=answerCache.current.get(key);
  if(cached){
   setMessages(old=>[...old,{role:"user",text:question},
    {role:"assistant",result:cached,elapsedMs:0,fromCache:true}]);
   setText("");setRequestError("");
   return;
  }
  const startedAt=Date.now();
  setMessages(old=>[...old,{role:"user",text:question}]);
  setText("");setRequestError("");setBusy(true);
  setProgress("Localizando páginas nos PDFs…");
  try{
   let result=null;
   if(mode==="documentary"){
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),15000);
    try{
     result=await apiCall(base+"/ask-knowledge",{method:"POST",headers:{"Content-Type":"application/json"},
      signal:controller.signal,body:JSON.stringify({project_id:projectId,question,mode:"documentary"})});
    }finally{clearTimeout(timeout)}
    if(result?.mode!=="documentary"||result?.ai_enabled)throw Error("API sem suporte à consulta rápida; confirme a instalação da versão compatível.");
   }else{
   const ticket=await apiCall(base+"/ask-knowledge-jobs",{
    method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({project_id:projectId,question})
   });
   if(!/^[0-9a-f]{32}$/.test(ticket.job_id||""))
    throw Error("A API não retornou um identificador válido da consulta.");
   for(let attempt=0;attempt<180;attempt++){
    await sleep(2000);
    if(generation!==requestGeneration.current)return;
    const update=await apiCall(base+"/ask-knowledge-jobs/"+ticket.job_id);
    if(update.status==="completed"){result=update.result;break}
    if(update.status==="failed"||update.status==="expired")
     throw Error(update.message||"A consulta não foi concluída.");
    if(update.status!=="processing"&&update.status!=="queued")
     throw Error("Status inesperado da consulta: "+String(update.status));
    setProgress("Consultando a IA local e organizando as fontes…");
   }
   if(!result)throw Error("A consulta excedeu o tempo de acompanhamento. Tente novamente.");
   }
   if(generation!==requestGeneration.current)return;
   if(result?.answer_type==="ai_local"||result?.answer_type==="approved_concept"){
    answerCache.current.set(key,result);
    if(answerCache.current.size>20)
     answerCache.current.delete(answerCache.current.keys().next().value);
   }
   setMessages(old=>[...old,{role:"assistant",result,elapsedMs:Date.now()-startedAt}]);
  }catch(e){
   if(generation!==requestGeneration.current)return;
   const message=e.name==="AbortError"?"Consulta rápida excedeu 15 segundos no navegador.":e.message;
   setMessages(old=>[...old,{role:"failure",text:message}]);
   setRequestError(message);
  }finally{if(generation===requestGeneration.current){setBusy(false);setProgress("")}}
 }
 const latest=[...messages].reverse().find(x=>x.role==="assistant");
 const aiMode=latest?.result?.answer_type==="ai_local";
 return <section className="knowledgeChatPanel" aria-label="Conversar com o conhecimento">
  <div className="knowledgeChatHead">
   <div>
    <p className="knowledgeKicker">CONSULTA AO CONHECIMENTO DO PROJETO</p>
    <h2>Faça perguntas sobre os PDFs</h2>
    <p>Escreva como se estivesse conversando com um especialista. As respostas ficam
     limitadas aos documentos deste projeto e mostram as páginas consultadas.</p>
   </div>
   {messages.length>0&&<button type="button" className="knowledgeQuietButton"
    disabled={busy} onClick={()=>{setMessages([]);setRequestError("");answerCache.current.clear()}}>Nova conversa</button>}
  </div>
  <div className="knowledgeMemoryStatus" role="status">
   <span className="knowledgeStatusMark" aria-hidden="true"/>
   {memoryError?<>Não foi possível consultar a memória: {memoryError}</>:
    memory?<><strong>{memory.indexed_documents} PDFs indexados</strong>
     <span>· {memory.indexed_pages} páginas pesquisáveis</span>
     {!!memory.pending_documents&&<span>· {memory.pending_documents} aguardando leitura</span>}</>:
     "Consultando biblioteca do projeto…"}
   {onGoToLibrary&&<button type="button" className="knowledgeTextButton"
    onClick={onGoToLibrary}>Gerenciar PDFs</button>}
  </div>
  <div className="knowledgeChatHistory" ref={historyRef} aria-live="polite" aria-relevant="additions text">
   {!messages.length&&<div className="knowledgeChatEmpty">
    <div className="knowledgeChatMark" aria-hidden="true">✦</div>
    <h3>O que você quer saber?</h3>
    <p>Por exemplo, pergunte sobre CAPAG, empenho ou regras presentes nos PDFs.</p>
    <div className="knowledgeChatSuggestions">
     {SUGGESTIONS.map(s=><button key={s} type="button"
      disabled={busy||!memory?.indexed_documents} onClick={()=>ask(s)}>{s}</button>)}
    </div>
   </div>}
   {messages.map((msg,index)=>msg.role==="user"?
    <div className="knowledgeChatMessage knowledgeChatUser" key={index}>
     <span className="knowledgeChatWho">Você</span>
     <p>{msg.text}</p>
    </div>:msg.role==="failure"?
    <div className="knowledgeChatMessage knowledgeChatFailed" key={index} role="alert">
     Não foi possível consultar: {msg.text}
    </div>:
    <div className="knowledgeChatMessage knowledgeChatAssistant" key={index}>
     <span className="knowledgeChatWho">Conhecimento do projeto</span>
     <p className="knowledgeChatAnswerType">{kind[msg.result?.answer_type]||"Resultado documental"}</p>
     {msg.result?.suggestion&&<p>{msg.result.suggestion}</p>}
     {msg.result?.answer?<p className="knowledgeChatAnswer">{msg.result.answer}</p>:
      <p>{msg.result?.message||"Não foi possível encontrar uma resposta nos arquivos."}</p>}
     <Sources items={msg.result?.evidence} base={base}/>
     {msg.elapsedMs!=null&&<p className="knowledgeChatDuration">
      {msg.fromCache?"Resposta já consultada nesta conversa (sem nova geração).":
       "Tempo de processamento: "+(msg.elapsedMs/1000).toFixed(1)+" s"}
     </p>}
     {msg.result?.answer_type==="excerpt"&&<p className="knowledgeAIWarning">
      Isto é um trecho literal localizado pelo sistema, não uma resposta interpretada.
      {msg.result?.mode==="documentary"?"Consulta rápida sem IA.":"A IA pode estar ausente, indisponível ou não ter concluído a interpretação."}</p>}
     {msg.result?.answer_type==="ai_local"&&<p className="knowledgeAIWarning">
      Resposta gerada por IA, ainda sujeita à conferência das fontes e da vigência normativa.</p>}
     {msg.result?.review_required&&msg.result?.answer_type!=="excerpt"&&
      msg.result?.answer_type!=="ai_local"&&<p className="knowledgeAIWarning">
       Verifique a fonte antes de aplicar conceitos e regras de cálculo.</p>}
    </div>)}
   {busy&&<div className="knowledgeChatMessage knowledgeChatAssistant" role="status">
    {progress||"Consultando conhecimento…"}
   </div>}

  </div>

  <form className="knowledgeChatComposer" onSubmit={e=>{e.preventDefault();ask(text)}}>
   <label htmlFor="knowledge-chat-input">Sua pergunta aos documentos</label>
   <div className="knowledgeChatInputRow">
    <textarea ref={inputRef} id="knowledge-chat-input" rows={2} value={text} maxLength={240}
     disabled={busy||!memory?.indexed_documents}
     onChange={e=>setText(e.target.value)}
     onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();ask(text)}}}
     placeholder="Pergunte algo sobre o conteúdo dos PDFs indexados…" />
    <button type="submit" disabled={busy||text.trim().length<3||!memory?.indexed_documents}>
     {busy?"Consultando…":"Perguntar"}
    </button>
   </div>
   <p className="knowledgeChatFootnote">
    {mode==="documentary"?"Consulta rápida: busca nos PDFs sem chamar a IA. ":aiMode?"IA local conectada para a última resposta. ":"O sistema consultará primeiro os textos dos PDFs. "}
    Sem modelo de IA local conectado, exibirá passagens documentais com fonte e página,
    sem inventar uma síntese. O histórico desta conversa não é salvo.
   </p>
  </form>
 </section>;
}

 return QuickChat;
})();
export default function BIQuickChatCompat(props){
 const [mode,setMode]=BIQuickReact.useState("intelligence");
 return <>
  <div className="knowledgeChatHead" style={{padding:"8px 12px",display:"flex",gap:12,alignItems:"center",flexWrap:"wrap"}}>
   <label htmlFor="bi-quick-mode">Modo de consulta</label>
   <select id="bi-quick-mode" value={mode} onChange={e=>setMode(e.target.value)}>
    <option value="intelligence">Nova inteligência local — Qwen3 4B</option>
    <option value="documentary">Consulta rápida — sem IA</option>
    <option value="interpret">Interpretação pela IA local — experimental</option>
   </select>
   <small>Ao trocar o modo, inicia-se uma nova conversa.</small>
  </div>
  {mode==="intelligence"?<IntelligenceLocal key={props.projectId} {...props}/>:mode==="documentary"?<BIQuickDocumentaryComponent {...props}/>:<KnowledgeChat {...props}/>}
 </>;
}
