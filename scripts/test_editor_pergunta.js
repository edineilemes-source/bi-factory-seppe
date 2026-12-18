/* Pergunta do gráfico no Editor 8507: payload enviado ao cubo e desenho da resposta.
 * Dados sintéticos. Rodar: node scripts/test_editor_pergunta.js */
const path=require("node:path"),assert=require("node:assert/strict");
const E=require(path.join(__dirname,"../prototypes/editor-visual/official-8507/engine.js"));
E.configure({id:"cub-000000000001",label:"Empenhos",dimensions:[{key:"data_ano",label:"Ano"},{key:"ug_codigo",label:"UG (código)"}],
 scopeDimensions:["data_ano","ug_codigo"],measures:[{key:"valor",label:"Valor empenhado",agg:"sum",format:"currency"},{key:"lancamentos",label:"Lançamentos",agg:"count",format:"number"}],
 allDimensions:[{key:"data_ano",label:"Ano",kind:"tempo"},{key:"ug_codigo",label:"UG (código)",kind:"dimensao",group:"UG",part:"codigo"},
  {key:"ug",label:"UG",kind:"dimensao",group:"UG",part:"descricao"},{key:"contrato",label:"Contrato",kind:"dimensao",group:"Contrato",part:"codigo",cardinality:7348},
  {key:"empenho",label:"Empenho",kind:"dimensao",group:"Empenho",part:"codigo"}]});

// gráficos antigos (sem question) continuam no modelo anterior
const antigo=E.createChart("g1",{type:"BAR"});
assert.equal(E.isQuestion(antigo),false);

// 1) Ano × valor, séries por UG (10 maiores + Demais), empilhado
const c1=E.createChart("g2",{type:"BAR",title:"Valor por ano",question:E.newQuestion({measures:[{calc:"measure",key:"valor"}],groupBy:["data_ano"],splitBy:"ug_codigo",limit:{n:10,others:true},sort:{by:null,desc:false}})});
assert.deepEqual(E.validate(c1),[]);
const p1=E.questionPayload(c1,{data_ano:["2025"],ug_codigo:[]});
assert.deepEqual(p1.filters,{data_ano:["2025"]});           // filtros da página entram
assert.deepEqual(p1.limit,{n:10,desc:true,within:[],others:true,target:"series"});  // ordem natural do eixo não vira "menores"
const r1={dimensions:[{key:"data_ano",label:"Ano"},{key:"ug_codigo",label:"UG (código)",desc:"ug_codigo__desc"}],groupBy:["data_ano"],splitBy:"ug_codigo",
 measures:[{id:"m0",label:"Valor empenhado",format:"currency"}],series:["02","01"],
 rows:[{data_ano:"2024",ug_codigo:"01",ug_codigo__desc:"Saúde",m0:450},{data_ano:"2024",ug_codigo:"02",ug_codigo__desc:"Educação",m0:400},{data_ano:"2024",ug_codigo:"Demais",m0:20},
  {data_ano:"2025",ug_codigo:"02",ug_codigo__desc:"Educação",m0:910},{data_ano:"2025",ug_codigo:"01",ug_codigo__desc:"Saúde",m0:80},{data_ano:"2025",ug_codigo:"Demais",m0:400}]};
const v1=E.buildQuestion(c1,r1);
assert.deepEqual(v1.options.xAxis.data,["2024","2025"]);
assert.deepEqual(v1.options.series.map(s=>s.name),["02 — Educação","01 — Saúde","Demais"]);
assert.deepEqual(v1.options.series[0].data,[400,910]);
assert.equal(v1.options.series[0].stack,"s0");

// a filtragem do próprio gráfico tem prioridade sobre a da página; pode-se ignorar a página
c1.question.filters={data_ano:["2024"]};
assert.deepEqual(E.questionPayload(c1,{data_ano:["2025"]}).filters,{data_ano:["2024"]});
c1.question.pageFilters=false;c1.question.filters={};
assert.deepEqual(E.questionPayload(c1,{data_ano:["2025"]}).filters,{});

// 2) Maiores contratos: ranking horizontal, Demais em cinza
const c2=E.createChart("g3",{type:"RANKING",question:E.newQuestion({groupBy:["contrato"],limit:{n:2,others:true}})});
const v2=E.buildQuestion(c2,{dimensions:[{key:"contrato",label:"Contrato"}],groupBy:["contrato"],splitBy:null,measures:[{id:"m0",label:"Valor empenhado",format:"currency"}],
 rows:[{contrato:"C5",m0:900},{contrato:"C7",m0:400},{contrato:"Demais",m0:90}]});
assert.equal(v2.options.yAxis.type,"category");assert.equal(v2.options.yAxis.inverse,true);
assert.deepEqual(v2.options.yAxis.data,["C5","C7","Demais"]);
assert.equal(v2.options.series[0].data[2].itemStyle.color,"#b8c2cc");

// 3) Nº de empenhos (distintos, por ano)
const c3=E.createChart("g4",{type:"RANKING",question:E.newQuestion({measures:[{calc:"distinct",of:["empenho","data_ano"]}],groupBy:["ug"],limit:{n:10}})});
assert.match(E.describeQuestion(c3.question),/Nº de Empenho \+ Ano · por UG · os 10 maiores/);
const v3=E.buildQuestion(c3,{dimensions:[{key:"ug",label:"UG"}],groupBy:["ug"],measures:[{id:"m0",label:"Nº de Empenho (por Ano)",format:"number"}],rows:[{ug:"Saúde",m0:3}]});
assert.equal(v3.options.series[0].name,"Nº de Empenho (por Ano)");

