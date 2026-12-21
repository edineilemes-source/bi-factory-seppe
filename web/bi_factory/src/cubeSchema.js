/* Esquema estrela a partir do catálogo (campos com tipo/dimensão) e, se houver, do cubo construído.
 * Separa com clareza: tabela fato (chaves + medidas) × dimensões (chave + descrição) × Tempo.
 * Função pura: usada no desenho da etapa 6 e testada em scripts/test_cube_schema.mjs. */

export const LIMITE_FILTRO = 400;

export function esquema(campos, man) {
  const card = {};
  for (const d of man?.dimensions || []) {
    // a dimensão "principal" de cada coluna (a data tem Ano/Mês derivados; fica a cardinalidade da data)
    if (d.kind === "tempo" && /_(ano|mes)$/.test(d.key)) continue;
    if (d.kind === "derivada") continue;
    card[d.source] = d.cardinality;
  }
  const dims = new Map(), tempos = [], medidas = [], fora = [], avisos = [];
  for (const c of campos || []) {
    const nome = c.nome_claro || c.coluna;
    if (c.tipo === "valor") medidas.push({ coluna: c.coluna, nome, agg: "soma" });
    else if (c.tipo === "data") tempos.push({ coluna: c.coluna, nome, valores: card[c.coluna] });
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
  const tempo = tempos.map((t, i) => ({
    nome: tempos.length > 1 ? `Tempo — ${t.nome}` : "Tempo", tipo: "tempo",
    chave: t, chaveTipo: "data", descricoes: [], extras: [], valores: t.valores,
    niveis: ["Ano", "Mês", "Data"], principal: i === 0,
  }));
  if (tempos.length > 1) avisos.push(`Há ${tempos.length} datas; cada uma vira uma dimensão Tempo própria.`);
  if (!medidas.length) avisos.push("Nenhum campo é valor a somar: o cubo precisa de ao menos uma medida.");
  const todas = [...tempo, ...dimensoes];
  return {
    fato: {
      chaves: todas.map(d => ({ dimensao: d.nome, coluna: d.chave?.coluna, nome: d.chave?.nome, tipo: d.chaveTipo })),
      medidas: [...medidas, { coluna: null, nome: "Lançamentos", agg: "contagem" }],
    },
    dimensoes: todas, fora, avisos,
    ok: medidas.length > 0,
  };
}

/* Onde cada campo vai parar, em palavras (coluna "Fica no cubo como"). */
export function destino(c) {
  if (c.tipo === "valor") return "Tabela fato · medida (somada)";
  if (c.tipo === "data") return "Dimensão Tempo · chave (Ano › Mês › Data)";
  if (c.tipo === "codigo") return `Dimensão ${c.dimensao || "?"} · chave (código)`;
  if (c.tipo === "descricao") return `Dimensão ${c.dimensao || "?"} · descrição`;
  if (c.tipo === "documento") return `Dimensão ${c.dimensao || "?"} · chave (CPF/CNPJ mascarado)`;
  return "Fora do cubo";
}
