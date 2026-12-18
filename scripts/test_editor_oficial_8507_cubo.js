/* Editor Visual oficial 8507 ligado a cubo genérico.
 * 1) Regressão: a bateria do laboratório (RREO acumulado) roda sobre o motor OFICIAL,
 *    provando que o modo legado não mudou.
 * 2) Cubo genérico com dados sintéticos de folha de pagamento (nenhum dado real).
 * Rodar: node scripts/test_editor_oficial_8507_cubo.js
 */
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const official=path.join(__dirname,"../prototypes/editor-visual/official-8507/engine.js");

// 1) regressão do modo RREO sobre o motor oficial
const legacyTest=fs.readFileSync(path.join(__dirname,"test_echarts_axes_8507.js"),"utf8")
  .replace('require("../experiments/echarts-axes-8507/engine.js")',"require("+JSON.stringify(official)+")");
new Function("require","console",legacyTest)(require,{log:()=>{}});

const E=require(official);
assert.equal(E.isLegacy(),true,"padrão continua sendo o RREO");

// 2) cubo genérico: folha de pagamento sintética
const model={id:"cub-folha000001",label:"Folha sintética",
 dimensions:[{key:"competencia_ano",label:"Ano"},{key:"competencia_mes",label:"Mês"},
   {key:"secretaria",label:"Secretaria"},{key:"vinculo",label:"Vínculo"}],
 scopeDimensions:["competencia_ano","secretaria","vinculo"],
 measures:[{key:"bruto",label:"Remuneração bruta",agg:"sum",format:"currency"},
   {key:"descontos",label:"Descontos",agg:"sum",format:"currency"},
   {key:"pct_desconto",label:"% de desconto",agg:"ratio",num:"descontos",den:"bruto",format:"percent"},
   {key:"lancamentos",label:"Lançamentos",agg:"count",format:"number"}]};
E.configure(model);
assert.equal(E.isLegacy(),false);
assert.deepEqual(Object.keys(E.DIMENSIONS),["competencia_ano","competencia_mes","secretaria","vinculo"]);
assert.equal(E.byKey.bruto,"Remuneração bruta");
assert.equal(E.AXES.valor,"Valor");

const payload={count:4,dimensions:{
  competencia_ano:{dict:["2025","2026"],idx:[0,0,1,1]},
  competencia_mes:{dict:["2025-01","2026-01"],idx:[0,0,1,1]},
  secretaria:{dict:["Saúde","Educação"],idx:[0,1,0,1]},
  vinculo:{dict:["Efetivo","Comissionado"],idx:[0,1,0,0]}},
 measures:{bruto:[100,300,200,400],descontos:[10,60,20,40],lancamentos:[1,3,2,4]}};
const rows=E.normalizedRows(payload);
assert.equal(rows.length,4);
assert.equal(rows[1].secretaria,"Educação");

const bySec=E.createChart("c1",{type:"BAR",measures:["bruto","pct_desconto"],axes:{x:"secretaria",y:"valor"}});
assert.deepEqual(E.validate(bySec),[]);
let view=E.build(bySec,rows);
assert.equal(view.kind,"chart");
assert.deepEqual(view.options.xAxis.data,["Educação","Saúde"],"ordena pela medida");
assert.deepEqual(view.options.series[0].data,[700,300],"soma por secretaria");
assert.ok(Math.abs(view.options.series[1].data[0]-100/700)<1e-9,"razão recalculada após a soma");

// filtro do produto só afeta dimensões filtráveis
view=E.build(bySec,rows,{competencia_ano:["2026"]});
assert.deepEqual(view.options.series[0].data,[400,200]);
const fixed=E.createChart("c2",{type:"KPI",measures:["bruto"],scope:{competencia_ano:{mode:"fixed",fixed:"2025"}}});
assert.deepEqual(E.validate(fixed),[]);
view=E.build(fixed,rows,{competencia_ano:["2026"]});
assert.equal(view.kind,"kpi");
assert.equal(view.value,400,"escopo fixo ignora filtro externo");
assert.equal(E.formatValue("pct_desconto",0.25),"25%");

// opções de filtro respeitam gráficos autorizados
assert.deepEqual(E.allowedOptions([bySec],rows,"secretaria"),["Educação","Saúde"]);
assert.deepEqual(E.allowedOptions([fixed],rows,"competencia_ano"),[]);

// eixo temporal mantém a ordem do tempo
const time=E.createChart("c3",{type:"LINE",measures:["bruto"],axes:{x:"competencia_mes",y:"valor"}});
view=E.build(time,rows);
assert.deepEqual(view.options.xAxis.data,["2025-01","2026-01"]);
assert.deepEqual(view.options.series[0].data,[400,600]);

// ranking, mapa de calor e tabela
view=E.build(E.createChart("c4",{type:"RANKING",measures:["descontos"],axes:{x:"valor",y:"vinculo"},topN:1}),rows);
assert.deepEqual(view.options.yAxis.data,["Efetivo"],"70 contra 60");
view=E.build(E.createChart("c5",{type:"HEATMAP",measures:["bruto"],axes:{x:"secretaria",y:"vinculo"}}),rows);
assert.equal(view.options.series[0].data.length,3);
view=E.build(E.createChart("c6",{type:"TABLE",measures:["bruto"],axes:{x:"vinculo",y:"valor"}}),rows);
assert.deepEqual(view.dims,["vinculo"]);

// gráfico de outro cubo é sinalizado, nunca reinterpretado em silêncio
assert.ok(E.validate({...bySec,model:"cub-outro0000001"}).some(p=>/outro cubo/.test(p)));

// voltar ao RREO restaura o contrato legado
E.configure(null);
assert.equal(E.isLegacy(),true);
assert.deepEqual(Object.keys(E.DIMENSIONS),["ano","bimestre"]);
assert.equal(E.MEASURES.length,7);
console.log("Editor 8507 + cubo genérico: modo RREO preservado e cubo de folha sintético OK.");
