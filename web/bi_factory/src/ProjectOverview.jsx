import React,{useEffect,useState} from "react";
import SubjectList from "./SubjectList.jsx";

/* Painel do projeto e situação da jornada (Ensinar o assunto → Modelagem → Produtos → Publicação).
 * Os números vêm das APIs existentes: acervo do projeto, cubos e catálogo de produtos. */
const brl=v=>{const a=Math.abs(v||0);return "R$ "+(a>=1e9?(v/1e9).toLocaleString("pt-BR",{maximumFractionDigits:1})+" bi":a>=1e6?(v/1e6).toLocaleString("pt-BR",{maximumFractionDigits:1})+" mi":a>=1e3?(v/1e3).toLocaleString("pt-BR",{maximumFractionDigits:1})+" mil":Math.round(v||0).toLocaleString("pt-BR"))};

export function useProjectStatus(projectId,products,section,versao=0){
 const [status,setStatus]=useState({docs:null,cubes:[],totals:null,sources:0});
 useEffect(()=>{
  if(!projectId){setStatus({docs:null,cubes:[],totals:null,sources:0});return}
  let alive=true;const id=encodeURIComponent(projectId);
  Promise.all([
   fetch("/api/projects/"+id+"/knowledge").then(r=>r.ok?r.json():{items:[]}).catch(()=>({items:[]})),
   fetch("/api/projects/"+id+"/cubes").then(r=>r.ok?r.json():{cubes:[]}).catch(()=>({cubes:[]})),
   fetch("/api/projects/"+id+"/domains/list",{cache:"no-store"}).then(r=>r.ok?r.json():{sources:[]}).catch(()=>({sources:[]})),
   fetch("/api/projects/"+id+"/ensino",{cache:"no-store"}).then(r=>r.ok?r.json():{sessoes:[]}).catch(()=>({sessoes:[]}))
  ]).then(async([k,c,reg,ens])=>{
   const cubes=c.cubes||[],approved=cubes.find(x=>x.status==="aprovado");
   let totals=null;
   if(approved){
    try{
     const man=await fetch("/api/projects/"+id+"/cubes/"+approved.id).then(r=>r.json());
     const sums=man.measures.filter(m=>m.agg==="sum").slice(0,3);
     const q=await fetch("/api/projects/"+id+"/cubes/"+approved.id+"/query",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({dimensions:[],measures:[...sums.map(m=>m.key),"lancamentos"]})}).then(r=>r.json());
     totals={cube:approved,measures:sums,row:q.rows?.[0]||{}};
    }catch{totals=null}
   }
   if(alive)setStatus({docs:(k.items||[]).length,cubes,totals,sources:(reg.sources||[]).length,teach:ens.sessoes||[],pid:projectId});
  });
  return()=>{alive=false};
 },[projectId,products,section,versao]);
 const approved=status.cubes.filter(c=>c.status==="aprovado");
 const ensinados=(status.teach||[]).filter(x=>x.catalogo==="aprovado").length;
 // Jornada única: o Ensinar o assunto reúne dados e conhecimento (o fluxo anterior fica fora da contagem).
 const fontes=[status.sources?`${status.sources} planilha(s)`:"",status.docs?`${status.docs} documento(s)`:""].filter(Boolean).join(" · ");
 const steps=[
  {name:"Ensinar o assunto",done:ensinados>0,detail:ensinados?`${ensinados} tabela(s) ensinada(s)`:(status.teach||[]).length?"Ensino em andamento":fontes?fontes+" — falta ensinar":"Planilhas + documentos + contexto"},
  {name:"Modelagem",done:approved.length>0,detail:approved.length?`${approved.length} cubo(s) aprovado(s)`:status.cubes.length?"Revise e aprove o cubo":"Cubo sai do catálogo aprovado"},
  {name:"Produtos",done:products>0&&approved.length>0,detail:products?`${products} produto(s)`:"Painéis, páginas, sites e PDF"},
  {name:"Publicações",done:false,detail:"Sala de Situação"},
 ];
 const current=steps.findIndex(s=>!s.done);
 return {...status,steps,current:current<0?steps.length-1:current};
}

