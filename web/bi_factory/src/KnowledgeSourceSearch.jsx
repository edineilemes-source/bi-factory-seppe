import React,{useRef,useState} from "react";
import KnowledgeLibraryOverview from "./KnowledgeLibraryOverview.jsx";

const MAX_BYTES=100*1024*1024;
const fileKey=f=>[f.name,f.size,f.lastModified].join("\u0000");
const ACCEPT=".pdf,.docx,.txt,.csv,.json,.xml,.xlsx,.png,.jpg,.jpeg,.webp";
const TYPES=[["outro","Outro documento"],["legislacao","Legislação"],["norma","Norma / regulamento"],["manual","Manual"],["regra","Regra de negócio"],["relatorio","Relatório"],["planilha","Planilha de referência"],["der","Modelo entidade-relacionamento"],["fluxograma","Fluxograma"],["mapa_processo","Mapa de processo"],["arquitetura","Arquitetura de sistemas"],["organograma","Organograma / hierarquia"],["infraestrutura","Infraestrutura / data center"]];
async function api(url,body){
 const response=await fetch(url,{method:"POST",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const data=await response.json().catch(()=>({}));
 if(!response.ok)throw Error(data.error||"Erro HTTP "+response.status);
 return data;
}
export default function KnowledgeSourceSearch({project,revision=0,onDocumentsChanged,onGoLibrary,onGoCompiler}){
 const id=project?.id,base="/api/projects/"+encodeURIComponent(id||"");
 const picker=useRef(null);
 const [localRevision,setLocalRevision]=useState(0);
 const [files,setFiles]=useState([]),[kind,setKind]=useState("outro"),[reference,setReference]=useState(""),[source,setSource]=useState("");
 const [busy,setBusy]=useState(false),[results,setResults]=useState([]),[notice,setNotice]=useState(""),[mode,setMode]=useState("quick");
 const choose=e=>{const incoming=Array.from(e.target.files||[]);setFiles(old=>{const all=new Map(old.map(f=>[fileKey(f),f]));incoming.forEach(f=>{if(!all.has(fileKey(f)))all.set(fileKey(f),f)});return Array.from(all.values())});setNotice("");e.target.value=""};
 async function upload(){
  if(busy||!files.length||files.length>10)return;
  setBusy(true);setNotice("");
  const failed=[],rows=[];let indexed=0;
  const report=()=>setResults(old=>[...old.filter(r=>!rows.some(x=>x.key===r.key)),...rows]);
  try{
   for(const file of files){
    let item;
    try{
     if(!ACCEPT.split(",").some(x=>file.name.toLowerCase().endsWith(x)))throw Error("Formato não suportado.");
     if(!file.size||file.size>MAX_BYTES)throw Error("Arquivo vazio ou maior que 100 MB.");
     const response=await fetch(base+"/documents",{method:"POST",cache:"no-store",headers:{"Content-Type":"application/octet-stream","X-Document-Metadata":encodeURIComponent(JSON.stringify({project_id:id,filename:file.name,title:file.name,document_kind:kind,reference,source}))},body:file});
     item=await response.json().catch(()=>({}));
     if(!response.ok)throw Error(item.error||"Erro HTTP "+response.status);
     if(!item.id)throw Error("Resposta de envio inválida.");
     setLocalRevision(n=>n+1);
    }catch(e){failed.push(file);rows.push({key:fileKey(file),name:file.name,ok:false,message:"Não enviado: "+e.message});report();continue}
    let message="Arquivo recebido.";
    if(mode!=="store"){
     try{
      const data=await api(base+"/read-documents",{project_id:id,document_ids:[item.id]});
      const stats=data.read?.[0]?.stats;
      if(stats?.pages_with_text>0){indexed++;message="Texto indexado: "+stats.pages_with_text+" página(s)/segmento(s)"+(stats.truncated?" — leitura parcial.":".")}
      else message="Recebido, mas sem texto extraível. Revise o documento ou OCR.";
     }catch(e){message="Recebido; leitura pendente: "+e.message}
    }
    rows.push({key:fileKey(file),name:file.name,ok:true,message});report();setLocalRevision(n=>n+1);
   }
   setFiles(failed);
   if(rows.some(r=>r.ok))onDocumentsChanged?.();
   let msg=rows.filter(r=>r.ok).length+" de "+rows.length+" arquivo(s) recebido(s).";
   if(indexed&&["quick","focused"].includes(mode)){
    try{
     await api(base+"/compiler/start",{project_id:id,mode,limit:mode==="quick"?0:5});
     msg+=" Aquisição de conhecimento iniciada. Confira o progresso na aba Aquisição.";
    }catch(e){msg+=" Textos preservados. Aquisição: "+e.message}
   }
   setNotice(msg);
  }finally{setBusy(false)}
 }
 return <section className="knowledgeIntake" aria-label="Entrada de conhecimento">
  <section className="knowledgePanel knowledgeUploadForm">
  <div className="eyebrow">REPOSITÓRIO LOCAL · CONHECIMENTO</div>
  <h2 style={{margin:0}}>Adicionar documentos próprios</h2>
  <p>Envie legislação, manuais, regras, relatórios, planilhas de referência e imagens do projeto. Os originais ficam no acervo local. Nenhuma pesquisa externa é necessária.</p>
  <input ref={picker} type="file" multiple accept={ACCEPT} onChange={choose} disabled={busy} style={{position:"absolute",width:1,height:1,opacity:0}} tabIndex={-1} aria-label="Arquivos do computador"/>
  <button type="button" disabled={busy} onClick={()=>picker.current?.click()} style={{padding:20,border:"2px dashed #92b6c7",borderRadius:10}}>Selecionar arquivos do computador</button>
  <p className="hint">PDF, DOCX, TXT, CSV, JSON, XML, XLSX e imagens PNG/JPEG/WEBP. Até 10 arquivos por lote, 100 MB por arquivo (limites de leitura e validação variam por formato). Planilhas extensas devem entrar pela área Entrada de dados.</p>
  {files.length>0&&<div className="knowledgeQueue"><h3>Arquivos selecionados ({files.length})</h3>{files.map(f=><div key={fileKey(f)} className="knowledgeQueueRow"><span>{f.name}<small>{(f.size/1024/1024).toFixed(2)} MB</small></span><button type="button" className="knowledgeQuietButton" disabled={busy} aria-label={"Retirar "+f.name+" da fila"} onClick={()=>setFiles(old=>old.filter(x=>fileKey(x)!==fileKey(f)))}>Retirar</button></div>)}</div>}
  <label>Tipo de conhecimento <select disabled={busy} value={kind} onChange={e=>setKind(e.target.value)}>{TYPES.map(([v,n])=><option key={v} value={v}>{n}</option>)}</select></label>
  <label>Assunto ou referência (opcional)<input disabled={busy} value={reference} onChange={e=>setReference(e.target.value)} placeholder="Ex.: RREO, RGF, regras do projeto"/></label>
  <label>Origem ou órgão (opcional)<input disabled={busy} value={source} onChange={e=>setSource(e.target.value)}/></label>
  <label>Após o envio <select value={mode} disabled={busy} onChange={e=>setMode(e.target.value)}>
    <option value="quick">Ler, indexar e mapear conceitos rapidamente</option>
    <option value="focused">Ler, indexar e interpretar com IA local (lote de 5 trechos)</option>
    <option value="index">Somente ler e indexar</option>
    <option value="store">Somente guardar os originais</option>
  </select></label>
  <p className="hint">OCR local transcreve imagens quando disponível; a interpretação de diagramas ocorre na Biblioteca. Conceitos e relações exigem revisão. A IA local pode demorar.</p>
  <button type="button" disabled={busy||!files.length||files.length>10} onClick={upload}>{busy?"Processando arquivos…":"Adicionar documentos ao conhecimento"}</button>
  {files.length>10&&<p role="alert">Selecione até 10 arquivos por vez.</p>}
  {results.length>0&&<details open><summary>Resultado dos envios</summary><div role="status">{results.map((r,i)=><p key={i} style={{color:r.ok?"inherit":"#a32a2a"}}><strong>{r.name}</strong> — {r.message}</p>)}</div></details>}
  {notice&&<p role="status">{notice}</p>}
  <div className="actions"><button type="button" disabled={busy} onClick={onGoLibrary}>Abrir biblioteca</button><button type="button" disabled={busy} onClick={onGoCompiler}>Aquisição de conhecimento</button></div>
  </section>
  <KnowledgeLibraryOverview project={project} revision={revision+localRevision} onUpdated={onDocumentsChanged} compact blocked={busy}/>
 </section>;
}
