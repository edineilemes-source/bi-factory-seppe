import React,{useEffect,useState} from "react";

/* Uma pesquisa, fontes opcionais, seleção direta dos documentos e biblioteca.
 * Nunca promete cobertura universal nem mistura notícias com atos normativos.
 */
const SOURCES=[
 ["tesouro","Tesouro Nacional e Siconfi"],
 ["federal","DOU, Planalto e legislação federal"],
 ["lexml","LexML / Senado"],
 ["ms","TCE-MS e legislação estadual"],
 ["campo_grande","Campo Grande / DIOGRANDE"]
];
const CATEGORIES=[
 ["legislacao","Leis, portarias e decretos"],
 ["normas","Resoluções e outras normas"],
 ["manuais","Manuais e orientações"],
 ["sites_oficiais","Outras páginas oficiais"],
 ["metodos","Referências técnicas"]
];
function latestUniqueResearch(items){
 const seen=new Set();
 return (items||[]).filter(x=>x.type==="research_result").reverse()
  .filter(x=>{
   const key=String(x.topic||"").trim().toLocaleLowerCase("pt-BR");
   if(!key||seen.has(key))return false;
   seen.add(key);return true;
  }).slice(0,5);
}
const TOPICS=["CAPAG","Capacidade de pagamento","Receita","Despesa","Prestação de contas","RREO","RGF","DCA","PCASP","Empenho","Liquidação","Balanço"];
async function api(url,body){
 const response=await fetch(url,{method:body?"POST":"GET",cache:"no-store",
  headers:body?{"Content-Type":"application/json"}:undefined,
  body:body?JSON.stringify(body):undefined});
 const data=await response.json().catch(()=>({}));
 if(!response.ok)throw Error(data.error||"Erro HTTP "+response.status);
 return data;
}
function DocumentRow({entry,selected,busy,onChange}){
 return <label style={{display:"grid",gridTemplateColumns:"auto minmax(0,1fr)",gap:12,
  border:"1px solid #dce5ef",padding:12,borderRadius:8,alignItems:"start"}}>
  <input type="checkbox" checked={selected} disabled={busy} onChange={e=>onChange(e.target.checked)}
   aria-label={"Marcar "+entry.title}/>
  <div style={{minWidth:0}}>
   <a href={entry.url} target="_blank" rel="noopener noreferrer" style={{fontWeight:700}}>
    {entry.title}</a>
   <div className="hint">{entry.source} · {entry.downloadable?"PDF disponível":"Referência / página oficial"}
    {entry.validity_note?" · "+entry.validity_note:""}</div>
  </div>
 </label>;
}
export default function KnowledgeSourceSearch({project,onDocumentsChanged}){
 const id=project?.id,base="/api/projects/"+encodeURIComponent(id||"");
 const [topic,setTopic]=useState(project?.theme||"");
 const [scope,setScope]=useState(project?.scope||"Brasil");
 const [groups,setGroups]=useState(SOURCES.map(s=>s[0]));
 const [categories,setCategories]=useState(CATEGORIES.map(c=>c[0]));
 const [autoDownload,setAutoDownload]=useState(false);
 const [result,setResult]=useState(null);
 const [selected,setSelected]=useState([]);
 const [previous,setPrevious]=useState([]);
 const [libraryVersion,setLibraryVersion]=useState(0);
 useEffect(()=>{if(libraryVersion>0)onDocumentsChanged?.()},[libraryVersion,onDocumentsChanged]);
 const [lastDownload,setLastDownload]=useState(null);
 const [uploadFiles,setUploadFiles]=useState([]);
 const [uploadInputVersion,setUploadInputVersion]=useState(0);
 const [indexUploads,setIndexUploads]=useState(true);
 const [uploadResults,setUploadResults]=useState([]);
 const [uploadTitle,setUploadTitle]=useState("");
 const [uploadSource,setUploadSource]=useState("");
 const [uploadReference,setUploadReference]=useState("");
 const [uploadDescription,setUploadDescription]=useState("");
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 useEffect(()=>{
  setTopic(project?.theme||"");setScope(project?.scope||"Brasil");
  setResult(null);setSelected([]);setLastDownload(null);
  setUploadFiles([]);setUploadResults([]);setUploadTitle("");setUploadSource("");setUploadReference("");setUploadDescription("");setUploadInputVersion(v=>v+1);
 },[id]);
 useEffect(()=>{
  if(!id)return;
  let active=true;
  api(base+"/knowledge").then(data=>{
   if(active)setPrevious(latestUniqueResearch(data.items));
  }).catch(()=>{});
  return()=>{active=false};
 },[id,base]);
 const run=async callback=>{
  setBusy(true);setError("");setNotice("");
  try{
   await callback();
   const summary=await api(base+"/knowledge");
   setPrevious(latestUniqueResearch(summary.items));
  }catch(e){setError(e.message)}
  finally{setBusy(false)}
 };
 const invalidate=message=>{
  setResult(null);setSelected([]);setLastDownload(null);
  setNotice(message||"Critérios modificados. Clique em Pesquisar documentos para obter novos resultados.");
 };
 const toggle=(value,active,update)=>{
  update(old=>active?[...new Set([...old,value])]:old.filter(x=>x!==value));
  invalidate();
 };
 const choose=(sourceId,checked)=>{
  setSelected(old=>checked?(old.length>=10?old:[...old,sourceId]):old.filter(x=>x!==sourceId));
 };
 const doSearch=()=>run(async()=>{
  const data=await api(base+"/discover",{
   project_id:id,topic:topic.trim(),scope,categories,sources:groups
  });
  setResult(data);setSelected([]);setLastDownload(null);
  if(autoDownload){
   const saved=await api(base+"/auto-download",{
    project_id:id,discovery_id:data.id,max_files:5,restore_deleted:true
   });
   setLastDownload(saved);setLibraryVersion(v=>v+1);
   setNotice("Nova pesquisa concluída: "+data.sources.length+" referências. "+
    saved.downloaded+" PDF(s) baixado(s) e "+(saved.restored||0)+
    " restaurado(s) por sua solicitação. Confira os PDFs na biblioteca.");
  }else{
   setNotice("Nova pesquisa concluída: "+data.sources.length+
    " referências. Marque os PDFs e clique em Baixar e incorporar selecionados.");
  }
 });
 const uploadOwn=()=>run(async()=>{
  if(!uploadFiles.length)throw Error("Selecione pelo menos um documento.");
  if(uploadFiles.length>10)throw Error("Selecione até 10 arquivos por vez.");
  const results=[],failed=[];
  setUploadResults([]);
  for(const file of uploadFiles){
   let item;
   try{
    if(!/\.(pdf|docx|txt)$/i.test(file.name))throw Error("Formato não suportado.");
    if(!file.size||file.size>12*1024*1024)throw Error("Arquivo vazio ou maior que 12 MB.");
    const bytes=new Uint8Array(await file.arrayBuffer());
    let raw="";
    for(let i=0;i<bytes.length;i+=8192)
     raw+=String.fromCharCode(...bytes.subarray(i,i+8192));
    item=await api(base+"/documents",{
     project_id:id,filename:file.name,base64:btoa(raw),
     title:uploadFiles.length===1?(uploadTitle.trim()||file.name):file.name,
     source:uploadSource,reference:uploadReference,description:uploadDescription
    });
   }catch(e){
    failed.push(file);
    results.push({name:file.name,ok:false,message:"Não enviado: "+e.message});
    setUploadResults([...results]);
    continue;
   }
   let message="Recebido. PDF aguardando indexação.";
   if(!/\.pdf$/i.test(file.name)){
    message="Recebido para guarda. A indexação de conhecimento atual aceita somente PDF.";
   }else if(indexUploads){
    try{
     const read=await api(base+"/read-documents",{project_id:id,document_ids:[item.id]});
     const entry=read.read?.[0];
     message=entry?.stats?.pages_with_text>0
      ?"PDF indexado: "+entry.stats.pages_with_text+" página(s) com texto"+(entry.stats.truncated?" (leitura parcial).":".")
      :"PDF recebido, sem texto selecionável. Requer OCR.";
    }catch(e){
     message="PDF recebido; indexação pendente: "+e.message;
    }
   }
   results.push({name:file.name,ok:true,message});
   setUploadResults([...results]);
  }
  setUploadFiles(failed);setUploadInputVersion(v=>v+1);
  if(!failed.length){setUploadTitle("");setUploadSource("");setUploadReference("");setUploadDescription("");}
  if(results.some(r=>r.ok))setLibraryVersion(v=>v+1);
  setNotice(results.filter(r=>r.ok).length+" de "+results.length+" arquivo(s) recebido(s). Confira a situação de cada documento abaixo.");
 });
 const addSelected=()=>run(async()=>{
  const saved=await api(base+"/approve",{
   project_id:id,discovery_id:result.id,source_ids:selected
  });
  setLibraryVersion(v=>v+1);setSelected([]);
  const restored=saved.imported.filter(x=>x.status==="restaurado da lixeira").length;
  setNotice(saved.imported.length+" documento(s)/referência(s) no acervo ("+restored+
   " recuperado(s) da lixeira). Os PDFs estão na aba Biblioteca de PDFs."+
   (saved.failed.length?" Falhas: "+saved.failed.map(x=>x.title+": "+x.error).join("; "):""));
 });
 if(!id)return null;
 const foundPdfs=(result?.sources||[]).filter(item=>item.downloadable);
 const foundLinks=(result?.sources||[]).filter(item=>!item.downloadable);
 const selectedPdfCount=selected.filter(sourceId=>foundPdfs.some(doc=>doc.id===sourceId)).length;
 const selectedReferenceCount=selected.length-selectedPdfCount;
 const renderItems=items=>items.map(item=><DocumentRow key={item.id} entry={item}
  busy={busy} selected={selected.includes(item.id)}
  onChange={checked=>choose(item.id,checked)}/>);
 return <section className="card" style={{padding:20,marginBottom:16,display:"grid",gap:14}}>
  <div className="eyebrow">PESQUISA EM PORTAIS OFICIAIS</div>
  <h2 style={{margin:0}}>Localizar documentos e normas</h2>
  <p className="hint" style={{margin:0}}>Digite um tema, número de norma ou assunto.
   A pesquisa prioriza leis, portarias e resoluções. Depois, selecione os documentos que deseja incorporar à biblioteca.</p>
  {error&&<p role="alert" style={{color:"#a32a2a"}}>{error}</p>}
  {notice&&<p role="status">{notice}</p>}
  <section aria-label="Adicionar documentos próprios" style={{border:"1px solid #b8d6e2",borderRadius:10,padding:16,display:"grid",gap:10}}>
   <h3 style={{margin:0}}>Adicionar documentos próprios</h3>
   <p className="hint" style={{margin:0}}>Envie arquivos de conhecimento que você já possui, como manuais e normas do RREO, RGF ou CAPAG. Não é necessário pesquisar na internet.</p>
   <label>Selecionar documentos (até 10 por vez, 12 MB por arquivo)
    <input key={uploadInputVersion} type="file" multiple accept=".pdf,.docx,.txt" disabled={busy}
     onChange={e=>{
      const files=Array.from(e.target.files||[]);
      setUploadFiles(files);setUploadTitle(files.length===1?files[0].name:"");setUploadResults([]);
     }}/>
   </label>
   {uploadFiles.length>0&&<ul style={{margin:0,paddingLeft:20}}>{uploadFiles.map((file,i)=><li key={i}>{file.name}</li>)}</ul>}
   <label style={{display:"flex",alignItems:"center",gap:8}}>
    <input type="checkbox" checked={indexUploads} disabled={busy} onChange={e=>setIndexUploads(e.target.checked)}/>
    Indexar o texto dos PDFs enviados para consultar e criar conceitos
   </label>
   <p className="hint" style={{margin:0}}>PDFs com texto são pesquisáveis após indexação. DOCX e TXT podem ser recebidos para guarda; a leitura de conhecimento desta versão é de PDFs. PDFs digitalizados exigem OCR.</p>
   <details>
    <summary>Informações complementares (opcionais)</summary>
    <div className="catalogForm" style={{display:"grid",gap:9,padding:12}}>
     {uploadFiles.length===1&&<label>Título<input value={uploadTitle} disabled={busy} onChange={e=>setUploadTitle(e.target.value)}/></label>}
     <label>Órgão emissor<input value={uploadSource} disabled={busy} onChange={e=>setUploadSource(e.target.value)}/></label>
     <label>Referência ou assunto (ex.: RREO, RGF)<input value={uploadReference} disabled={busy} onChange={e=>setUploadReference(e.target.value)}/></label>
     <label>Descrição<textarea value={uploadDescription} disabled={busy} onChange={e=>setUploadDescription(e.target.value)}/></label>
    </div>
   </details>
   <div className="actions">
    <button type="button" disabled={busy||!uploadFiles.length||uploadFiles.length>10} onClick={uploadOwn}>
     {busy?"Processando…":"Adicionar documentos ao conhecimento"}
    </button>
   </div>
   {uploadFiles.length>10&&<p role="alert">Selecione no máximo 10 arquivos.</p>}
   {uploadResults.length>0&&<div role="status">{uploadResults.map((r,i)=><p key={i} style={{margin:"4px 0",color:r.ok?"inherit":"#a32a2a"}}><strong>{r.name}</strong> — {r.message}</p>)}</div>}
  </section>
  <h3 style={{margin:"8px 0 0"}}>Pesquisar em fontes oficiais</h3>
  <div className="catalogForm" style={{display:"grid",gap:12}}>
   <label>Tema ou número da norma
    <input value={topic} list="conhecimento-temas" onChange={e=>{
     setTopic(e.target.value);invalidate("Tema modificado. Pesquise novamente para atualizar os documentos.");
    }}
     onKeyDown={e=>{if(e.key==="Enter"&&!busy&&topic.trim().length>=3&&groups.length)doSearch()}}
     placeholder="Ex.: CAPAG, Portaria 1.583/2023, Lei 4.320, RREO"/>
   </label>
   <datalist id="conhecimento-temas">
    {TOPICS.map(value=><option key={value} value={value}/>)}
   </datalist>
   <div style={{display:"grid",gap:6}}>
    <strong>Onde pesquisar?</strong>
    <div className="hint">Todas as bases estão marcadas. Desmarque as que não quiser consultar.</div>
    <div style={{display:"flex",flexWrap:"wrap",gap:"6px 14px"}}>
     {SOURCES.map(([key,name])=><label key={key} style={{display:"flex",alignItems:"center",gap:6}}>
      <input type="checkbox" checked={groups.includes(key)} disabled={busy}
       onChange={e=>toggle(key,e.target.checked,setGroups)}/>{name}
     </label>)}
    </div>
   </div>
   <details>
    <summary>Mais filtros (opcional)</summary>
    <div style={{display:"grid",gap:12,padding:12}}>
     <label>Abrangência<input value={scope} onChange={e=>{
      setScope(e.target.value);invalidate();
     }}
      placeholder="Brasil, MS, Campo Grande"/></label>
     <strong>Tipos de documento</strong>
     <div style={{display:"flex",flexWrap:"wrap",gap:10}}>
      {CATEGORIES.map(([key,name])=><label key={key}
       style={{display:"flex",alignItems:"center",gap:6}}>
       <input type="checkbox" checked={categories.includes(key)} disabled={busy}
        onChange={e=>toggle(key,e.target.checked,setCategories)}/>{name}
      </label>)}
     </div>
     <label style={{display:"flex",alignItems:"center",gap:8}}>
      <input type="checkbox" checked={autoDownload} disabled={busy}
       onChange={e=>setAutoDownload(e.target.checked)}/>
      Baixar automaticamente até 5 PDFs encontrados (opcional)
     </label>
    </div>
   </details>
   <div className="actions">
    <button disabled={busy||topic.trim().length<3||groups.length===0||categories.length===0}
     onClick={doSearch}>{busy?"Pesquisando…":result?"Refazer pesquisa":"Pesquisar documentos"}</button>
   </div>
  </div>

  {result&&<>
   <div style={{display:"flex",justifyContent:"space-between",gap:10,flexWrap:"wrap"}}>
    <h3 style={{margin:0}}>Pesquisa concluída — {foundPdfs.length} PDF(s) e {foundLinks.length} outra(s) referência(s)</h3>
    <span className="hint">{selected.length} de 10 marcados</span>
   </div>
   <p className="hint" style={{margin:0}}>Abaixo estão os PDFs encontrados nos portais oficiais.
    Marque os documentos desejados e clique em <strong>Baixar e incorporar selecionados</strong>.
    Quando armazenados, eles aparecem na aba Biblioteca de PDFs.</p>
   {foundPdfs.length>0&&<div className="actions">
    <button type="button" disabled={busy} onClick={()=>setSelected(foundPdfs.slice(0,10).map(x=>x.id))}>
     Marcar os PDFs encontrados (até 10)
    </button>
   </div>}
   {!!result.warnings?.length&&<details>
    <summary>Fontes indisponíveis ou com restrições ({result.warnings.length})</summary>
    {result.warnings.map((message,index)=><p key={index} className="hint">{message}</p>)}
   </details>}
   {foundPdfs.length>0&&<>
    <h4 style={{margin:"4px 0 0"}}>Arquivos PDF encontrados nos sites ({foundPdfs.length})</h4>
    <div style={{display:"grid",gap:8}}>{renderItems(foundPdfs)}</div>
   </>}
   {foundLinks.length>0&&<details>
    <summary>Outras normas e referências de sites — sem PDF direto ({foundLinks.length})</summary>
    <p className="hint">Estas páginas podem ser importantes, mas não são arquivos PDF já baixados.
     Se desejar guardar uma página como referência, marque-a e incorpore ao acervo.</p>
    <div style={{display:"grid",gap:8,marginTop:10}}>{renderItems(foundLinks)}</div>
   </details>}
   {result.sources.length===0&&<p>Não foram encontrados documentos nessas fontes.
    Consulte as advertências de conexão ou experimente outro termo.</p>}
   {selected.length>0&&<div className="actions">
    <button disabled={busy} onClick={addSelected}>
     {selectedPdfCount>0?"Baixar e incorporar "+selectedPdfCount+" PDF(s)":"Incorporar "+selectedReferenceCount+" referência(s)"}
     {selectedPdfCount>0&&selectedReferenceCount>0?" e "+selectedReferenceCount+" referência(s)":""}
    </button>
   </div>}
   {lastDownload&&<p className="hint">Download automático:
    {lastDownload.downloaded} novo(s) PDF(s); {lastDownload.restored||0} restaurado(s); {lastDownload.existing} já existente(s).
    Confira os arquivos na aba Biblioteca de PDFs.</p>}
  </>}
  {previous.length>0&&<details>
   <summary>Histórico — {previous.length} assunto(s) pesquisado(s) (opcional)</summary>
   <div style={{display:"grid",gap:6,padding:12}}>
    {previous.map(item=><button key={item.id} disabled={busy} type="button"
     style={{textAlign:"left"}} onClick={()=>run(async()=>{
      const data=await api(base+"/discovery/"+encodeURIComponent(item.id));
      setResult(data);setSelected([]);setLastDownload(null);
      setNotice("Pesquisa recuperada. Marque os arquivos que deseja incorporar.");
     })}>{item.topic} · última pesquisa · {item.count||0} referências</button>)}
   </div>
  </details>}
 </section>;
}
