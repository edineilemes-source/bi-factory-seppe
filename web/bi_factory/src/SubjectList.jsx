import React from "react";

/* Assuntos do projeto: é daqui que se entra em UM assunto (continuar/editar) ou se começa um novo.
 * Cubos anteriores e a junção de cubos ficam numa entrada própria. */
export const NOME_ETAPA={traducao:"Traduzir",limpeza:"Limpar",contexto:"Contar o contexto",catalogo:"Catálogo",cubo:"Cubo"};
export default function SubjectList({subjects,cubes=[],onOpen,onNew,onCubes}){
 const lista=[...(subjects||[])].sort((a,b)=>String(b.atualizado_em||"").localeCompare(String(a.atualizado_em||"")));
 const situacao=x=>{const c=cubes.find(c=>c.id===x.cubo)||(!x.cubo&&cubes.find(c=>c.teach_session===x.id));
  if(c?.status==="aprovado")return ["Cubo aprovado","ok"];
  if(c)return ["Cubo a aprovar","info"];
  return ["Em andamento: "+(NOME_ETAPA[x.etapa]||x.etapa),""]};
 return <section className="panel subjects" aria-label="Assuntos do projeto">
  <div className="panelHead"><h3>Assuntos do projeto</h3><div className="row">
   <button className="ghost small" onClick={onCubes}>Usar cubos anteriores / juntar cubos</button>
   <button className="primary" onClick={onNew}>＋ Novo assunto</button></div></div>
  {!subjects?<p className="muted">Carregando os assuntos…</p>:!lista.length?<p className="muted">Nenhum assunto ainda. Clique em “Novo assunto” e envie a planilha.</p>
   :<div className="subjectGrid">{lista.map(x=>{const [t,cor]=situacao(x);return <button key={x.id} className="subjectCard" onClick={()=>onOpen(x.id)}>
    <b>{x.nome}</b><small>{Number(x.linhas||0).toLocaleString("pt-BR")} linhas · {x.fontes.length===1?x.fontes[0]:x.fontes.length+" planilhas"}</small>
    <span className={"chip "+cor}>{t}</span></button>})}</div>}
 </section>;
}
