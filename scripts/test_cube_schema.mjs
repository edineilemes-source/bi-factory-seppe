/* Esquema estrela da etapa 6 do Ensinar: separa fato (chaves + medidas), dimensões (chave + descrição) e Tempo.
 * Rodar: node scripts/test_cube_schema.mjs */
import assert from "node:assert/strict";
import {esquema,destino} from "../web/bi_factory/src/cubeSchema.js";

const campos=[
 {coluna:"Número Empenho",nome_claro:"Número do empenho",tipo:"codigo",dimensao:"Empenho"},
 {coluna:"Código Unidade Gestora",nome_claro:"Código da UG",tipo:"codigo",dimensao:"Unidade gestora"},
 {coluna:"Nome Unidade Gestora",nome_claro:"Nome da UG",tipo:"descricao",dimensao:"Unidade gestora"},
 {coluna:"Contrato_Mestre",nome_claro:"Contrato",tipo:"codigo",dimensao:"Contrato"},
 {coluna:"Data Empenho",nome_claro:"Data do empenho",tipo:"data"},
 {coluna:"Empenhado",nome_claro:"Valor empenhado",tipo:"valor"},
 {coluna:"XPTO",nome_claro:"Xpto",tipo:"nao_usar"},
];
const man={dimensions:[{source:"Número Empenho",key:"empenho_codigo",kind:"dimensao",cardinality:6508},
 {source:"Data Empenho",key:"data_do_empenho_ano",kind:"tempo",cardinality:6},{source:"Data Empenho",key:"data_do_empenho",kind:"tempo",cardinality:1796},
 {source:"Código Unidade Gestora",key:"ug_codigo",kind:"dimensao",cardinality:48}]};
const e=esquema(campos,man);
// Tempo é dimensão própria (chave = data, níveis), e NÃO aparece como medida
const tempo=e.dimensoes.find(d=>d.tipo==="tempo");
assert.equal(tempo.nome,"Tempo"); assert.equal(tempo.chave.coluna,"Data Empenho"); assert.deepEqual(tempo.niveis,["Dia","Semana","Mês","Bimestre","Trimestre","Quadrimestre","Semestre","Ano"]);
assert.equal(tempo.valores,1796);
// medidas só na fato: o valor e a contagem
assert.deepEqual(e.fato.medidas.map(m=>m.nome),["Valor empenhado","Lançamentos"]);
assert.ok(!e.dimensoes.some(d=>d.nome==="Valor empenhado"));
// código e nome da mesma coisa = uma dimensão, chave = código, descrição = nome
const ug=e.dimensoes.find(d=>d.nome==="Unidade gestora");
assert.equal(ug.chave.coluna,"Código Unidade Gestora"); assert.deepEqual(ug.descricoes.map(x=>x.coluna),["Nome Unidade Gestora"]);
assert.equal(ug.valores,48);
// a fato tem uma chave para cada dimensão (incluindo Tempo)
assert.deepEqual(e.fato.chaves.map(k=>[k.dimensao,k.coluna]),[["Tempo","Data Empenho"],["Empenho","Número Empenho"],["Unidade gestora","Código Unidade Gestora"],["Contrato","Contrato_Mestre"]]);
assert.deepEqual(e.fora.map(f=>f.coluna),["XPTO"]);
// avisos: dimensão só com código; muitos valores fora dos filtros
assert.ok(e.avisos.some(a=>a.startsWith("Empenho: só tem código")));
assert.ok(e.avisos.some(a=>a.includes("6.508 valores")));
assert.ok(e.ok);
// sem medida: não fica ok
assert.equal(esquema(campos.filter(c=>c.tipo!=="valor")).ok,false);
// dimensão sem código: descrição vira chave
const s2=esquema([{coluna:"Órgão",tipo:"descricao",dimensao:"Órgão"},{coluna:"V",tipo:"valor"}]);
assert.equal(s2.dimensoes[0].chaveTipo,"descricao");
assert.equal(destino({tipo:"valor"}),"Tabela fato · medida (somada)");
assert.equal(destino({tipo:"descricao",dimensao:"UG"}),"Dimensão UG · descrição");
console.log("Esquema do cubo (etapa 6): fato, dimensões e Tempo separados OK.");
// Ano, Mês e Dia em colunas separadas = uma dimensão Tempo só (prévia, antes de construir)
const partes=[{coluna:"Ano",nome_claro:"Ano do pagamento",tipo:"data"},{coluna:"Dia",nome_claro:"Dia do pagamento",tipo:"data"},
 {coluna:"Mês",nome_claro:"Mês do pagamento",tipo:"data"},{coluna:"Total Pago",nome_claro:"Valor pago",tipo:"valor"}];
