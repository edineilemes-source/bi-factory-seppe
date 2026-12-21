import React,{useState} from "react";

const names={entity:"Entidade",concept:"Conceito",indicator:"Indicador",measure:"Medida",dimension:"Dimensão",fact:"Fato candidato",fact_to_review:"Fato a revisar",rule:"Regra"};
const colors={entity:"#e2edfa",indicator:"#f7ead4",measure:"#dff0e5",dimension:"#e4e9f6",fact:"#e2edfa",fact_to_review:"#e2edfa",concept:"#edf1f4",rule:"#f2e7e7"};
export function ConceptualGraph({graph}){
 const [selection,setSelection]=useState("");
 const nodes=graph.nodes||[];
 const center=nodes.find(n=>n.id===selection)||nodes.find(n=>n.kind==="indicator"&&graph.edges.some(e=>e.from===n.id))||nodes.find(n=>n.kind==="indicator")||nodes[0];
 if(!center)return <p>Nenhum elemento conceitual identificado no domínio. Esta visão depende da compilação de conceitos por IA, que está desativada. Para modelar agora, use <b>Cubo do projeto → Criar cubo desta fonte</b>: ele aproveita os campos confirmados no dicionário semântico, inclusive os trechos dos documentos.</p>;
 const neighbors=graph.edges.filter(e=>e.from===center.id||e.to===center.id);
 const linked=[...new Set(neighbors.map(e=>e.from===center.id?e.to:e.from))].map(id=>nodes.find(n=>n.id===id)).filter(Boolean);
 const shown=linked.slice(0,10);
 const h=Math.max(110,shown.length*66+20);
 return <section className="catalogForm">
  <h3>Mapa conceitual do domínio</h3>
  <p>{nodes.length} elementos · {graph.edges.length} vínculos candidatos · {graph.unresolved_relationships.length} relações a revisar</p>
  <label>Elemento central<select value={center.id} onChange={e=>setSelection(e.target.value)}>{nodes.map(n=><option key={n.id} value={n.id}>{n.name} · {names[n.kind]||n.kind}</option>)}</select></label>
  <div style={{overflowX:"auto"}}><svg role="img" aria-label="Diagrama de relações candidatas" viewBox={"0 0 760 "+h} style={{width:"100%",minWidth:580,maxHeight:700}}>
   {shown.map((n,i)=><line key={n.id} x1={250} y1={h/2} x2={495} y2={43+i*66} stroke="#8494a5" strokeDasharray="5 3"/>)}
   <rect x={10} y={h/2-28} width={240} height={56} rx={6} fill={colors[center.kind]||"#edf1f4"} stroke="#9aafbf"/>
   <text x={22} y={h/2-5} fontSize={13} fontWeight={700}>{center.name.slice(0,30)}</text>
   <text x={22} y={h/2+15} fontSize={11}>{names[center.kind]||center.kind}</text>
   {shown.map((n,i)=><g key={n.id}><rect x={495} y={17+i*66} width={255} height={52} rx={6} fill={colors[n.kind]||"#edf1f4"} stroke="#9aafbf"/><text x={505} y={38+i*66} fontSize={12} fontWeight={700}>{n.name.slice(0,34)}</text><text x={505} y={55+i*66} fontSize={11}>{names[n.kind]||n.kind}</text></g>)}
  </svg></div>
  {!linked.length&&<p>Nenhuma relação explícita resolvida para este elemento. A ferramenta não inventa vínculos.</p>}
  {linked.length>10&&<p>Diagrama limitado aos primeiros dez vizinhos; todos os vínculos aparecem abaixo.</p>}
  {neighbors.map((e,i)=><details key={i}><summary>{nodes.find(n=>n.id===e.from)?.name} → {e.label} → {nodes.find(n=>n.id===e.to)?.name}</summary><p>{e.evidence.title}, p. {e.evidence.page}: {e.evidence.quote}</p><p>{e.cardinality==="not_applicable"?"Dependência de cálculo, não chave estrangeira.":"Cardinalidade não confirmada."}</p></details>)}
  <details><summary>Evidências do elemento central</summary>{center.evidence.map(e=><p key={e.id}>{e.documento}, p. {e.pagina}: {e.trecho}</p>)}</details>
  {graph.unresolved_relationships.length>0&&<details><summary>Relações não resolvidas</summary>{graph.unresolved_relationships.map((r,i)=><p key={i}>{r.source} → {r.target}: {r.reason}</p>)}</details>}
  {graph.warnings.map((w,i)=><p key={i} className="hint">{w}</p>)}
 </section>;
}
export function IndicatorRequirements({items=[]}){
 if(!items.length)return <p>Nenhum indicador candidato identificado. As medidas do cubo do projeto cumprem esse papel.</p>;
 return <section className="catalogForm">
  <h3>Indicadores e dados a levantar</h3>
  <p>Somente cláusulas explícitas de cálculo e relações candidatas específicas. Fórmulas interpretadas exigem revisão de escopo, ajustes e vigência.</p>
  {items.map((item,i)=><details key={i}><summary>{item.indicator} · {item.inputs.length} medida(s) candidata(s)</summary>
   {!item.inputs.length&&<p>Componentes ainda não identificados. Aprofunde a interpretação documental.</p>}
   {item.inputs.map((v,j)=><article key={j} style={{padding:10,borderBottom:"1px solid #dce6ef"}}><b>{v.name}</b> · {v.status==="calculation_clause_candidate"?"Componente de cálculo extraído":"Relação candidata"}
    {v.availability&&<p>{v.availability==="candidate_match"?"Possíveis campos na fonte: "+v.fields.map(f=>f.sheet+" / "+f.name).join(", "):"Sem campo correspondente identificado"}</p>}
    {v.evidence.map(e=><p key={e.id} className="hint">{e.title}, p. {e.page}: {e.quote}</p>)}</article>)}
   {item.formula_candidates.length?item.formula_candidates.map((f,k)=><p key={k}>{f.kind==="interpreted_clause"?"Expressão interpretada — revisar":"Fórmula literal candidata"}: {f.text} · {f.evidence.title}, p. {f.evidence.page}</p>):<p>Nenhuma expressão de cálculo reconhecida nesta etapa.</p>}
   <p className="hint">{item.note}</p>
  </details>)}
 </section>;
}
