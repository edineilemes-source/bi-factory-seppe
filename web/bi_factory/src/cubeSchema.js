/* Esquema estrela a partir do catálogo (campos com tipo/dimensão) e, se houver, do cubo construído.
 * Separa com clareza: tabela fato (chaves + medidas) × dimensões (chave + descrição) × Tempo.
 * Função pura: usada no desenho da etapa 6 e testada em scripts/test_cube_schema.mjs. */

export const LIMITE_FILTRO = 400;

/* Ano, Mês e Dia em colunas separadas formam uma data só (mesma regra de core/cube/tempo.py).
 * Com o cubo construído vale o que o servidor juntou; antes disso, a prévia usa o nome das colunas. */
const PARTES = { ano: ["ano", "exercicio"], mes: ["mes", "competencia"], dia: ["dia"],
  bimestre: ["bimestre"], trimestre: ["trimestre"], quadrimestre: ["quadrimestre"], semestre: ["semestre"] };
/* Do menor grão para o maior: atributos da única tabela Tempo. */
export const NIVEIS_TEMPO = ["Dia", "Semana", "Mês", "Bimestre", "Trimestre", "Quadrimestre", "Semestre", "Ano"];
const RE_NIVEL = /_(ano|semestre|quadrimestre|trimestre|bimestre|mes|semana|\w+doano|diadomes|diadasemana)$/;
const LIGACAO = ["de", "do", "da", "dos", "das"];
export function juntarTempo(tempos, man) {
  const palavras = c => (String(c).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().match(/[a-z0-9]+/g) || []);
  let grupos = [];
  if (man?.time_parts) grupos = man.time_parts.map(t => t.columns.filter(c => tempos.some(x => x.coluna === c))).filter(g => g.length);
  if (!grupos.length) {
    const porResto = new Map(), todos = Object.values(PARTES).flat();
    for (const t of tempos) {
      const ps = palavras(t.coluna), parte = Object.keys(PARTES).find(p => ps.some(w => PARTES[p].includes(w)));
      if (!parte) continue;
      const k = ps.filter(w => !todos.includes(w) && !LIGACAO.includes(w)).join(" ");
      const g = porResto.get(k) || {}; g[parte] ??= t.coluna; porResto.set(k, g);
    }
    const comAno = [...porResto.values()].filter(g => g.ano);
    if (comAno.length === 1) for (const g of porResto.values()) if (!g.ano) for (const p in g) comAno[0][p] ??= g[p];
    grupos = comAno.map(g => ["ano", "mes", "dia", "bimestre", "trimestre", "quadrimestre", "semestre"].map(p => g[p]).filter(Boolean));
  }
  const out = [], feitos = new Set();
  for (const t of tempos) {
    if (feitos.has(t.coluna)) continue;
    const g = grupos.find(x => x.includes(t.coluna));
    if (!g) { out.push(t); continue; }
    g.forEach(c => feitos.add(c));
    const coluna = g.join(" + "), ano = tempos.find(x => x.coluna === g[0]);
    const pronto = man?.time_parts?.find(t => t.columns.join(" + ") === coluna);
    const m = /^\s*(?:ano|exerc[ií]cio)(?=\s|$)\s*(.*)$/i.exec(ano?.nome || "");
    const d = (man?.dimensions || []).find(x => x.source === coluna && !RE_NIVEL.test(x.key));
    out.push({ coluna, nome: pronto?.label || ("Data " + (m ? m[1] : "")).trim(), valores: d?.cardinality });
  }
  return out;
}