const tp=esquema(partes).dimensoes;
assert.equal(tp.length,1);assert.equal(tp[0].nome,"Tempo");assert.equal(tp[0].chave.coluna,"Ano + Mês + Dia");assert.equal(tp[0].chave.nome,"Data do pagamento");
// duas datas na fato: uma dimensão Tempo, duas chaves
const dd=esquema([{coluna:"Data Empenho",tipo:"data"},{coluna:"Data Pagamento",tipo:"data"},{coluna:"V",tipo:"valor"}]);
assert.equal(dd.dimensoes.length,1);assert.deepEqual(dd.fato.chaves.map(k=>[k.dimensao,k.coluna]),[["Tempo","Data Empenho"],["Tempo","Data Pagamento"]]);
const mp={time_parts:[{columns:["Ano","Mês","Dia"]}],warnings:["aviso"],dimensions:[{source:"Ano + Mês + Dia",key:"data_do_pagamento",kind:"tempo",cardinality:900}]};
assert.equal(esquema(partes,mp).dimensoes[0].valores,900);assert.ok(esquema(partes,mp).avisos.includes("aviso"));
console.log("Ano + Mês + Dia em colunas separadas: uma dimensão Tempo OK.");

// cubo integrado: medidas separadas pelo cubo de origem; cada dimensão diz de onde veio
import {esquemaDoCubo,ligacoesDoCubo} from "../web/bi_factory/src/cubeSchema.js";
const mi={name:"Pago × Empenho",mapping:[{coluna:"Data de referência",label:"Data de referência",papel:"tempo"},
  {coluna:"Empenho",label:"Empenho",papel:"dimensao"},{coluna:"UG",label:"UG",papel:"dimensao",grupo:"Unidade gestora",parte:"descricao"},
  {coluna:"Valor pago",label:"Valor pago",papel:"medida"},{coluna:"Valor empenhado",label:"Valor empenhado",papel:"medida"}],
 dimensions:[{key:"empenho",label:"Empenho",source:"Empenho",kind:"dimensao",cardinality:9}],measures:[{key:"lancamentos",label:"Nº de pago × mês",agg:"count"}],
 integracao:{principal:{name:"Pago",tipo:"Pago"},ligados:[{name:"Empenho — 2 fontes",tipo:"Empenho"}],chave:["empenho"],tempo:{nivel:"mes"},itens:5,
  ligacao:[{tipo:"Empenho",ligadas:3,fora:1}],conciliacao:[{cubo:"Pago",medida:"Valor pago"},{cubo:"Empenho",medida:"Valor empenhado"}]}};
const ei=esquemaDoCubo(mi);
assert.deepEqual(ei.fato.grupos.map(g=>[g.origem,g.medidas.map(m=>m.nome)]),[["Pago",["Valor pago"]],["Empenho",["Valor empenhado"]],["Do cubo integrado",["Nº de pago × mês"]]]);
assert.deepEqual(ei.dimensoes.map(d=>d.nome),["Tempo","Empenho","Unidade gestora"]);
const li=ligacoesDoCubo(mi);  // integrado antigo, sem o desenho guardado
assert.deepEqual([li.ligados[0].chaves,li.ligados[0].tempo[2],li.ligados[0].fora],[[["Empenho"]],"mês",1]);
