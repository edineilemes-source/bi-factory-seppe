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
    { titulo: "Chaves (ligam às dimensões)", linhas: esq.fato.chaves.map(k => ["→", k.dimensao, k.nome, k.coluna]) },
    ...(esq.fato.grupos || [{ medidas: esq.fato.medidas }]).map(g => ({ titulo: g.origem ? "Medidas · " + g.origem : "Medidas (valores)", linhas: g.medidas.map(m =>
      [m.agg === "soma" ? "Σ" : m.agg === "calculo" ? "=" : "#", m.agg === "soma" ? "Soma" : m.agg === "calculo" ? "Cálculo" : "Contagem", m.nome, m.coluna]) })),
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

/* Os cubos (datamarts) e o que liga um ao outro: principal à esquerda, ligados à direita. */
export function LinkDiagram({ lig }) {
  const p = lig.principal, WL = 380, xD = W - 470, wD = 470;
  const linhasP = [["#", "Itens", num(p.itens)], ...(p.medidas || []).map(m => ["Σ", "Medida", m])];
  const linhasL = l => [
    ...(l.chaves || []).map(([a, b]) => ["🔑", "Liga por", b && b !== a ? `${a} = ${b}` : a]),
    ...(l.tempo ? [["📅", "E pelo tempo", `mesmo ${l.tempo[2]}` + (l.tempo[0] ? ` (${l.tempo[0]} = ${l.tempo[1]})` : "")]] : []),
    ...(l.ligadas != null ? [["✓", "Ligados", `${num(l.ligadas)} · fora: ${num(l.fora)}`]] : []),
    ...(l.medidas || []).map(m => ["Σ", "Medida", m])];
  let y = 0;
  const cx = lig.ligados.map(l => { const ls = linhasL(l), h = alturaCaixa(ls.length), r = { l, ls, y, h }; y += h + GAP; return r; });
  const hD = y - GAP, hP = alturaCaixa(linhasP.length), H = Math.max(hD, hP), yP = (H - hP) / 2, oD = (H - hD) / 2;
  return <svg role="img" aria-label={`Ligação dos cubos: ${p.nome} com ${lig.ligados.map(l => l.nome).join(", ")}`} viewBox={`0 -6 ${W} ${H + 12}`} style={{ width: "100%", maxWidth: W, height: "auto", display: "block", margin: "0 auto" }}>
    {cx.map(({ l, y, h }) => <line key={l.nome} x1={WL} y1={yP + hP / 2} x2={xD} y2={oD + y + h / 2} stroke="#94a3b8" strokeWidth="2" />)}
    <Caixa x={0} y={yP} w={WL} titulo={p.nome} subtitulo="CUBO PRINCIPAL · DEFINE OS ITENS" linhas={linhasP} cor={COR.fato} />
    {cx.map(({ l, ls, y }) => <Caixa key={l.nome} x={xD} y={oD + y} w={wD} titulo={l.nome} subtitulo="CUBO LIGADO" linhas={ls} cor={["#0f766e", "#f0fdfa"]} />)}
  </svg>;
}
