import React,{useMemo} from "react";
import CubeDiagram,{LinkDiagram} from "./CubeDiagram.jsx";
import {esquemaDoCubo,ligacoesDoCubo} from "./cubeSchema.js";

/* Desenho de um cubo pronto. No integrado: primeiro como os cubos se ligam, depois a estrela que resultou. */
export function Avisos({lista}){return lista?.length>0?<div className="legacyNote"><b>Atenção</b><ul>{lista.map(a=><li key={a}>{a}</li>)}</ul></div>:null}
export default function CuboDesenho({man}){
 const esq=useMemo(()=>esquemaDoCubo(man),[man]),lig=useMemo(()=>ligacoesDoCubo(man),[man]);
 return <section aria-label={"Desenho de "+man.name}>
  {lig&&<><h4>Dos datamarts para a fato</h4><div className="cubeDiagram"><LinkDiagram lig={lig} nome={man.name}/></div><Avisos lista={man.integracao.avisos}/></>}
  <h4>{lig?"Desenho do cubo integrado":"Desenho do cubo"}</h4>
  <div className="cubeLegend"><span className="lg fato">Tabela fato</span> chaves + medidas{lig?", separadas pelo cubo de origem":""} · <span className="lg dim">Dimensão</span> chave + descrição{lig?" (o título diz de qual cubo veio)":""} · <span className="lg tempo">Tempo</span> uma tabela só para todas as datas</div>
  <div className="cubeDiagram"><CubeDiagram esq={esq} titulo={man.name}/></div>
 </section>;
}
