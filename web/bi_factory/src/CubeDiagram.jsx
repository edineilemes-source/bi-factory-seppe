import React from "react";

/* Desenho do cubo (esquema estrela): tabela fato no centro, dimensões em volta.
 * Cada caixa diz o que é: TABELA FATO (chaves + medidas), DIMENSÃO (chave + descrição), DIMENSÃO TEMPO. */
const W = 1060, BOX = 300, FATO = 340, LINHA = 21, TOPO = 46, GAP = 22;
const COR = {
  fato: ["#1e3a8a", "#eef2ff"], dimensao: ["#166534", "#f0fdf4"], tempo: ["#6b21a8", "#faf5ff"], documento: ["#9a3412", "#fff7ed"],
};
const cortar = (t, n) => { t = String(t ?? ""); return t.length > n ? t.slice(0, n - 1) + "…" : t; };
const num = n => n == null ? "" : Number(n).toLocaleString("pt-BR");

function linhasDim(d) {
  const L = [];
  const chave = d.chaveTipo === "data" ? "Chave (data)" : d.chaveTipo === "documento" ? "Chave (CPF/CNPJ)" : d.chaveTipo === "codigo" ? "Chave (código)" : "Chave (descrição)";
  for (const k of d.chaves || [d.chave]) L.push(["🔑", chave, k?.nome, k?.coluna]);
  for (const x of d.descricoes) L.push(["📝", "Descrição", x.nome, x.coluna]);
  for (const x of d.extras) L.push(["·", "Outro código", x.nome, x.coluna]);
  if (d.niveis) for (let i = 0; i < d.niveis.length; i += 3) L.push(["↳", i ? "…" : "Níveis", d.niveis.slice(i, i + 3).join(" › ")]);
  for (const a of d.atributos || []) L.push(["↳", "Atributo", a]);
  if (d.valores != null) L.push(["#", "Valores", num(d.valores)]);
  return L;
}

function Caixa({ x, y, w, titulo, subtitulo, linhas, cor, secoes }) {
  const [forte, fundo] = cor;
  const corpo = secoes ? secoes.reduce((n, s) => n + 1 + s.linhas.length, 0) : linhas.length;
  const h = TOPO + corpo * LINHA + 12;
  let yy = y + TOPO + 16;
  const cabe = Math.floor((w - 24) / 6.9);  // caracteres que cabem na largura da caixa
  const linha = ([ic, rot, val, col]) => {
    const resto = Math.max(8, cabe - rot.length - 4);
    const v = cortar(val, resto);
    const mostraCol = col && col !== val && v.length + col.length + 3 <= resto;
    const el = <text key={rot + yy} x={x + 12} y={yy} fontSize="12.5" fill="#1f2937">
      <tspan fontWeight="700">{ic} {rot}: </tspan><tspan>{v}</tspan>
      {mostraCol && <tspan fill="#6b7280" fontSize="11"> ({col})</tspan>}
      <title>{rot}: {val}{col ? ` — coluna ${col}` : ""}</title></text>;
    yy += LINHA; return el;
  };
  return <g>
    <rect x={x} y={y} width={w} height={h} rx="10" fill={fundo} stroke={forte} strokeWidth="1.5" />
    <rect x={x} y={y} width={w} height={TOPO - 6} rx="10" fill={forte} />
    <rect x={x} y={y + TOPO - 16} width={w} height={10} fill={forte} />
    <text x={x + 12} y={y + 15} fontSize="10.5" fill="#fff" opacity=".85" fontWeight="700" letterSpacing=".06em">{subtitulo}</text>
    <text x={x + 12} y={y + 33} fontSize="14.5" fill="#fff" fontWeight="700">{cortar(titulo, Math.floor((w - 24) / 8.2))}</text>
    {secoes ? secoes.map(s => {
      const cab = <text key={"s" + s.titulo} x={x + 12} y={yy} fontSize="11" fill={forte} fontWeight="700" letterSpacing=".04em">{s.titulo.toUpperCase()}</text>;
      yy += LINHA;
      return <g key={s.titulo}>{cab}{s.linhas.map(linha)}</g>;
    }) : linhas.map(linha)}
  </g>;
}

