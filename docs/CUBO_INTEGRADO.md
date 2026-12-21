# Cubo integrado (juntar assuntos)

Modelagem → **Juntar cubos**. Cada assunto ensinado vira um cubo (datamart); o cubo integrado junta dois
deles numa fato só, ligados por uma chave. Código: `core/cube/integrar.py`; rotas
`POST /api/projects/<pid>/cubes/integrar/{sugerir,diagnostico,construir}`; tela `CubeMerge.jsx`.

## Regras (para os totais não se perderem)
1. **Uma linha por lançamento de origem.** A fato nova tem "Tipo de lançamento" (ex.: Empenho / Liquidação).
   Não se faz junção linha a linha, que repetiria o valor empenhado para cada liquidação.
2. **O ligado herda do principal** as dimensões pela chave (UG, contrato, data/ano do empenho).
   Dimensões com o mesmo nome nos dois ficam do principal (dimensões em comum).
3. **Ligado sem principal fica fora** (liquidação sem empenho): contado e somado na conciliação.
   Principal sem ligado é permitido (empenho não liquidado).
4. **Número que recomeça a cada ano:** se a chave não tem o ano, a liquidação vai para o empenho do ano
   mais recente que não seja posterior à data dela; essas ligações são contadas ("pelo ano mais recente").
5. **Conciliação gravada no manifesto:** total de origem = no cubo integrado + fora da ligação, por medida.

## O que o cubo integrado oferece
- Medidas: as do principal e as do ligado (ex.: Valor empenhado, Valor liquidado) e **Saldo** (diferença).
- Tempo: "Ano/Mês do lançamento" (quando cada fato aconteceu) e "Ano/Mês (empenho)" (exercício do empenho).
- Dimensões só do ligado (credor, elemento) aparecem como "(não se aplica)" nos lançamentos do principal.

## Avisos da conferência
Chave fraca (muitos lançamentos por item), ligação abaixo de 90% e maioria ligada "pelo ano mais recente".

## Fato por chave (padrão desde 2026-12-21)
Pedido do usuário: a fato integrada deve cruzar as chaves — para cada empenho, o total empenhado e o total
liquidado da MESMA chave, lado a lado. Agora há dois grãos (escolha em "Como montar a fato"):

| Grão | Uma linha por | Para que serve |
|---|---|---|
| **chave** (padrão) | empenho (chave + ano) | empenhado × liquidado × saldo de cada empenho; comparar só os que têm liquidação |
| lançamento | empenho/reforço/anulação e cada liquidação | ver quando cada fato aconteceu (mês da liquidação) |

Na fato por chave: Valor empenhado (soma de todas as linhas do empenho), Valor liquidado (soma de todas as
liquidações ligadas àquele empenho; 0 se não houver), Saldo, Nº de liquidações, Nº de empenhos;
"Situação (liquidação)" = Não liquidado / Liquidado parcialmente / Liquidado total / Liquidado acima do empenhado;
primeira e última data de liquidação (com Ano/Mês); dimensões do empenho (UG, contrato, ano/mês do empenho) e,
do ligado, o valor único por empenho (ex.: credor) ou "(vários)", e "(sem liquidação)" quando não há.
O manifesto guarda a conciliação e os totais só das chaves em comum (`integracao.em_comum`).
A sugestão de chave reconhece a mesma dimensão quando um cubo tem "(código)" no nome e o outro não.