export default function ProjectOverview({project,status,products,onGo,onSubject,onChange}){
 const next=status.steps[status.current];
 const t=status.totals;
 return <div className="overview">
  <div className="overviewHead">
   <div>
    <div className="eyebrowSoft">{[project.theme,project.scope].filter(Boolean).join(" · ")}</div>
    <h2 className="display">{project.name}</h2>
    <p>{project.goal||project.description||"Conhecimento, dados, modelo e produtos do projeto em um só lugar."}</p>
   </div>
   <div className="row">
    <button className="primary" onClick={()=>onGo("Produtos")}>Novo produto</button>
   </div>
  </div>

  <SubjectList projectId={project.id} onChange={onChange} subjects={status.pid===project.id?status.teach:null} cubes={status.cubes} onOpen={onSubject} onNew={()=>onSubject("novo")} onCubes={()=>onGo("Modelagem")}/>

  {t?<div className="kpiRow">
   {t.measures.map(m=><div key={m.key} className="kpi"><small>{m.label}</small><strong>{brl(t.row[m.key])}</strong><em>{m.key===t.measures[0].key?`${(t.row.lancamentos||0).toLocaleString("pt-BR")} lançamentos`:`${t.row[t.measures[0].key]?((100*t.row[m.key]/t.row[t.measures[0].key]).toLocaleString("pt-BR",{maximumFractionDigits:1})+"% de "+t.measures[0].label.toLowerCase()):""}`}</em></div>)}
   <div className="kpi"><small>Cubo</small><strong>{t.cube.dimensions} dim.</strong><em>{t.cube.name} · {t.cube.measures} medidas</em></div>
  </div>:<div className="kpiRow">
   {status.steps.slice(0,3).map(s=><div key={s.name} className="kpi"><small>{s.name}</small><strong>{s.done?"Pronto":"Pendente"}</strong><em>{s.detail}</em></div>)}
  </div>}

  <div className="overviewBody">
   <section className="panel grow">
    <div className="panelHead"><h3>Produtos do projeto</h3><span className="muted">{products.length} produto(s)</span></div>
    {products.length?<div className="tableBox"><table className="clean">
     <thead><tr><th style={{width:"46%"}}>Produto</th><th style={{width:"18%"}}>Tipo</th><th style={{width:"18%"}}>Código</th><th style={{width:"18%"}}>Situação</th></tr></thead>
     <tbody>{products.slice(0,8).map(p=><tr key={p.id}><th scope="row"><button className="linkish" onClick={()=>onGo("Produtos")}>{p.name}</button></th><td>{p.type}</td><td className="muted">{p.code||"—"}</td><td><span className={"chip "+(p.status==="Concluído"?"ok":p.status==="Rascunho"?"info":"")}>{p.status||"Cadastrado"}</span></td></tr>)}</tbody>
    </table></div>:<p className="muted">Nenhum produto ainda. Aprove um cubo em Modelagem e crie o primeiro painel, página, site ou PDF.</p>}
   </section>
   <aside className="side">
    <section className="panel dark">
     <div className="eyebrowSoft light">PRÓXIMA ETAPA</div>
     <h3>{next.name}</h3>
     <p>{next.detail}.</p>
     <button className="light" onClick={()=>onGo(next.name)}>Ir para {next.name.toLowerCase()}</button>
    </section>
    <section className="panel">
     <h3>Jornada</h3>
     <ol className="stepsList">{status.steps.map((s,i)=><li key={s.name} className={s.done?"done":i===status.current?"now":""}><span>{s.done?"✓":i+1}</span><div><b>{s.name}</b><small>{s.detail}</small></div></li>)}</ol>
    </section>
   </aside>
  </div>
 </div>;
}
