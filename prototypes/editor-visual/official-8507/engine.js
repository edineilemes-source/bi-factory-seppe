/* BI Factory SEPPE — laboratório isolado da porta 8507.
 * X, Y, Z e Cabeçalho são papéis visuais; os únicos campos de origem
 * do RREO são Ano, Bimestre e medidas acumuladas.
 * Não agrega nem soma bimestres acumulados.
 */
(function(root,factory){
 const api=factory();
 if(typeof module==="object"&&module.exports)module.exports=api;
 root.BIAxesEngine=api;
})(typeof globalThis!=="undefined"?globalThis:this,function(){
 "use strict";
 const MEASURES=[
  ["receita_realizada_acumulada","Receita realizada"],
  ["despesa_empenhada_acumulada","Despesa empenhada"],
  ["despesa_liquidada_acumulada","Despesa liquidada"],
  ["despesa_paga_acumulada","Despesa paga"],
  ["resultado_orcamentario_formal","Resultado orçamentário formal"],
  ["margem_receita_menos_liquidada","Margem receita × liquidada"],
  ["liquidada_nao_paga","Liquidada não paga"]
 ];
 const byKey=Object.fromEntries(MEASURES);
 const DIMENSIONS={ano:"Ano",bimestre:"Bimestre"};
 const AXES={ano:"Ano",bimestre:"Bimestre",valor:"Valor",medida:"Medida"};
 // Modelo ativo. Padrão: RREO acumulado (legado validado, comportamento inalterado).
 // Um cubo aprovado de qualquer projeto troca dimensões e medidas via configure(model).
 const RREO_MODEL={id:"rreo-stn",label:"RREO · STN/SICONFI",legacy:true,cumulative:true,
  dimensions:[{key:"ano",label:"Ano"},{key:"bimestre",label:"Bimestre"}],scopeDimensions:["ano","bimestre"],
  measures:MEASURES.map(([key,label])=>({key,label,agg:"last",format:"currency"}))};
 let MODEL=RREO_MODEL,MEASURE_INFO={};
 function configure(model){
  const ok=model&&!model.legacy&&Array.isArray(model.measures)&&model.measures.length&&
    Array.isArray(model.dimensions)&&model.dimensions.length;
  MODEL=ok?{...model,legacy:false,cumulative:false,
    scopeDimensions:(model.scopeDimensions||model.dimensions.map(d=>d.key))
      .filter(k=>model.dimensions.some(d=>d.key===k))}:RREO_MODEL;
  MEASURES.splice(0,MEASURES.length,...MODEL.measures.map(x=>[x.key,x.label]));
  for(const k of Object.keys(byKey))delete byKey[k];
  Object.assign(byKey,Object.fromEntries(MEASURES));
  for(const k of Object.keys(DIMENSIONS))delete DIMENSIONS[k];
  for(const d of MODEL.dimensions)DIMENSIONS[d.key]=d.label;
  for(const k of Object.keys(AXES))delete AXES[k];
  Object.assign(AXES,DIMENSIONS,{valor:"Valor",medida:"Medida"});
  MEASURE_INFO=Object.fromEntries(MODEL.measures.map(x=>[x.key,x]));
  return MODEL;
 }
 const model=()=>MODEL;
 const scopeDims=()=>MODEL.scopeDimensions;
 const isLegacy=()=>Boolean(MODEL.legacy);
 const TYPES={BAR:"Colunas",LINE:"Linhas",AREA:"Área",HORIZONTAL:"Barras horizontais",
  RANKING:"Ranking",POINTS:"Pontos",SCATTER:"Dispersão",HEATMAP:"Mapa de calor",
  KPI:"Indicador",TABLE:"Tabela"};
 const colors=["#25a0a7","#b0d96d","#ee9946","#6d7cce","#c66091","#4badd6","#dbbc56"];
 const money=v=>new Intl.NumberFormat("pt-BR",{style:"currency",currency:"BRL",maximumFractionDigits:2}).format(v);
 const compact=v=>{const a=Math.abs(v);return a>=1e9?(v/1e9).toLocaleString("pt-BR",{maximumFractionDigits:1})+" bi":
     a>=1e6?(v/1e6).toLocaleString("pt-BR",{maximumFractionDigits:1})+" mi":
     a>=1e3?(v/1e3).toLocaleString("pt-BR",{maximumFractionDigits:1})+" mil":v.toLocaleString("pt-BR",{maximumFractionDigits:0})};
 const numeric=v=>{if(v===null||v===undefined||v==="")return null;const n=Number(v);return Number.isFinite(n)?n:null};
 function normalizedRows(rows){
   if(!isLegacy())return genericRows(rows);
   if(!Array.isArray(rows))return [];
   const seen=new Set();
   return rows.map(r=>{
    const ano=Number(r.ano??r.exercicio), bimestre=Number(r.bimestre);
    if(!Number.isInteger(ano)||!Number.isInteger(bimestre)||bimestre<1||bimestre>6)return null;
    const key=ano+"-"+bimestre;if(seen.has(key))return null;seen.add(key);
    const item={ano,bimestre};
    for(const [field] of MEASURES)item[field]=numeric(r[field]);
    return item;
   }).filter(Boolean).sort((a,b)=>a.ano-b.ano||a.bimestre-b.bimestre);
 }
 function genericRows(input){
   // Aceita linhas prontas ou o formato colunar de /editor-rows (dict + idx).
   let list=input;
   if(input&&!Array.isArray(input)&&input.dimensions&&input.measures){
     const n=Number(input.count)||0;list=[];
     for(let i=0;i<n;i++){const r={};
       for(const [k,c] of Object.entries(input.dimensions))r[k]=c.dict[c.idx[i]];
       for(const [k,v] of Object.entries(input.measures))r[k]=numeric(v[i]);
       list.push(r)}
   }
   if(!Array.isArray(list))return [];
   const dims=MODEL.dimensions.map(d=>d.key),meas=MODEL.measures.filter(m=>m.agg!=="ratio").map(m=>m.key);
   return list.map(r=>{const o={};for(const d of dims)o[d]=r[d]==null?"":String(r[d]);
     for(const m of meas)o[m]=numeric(r[m]);return o});
 }
 // Soma linhas por categorias; razões (ex.: % pago) são recalculadas após a soma.
 function aggregate(rows,by){
   const meas=MODEL.measures,map=new Map();
   for(const r of rows){const key=by.map(d=>r[d]).join("\u0001");let a=map.get(key);
     if(!a){a={};for(const d of by)a[d]=r[d];for(const m of meas)if(m.agg!=="ratio")a[m.key]=null;map.set(key,a)}
     for(const m of meas)if(m.agg!=="ratio"&&r[m.key]!=null)a[m.key]=(a[m.key]||0)+r[m.key]}
   const out=[...map.values()];
   for(const m of meas)if(m.agg==="ratio")for(const a of out)a[m.key]=a[m.den]?a[m.num]/a[m.den]:null;
   return out;
 }
 const sortValues=vals=>vals.sort((a,b)=>{const x=Number(a),y=Number(b);
   return String(a)!==""&&String(b)!==""&&Number.isFinite(x)&&Number.isFinite(y)?x-y:
     String(a).localeCompare(String(b),"pt-BR",{numeric:true})});
 function formatValue(field,v){
   if(v==null)return "";
   const f=MEASURE_INFO[field]?.format;
   if(f==="percent")return (v*100).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%";
   if(f==="number")return Number(v).toLocaleString("pt-BR",{maximumFractionDigits:0});
   return money(v);
 }
 const scope=(mode="filterable",fixed=null)=>({mode,fixed});
 function createChart(id,opts={}){
  const available=new Set(MEASURES.map(([key])=>key));
  if(!isLegacy()){
   const first=MEASURES[0]?.[0],x=opts.axes?.x||(MODEL.dimensions.find(d=>/_ano$/.test(d.key))||MODEL.dimensions[0])?.key;
   const picked=(opts.measures||[first]).filter(k=>available.has(k));
   const sc={};for(const d of scopeDims())sc[d]=scope(opts.scope?.[d]?.mode||"filterable",opts.scope?.[d]?.fixed??null);
   return {id:id||"g-"+Math.random().toString(36).slice(2),type:opts.type||"BAR",title:opts.title||"Novo gráfico",
    model:MODEL.id,axes:{x,y:opts.axes?.y||"valor",z:opts.axes?.z||"nenhum",header:opts.axes?.header||"nenhum"},
    labelSchema:2,measures:picked.length?picked:[first],scope:sc,measureFilterable:Boolean(opts.measureFilterable),
    showLabels:opts.showLabels??false,topN:Number(opts.topN??10),width:Number(opts.width||6),
    height:Number(opts.height||4),palette:opts.palette||colors.slice(),
    // "pergunta do gráfico": só quando pedida (o editor pede para gráficos novos); sem question = modelo anterior
    ...(opts.question?{question:opts.question===true?newQuestion(opts.type==="KPI"?{groupBy:[]}:{}):opts.question}:{})};
  }
  const picked=(opts.measures||["receita_realizada_acumulada"]).filter(k=>available.has(k));
  return {
   id:id||"g-"+Math.random().toString(36).slice(2),type:opts.type||"BAR",
   title:opts.title||"Novo gráfico",
   axes:{x:opts.axes?.x||"bimestre",y:opts.axes?.y||"valor",
     z:opts.axes?.z||"nenhum",header:opts.axes?.header||"ano"},
   labelSchema:2,
   measures:picked.length?picked:["receita_realizada_acumulada"],
   scope:{
    ano:scope(opts.scope?.ano?.mode||"fixed",opts.scope?.ano?.fixed??2025),
    bimestre:scope(opts.scope?.bimestre?.mode||"filterable",opts.scope?.bimestre?.fixed??1)
   },
   measureFilterable:Boolean(opts.measureFilterable),
   showLabels:opts.showLabels??false,
   topN:Number(opts.topN??10),
   width:Number(opts.width||6),
   height:Number(opts.height||4),
   palette:opts.palette||colors.slice(),
  };
 }
 function validate(chart){
  if(isQuestion(chart))return validateQuestion(chart);
  const problems=[];
  if(!TYPES[chart.type])problems.push("Tipo de gráfico inválido");
  const x=chart.axes?.x,y=chart.axes?.y;
  if(!AXES[x]||!AXES[y])problems.push("Defina X e Y com campos válidos");
  if(x===y&&!(chart.type==="SCATTER"&&x==="valor"))
   problems.push("Eixos X e Y devem ter funções diferentes");
  if(chart.type==="SCATTER"&&(x!=="valor"||y!=="valor"))
   problems.push("Dispersão usa Valor nos dois eixos, com uma medida diferente em cada eixo");
  const keys=(chart.measures||[]).filter(k=>byKey[k]);
  if(!keys.length)problems.push("Escolha pelo menos uma medida");
  if(chart.type==="SCATTER"&&keys.length<2)problems.push("Dispersão exige duas medidas: X e Y");
  if(["BAR","LINE","AREA","HORIZONTAL","RANKING","POINTS"].includes(chart.type)){
   const vals=[x,y].filter(k=>k==="valor").length;
   if(vals!==1)problems.push(isLegacy()?"Este gráfico precisa de Valor em um eixo e Ano, Bimestre ou Medida no outro":
     "Este gráfico precisa de Valor em um eixo e uma dimensão ou Medida no outro");
  }
  if(chart.type==="HEATMAP"&&(x==="valor"||y==="valor"))
   problems.push("Mapa de calor exige dois eixos categóricos; Valor será a intensidade");
  if(!isLegacy()&&chart.model&&chart.model!==MODEL.id)problems.push("Gráfico criado para outro cubo; revise eixos e medidas");
  for(const dim of scopeDims()){
    const s=chart.scope?.[dim];
    if(!s&&!isLegacy())continue;
    if(!s||!["fixed","filterable","all"].includes(s.mode))
      problems.push("Escopo "+DIMENSIONS[dim]+" inválido");
    if(s?.mode==="fixed"&&(isLegacy()?!Number.isInteger(Number(s.fixed)):(s.fixed==null||s.fixed==="")))
      problems.push("Escolha um valor fixo de "+DIMENSIONS[dim]);
  }
  return problems;
 }
 // Agora Z controla somente os rótulos, e não a legenda.
 // Compatibilidade: antes da versão 2, Z="medida" controlava a legenda.
 function zMode(chart){
  const z=chart.axes?.z||"nenhum";
  if(chart.labelSchema!==2&&z==="medida")return chart.showLabels?"valor":"nenhum";
  if(chart.labelSchema!==2&&z==="nenhum"&&chart.showLabels)return "valor";
  return ["medida","valor","rotulo","nenhum"].includes(z)?z:"nenhum";
 }
 function dataLabel(mode,measure,category,value){
  if(mode==="medida")return measure||"";
  if(mode==="rotulo")return category||"";
  if(mode==="valor")return value==null?"":compact(value);
  return "";
 }
 const autoLegend=names=>({show:true,type:"scroll",top:0,left:"center",data:[...new Set(names)]});
 function filterValues(value){
  // [] e valor ausente significam Todos, inclusive para rascunhos antigos.
  if(value==null||value===""||value==="all")return [];
  const values=Array.isArray(value)?value:[value];
  return [...new Set(values.filter(v=>v!==null&&v!==undefined&&v!==""&&v!=="all").map(String))];
 }
 function allowedRows(chart,rows,globalFilters={}){
  return rows.filter(row=>{
   for(const d of scopeDims()){
    const s=chart.scope?.[d];
    if(s?.mode==="fixed"&&String(row[d])!==String(s.fixed))return false;
    const selected=filterValues(globalFilters[d]);
    if(s?.mode==="filterable"&&selected.length&&!selected.includes(String(row[d])))return false;
   }
   return true;
  });
 }
 function allowedOptions(charts,rows,dimension,globalFilters={}){
  if(!DIMENSIONS[dimension])return [];
  const applicable=charts.filter(c=>c.scope?.[dimension]?.mode==="filterable");
  if(!applicable.length)return [];
  const found=new Set();
  // Respeitar o escopo fixo de cada gráfico e os outros filtros do painel.
  const otherFilters={...globalFilters};delete otherFilters[dimension];
  for(const chart of applicable)for(const row of allowedRows(chart,rows,otherFilters))found.add(row[dimension]);
  return isLegacy()?[...found].sort((a,b)=>a-b):sortValues([...found]);
 }
 function allowedMeasures(charts){
  const found=new Set();
  for(const chart of charts){
   if(chart.measureFilterable)for(const field of chart.measures||[])if(byKey[field])found.add(field);
  }
  return [...found];
 }
 function fixedBadge(chart,dimension){
   const sc=chart.scope?.[dimension];
   if(!sc&&!isLegacy())return DIMENSIONS[dimension]+": todos (sem filtro externo)";
   if(sc?.mode==="fixed")return DIMENSIONS[dimension]+": "+sc.fixed+" (fixo no ECharts)";
   if(sc?.mode==="filterable")return DIMENSIONS[dimension]+": filtrável no produto";
   return DIMENSIONS[dimension]+": todos (sem filtro externo)";
 }
 function dimensionLabel(row,dim,field){
  if(dim==="medida")return byKey[field]||field;
  if(dim==="ano"&&isLegacy())return String(row.ano);
  if(dim==="bimestre"&&isLegacy())return row.bimestre+"º bim.";
  if(DIMENSIONS[dim])return String(row[dim]??"");
  return "";
 }
 function build(chart,rawRows,globalFilters={},measureSelection=""){
  const issues=validate(chart);
  if(issues.length)return {error:issues.join(". ")};
  const rows=allowedRows(chart,rawRows,globalFilters);
  if(!rows.length)return {empty:"Sem registros para o escopo definido no ECharts"};
  if(!isLegacy())return buildGeneric(chart,rows,globalFilters,measureSelection);
  let fields=chart.measures.filter(f=>byKey[f]);
  if(chart.measureFilterable){
   const chosen=filterValues(measureSelection);
   const matching=fields.filter(f=>chosen.includes(f));
   if(chosen.length&&matching.length)fields=matching;
  }
  const x=chart.axes.x,y=chart.axes.y,z=zMode(chart),heading=chart.axes.header;
  const headingParts=[chart.title];
  if(heading==="ano"){
   const years=[...new Set(rows.map(r=>r.ano))];
   headingParts.push(years.length===1?"Ano "+years[0]:years[0]+"–"+years.at(-1));
  }else if(heading==="bimestre"){
   const periods=[...new Set(rows.map(r=>r.bimestre))];
   headingParts.push(periods.length===1?periods[0]+"º bimestre":"Vários bimestres");
  }else if(heading==="medida")headingParts.push(fields.map(f=>byKey[f]).join(" / "));
  const header=headingParts.join(" · ");
  if(chart.type==="KPI"){
   // Não somar períodos acumulados: o valor exibido é o último registro.
   const last=rows.at(-1),field=fields[0];
   return {kind:"kpi",header,value:last[field],metric:byKey[field],period:last.ano+" / "+last.bimestre+"º bim.",
     rows,fields};
  }
  if(chart.type==="TABLE"){
   return {kind:"table",header,rows,fields};
  }
  if(chart.type==="SCATTER"){
   const ax=fields[0],ay=fields[1];
   const seriesName=byKey[ax]+" × "+byKey[ay];
   const points=rows.map(r=>[r[ax],r[ay],r.ano+" / "+r.bimestre+"º bim."])
     .filter(p=>p[0]!==null&&p[1]!==null);
   return {kind:"chart",header,rows,fields,options:{
      color:chart.palette||colors,legend:autoLegend([seriesName]),
      grid:{left:20,right:20,top:60,bottom:62,containLabel:true},
      xAxis:{type:"value",name:byKey[ax],nameLocation:"middle",nameGap:34,axisLabel:{formatter:compact}},
      yAxis:{type:"value",name:byKey[ay],nameLocation:"middle",nameGap:64,axisLabel:{formatter:compact}},
      tooltip:{trigger:"item",formatter:p=>p.value[2]+": "+money(p.value[0])+" × "+money(p.value[1])},
      series:[{type:"scatter",name:seriesName,symbolSize:12,data:points,
       label:{show:z!=="nenhum",position:"top",formatter:p=>
        z==="valor"?compact(p.value[0])+" × "+compact(p.value[1]):
        dataLabel(z,seriesName,p.value[2],p.value[1])}}]
    }};
  }
  const first=fields[0],categorical=x==="valor"?y:x;
  const chartRows=[];
  const multipleYears=new Set(rows.map(r=>r.ano)).size>1;
  for(const row of rows){
    for(const field of fields){
      const label=categorical==="bimestre"&&multipleYears?
        row.ano+" / "+row.bimestre+"º bim.":dimensionLabel(row,categorical,field);
      const value=row[field];
      if(value!==null)chartRows.push({label,value,field,row});
    }
  }
  if(chart.type==="HEATMAP"){
    const xs=[...new Set(rows.map(r=>dimensionLabel(r,x,first)))];
    const ys=[...new Set(rows.map(r=>dimensionLabel(r,y,first)))];
    const values=[];for(const r of rows){
      const i=xs.indexOf(dimensionLabel(r,x,first)),j=ys.indexOf(dimensionLabel(r,y,first));
      if(i>=0&&j>=0&&r[first]!==null)values.push([i,j,r[first]]);
    }
    if(!values.length)return {empty:"Sem valores para o mapa de calor"};
    const all=values.map(v=>v[2]);
    return {kind:"chart",header,rows,fields,options:{
      tooltip:{position:"top",formatter:p=>xs[p.value[0]]+" / "+ys[p.value[1]]+": "+money(p.value[2])},
      grid:{top:28,left:20,right:35,bottom:95,containLabel:true},
      xAxis:{type:"category",data:xs,splitArea:{show:true}},
      yAxis:{type:"category",data:ys,splitArea:{show:true}},
      // Legenda contínua automática: associa explicitamente a escala de cores à medida.
      visualMap:{show:true,min:Math.min(...all),max:Math.max(...all),calculable:true,
       text:[byKey[first]+" · maior valor","Menor valor"],textGap:10,
       orient:"horizontal",left:"center",bottom:4,inRange:{color:["#eaf4f7","#27a0a7"]}},
      series:[{type:"heatmap",name:byKey[first],data:values,
       label:{show:z!=="nenhum",formatter:p=>dataLabel(z,byKey[first],
        xs[p.value[0]]+" / "+ys[p.value[1]],p.value[2])}}]
    }};
  }
  if(!chartRows.length)return {empty:"Sem dados numéricos para o gráfico"};
  const categories=[...new Set(chartRows.map(p=>p.label))];
  const labelFor=p=>p.label;
  let series=[];
  if(chart.type==="RANKING"){
    const perCat=new Map();
    // Para campos temporais, existe uma única observação por categoria e medida.
    for(const p of chartRows.filter(p=>p.field===first)){
      if(!perCat.has(p.label)||p.row.ano>perCat.get(p.label).row.ano||
         (p.row.ano===perCat.get(p.label).row.ano&&p.row.bimestre>perCat.get(p.label).row.bimestre))
          perCat.set(p.label,p);
    }
    let ranked=[...perCat.values()].sort((a,b)=>b.value-a.value);
    if(chart.topN>0)ranked=ranked.slice(0,chart.topN);
    const labelPosition=x==="valor"?"right":"top";
    return {kind:"chart",header,rows,fields,options:{
      color:chart.palette||colors,legend:autoLegend([byKey[first]]),
      grid:{left:20,right:85,top:60,bottom:40,containLabel:true},
      xAxis:{type:"value",axisLabel:{formatter:compact}},
      yAxis:{type:"category",inverse:true,data:ranked.map(p=>p.label),
       axisLabel:{width:145,overflow:"truncate",interval:0}},
      tooltip:{trigger:"axis",valueFormatter:money,axisPointer:{type:"shadow"}},
      series:[{type:"bar",name:byKey[first],barMaxWidth:28,data:ranked.map(p=>p.value),
       label:{show:z!=="nenhum",position:"right",formatter:p=>dataLabel(z,byKey[first],
        ranked[p.dataIndex]?.label,p.value)}}]
     }};
  }
  // Evitar somas de acumulados: se o eixo usa Ano, escolher último bimestre
  // de cada ano; o escopo de bimestre fixo/filtrável já foi aplicado acima.
  let prepared=rows;
  if(categorical==="ano"&&chart.scope.bimestre.mode!=="fixed"&&
     !(chart.scope.bimestre.mode==="filterable"&&filterValues(globalFilters.bimestre).length)){
    const map=new Map();for(const r of rows)map.set(r.ano,r);prepared=[...map.values()];
  }
  let categoryValues=[];
  if(categorical==="medida")categoryValues=fields.map(f=>byKey[f]);
  else categoryValues=[...new Set(prepared.map(r=>dimensionLabel(r,categorical,fields[0])))];
  // Quando o período é um bimestre e há diversos anos, distinguir cada par.
  const useCombined=categorical==="bimestre"&&new Set(prepared.map(r=>r.ano)).size>1;
  if(useCombined)categoryValues=prepared.map(r=>r.ano+" / "+r.bimestre+"º bim.");
  const labelOf=r=>useCombined?r.ano+" / "+r.bimestre+"º bim.":dimensionLabel(r,categorical,fields[0]);
  const valueFor=(field,label)=>{
    if(categorical==="medida"){
      const last=prepared.at(-1);return field===fields.find(f=>byKey[f]===label)?last[field]:null;
    }
    const row=prepared.find(r=>labelOf(r)===label);
    return row?row[field]:null;
  };
  const horizontal=x==="valor";
  if(categorical==="medida"){
    // Cada categoria Medida recebe sua própria cor e nome na legenda.
    const latest=prepared.at(-1);
    series=fields.map((field,i)=>({
      name:byKey[field],type:chart.type==="LINE"||chart.type==="AREA"?"line":
        chart.type==="POINTS"?"scatter":"bar",
      barMaxWidth:40,symbolSize:chart.type==="POINTS"?12:undefined,
      itemStyle:{color:(chart.palette||colors)[i%(chart.palette||colors).length]},
      areaStyle:chart.type==="AREA"?{}:undefined,
      data:categoryValues.map(label=>label===byKey[field]?latest[field]:null),
      label:{show:z!=="nenhum",position:horizontal?"right":"top",
       formatter:p=>dataLabel(z,byKey[field],p.name,p.value)}
    }));
  }else series=fields.map((field,i)=>({
    name:byKey[field],type:["LINE","AREA"].includes(chart.type)?"line":
      chart.type==="POINTS"?"scatter":"bar",
    barMaxWidth:40,symbolSize:chart.type==="POINTS"?12:undefined,
    areaStyle:chart.type==="AREA"?{}:undefined,
    data:categoryValues.map(label=>{
      const v=valueFor(field,label);
      if(v===null)return null;
      return horizontal&&["LINE","AREA","POINTS"].includes(chart.type)?[v,label]:v;
    }),
    label:{show:z!=="nenhum",position:horizontal?"right":"top",
      formatter:p=>{const v=Array.isArray(p.value)?p.value[0]:p.value;
        return dataLabel(z,byKey[field],p.name,v)}}
  }));
  const categoryAxis={type:"category",data:categoryValues,
   axisLabel:{hideOverlap:true,width:120,overflow:"truncate",interval:"auto"}},
   valueAxis={type:"value",axisLabel:{formatter:compact}};
  return {kind:"chart",header,rows,fields,options:{
    color:chart.palette||colors,
    legend:autoLegend(series.map(item=>item.name)),
    tooltip:{trigger:"axis",valueFormatter:v=>money(Array.isArray(v)?v[0]:v)},
    grid:{left:20,right:28,top:60,bottom:48,containLabel:true},
    xAxis:horizontal?valueAxis:categoryAxis,
    yAxis:horizontal?categoryAxis:valueAxis,
    series
  }};
 }
 // Cubo genérico: as linhas chegam no grão das dimensões do editor e são
 // somadas aqui conforme os eixos escolhidos (medidas aditivas do manifesto).
 function buildGeneric(chart,filtered,globalFilters,measureSelection){
  let fields=chart.measures.filter(f=>byKey[f]);
  if(chart.measureFilterable){
   const chosen=filterValues(measureSelection),matching=fields.filter(f=>chosen.includes(f));
   if(chosen.length&&matching.length)fields=matching;
  }
  // contada uma vez por item (ex.: valor do empenho nos seus pagamentos): só o servidor sabe somar
  const unica=fields.find(f=>MEASURE_INFO[f]?.agg==="sum_distinct");
  if(unica)return {error:"“"+byKey[unica]+"” conta uma vez por item e só funciona no modo Pergunta. Abra o gráfico e escolha Pergunta."};
  const x=chart.axes.x,y=chart.axes.y,z=zMode(chart),heading=chart.axes.header,pal=chart.palette||colors;
  const headingParts=[chart.title];
  if(DIMENSIONS[heading]){
   const vals=sortValues([...new Set(filtered.map(r=>r[heading]))]);
   headingParts.push(vals.length===1?DIMENSIONS[heading]+" "+vals[0]:
     DIMENSIONS[heading]+": "+(vals.length>3?vals.length+" valores":vals.join(", ")));
  }else if(heading==="medida")headingParts.push(fields.map(f=>byKey[f]).join(" / "));
  const header=headingParts.join(" · ");
  if(chart.type==="KPI"){
   const total=aggregate(filtered,[])[0]||{},field=fields[0];
   return {kind:"kpi",header,value:total[field],metric:byKey[field],period:scopeSummary(chart),
     rows:[total],fields,format:MEASURE_INFO[field]?.format||"currency"};
  }
  const cat=x==="valor"?y:x;
  if(chart.type==="TABLE"){
   const by=[DIMENSIONS[x]?x:null,DIMENSIONS[y]&&y!==x?y:null].filter(Boolean);
   const dims=by.length?by:[MODEL.dimensions[0].key];
   const rows=aggregate(filtered,dims).sort((a,b)=>(b[fields[0]]??0)-(a[fields[0]]??0));
   return {kind:"table",header,rows:chart.topN>0?rows.slice(0,Math.max(chart.topN,50)):rows,fields,dims};
  }
  if(chart.type==="SCATTER"){
   const ax=fields[0],ay=fields[1],by=DIMENSIONS[heading]?heading:MODEL.dimensions[0].key;
   const pts=aggregate(filtered,[by]).map(r=>[r[ax],r[ay],r[by]]).filter(p=>p[0]!=null&&p[1]!=null);
   const seriesName=byKey[ax]+" × "+byKey[ay];
   return {kind:"chart",header,rows:filtered,fields,options:{color:pal,legend:autoLegend([seriesName]),
    grid:{left:20,right:20,top:60,bottom:62,containLabel:true},
    xAxis:{type:"value",name:byKey[ax],nameLocation:"middle",nameGap:34,axisLabel:{formatter:compact}},
    yAxis:{type:"value",name:byKey[ay],nameLocation:"middle",nameGap:64,axisLabel:{formatter:compact}},
    tooltip:{trigger:"item",formatter:p=>p.value[2]+": "+formatValue(ax,p.value[0])+" × "+formatValue(ay,p.value[1])},
    series:[{type:"scatter",name:seriesName,symbolSize:12,data:pts,label:{show:z!=="nenhum",position:"top",
     formatter:p=>dataLabel(z,seriesName,p.value[2],p.value[1])}}]}};
  }
  if(chart.type==="HEATMAP"){
   const first=fields[0],ag=aggregate(filtered,[x,y].filter(d=>DIMENSIONS[d]));
   const xs=sortValues([...new Set(ag.map(r=>r[x]))]),ys=sortValues([...new Set(ag.map(r=>r[y]))]);
   const values=ag.filter(r=>r[first]!=null).map(r=>[xs.indexOf(r[x]),ys.indexOf(r[y]),r[first]]);
   if(!values.length)return {empty:"Sem valores para o mapa de calor"};
   const all=values.map(v=>v[2]);
   return {kind:"chart",header,rows:ag,fields,options:{
    tooltip:{position:"top",formatter:p=>xs[p.value[0]]+" / "+ys[p.value[1]]+": "+formatValue(first,p.value[2])},
    grid:{top:28,left:20,right:35,bottom:95,containLabel:true},
    xAxis:{type:"category",data:xs,splitArea:{show:true}},yAxis:{type:"category",data:ys,splitArea:{show:true}},
    visualMap:{show:true,min:Math.min(...all),max:Math.max(...all),calculable:true,
     text:[byKey[first]+" · maior valor","Menor valor"],textGap:10,orient:"horizontal",left:"center",bottom:4,
     inRange:{color:["#eaf4f7","#27a0a7"]}},
    series:[{type:"heatmap",name:byKey[first],data:values,label:{show:z!=="nenhum",
     formatter:p=>dataLabel(z,byKey[first],xs[p.value[0]]+" / "+ys[p.value[1]],p.value[2])}}]}};
  }
  const horizontal=x==="valor";
  const valueAxis={type:"value",axisLabel:{formatter:compact}};
  const kind=t=>["LINE","AREA"].includes(t)?"line":t==="POINTS"?"scatter":"bar";
  if(cat==="medida"){
   const total=aggregate(filtered,[])[0]||{},cats=fields.map(f=>byKey[f]);
   const series=fields.map((f,i)=>({name:byKey[f],type:kind(chart.type),barMaxWidth:40,
    itemStyle:{color:pal[i%pal.length]},areaStyle:chart.type==="AREA"?{}:undefined,
    data:cats.map(c=>c===byKey[f]?total[f]:null),
    label:{show:z!=="nenhum",position:horizontal?"right":"top",formatter:p=>dataLabel(z,byKey[f],p.name,p.value)}}));
   const catAxis={type:"category",data:cats};
   return {kind:"chart",header,rows:[total],fields,options:{color:pal,legend:autoLegend(series.map(s=>s.name)),
    tooltip:{trigger:"axis",valueFormatter:v=>money(Array.isArray(v)?v[0]:v)},
    grid:{left:20,right:28,top:60,bottom:48,containLabel:true},
    xAxis:horizontal?valueAxis:catAxis,yAxis:horizontal?catAxis:valueAxis,series}};
  }
  if(!DIMENSIONS[cat])return {error:"Escolha uma dimensão do cubo para o eixo categórico"};
  let ag=aggregate(filtered,[cat]);
  const timeLike=/(^|_)(ano|mes|data|periodo|exercicio|competencia|semana|bimestre|trimestre|quadrimestre|semestre)(_|$)/.test(cat);
  if(chart.type==="RANKING"||!timeLike){
   ag.sort((a,b)=>(b[fields[0]]??-Infinity)-(a[fields[0]]??-Infinity));
   if(chart.topN>0)ag=ag.slice(0,chart.topN);
  }else{const order=sortValues(ag.map(r=>r[cat]));ag.sort((a,b)=>order.indexOf(a[cat])-order.indexOf(b[cat]))}
  const categories=ag.map(r=>r[cat]);
  if(chart.type==="RANKING"){
   const first=fields[0];
   return {kind:"chart",header,rows:ag,fields,options:{color:pal,legend:autoLegend([byKey[first]]),
    grid:{left:20,right:85,top:60,bottom:40,containLabel:true},xAxis:valueAxis,
    yAxis:{type:"category",inverse:true,data:categories,axisLabel:{width:145,overflow:"truncate",interval:0}},
    tooltip:{trigger:"axis",valueFormatter:v=>formatValue(first,v),axisPointer:{type:"shadow"}},
    series:[{type:"bar",name:byKey[first],barMaxWidth:28,data:ag.map(r=>r[first]),
     label:{show:z!=="nenhum",position:"right",formatter:p=>dataLabel(z,byKey[first],categories[p.dataIndex],p.value)}}]}};
  }
  const series=fields.map(f=>({name:byKey[f],type:kind(chart.type),barMaxWidth:40,
   symbolSize:chart.type==="POINTS"?12:undefined,areaStyle:chart.type==="AREA"?{}:undefined,
   data:ag.map(r=>r[f]==null?null:(horizontal&&["LINE","AREA","POINTS"].includes(chart.type)?[r[f],r[cat]]:r[f])),
   label:{show:z!=="nenhum",position:horizontal?"right":"top",
    formatter:p=>{const v=Array.isArray(p.value)?p.value[0]:p.value;return dataLabel(z,byKey[f],p.name,v)}}}));
  const categoryAxis={type:"category",data:categories,axisLabel:{hideOverlap:true,width:120,overflow:"truncate",interval:"auto"}};
  return {kind:"chart",header,rows:ag,fields,options:{color:pal,legend:autoLegend(series.map(s=>s.name)),
   tooltip:{trigger:"axis",valueFormatter:v=>formatValue(fields[0],Array.isArray(v)?v[0]:v)},
   grid:{left:20,right:28,top:60,bottom:48,containLabel:true},
   xAxis:horizontal?valueAxis:categoryAxis,yAxis:horizontal?categoryAxis:valueAxis,series}};
 }
 // ---------------------------------------------------------------- Pergunta do gráfico
 // O gráfico guarda a PERGUNTA (medidas, eixo, séries, filtros, ordem, limite); o cubo responde
 // no servidor (/cubes/<id>/ask) e aqui só se desenha a resposta. ECharts = só o visual.
 const MESES=["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"];
 const allDims=()=>(MODEL.allDimensions&&MODEL.allDimensions.length?MODEL.allDimensions:MODEL.dimensions);
 const dimLabel=k=>allDims().find(d=>d.key===k)?.label||DIMENSIONS[k]||k;
 const isQuestion=chart=>!isLegacy()&&Boolean(chart?.question);
 const yearDim=()=>allDims().find(d=>/_ano$/.test(d.key))?.key||null;
 function newQuestion(opts={}){
  const time=yearDim()||allDims()[0]?.key;
  return {measures:opts.measures||[{calc:"measure",key:MEASURES[0]?.[0]}],groupBy:opts.groupBy||(time?[time]:[]),
   splitBy:opts.splitBy||null,filters:opts.filters||{},sort:opts.sort||{by:"m0",desc:true},
   limit:{n:0,within:[],others:false,...(opts.limit||{})},pageFilters:opts.pageFilters!==false,stack:opts.stack!==false,
   skipBlank:Boolean(opts.skipBlank),...(opts.model?{model:opts.model}:{})};
 }
 function questionPayload(chart,pageFilters={}){
  const q=chart.question,filters={};
  for(const [d,v] of Object.entries(q.filters||{})){const vals=filterValues(v);if(vals.length)filters[d]=vals}
  if(q.pageFilters!==false)for(const d of Object.keys(DIMENSIONS)){
   if(filters[d])continue;const vals=filterValues(pageFilters[d]);if(vals.length)filters[d]=vals}
  const lim=q.limit||{};
  return {measures:(q.measures||[]).filter(Boolean),groupBy:(q.groupBy||[]).filter(Boolean),splitBy:q.splitBy||null,filters,
   ...(q.skipBlank?{skipBlank:true}:{}),
   sort:q.sort||{by:"m0",desc:true},
   limit:lim.n>0?{n:Number(lim.n),desc:lim.desc!==undefined?Boolean(lim.desc):!(q.sort?.by&&q.sort.desc===false),within:(lim.within||[]).filter(Boolean),others:Boolean(lim.others),
    ...(q.splitBy&&!(lim.within||[]).length?{target:"series"}:{})}:{}};
 }
 function validateQuestion(chart){
  const q=chart.question,p=[];
  if(!TYPES[chart.type])p.push("Tipo de gráfico inválido");
  if(!(q.measures||[]).length)p.push("Escolha a medida");
  for(const m of q.measures||[])if(m.calc==="distinct"&&!(m.of||[]).length)p.push("Escolha o que contar em “Nº de…”");
  const g=(q.groupBy||[]).filter(Boolean);
  if(chart.type!=="KPI"&&!g.length)p.push("Escolha a dimensão do eixo (Agrupar por)");
  if(chart.type==="KPI"&&(g.length||q.splitBy))p.push("Indicador mostra um único número: deixe Agrupar por e Séries vazios");
  if(q.splitBy&&g.includes(q.splitBy))p.push("A dimensão das séries deve ser diferente das do eixo");
  if(chart.type==="SCATTER"&&(q.measures||[]).length<2)p.push("Dispersão exige duas medidas");
  if(chart.type==="HEATMAP"&&!q.splitBy&&g.length<2)p.push("Mapa de calor precisa de duas dimensões (eixo + séries)");
  const w=(q.limit?.within||[]).filter(Boolean);
  if(w.length&&w.length>=g.length)p.push("“Dentro de cada” precisa de mais um nível no eixo");
  return p;
 }
 function fmtBy(format,v){
  if(v==null)return "";
  if(format==="percent")return (v*100).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%";
  if(format==="number")return Number(v).toLocaleString("pt-BR",{maximumFractionDigits:0});
  return money(v);
 }
 const compactBy=(format,v)=>format==="percent"?fmtBy(format,v):compact(Number(v)||0);
 function describeQuestion(q){
  const med=(q.measures||[]).map(m=>m.calc==="count"?"Lançamentos":m.calc==="distinct"?"Nº de "+(m.of||[]).map(dimLabel).join(" + "):
   (m.calc==="avg"?"Média de ":"")+(byKey[m.key]||m.key)+(m.share?" (% do total)":"")).join(" e ");
  const lim=q.limit||{},g=(q.groupBy||[]).filter(Boolean),w=(lim.within||[]).filter(Boolean);
  const partes=[med||"(sem medida)"];
  if(g.length)partes.push("por "+g.map(dimLabel).join(" › "));
  if(q.splitBy)partes.push("em séries por "+dimLabel(q.splitBy));
  if(q.skipBlank)partes.push("sem valores em branco");
  const f=Object.entries(q.filters||{}).filter(([,v])=>filterValues(v).length);
  if(f.length)partes.push("só "+f.map(([d,v])=>dimLabel(d)+" = "+filterValues(v).join(", ")).join("; "));
  const menores=lim.desc!==undefined?lim.desc===false:Boolean(q.sort?.by&&q.sort.desc===false);
  if(lim.n>0)partes.push((menores?"os "+lim.n+" menores":"os "+lim.n+" maiores")+
   (w.length?" dentro de cada "+w.map(dimLabel).join(" › "):q.splitBy?" "+dimLabel(q.splitBy):"")+(lim.others?", resto em “Demais”":""));
  return partes.join(" · ");
 }
 function buildQuestion(chart,res){
  const q=chart.question,z=zMode(chart),pal=chart.palette||colors,meds=res.measures||[],rows=res.rows||[];
  const filtros=Object.entries(q.filters||{}).filter(([,v])=>filterValues(v).length).map(([d,v])=>dimLabel(d)+" "+filterValues(v).join(", "));
  const header=[chart.title,...filtros].join(" · ");
  if(!rows.length)return {empty:"Sem dados para esta pergunta (verifique os filtros)."};
  const lab=(r,d)=>{const info=res.dimensions.find(x=>x.key===d);const v=r[d]==null||r[d]===""?"(não informado)":String(r[d]);
   if(/_mesdoano$/.test(d)&&MESES[Number(v)-1])return MESES[Number(v)-1];
   if(/_mes$/.test(d)&&/^\d{4}-\d{2}$/.test(v))return MESES[Number(v.slice(5))-1]+"/"+v.slice(0,4);
   return info?.desc&&r[info.desc]&&v!=="Demais"?v+" — "+r[info.desc]:v};
  const g=res.groupBy||[],sp=res.splitBy,m0=meds[0],fmt0=v=>fmtBy(m0.format,v);
  const catOf=r=>g.map(d=>lab(r,d)).join(" · ");
  const base={kind:"chart",header,rows,fields:meds.map(m=>m.id),warnings:res.warnings||[],truncated:res.truncated};
  if(chart.type==="KPI")return {kind:"kpi",header,value:rows[0][m0.id],metric:m0.label,period:filtros.join(" · ")||"Total do escopo",
   text:fmt0(rows[0][m0.id]),rows,fields:[m0.id]};
  if(chart.type==="TABLE"){
   const cols=[...g,...(sp?[sp]:[])];
   return {kind:"table",header,rows:rows.map(r=>{const o={};for(const d of cols)o[d]=lab(r,d);for(const m of meds)o[m.id]=fmtBy(m.format,r[m.id]);return o}),
    columns:[...cols.map(d=>({key:d,label:dimLabel(d)})),...meds.map(m=>({key:m.id,label:m.label,num:true}))],textRows:true};
  }
  const lbl=(name,cat,v,f)=>z==="medida"?name:z==="rotulo"?cat:z==="valor"?compactBy(f,v):"";
  const valueAxis={type:"value",axisLabel:{formatter:v=>compactBy(m0.format,v)}};
  const tooltipFmt=v=>fmt0(Array.isArray(v)?v[0]:v);
  if(chart.type==="SCATTER"){
   const m1=meds[1];
   const pts=rows.map(r=>[r[m0.id],r[m1.id],catOf(r)]).filter(p=>p[0]!=null&&p[1]!=null);
   return {...base,options:{color:pal,grid:{left:20,right:20,top:40,bottom:50,containLabel:true},
    xAxis:{type:"value",name:m0.label,nameLocation:"middle",nameGap:30,axisLabel:{formatter:v=>compactBy(m0.format,v)}},
    yAxis:{type:"value",name:m1.label,nameLocation:"middle",nameGap:60,axisLabel:{formatter:v=>compactBy(m1.format,v)}},
    tooltip:{trigger:"item",formatter:p=>p.value[2]+": "+fmtBy(m0.format,p.value[0])+" × "+fmtBy(m1.format,p.value[1])},
    series:[{type:"scatter",symbolSize:12,data:pts,label:{show:z!=="nenhum",position:"top",formatter:p=>lbl(m0.label,p.value[2],p.value[1],m1.format)}}]}};
  }
  const horizontal=["RANKING","HORIZONTAL"].includes(chart.type);
  const kind=["LINE","AREA"].includes(chart.type)?"line":chart.type==="POINTS"?"scatter":"bar";
  const cats=[];for(const r of rows){const c=catOf(r);if(!cats.includes(c))cats.push(c)}
  if(sp){
   const order=[...(res.series||[])];
   for(const r of rows){const s=String(r[sp]);if(!order.includes(s))order.push(s)}
   if(!(res.series||[]).length&&/_(ano|semestre|quadrimestre|trimestre|bimestre|mes|semana|\w+doano|diadomes|diadasemana)$/.test(sp))order.sort();  // anos e meses em ordem
   if(order.includes("Demais"))order.push(order.splice(order.indexOf("Demais"),1)[0]);
   const names=order.map(s=>{const r=rows.find(x=>String(x[sp])===s);return r?lab(r,sp):s});
   // ordem natural de séries de tempo (2024, 2025, 2026) quando não há limite por tamanho
   if(chart.type==="HEATMAP"){
    const vals=rows.map(r=>[cats.indexOf(catOf(r)),order.indexOf(String(r[sp])),r[m0.id]]).filter(v=>v[2]!=null);
    const all=vals.map(v=>v[2]);
    return {...base,options:{tooltip:{formatter:p=>cats[p.value[0]]+" / "+names[p.value[1]]+": "+fmt0(p.value[2])},
     grid:{top:20,left:20,right:30,bottom:90,containLabel:true},xAxis:{type:"category",data:cats},yAxis:{type:"category",data:names},
     visualMap:{min:Math.min(...all),max:Math.max(...all),calculable:true,orient:"horizontal",left:"center",bottom:4,inRange:{color:["#eaf4f7","#27a0a7"]}},
     series:[{type:"heatmap",data:vals,label:{show:z!=="nenhum",formatter:p=>lbl(m0.label,cats[p.value[0]],p.value[2],m0.format)}}]}};
   }
   const empilha=q.stack!==false&&["BAR","HORIZONTAL","RANKING","AREA"].includes(chart.type);
   // vários valores + séries: uma série por (valor × série); cada valor empilha na sua própria coluna
   const idx=new Map(rows.map(r=>[catOf(r)+"\u0001"+String(r[sp]),r]));
   const series=meds.flatMap((m,mi)=>order.map((s,i)=>{const nome=meds.length>1?m.label+" · "+names[i]:names[i];
    return {name:nome,type:kind,stack:empilha?"s"+mi:undefined,barMaxWidth:44,areaStyle:chart.type==="AREA"?{}:undefined,
    emphasis:{focus:"series"},itemStyle:s==="Demais"?{color:"#b8c2cc"}:undefined,
    data:cats.map(c=>{const r=idx.get(c+"\u0001"+s);return r?r[m.id]:null}),
    label:{show:z!=="nenhum",position:empilha?"inside":horizontal?"right":"top",formatter:p=>lbl(nome,p.name,p.value,m.format)}}}));
   const catAxis={type:"category",data:cats,inverse:horizontal,axisLabel:{hideOverlap:true,width:140,overflow:"truncate"}};
   return {...base,options:{color:pal,legend:autoLegend(series.map(x=>x.name)),tooltip:{trigger:"axis",axisPointer:{type:"shadow"},valueFormatter:tooltipFmt},
    grid:{left:20,right:28,top:60,bottom:40,containLabel:true},xAxis:horizontal?valueAxis:catAxis,yAxis:horizontal?catAxis:valueAxis,series}};
  }
  const series=meds.map((m,i)=>({name:m.label,type:kind,barMaxWidth:40,areaStyle:chart.type==="AREA"?{}:undefined,
   yAxisIndex:!horizontal&&i>0&&m.format!==m0.format?1:0,xAxisIndex:horizontal&&i>0&&m.format!==m0.format?1:0,
   data:rows.map(r=>r[m.id]),itemStyle:undefined,
   label:{show:z!=="nenhum",position:horizontal?"right":"top",formatter:p=>lbl(m.label,p.name,p.value,m.format)}}));
  // Demais em cinza
  const idxDemais=cats.findIndex(c=>c.split(" · ").includes("Demais"));
  if(idxDemais>=0)for(const s of series)s.data=s.data.map((v,i)=>i===idxDemais?{value:v,itemStyle:{color:"#b8c2cc"}}:v);
  const outro=meds.find((m,i)=>i>0&&m.format!==m0.format);
  const vAxes=outro?[valueAxis,{type:"value",axisLabel:{formatter:v=>compactBy(outro.format,v)},splitLine:{show:false}}]:valueAxis;
  const catAxis={type:"category",data:cats,inverse:horizontal,axisLabel:{hideOverlap:true,width:horizontal?210:150,overflow:"truncate",interval:horizontal?0:"auto"}};
  return {...base,options:{color:pal,legend:autoLegend(series.map(s=>s.name)),
   tooltip:{trigger:"axis",axisPointer:{type:"shadow"},formatter:ps=>{const a=Array.isArray(ps)?ps:[ps];
    return a[0]?.name+"<br>"+a.map(p=>p.marker+p.seriesName+": "+fmtBy(meds[p.seriesIndex]?.format,Array.isArray(p.value)?p.value[0]:(p.value?.value??p.value))).join("<br>")}},
   grid:{left:20,right:horizontal?85:28,top:60,bottom:40,containLabel:true},
   xAxis:horizontal?vAxes:catAxis,yAxis:horizontal?catAxis:vAxes,series}};
 }
 function scopeSummary(chart){
  const fixed=scopeDims().filter(d=>chart.scope?.[d]?.mode==="fixed").map(d=>DIMENSIONS[d]+" "+chart.scope[d].fixed);
  return fixed.length?fixed.join(" · "):"Total do escopo";
 }
 const somavel=k=>(MEASURE_INFO[k]?.agg||"sum")==="sum";
 return {somavel,isQuestion,newQuestion,questionPayload,validateQuestion,buildQuestion,describeQuestion,allDims,dimLabel,fmtBy,yearDim,
   MEASURES,byKey,DIMENSIONS,AXES,TYPES,colors,money,compact,normalizedRows,
   createChart,validate,zMode,filterValues,allowedRows,allowedOptions,allowedMeasures,fixedBadge,build,
   configure,model,scopeDims,isLegacy,aggregate,formatValue,sortValues};
});