export function esquema(campos, man) {
  const card = {};
  for (const d of man?.dimensions || []) {
    // a dimensão "principal" de cada coluna (a data tem Ano/Mês derivados; fica a cardinalidade da data)
    if (d.kind === "tempo" && RE_NIVEL.test(d.key)) continue;
    if (d.kind === "derivada") continue;
    card[d.source] = d.cardinality;
  }
  const dims = new Map(), datas = [], medidas = [], fora = [], avisos = [];
  for (const c of campos || []) {
    const nome = c.nome_claro || c.coluna;
    if (c.tipo === "valor") medidas.push({ coluna: c.coluna, nome, agg: "soma" });
    else if (c.tipo === "data") datas.push({ coluna: c.coluna, nome, valores: card[c.coluna] });
    else if (["codigo", "descricao", "documento"].includes(c.tipo)) {
      const dn = (c.dimensao || "").trim() || "(sem nome)";
      if (!dims.has(dn)) dims.set(dn, { nome: dn, codigo: [], descricao: [], documento: [] });
      dims.get(dn)[c.tipo].push({ coluna: c.coluna, nome, valores: card[c.coluna] });
    } else fora.push({ coluna: c.coluna, nome });
  }
  const dimensoes = [...dims.values()].map(d => {
    const chave = d.codigo[0] || d.documento[0] || d.descricao[0];
    const chaveTipo = d.codigo[0] ? "codigo" : d.documento[0] ? "documento" : "descricao";
    const descricoes = d.descricao.filter(x => x !== chave);
    const extras = [...d.codigo.slice(1), ...d.documento.slice(chaveTipo === "documento" ? 1 : 0)];
    const valores = chave?.valores;
    const a = [];
    if (chaveTipo === "descricao") a.push(`${d.nome}: não tem código; a própria descrição faz o papel de chave.`);
    if (chaveTipo === "codigo" && !descricoes.length) a.push(`${d.nome}: só tem código; nos painéis aparece o código, sem nome.`);
    if (d.codigo.length > 1) a.push(`${d.nome}: tem ${d.codigo.length} campos de código; só o primeiro é a chave.`);
    if (valores > LIMITE_FILTRO) a.push(`${d.nome}: ${valores.toLocaleString("pt-BR")} valores; fica fora dos filtros do editor (consultável em tabelas).`);
    avisos.push(...a);
    return {
      nome: d.nome, tipo: chaveTipo === "documento" ? "documento" : "dimensao",
      chave, chaveTipo, descricoes, extras, valores,
      atributos: chaveTipo === "documento" ? ["Tipo de pessoa (física/jurídica)"] : [],
    };
  });
  const tempos = juntarTempo(datas, man);
  // uma dimensão Tempo só: cada data da fato é uma chave para a mesma tabela
  const nomesNiveis = new Set((man?.dimensions || []).filter(d => d.nivel && !d.virtual).map(d => d.nivel_nome === "Data" ? "Dia" : d.nivel_nome));
  const tempo = tempos.length ? [{
    nome: "Tempo", tipo: "tempo", chave: tempos[0], chaves: tempos, chaveTipo: "data", descricoes: [], extras: [],
    valores: tempos.length === 1 ? tempos[0].valores : undefined,
    niveis: nomesNiveis.size ? NIVEIS_TEMPO.filter(n => nomesNiveis.has(n)) : NIVEIS_TEMPO,
  }] : [];
  if (tempos.length > 1) avisos.push(`A fato tem ${tempos.length} datas; todas usam a mesma dimensão Tempo, cada uma com a sua chave.`);
  if (!medidas.length) avisos.push("Nenhum campo é valor a somar: o cubo precisa de ao menos uma medida.");
  avisos.push(...(man?.warnings || []));
  const todas = [...tempo, ...dimensoes];
  return {
    fato: {
      chaves: todas.flatMap(d => (d.chaves || [d.chave]).map(k => ({ dimensao: d.nome, coluna: k?.coluna, nome: k?.nome, tipo: d.chaveTipo }))),
      medidas: [...medidas, { coluna: null, nome: "Lançamentos", agg: "contagem" }],
    },
    dimensoes: todas, fora, avisos,
    ok: medidas.length > 0,
  };
}