const sub = d => d.tipo === "tempo" ? "DIMENSÃO TEMPO" : "DIMENSÃO" + (d.origem ? " · " + cortar(d.origem, 24).toUpperCase() : "");

export function alturaCaixa(n) { return TOPO + n * LINHA + 12; }

export default function CubeDiagram({ esq, titulo }) {
  const dims = esq.dimensoes;
  const fatoSecoes = [
    ...(esq.fato.chavesDatamart?.length ? [{ titulo: "Chaves dos datamarts", linhas: esq.fato.chavesDatamart.map(k => ["🔑", "Chave", k.replace(/^Chave: /, "")]) }] : []),
    { titulo: "Chaves (ligam às dimensões)", linhas: esq.fato.chaves.map(k => ["→", k.dimensao, k.nome, k.coluna]) },
    ...(esq.fato.grupos || [{ medidas: esq.fato.medidas }]).map(g => ({ titulo: g.origem ? "Medidas · " + g.origem : "Medidas (valores)", linhas: g.medidas.map(m =>
      [["soma", "unica"].includes(m.agg) ? "Σ" : m.agg === "calculo" ? "=" : "#", m.agg === "soma" ? "Soma" : m.agg === "unica" ? "1 vez por item" : m.agg === "calculo" ? "Cálculo" : "Contagem", m.nome, m.coluna]) })),
  ];
  const hFato = alturaCaixa(fatoSecoes.reduce((n, s) => n + 1 + s.linhas.length, 0));
  const esq_ = [], dir = [];
  dims.forEach((d, i) => (i % 2 ? dir : esq_).push(d));
  const coluna = (lista) => { let y = 0; return lista.map(d => { const h = alturaCaixa(linhasDim(d).length); const r = { d, y, h }; y += h + GAP; return r; }); };
  const L = coluna(esq_), R = coluna(dir);
  const hCol = l => l.length ? l[l.length - 1].y + l[l.length - 1].h : 0;
  const H = Math.max(hFato, hCol(L), hCol(R)) + 20;
  const off = l => (H - hCol(l)) / 2;
  const xF = (W - FATO) / 2, yF = (H - hFato) / 2;
  const xL = 0, xR = W - BOX;
  return <svg role="img" aria-label={"Desenho do cubo: tabela fato com " + esq.fato.medidas.length + " medidas e " + dims.length + " dimensões"}
    viewBox={`0 -6 ${W} ${H + 12}`} style={{ width: "100%", maxWidth: W, height: "auto", display: "block", margin: "0 auto" }}>
    {L.map(({ d, y, h }) => <line key={"l" + d.nome} x1={xL + BOX} y1={off(L) + y + h / 2} x2={xF} y2={yF + hFato / 2} stroke="#94a3b8" strokeWidth="1.5" />)}
    {R.map(({ d, y, h }) => <line key={"r" + d.nome} x1={xR} y1={off(R) + y + h / 2} x2={xF + FATO} y2={yF + hFato / 2} stroke="#94a3b8" strokeWidth="1.5" />)}
    {L.map(({ d, y }) => <Caixa key={d.nome} x={xL} y={off(L) + y} w={BOX} titulo={d.nome} subtitulo={sub(d)} linhas={linhasDim(d)} cor={COR[d.tipo]} />)}
    {R.map(({ d, y }) => <Caixa key={d.nome} x={xR} y={off(R) + y} w={BOX} titulo={d.nome} subtitulo={sub(d)} linhas={linhasDim(d)} cor={COR[d.tipo]} />)}
    <Caixa x={xF} y={yF} w={FATO} titulo={titulo || "Fato"} subtitulo="TABELA FATO" secoes={fatoSecoes} cor={COR.fato} />
  </svg>;
}

/* Os datamarts à esquerda e, à direita, a tabela fato NOVA que recebe as chaves e as medidas deles.
 * Os datamarts não mudam; o principal decide o que entra. */