// 4) Maior contrato de cada ano: tabela com descrições e valores formatados
const c4=E.createChart("g5",{type:"TABLE",question:E.newQuestion({groupBy:["data_ano","ug","contrato"],limit:{n:1,within:["data_ano"]}})});
assert.deepEqual(E.validate(c4),[]);
assert.deepEqual(E.questionPayload(c4).limit,{n:1,desc:true,within:["data_ano"],others:false});
const v4=E.buildQuestion(c4,{dimensions:[{key:"data_ano",label:"Ano"},{key:"ug",label:"UG"},{key:"contrato",label:"Contrato"}],groupBy:["data_ano","ug","contrato"],
 measures:[{id:"m0",label:"Valor empenhado",format:"currency"}],rows:[{data_ano:"2024",ug:"Educação",contrato:"C3",m0:400}]});
assert.deepEqual(v4.columns.map(c=>c.label),["Ano","UG","Contrato","Valor empenhado"]);
assert.match(v4.rows[0].m0,/400,00/);

// vários valores no mesmo gráfico: empenhado, liquidado e pago lado a lado por ano (barras agrupadas)
const c5=E.createChart("g8",{type:"BAR",question:E.newQuestion({measures:[{calc:"measure",key:"valor"},{calc:"measure",key:"liq"},{calc:"measure",key:"pago"}],groupBy:["data_ano"],sort:{by:null,desc:false}})});
assert.deepEqual(E.validate(c5),[]);
assert.equal(E.questionPayload(c5).measures.length,3);
const v5=E.buildQuestion(c5,{dimensions:[{key:"data_ano",label:"Ano"}],groupBy:["data_ano"],splitBy:null,
 measures:[{id:"m0",label:"Empenhado",format:"currency"},{id:"m1",label:"Liquidado",format:"currency"},{id:"m2",label:"Pago",format:"currency"}],
 rows:[{data_ano:"2024",m0:10,m1:8,m2:6},{data_ano:"2025",m0:12,m1:9,m2:7}]});
assert.deepEqual(v5.options.series.map(x=>x.name),["Empenhado","Liquidado","Pago"]);
assert.ok(v5.options.series.every(x=>!x.stack));                 // lado a lado
assert.deepEqual(v5.options.series[1].data,[8,9]);
// comparar anos mês a mês: eixo = mês (jan–dez), uma linha por ano, em ordem
const c6=E.createChart("g9",{type:"LINE",question:E.newQuestion({groupBy:["data_mesdoano"],splitBy:"data_ano",sort:{by:null,desc:false}})});
const v6=E.buildQuestion(c6,{dimensions:[{key:"data_mesdoano",label:"Mês"},{key:"data_ano",label:"Ano"}],groupBy:["data_mesdoano"],splitBy:"data_ano",
 measures:[{id:"m0",label:"Empenhado",format:"currency"}],rows:[{data_mesdoano:"01",data_ano:"2025",m0:5},{data_mesdoano:"01",data_ano:"2024",m0:4},{data_mesdoano:"02",data_ano:"2024",m0:3}]});
assert.deepEqual(v6.options.xAxis.data,["jan","fev"]);
assert.deepEqual(v6.options.series.map(x=>x.name),["2024","2025"]);
assert.deepEqual(v6.options.series[1].data,[5,null]);
// vários valores + séries: "Empenhado · 2024", "Liquidado · 2024"...; cada valor empilha na sua coluna
const v7=E.buildQuestion({...c6,type:"BAR",question:{...c6.question,measures:[{calc:"measure",key:"valor"},{calc:"measure",key:"liq"}]}},
 {dimensions:[{key:"data_mes",label:"Mês"},{key:"data_ano",label:"Ano"}],groupBy:["data_mes"],splitBy:"data_ano",
 measures:[{id:"m0",label:"Empenhado",format:"currency"},{id:"m1",label:"Liquidado",format:"currency"}],rows:[{data_mes:"2025-03",data_ano:"2025",m0:1,m1:2}]});
assert.deepEqual(v7.options.series.map(x=>[x.name,x.stack]),[["Empenhado · 2025","s0"],["Liquidado · 2025","s1"]]);
assert.deepEqual(v7.options.xAxis.data,["mar/2025"]);

// KPI e validações
const k=E.createChart("g6",{type:"KPI",question:true});
assert.deepEqual(k.question.groupBy,[]);assert.deepEqual(E.validate(k),[]);
const kv=E.buildQuestion(k,{dimensions:[],groupBy:[],measures:[{id:"m0",label:"Valor empenhado",format:"currency"}],rows:[{m0:1234.5}]});
assert.equal(kv.kind,"kpi");assert.match(kv.text,/1\.234,50/);
c4.question.limit.within=["data_ano","ug","contrato"];assert.ok(E.validate(c4).some(x=>/Dentro de cada/.test(x)));
const sem=E.createChart("g7",{type:"BAR",question:E.newQuestion({groupBy:[]})});assert.ok(E.validate(sem).some(x=>/eixo/.test(x)));
console.log("Editor 8507 — pergunta do gráfico: séries por dimensão, top N, Demais, distintos, tabela e KPI OK.");