/* Onde cada campo vai parar, em palavras (coluna "Fica no cubo como"). */
export function destino(c) {
  if (c.tipo === "valor") return "Tabela fato · medida (somada)";
  if (c.tipo === "data") return "Chave para a dimensão Tempo (uma tabela só)";
  if (c.tipo === "codigo") return `Dimensão ${c.dimensao || "?"} · chave (código)`;
  if (c.tipo === "descricao") return `Dimensão ${c.dimensao || "?"} · descrição`;
  if (c.tipo === "documento") return `Dimensão ${c.dimensao || "?"} · chave (CPF/CNPJ mascarado)`;
  return "Fora do cubo";
}

/* Desenho de qualquer cubo já construído (inclusive o integrado), a partir do manifesto.
 * No integrado, cada campo diz de que cubo (datamart) veio e as medidas ficam separadas por cubo. */
export function esquemaDoCubo(man) {
  const papel = m => m.papel === "medida" ? "valor" : m.papel === "tempo" ? "data" : m.papel === "chave" ? "documento"
    : m.papel === "ignorar" ? "nao_usar" : m.parte === "descricao" ? "descricao" : "codigo";
  const dm = new Set(man?.integracao?.chaves_datamart || []);  // chaves dos datamarts: ficam na fato, não são dimensões
  const campos = (man?.mapping || []).filter(m => !dm.has(m.coluna)).map(m => ({ coluna: m.coluna, nome_claro: m.label, tipo: papel(m), dimensao: m.grupo || m.label }));
  const esq = esquema(campos, man), int = man?.integracao;
  const cont = (man?.measures || []).find(m => m.key === "lancamentos")?.label;
  const linhas = esq.fato.medidas.find(m => m.agg === "contagem");
  if (cont && linhas) linhas.nome = cont;
  for (const m of esq.fato.medidas) if ((man?.measures || []).some(x => x.agg === "sum_distinct" && x.label === m.nome)) m.agg = "unica";
  for (const m of man?.measures || []) if (m.agg === "sum_expr") esq.fato.medidas.push({ coluna: null, nome: m.label, agg: "calculo" });
  if (!int) return esq;
  // cubos feitos antes de o manifesto guardar a origem: a conciliação diz de qual cubo é cada medida
  const de = int.origem_campos || Object.fromEntries((int.conciliacao || []).map(c => [c.medida, c.cubo]));
  for (const d of esq.dimensoes) if (d.tipo !== "tempo") d.origem = de[d.chave?.coluna];
  const grupos = new Map();
  for (const m of esq.fato.medidas) {
    const o = m.agg === "soma" || m.agg === "unica" ? de[m.coluna] || "Contagens" : "Do cubo integrado";
    if (!grupos.has(o)) grupos.set(o, []);
    grupos.get(o).push(m);
  }
  esq.fato.chavesDatamart = [...dm];
  esq.fato.grupos = [...grupos].map(([origem, medidas]) => ({ origem, medidas }));
  return esq;
}

/* Como os cubos se ligam. Cubos integrados antigos não guardavam o desenho: monta com o que houver. */
export function ligacoesDoCubo(man) {
  const i = man?.integracao;
  if (!i) return null;
  if (i.desenho) return i.desenho;
  const rot = k => (man.dimensions || []).find(d => d.key === k)?.label || k;
  const med = t => (i.conciliacao || []).filter(c => c.cubo === t).map(c => c.medida);
  return {
    principal: { nome: i.principal?.name, tipo: i.principal?.tipo, itens: i.itens, medidas: med(i.principal?.tipo) },
    ligados: (i.ligados || [i.ligado]).filter(Boolean).map(l => {
      const x = (i.ligacao || []).find(y => y.tipo === l.tipo) || {};
      return { nome: l.name, tipo: l.tipo, ligadas: x.ligadas, fora: x.fora, medidas: med(l.tipo), chaves: (i.chave || []).map(k => [rot(k)]),
        tempo: i.tempo ? [null, null, { dia: "dia", mes: "mês", ano: "ano" }[i.tempo.nivel]] : null };
    }),
  };
}