export function LinkDiagram({ lig, nome }) {
  const p = lig.principal, WL = 520, WD = 400, xD = W - WD;
  const linhasP = [["✓", "Entram todos", p.linhas != null ? `${num(p.linhas)} lançamentos` : `${num(p.itens)} itens`], ...(p.medidas || []).map(m => ["Σ", "Medida", m])];
  const linhasL = l => [
    ...(l.chaves || []).map(([a, b]) => ["🔑", "Chave", b ? `${b} = ${a} (${p.tipo})` : a]),
    ...(l.tempo ? [["📅", "E pelo tempo", `mesmo ${l.tempo[2]}`]] : []),
    ...(l.ligadas != null ? [["✓", `Com ${String(p.tipo).toLowerCase()}`, `${num(l.ligadas)} · fora: ${num(l.fora)}`]] : []),
    ...(l.p_com != null ? [["·", `${p.tipo} que encontrou`, `${num(l.p_com)} de ${num(p.linhas)}`]] : []),
    ...(l.medidas || []).map(m => ["Σ", "Medida", m])];
  const caixas = [{ t: p.nome, sub: "DATAMART PRINCIPAL · DECIDE O QUE ENTRA", ls: linhasP, cor: ["#0f766e", "#ecfdf5"] },
    ...lig.ligados.map(l => ({ t: l.nome, sub: "DATAMART", ls: linhasL(l), cor: ["#475569", "#f8fafc"] }))];
  let y = 0;
  for (const c of caixas) { c.h = alturaCaixa(c.ls.length); c.y = y; y += c.h + GAP; }
  const tipos = [p, ...lig.ligados];
  const f = lig.fato, unica = f ? "1 vez por item" : "Soma";  // fato do principal: mostra os campos que ela guarda
  const secoes = f ? [
    { titulo: `Chaves (vêm do ${p.tipo})`, linhas: f.chaves.map(([c, o]) => ["🔑", o === "opcional" ? "Opcional" : "Chave", c]) },
    ...(f.outros?.length ? [{ titulo: `Outros campos do ${p.tipo}`, linhas: f.outros.map(c => ["·", "Campo", c]) }] : []),
    ...lig.ligados.map(l => ({ titulo: `Buscado em ${l.tipo}`, linhas: [...f.trazidos.filter(t => t[1] === l.tipo).map(([c]) => ["↙", "Campo", c]), ...(l.medidas || []).map(m => ["Σ", unica, m])] })),
    { titulo: `Medidas · ${p.tipo}`, linhas: (p.medidas || []).map(m => ["Σ", "Soma", m]) },
  ] : [{ titulo: "Chaves dos datamarts", linhas: tipos.map(x => ["🔑", "Chave", x.tipo]) },
    ...tipos.filter(x => x.medidas?.length).map(x => ({ titulo: "Medidas · " + x.tipo, linhas: x.medidas.map(m => ["Σ", "Soma", m]) }))];
  const hE = y - GAP, hF = alturaCaixa(secoes.reduce((n, s) => n + 1 + s.linhas.length, 0)), H = Math.max(hE, hF), oE = (H - hE) / 2, yF = (H - hF) / 2;
  return <svg role="img" aria-label={`Ligação dos cubos: ${tipos.map(x => x.nome).join(", ")} na tabela fato geral`} viewBox={`0 -6 ${W} ${H + 12}`} style={{ width: "100%", maxWidth: W, height: "auto", display: "block", margin: "0 auto" }}>
    <defs><marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#64748b" /></marker></defs>
    {caixas.map(c => <line key={c.t} x1={WL} y1={oE + c.y + c.h / 2} x2={xD - 2} y2={yF + hF / 2} stroke="#64748b" strokeWidth="1.8" markerEnd="url(#seta)" />)}
    {caixas.map(c => <Caixa key={c.t} x={0} y={oE + c.y} w={WL} titulo={c.t} subtitulo={c.sub} linhas={c.ls} cor={c.cor} />)}
    <Caixa x={xD} y={yF} w={WD} titulo={nome || "Fato geral"} subtitulo={f ? `TABELA FATO NOVA · 1 LINHA POR ${String(p.tipo).toUpperCase()}` : "TABELA FATO GERAL (NOVA)"} secoes={secoes} cor={COR.fato} />
  </svg>;
}
